"""EEWH-2023 hybrid EAC calculation engine (chiller + fan + pump + VRF + individual + Table 2-4.8)."""

from __future__ import annotations

from dataclasses import dataclass, field
import math

from eewh_bers.models import BuildingMeta, DiagnosticItem, FormulaProvenance, HvacConfig, SpaceItem
from eewh_bers.rulesets.registry import SAVING_TECH_RULES, get_ruleset, lookup_chiller_copci, lookup_vrf_cspf_base

SAVING_TECH_MAP = {r.code: r for r in SAVING_TECH_RULES}
MIN_VALID_COP = 0.1  # Guards against subnormal/zero IEEE-754 overflow (Counterexample #1)


@dataclass
class EacOutput:
    eac_central: float | None = None
    eac_vrf: float | None = None
    eac_individual: float | None = None
    eac_final: float = 1.0
    eac_pass: bool = False
    chiller_ratio: float | None = None
    fan_ratio: float | None = None
    pump_ratio: float | None = None
    rm_credit: float = 0.0
    total_chiller_usrt: float = 0.0
    total_hvac_power_kw: float = 0.0
    provenance: list[FormulaProvenance] = field(default_factory=list)
    diagnostics: list[DiagnosticItem] = field(default_factory=list)


def _finite(val: float, fallback: float = 1.0, lo: float = 0.0, hi: float = 10.0) -> float:
    return fallback if (math.isnan(val) or math.isinf(val)) else max(lo, min(hi, val))


def calculate_eac(hvac: HvacConfig, meta: BuildingMeta, spaces: list[SpaceItem], ruleset_id: str) -> EacOutput:
    out = EacOutput()
    rs = get_ruleset(ruleset_id)
    floor_min, pass_limit, citation = float(rs["eac_min_floor"]), float(rs["eac_pass_threshold"]), rs["reference"]
    space_area = {s.id: s.areaM2 * s.count for s in spaces if not s.isExempt}
    total_ac_area = sum(s.areaM2 * s.count for s in spaces if s.isAirConditioned and not s.isExempt)

    # 1. Central chilled-water plant (2.1 chillers + 2.2 fans + 2.3 pumps + Table 2-4.8)
    sum_hc_copci = sum_hc_cop_ht = ps_kw = pt_kw = total_usrt = 0.0
    for ch in hvac.chillers:
        qty = max(1, ch.units)
        hc = ch.capacityUsrt * qty
        total_usrt += hc
        copci = ch.copciOverride if (ch.copciOverride and ch.copciOverride > 0) else lookup_chiller_copci(ch.chillerType, ch.capacityUsrt)
        if ch.cop < MIN_VALID_COP or not math.isfinite(ch.cop):
            out.diagnostics.append(DiagnosticItem(id=f"diag_ch_cop_{ch.id}", severity="error", module="hvac", targetId=ch.id, field="cop", message=f"冰水主機 {ch.tag}：COP 須 ≥ {MIN_VALID_COP}（避免無效數值或溢位）。"))
            continue
        if ch.cop < copci:
            out.diagnostics.append(DiagnosticItem(id=f"diag_ch_low_{ch.id}", severity="warning", module="hvac", targetId=ch.id, field="cop", message=f"冰水主機 {ch.tag}：COP ({ch.cop:.2f}) 低於法定基準 COPci ({copci:.2f})。"))
        sum_hc_copci += hc * copci
        sum_hc_cop_ht += hc * ch.cop * ch.htFactor
        ps_kw += (ch.inputPowerKw if ch.inputPowerKw > 0 else (ch.capacityUsrt * 3.517 / ch.cop)) * qty
        pt_kw += ch.towerPowerKw * qty

    sum_pfi = sum_pfci = 0.0
    for f in hvac.fans:
        q = max(1, f.units)
        pfi = f.motorPowerKw * q
        pfci = (f.baselinePowerKw * q) if (f.baselinePowerKw and f.baselinePowerKw > 0) else (
            ((f.airflowCmm / 60.0) * f.staticPressurePa / 550.0) * q if (f.mode == "detailed" and f.airflowCmm > 0 and f.staticPressurePa > 0)
            else (f.airflowCmm * 0.022 * q if f.airflowCmm > 0 else pfi)
        )
        sum_pfi += pfi
        sum_pfci += pfci

    sum_ppi = sum_ppci = 0.0
    for p in hvac.pumps:
        q = max(1, p.units)
        ppi = p.motorPowerKw * q
        ppci = (p.baselinePowerKw * q) if (p.baselinePowerKw and p.baselinePowerKw > 0) else (
            ((p.flowLpm / 60.0) * 9.81 * p.headM / 620.0) * q if (p.flowLpm > 0 and p.headM > 0) else ppi
        )
        sum_ppi += ppi
        sum_ppci += ppci

    rm = min(0.50, sum(((s.customAlpha if s.customAlpha is not None else (SAVING_TECH_MAP[s.code].alpha if s.code in SAVING_TECH_MAP else 0.0)) * max(0.0, min(1.0, s.areaRatio))) for s in hvac.savingTechs if s.enabled))
    out.rm_credit = round(rm, 4)

    central_area = hvac.centralServedAreaM2 or sum(space_area.get(sid, 0.0) for ch in hvac.chillers for sid in set(ch.servedSpaceIds))
    if hvac.chillers and sum_hc_cop_ht > 0:
        cr = _finite(sum_hc_copci / sum_hc_cop_ht, 1.0, 0.0, 5.0)
        fr = _finite(sum_pfi / sum_pfci, 1.0, 0.0, 5.0) if sum_pfci > 0 else 1.0
        pr = _finite(sum_ppi / sum_ppci, 1.0, 0.0, 5.0) if sum_ppci > 0 else 1.0
        ptot = ps_kw + sum_pfi + sum_ppi + pt_kw
        prs, prf, prp, prt = (ps_kw / ptot, sum_pfi / ptot, sum_ppi / ptot, pt_kw / ptot) if ptot > 0 else (1.0, 0.0, 0.0, 0.0)
        ec = round(_finite((prs * cr + prf * fr + prp * pr + prt) - rm, 1.0, floor_min, 3.0), 3)
        out.eac_central, out.chiller_ratio, out.fan_ratio, out.pump_ratio = ec, round(cr, 3), round(fr, 3), round(pr, 3)
        out.provenance.append(FormulaProvenance(
            metric="eacCentral", label="中央冰水空調 EAC", value=ec,
            formula="max(0.40, PRs×[Σ(HCi×COPci)/Σ(HCi×COPi×HTi)] + PRf×[ΣPFi/ΣPFci] + PRp×[ΣPPi/ΣPPci] + PRt - Rm)",
            substituted=f"max(0.40, {prs:.3f}×{cr:.3f} + {prf:.3f}×{fr:.3f} + {prp:.3f}×{pr:.3f} + {prt:.3f} - {rm:.3f}) = {ec:.3f}",
            citation=f"{citation}（2.1 主機 / 2.2 風機 / 2.3 水泵 / 表 2-4.8）",
        ))

    # 2. VRF multi-split systems
    vrf_area = vrf_wsum = vrf_kw = 0.0
    for v in hvac.vrfSystems:
        if v.outdoorCapacityKw <= 0 or v.cspf < MIN_VALID_COP:
            out.diagnostics.append(DiagnosticItem(id=f"diag_vrf_{v.id}", severity="error", module="hvac", targetId=v.id, field="outdoorCapacityKw", message=f"VRF 系統 {v.tag}：外機能力須 > 0 且 CSPF ≥ {MIN_VALID_COP}。"))
            continue
        if v.indoorTotalCapacityKw > 0:
            conn = (v.indoorTotalCapacityKw / v.outdoorCapacityKw) * 100.0
            if conn < 50.0 or conn > 130.0:
                out.diagnostics.append(DiagnosticItem(id=f"diag_vrf_conn_{v.id}", severity="warning", module="hvac", targetId=v.id, field="indoorTotalCapacityKw", message=f"VRF 系統 {v.tag}：連結率 {conn:.1f}% 超出建議範圍（50%～130%）。"))
        eq_len = round(max(0.0, v.horizontalPipeM) + 0.5 * max(0, v.bendCount) + 1.0 * max(0, v.branchCount), 2)
        f_pipe = round(max(0.75, min(1.0, 1.0 - 0.0012 * max(0.0, eq_len - 7.5) - 0.0015 * max(0.0, v.verticalPipeM))), 4)
        cspf_b = v.cspfBaseOverride if (v.cspfBaseOverride and v.cspfBaseOverride > 0) else lookup_vrf_cspf_base(v.outdoorCapacityKw)
        ueac = _finite(cspf_b / (v.cspf * f_pipe), 1.0, floor_min, 3.0)
        area = v.servedAreaM2 or sum(space_area.get(sid, 0.0) for sid in v.servedSpaceIds)
        vrf_area += area
        vrf_wsum += ueac * (area if area > 0 else v.outdoorCapacityKw)
        total_usrt += v.outdoorCapacityKw / 3.517
        vrf_kw += v.inputPowerKw if v.inputPowerKw > 0 else (v.outdoorCapacityKw / max(v.cspf, 1.0))
        out.provenance.append(FormulaProvenance(
            metric=f"vrf_{v.tag}", label=f"VRF {v.tag} 配管修正 EAC", value=round(ueac, 3),
            formula="CSPF_base / (CSPF × F_pipe)",
            substituted=f"{cspf_b:.2f} / ({v.cspf:.2f} × {f_pipe:.4f}) [Leq={eq_len}m] = {ueac:.3f}",
            citation=f"{citation}（VRF 多聯式配管修正）",
        ))
    if hvac.vrfSystems:
        denom = vrf_area if vrf_area > 0 else sum(v.outdoorCapacityKw for v in hvac.vrfSystems if v.outdoorCapacityKw > 0)
        if denom > 0:
            out.eac_vrf = round(max(floor_min, vrf_wsum / denom), 3)

    # 3. Individual / Packaged AC (EEWH Table 2-4.14a / 2-4.16)
    tier_area = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    ind_kw = 0.0
    for u in hvac.individualUnits:
        q = max(1, u.units)
        area = u.servedAreaM2 or sum(space_area.get(sid, 0.0) for sid in u.servedSpaceIds) or (u.capacityKw * q * 12.0)
        tier_area[5 if u.acCategory == "ducted_exempt" else int(u.efficiencyTier)] += area
        total_usrt += (u.capacityKw * q) / 3.517
        ind_kw += (u.inputPowerKw * q) if u.inputPowerKw > 0 else (u.capacityKw * q / max(u.cspf, 1.0))

    a14, a5 = sum(tier_area[1:5]), tier_area[5]
    ind_area = a14 + a5
    if ind_area > 0:
        is_res = meta.buildingType == "residential"
        e14 = 0.0
        if a14 > 0:
            credit = (0.39 * tier_area[1] + 0.29 * tier_area[2] + 0.25 * tier_area[3] + 0.12 * tier_area[4]) / a14 * hvac.inacFactor
            base_v = max(0.40, 1.0 - credit)
            e14 = base_v if is_res else 0.90 * base_v
        e5 = 0.90 if is_res else 0.80
        out.eac_individual = round(max(floor_min, (e14 * a14 + e5 * a5) / ind_area), 3)
        out.provenance.append(FormulaProvenance(
            metric="eacIndividual", label="個別空調加權 EAC", value=out.eac_individual,
            formula="0.9×[1 - (0.39Ar1+0.29Ar2+0.25Ar3+0.12Ar4)×INAC] 與五級(0.8)面積加權" if not is_res else "[1 - (0.39Ar1+0.29Ar2+0.25Ar3+0.12Ar4)×INAC] 與五級(0.9)面積加權",
            substituted=f"1~4級 {a14:.1f}m² (EAC={e14:.3f}) + 5級/吊隱 {a5:.1f}m² (EAC={e5:.2f}) → {out.eac_individual:.3f}",
            citation=f"{citation}（表 2-4.14a / 2-4.16）",
        ))

    # 4. Hybrid weighted EAC
    parts: list[tuple[str, float, float]] = []
    if out.eac_central is not None:
        parts.append(("中央冰水", out.eac_central, central_area or max(1.0, total_ac_area - vrf_area - ind_area)))
    if out.eac_vrf is not None:
        parts.append(("VRF", out.eac_vrf, vrf_area or max(1.0, sum(v.outdoorCapacityKw for v in hvac.vrfSystems) * 12.0)))
    if out.eac_individual is not None:
        parts.append(("個別空調", out.eac_individual, ind_area))

    if not parts:
        out.diagnostics.append(DiagnosticItem(id="diag_hvac_empty", severity="error", module="hvac", message="尚未輸入任何空調系統，暫以 EAC = 1.00 估算。"))
    else:
        tw = sum(w for _, _, w in parts)
        out.eac_final = round(max(floor_min, sum(v * w for _, v, w in parts) / tw), 3)
        out.eac_pass = out.eac_final <= pass_limit
        out.provenance.append(FormulaProvenance(
            metric="eacFinal", label="建築物總空調系統節能效率 EAC", value=out.eac_final,
            formula="Σ(EAC_sys × A_sys) / Σ(A_sys)",
            substituted=f"({' + '.join(f'{n} {v:.3f}×{w:.1f}m²' for n, v, w in parts)}) / {tw:.1f}m² = {out.eac_final:.3f}（門檻 ≤ {pass_limit:.2f}）",
            citation=citation,
        ))

    out.total_chiller_usrt = round(total_usrt, 2)
    out.total_hvac_power_kw = round(ps_kw + sum_pfi + sum_ppi + pt_kw + vrf_kw + ind_kw, 2)
    return out
