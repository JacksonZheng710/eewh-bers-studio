"""EEWH-2023 hybrid EAC calculation engine (chiller + fan + pump + VRF + individual + Table 2-4.8)."""

from __future__ import annotations

from dataclasses import dataclass, field
import math

from eewh_bers.models import BuildingMeta, DiagnosticItem, FormulaProvenance, HvacConfig, SpaceItem
from eewh_bers.rulesets.registry import (
    EEWH_RS42_RULES,
    HSC_LIMITS,
    SAVING_TECH_RULES,
    get_ruleset,
    lookup_chiller_copci,
    lookup_vrf_cspf_base,
)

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
    rs42_central: float | None = None
    rs42_vrf: float | None = None
    rs42_individual: float | None = None
    rs42_by_eac: float = 0.0
    rs42_weighted: float = 0.0
    rs42_max: float = 16.0
    gf_ren2: float | None = None
    gf_is_central_dominant: bool | None = None
    acs_m2_per_usrt: float | None = None
    hsc_ratio: float | None = None
    hsc_limit: float = 1.35
    hsc_pass: bool | None = None
    provenance: list[FormulaProvenance] = field(default_factory=list)
    diagnostics: list[DiagnosticItem] = field(default_factory=list)


def _finite(val: float, fallback: float = 1.0, lo: float = 0.0, hi: float = 10.0) -> float:
    return fallback if (math.isnan(val) or math.isinf(val)) else max(lo, min(hi, val))


def compute_rs42_score(
    eac: float,
    category: str,
    *,
    gf_cap: float = 18.0,
    ruleset_id: str = "eewh_2023_bc",
    t_factor: float = 0.0,
    rs_factor: float = 0.0,
) -> float:
    """Official EEWH-2019 & EEWH-2023 RS42 / GF Ren2 score for a given EAC value."""
    if category == "GF":
        ren2 = max(0.0, min(1.0, 1.67 - 1.67 * eac))
        return round(ren2 * gf_cap, 3)
    if ruleset_id == "eewh_2019_bc":
        if category in ("RS_DETACHED", "RS_APARTMENT"):
            if eac > 0.80:
                return 0.0
            raw = 10.0 * ((0.80 - eac) / 0.80) + 1.5
            return round(max(0.0, min(6.0, raw)), 3)
        raw = 53.3 * (0.80 - eac) * (1.0 + 0.1 * max(0.0, t_factor) * max(0.0, rs_factor))
        return round(max(0.0, min(16.0, raw)), 3)
    rule = EEWH_RS42_RULES.get(category, EEWH_RS42_RULES["BC"])
    raw = float(rule["coeff"]) * (float(rule["baseline"]) - eac)
    return round(max(0.0, min(float(rule["max_score"]), raw)), 3)


def calculate_eac(hvac: HvacConfig, meta: BuildingMeta, spaces: list[SpaceItem], ruleset_id: str) -> EacOutput:
    out = EacOutput()
    rs = get_ruleset(ruleset_id)
    is_2019 = ruleset_id == "eewh_2019_bc"
    cat = meta.eewhCategory
    cat_rule = EEWH_RS42_RULES.get(cat, EEWH_RS42_RULES["BC"])
    floor_min = float(rs["eac_min_floor"])
    pass_limit = 0.80 if is_2019 else (float(cat_rule["baseline"]) if cat in ("RS_DETACHED", "RS_APARTMENT") else float(rs["eac_pass_threshold"]))
    eac_digits = 2 if ruleset_id in ("eewh_2019_bc", "eewh_2023_bc") else 3
    citation = rs["reference"]
    space_area = {s.id: s.areaM2 * s.count for s in spaces if not s.isExempt}
    total_ac_area = sum(s.areaM2 * s.count for s in spaces if s.isAirConditioned and not s.isExempt)

    # 1. Central chilled-water plant (2.1 chillers + 2.2 fans + 2.3 pumps + Table 2-4.8)
    sum_hc_copci = sum_hc_cop_ht = ps_kw = pt_kw = total_usrt = central_usrt = 0.0
    for ch in hvac.chillers:
        qty = max(1, ch.units)
        hc = ch.capacityUsrt * qty
        total_usrt += hc
        central_usrt += hc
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
        ec = round(_finite((prs * cr + prf * fr + prp * pr + prt) - rm, 1.0, floor_min, 3.0), eac_digits)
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
        total_pipe = round(max(0.0, v.horizontalPipeM) + max(0.0, v.verticalPipeM), 2)
        eq_len = round(total_pipe + 0.5 * (max(0, v.bendCount) + max(0, v.branchCount)), 2)
        if v.pipeLossOverride is not None and 0.5 <= v.pipeLossOverride <= 1.0:
            f_pipe = round(v.pipeLossOverride, 4)
            loss_src = "型錄查表"
        else:
            f_pipe = round(max(0.75, min(1.0, 1.0 - 0.0012 * max(0.0, eq_len - 7.5) - 0.0015 * max(0.0, v.verticalPipeM))), 4)
            loss_src = "自動估算"
        cspf_eff = round(v.cspf * f_pipe, 3)
        cspf_b = v.cspfBaseOverride if (v.cspfBaseOverride and v.cspfBaseOverride > 0) else lookup_vrf_cspf_base(v.outdoorCapacityKw)
        ueac = _finite(cspf_b / max(cspf_eff, MIN_VALID_COP), 1.0, floor_min, 3.0)
        area = v.servedAreaM2 or sum(space_area.get(sid, 0.0) for sid in v.servedSpaceIds)
        vrf_area += area
        vrf_wsum += ueac * (area if area > 0 else v.outdoorCapacityKw)
        total_usrt += v.outdoorCapacityKw / 3.517
        vrf_kw += v.inputPowerKw if v.inputPowerKw > 0 else (v.outdoorCapacityKw / max(v.cspf, 1.0))
        out.provenance.append(FormulaProvenance(
            metric=f"vrf_{v.tag}", label=f"VRF {v.tag} 管損修正 EAC", value=round(ueac, 3),
            formula="L相當 = L水平 + L垂直 + 0.5×(彎頭+分歧管)；實際CSPF = 出廠CSPF × F_pipe；EAC = CSPF_base / 實際CSPF",
            substituted=f"L總={total_pipe}m, L相當={eq_len}m, F_pipe={f_pipe:.4f}({loss_src}) → 實際CSPF={cspf_eff:.3f}, EAC={cspf_b:.2f}/{cspf_eff:.3f}={ueac:.3f}",
            citation=f"{citation}（VRF 多聯式冷媒管損修正）",
        ))
    if hvac.vrfSystems:
        denom = vrf_area if vrf_area > 0 else sum(v.outdoorCapacityKw for v in hvac.vrfSystems if v.outdoorCapacityKw > 0)
        if denom > 0:
            out.eac_vrf = round(max(floor_min, vrf_wsum / denom), eac_digits)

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
            raw_credit = (0.39 * tier_area[1] + 0.29 * tier_area[2] + 0.25 * tier_area[3] + 0.12 * tier_area[4]) / a14
            if is_2019:
                # EEWH-2019 (3rd ed., 2nd printing): no 0.90 non-res multiplier & no INAC
                e14 = max(0.40, 1.0 - raw_credit)
            else:
                base_v = max(0.40, 1.0 - raw_credit * hvac.inacFactor)
                e14 = base_v if is_res else 0.90 * base_v
        e5 = 0.80 if is_2019 else (0.90 if is_res else 0.80)
        out.eac_individual = round(max(floor_min, (e14 * a14 + e5 * a5) / ind_area), eac_digits)
        ind_formula = (
            "[1 - (0.39Ar1+0.29Ar2+0.25Ar3+0.12Ar4)] 與五級(0.8)面積加權（2019年版）"
            if is_2019
            else (
                "0.9×[1 - (0.39Ar1+0.29Ar2+0.25Ar3+0.12Ar4)×INAC] 與五級(0.8)面積加權"
                if not is_res
                else "[1 - (0.39Ar1+0.29Ar2+0.25Ar3+0.12Ar4)×INAC] 與五級(0.9)面積加權"
            )
        )
        out.provenance.append(FormulaProvenance(
            metric="eacIndividual", label="個別空調加權 EAC", value=out.eac_individual,
            formula=ind_formula,
            substituted=f"1~4級 {a14:.1f}m² (EAC={e14:.3f}) + 5級/吊隱 {a5:.1f}m² (EAC={e5:.2f}) → {out.eac_individual:.3f}",
            citation=f"{citation}（個別空調 EAC）",
        ))

    # 4. Hybrid weighted EAC + EEWH-2023 RS42 / Ren2 + Acs / HSC checks
    parts: list[tuple[str, str, float, float]] = []
    eff_central_area = central_area or max(1.0, total_ac_area - vrf_area - ind_area) if out.eac_central is not None else 0.0
    eff_vrf_area = vrf_area or max(1.0, sum(v.outdoorCapacityKw for v in hvac.vrfSystems) * 12.0) if out.eac_vrf is not None else 0.0
    if out.eac_central is not None:
        parts.append(("central", "中央冰水", out.eac_central, eff_central_area))
    if out.eac_vrf is not None:
        parts.append(("vrf", "VRF", out.eac_vrf, eff_vrf_area))
    if out.eac_individual is not None:
        parts.append(("individual", "個別空調", out.eac_individual, ind_area))

    if not parts:
        out.diagnostics.append(DiagnosticItem(id="diag_hvac_empty", severity="error", module="hvac", message="尚未輸入任何空調系統，暫以 EAC = 1.00 估算。"))
    else:
        tw = sum(w for _, _, _, w in parts)
        out.eac_final = round(max(floor_min, sum(v * w for _, _, v, w in parts) / tw), eac_digits)
        out.eac_pass = out.eac_final <= pass_limit
        out.provenance.append(FormulaProvenance(
            metric="eacFinal", label="建築物總空調系統節能效率 EAC", value=out.eac_final,
            formula="Σ(EAC_sys × A_sys) / Σ(A_sys)",
            substituted=f"({' + '.join(f'{n} {v:.3f}×{w:.1f}m²' for _, n, v, w in parts)}) / {tw:.1f}m² = {out.eac_final:.3f}（門檻 ≤ {pass_limit:.2f}）",
            citation=citation,
        ))

        # EEWH-2019 / EEWH-2023 RS42 / GF Ren2 scoring
        is_central_dom = (eff_central_area / tw) > 0.50 if tw > 0 else False
        if cat == "GF":
            gf_cap = float(cat_rule["max_score"]) if is_central_dom else float(cat_rule["max_score_non_central"])
            out.gf_is_central_dominant = is_central_dom
            out.gf_ren2 = round(max(0.0, min(1.0, 1.67 - 1.67 * out.eac_final)), 4)
            out.rs42_max = gf_cap
        elif is_2019 and cat in ("RS_DETACHED", "RS_APARTMENT"):
            gf_cap = 6.0
            out.rs42_max = 6.0
        else:
            gf_cap = float(cat_rule["max_score"])
            out.rs42_max = gf_cap

        sub_scores: list[tuple[str, float, float]] = []
        for kind, _, sub_eac, w in parts:
            sc_i = compute_rs42_score(
                sub_eac, cat, gf_cap=gf_cap, ruleset_id=ruleset_id,
                t_factor=hvac.eewh2019TFactor, rs_factor=hvac.eewh2019RsFactor,
            )
            if kind == "central":
                out.rs42_central = sc_i
            elif kind == "vrf":
                out.rs42_vrf = sc_i
            else:
                out.rs42_individual = sc_i
            sub_scores.append((kind, sc_i, w))

        out.rs42_by_eac = compute_rs42_score(
            out.eac_final, cat, gf_cap=gf_cap, ruleset_id=ruleset_id,
            t_factor=hvac.eewh2019TFactor, rs_factor=hvac.eewh2019RsFactor,
        )
        out.rs42_weighted = round(max(0.0, min(out.rs42_max, sum(sc * w for _, sc, w in sub_scores) / tw)), 3)

        if cat == "GF":
            assert out.gf_ren2 is not None
            out.provenance.append(FormulaProvenance(
                metric="rs42ByEac", label="綠建築廠房空調節能得分（GF Ren2）", value=out.rs42_by_eac, unit="分",
                formula="Ren2 = clamp(1.67 - 1.67 × EAC, 0, 1.0)；得分 = Ren2 × (18 中央型 / 9 非中央型)",
                substituted=f"Ren2 = clamp(1.67 - 1.67×{out.eac_final:.3f}) = {out.gf_ren2:.4f} × {out.rs42_max:.0f} ({'中央型>50%' if is_central_dom else '非中央型≤50%'}) = {out.rs42_by_eac:.3f} 分",
                citation=f"EEWH-GF 廠房類（{'2019' if is_2019 else '2023'}年版）空調節能評估指標 Ren2",
            ))
        elif is_2019 and cat in ("RS_DETACHED", "RS_APARTMENT"):
            out.provenance.append(FormulaProvenance(
                metric="rs42ByEac", label="綠建築空調系統得分 RS42（EEWH-2019 RS 住宿類）", value=out.rs42_by_eac, unit="分",
                formula="EAC ≤ 0.80: clamp(10 × (0.80 - EAC) / 0.80 + 1.5, 0, 6.0)；EAC > 0.80: 0",
                substituted=f"10 × ((0.80 - {out.eac_final:.2f}) / 0.80) + 1.5 = {out.rs42_by_eac:.3f} 分（滿分 6.0，分系統加權 {out.rs42_weighted:.3f} 分）",
                citation="綠建築評估手冊－住宿類（2019年版）系統得分 RS42",
            ))
        elif is_2019:
            mult_19 = 1.0 + 0.1 * hvac.eewh2019TFactor * hvac.eewh2019RsFactor
            out.provenance.append(FormulaProvenance(
                metric="rs42ByEac", label="綠建築空調系統得分 RS42（EEWH-2019 BC 基本型）", value=out.rs42_by_eac, unit="分",
                formula="clamp(53.3 × (0.80 - EAC) × (1 + 0.1 × T × Rs), 0, 16.0)",
                substituted=f"clamp(53.3 × (0.80 - {out.eac_final:.2f}) × {mult_19:.3f}, 0, 16.0) = {out.rs42_by_eac:.3f} 分（分系統加權 {out.rs42_weighted:.3f} 分）",
                citation="綠建築評估手冊－基本型（2019年版三版二刷）系統得分 RS42",
            ))
        else:
            out.provenance.append(FormulaProvenance(
                metric="rs42ByEac", label=f"綠建築空調系統得分 RS42（{cat_rule['label']}）", value=out.rs42_by_eac, unit="分",
                formula=cat_rule["formula"],
                substituted=f"clamp({cat_rule['coeff']} × ({cat_rule['baseline']:.2f} - {out.eac_final:.3f}), 0, {out.rs42_max:.1f}) = {out.rs42_by_eac:.3f} 分（分系統加權 {out.rs42_weighted:.3f} 分）",
                citation=f"{cat_rule['label']}（2023年版）系統得分 RS42",
            ))

    # 5. Acs (m²/USRT) & HSC chiller sizing check
    out.total_chiller_usrt = round(total_usrt, 2)
    out.total_hvac_power_kw = round(ps_kw + sum_pfi + sum_ppi + pt_kw + vrf_kw + ind_kw, 2)
    out.hsc_limit = HSC_LIMITS.get(meta.hscBuildingClass, 1.35)
    if central_usrt > 0 and eff_central_area > 0:
        out.acs_m2_per_usrt = round(eff_central_area / central_usrt, 2)
    design_kw = (
        meta.designCoolingLoadKw
        if (meta.designCoolingLoadKw and meta.designCoolingLoadKw > 0)
        else sum((s.designCoolingLoadKw or 0.0) * s.count for s in spaces if not s.isExempt and (s.designCoolingLoadKw or 0.0) > 0)
    )
    if design_kw > 0 and total_usrt > 0:
        installed_kw = total_usrt * 3.517
        out.hsc_ratio = round(installed_kw / design_kw, 3)
        out.hsc_pass = out.hsc_ratio <= out.hsc_limit
        if not out.hsc_pass:
            out.diagnostics.append(DiagnosticItem(
                id="diag_hsc_exceed", severity="warning", module="hvac", field="designCoolingLoadKw",
                message=f"主機容量合理性 HSC = {out.hsc_ratio:.3f} 超過建議上限 {out.hsc_limit:.2f}（總裝機 {installed_kw:.1f} kW / 設計熱負荷 {design_kw:.1f} kW），建議檢核主機是否過度設計。",
            ))
        out.provenance.append(FormulaProvenance(
            metric="hscRatio", label="主機容量合理性檢核 HSC", value=out.hsc_ratio,
            formula="HSC = (ΣHCi × 3.517) / Q_design_kW",
            substituted=f"({total_usrt:.2f} RT × 3.517) / {design_kw:.1f} kW = {out.hsc_ratio:.3f}（上限 ≤ {out.hsc_limit:.2f}，{'合格' if out.hsc_pass else '偏高'}）",
            citation="EEWH 空調系統節能計算表（主機容量合理性 HSC 檢核）",
        ))
    return out
