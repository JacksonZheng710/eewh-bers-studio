"""EEWH-2023 Air-Conditioning Energy Efficiency (EAC) calculation engine.

Supports hybrid buildings combining:
- Central chilled-water plants (2.1 chillers, 2.2 fans, 2.3 pumps, towers, Table 2-4.8)
- VRF multi-split systems (with equivalent pipe length & connection ratio check)
- Individual / packaged AC systems (Tier 1-5 area-weighted formula 2-4.14a / 2-4.16)
"""

from __future__ import annotations

from dataclasses import dataclass, field

from eewh_bers.models import (
    BuildingMeta,
    DiagnosticItem,
    FormulaProvenance,
    HvacConfig,
    SpaceItem,
)
from eewh_bers.rulesets.registry import (
    SAVING_TECH_RULES,
    get_ruleset,
    lookup_chiller_copci,
    lookup_vrf_cspf_base,
)

SAVING_TECH_MAP = {r.code: r for r in SAVING_TECH_RULES}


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


def _vrf_pipe_loss_factor(horiz_m: float, vert_m: float, bends: int, branches: int) -> tuple[float, float]:
    """Return (equivalent_length_m, capacity_correction_factor)."""
    eq_len = max(0.0, horiz_m) + 0.5 * max(0, bends) + 1.0 * max(0, branches)
    excess = max(0.0, eq_len - 7.5)
    factor = 1.0 - 0.0012 * excess - 0.0015 * max(0.0, vert_m)
    return round(eq_len, 2), round(max(0.75, min(1.0, factor)), 4)


def calculate_eac(
    hvac: HvacConfig,
    meta: BuildingMeta,
    spaces: list[SpaceItem],
    ruleset_id: str,
) -> EacOutput:
    out = EacOutput()
    ruleset = get_ruleset(ruleset_id)
    floor_min = float(ruleset.get("eac_min_floor", 0.40))
    pass_limit = float(ruleset.get("eac_pass_threshold", 0.80))
    citation = ruleset.get("reference", "EEWH 2023")

    space_area_map = {s.id: s.areaM2 * s.count for s in spaces if not s.isExempt}
    total_ac_area = sum(s.areaM2 * s.count for s in spaces if s.isAirConditioned and not s.isExempt)

    # ------------------------------------------------------------------
    # 1. Central Chilled-Water Plant (2.1 Chillers + 2.2 Fans + 2.3 Pumps + Table 2-4.8)
    # ------------------------------------------------------------------
    sum_hc_copci = 0.0
    sum_hc_cop_ht = 0.0
    ps_kw = 0.0
    pt_kw = 0.0
    total_usrt = 0.0

    for ch in hvac.chillers:
        qty = max(1, ch.units)
        hc = ch.capacityUsrt * qty
        total_usrt += hc
        copci = ch.copciOverride if (ch.copciOverride and ch.copciOverride > 0) else lookup_chiller_copci(ch.chillerType, ch.capacityUsrt)
        if ch.cop <= 0:
            out.diagnostics.append(
                DiagnosticItem(
                    id=f"diag_ch_cop_{ch.id}",
                    severity="error",
                    module="hvac",
                    targetId=ch.id,
                    field="cop",
                    message=f"冰水主機 {ch.tag}：COP 須大於 0。",
                )
            )
            continue
        if ch.cop < copci:
            out.diagnostics.append(
                DiagnosticItem(
                    id=f"diag_ch_low_{ch.id}",
                    severity="warning",
                    module="hvac",
                    targetId=ch.id,
                    field="cop",
                    message=f"冰水主機 {ch.tag}：實測/型錄 COP ({ch.cop:.2f}) 低於法定基準 COPci ({copci:.2f})。",
                )
            )
        sum_hc_copci += hc * copci
        sum_hc_cop_ht += hc * ch.cop * ch.htFactor
        # If inputPowerKw not provided, derive from capacityUsrt * 3.517 / COP
        unit_kw = ch.inputPowerKw if ch.inputPowerKw > 0 else (ch.capacityUsrt * 3.517 / ch.cop)
        ps_kw += unit_kw * qty
        pt_kw += ch.towerPowerKw * qty

    # 2.2 Fans
    sum_pfi = 0.0
    sum_pfci = 0.0
    for fan in hvac.fans:
        qty = max(1, fan.units)
        pfi = fan.motorPowerKw * qty
        if fan.baselinePowerKw and fan.baselinePowerKw > 0:
            pfci = fan.baselinePowerKw * qty
        elif fan.mode == "detailed" and fan.airflowCmm > 0 and fan.staticPressurePa > 0:
            # Statutory air-side baseline estimate: Q(m3/s)*dP(Pa)/(1000*0.55)
            pfci = ((fan.airflowCmm / 60.0) * fan.staticPressurePa / (1000.0 * 0.55)) * qty
        else:
            # No air-side data fallback: ~1.10x or 0.022 kW/CMM
            pfci = (fan.airflowCmm * 0.022 * qty) if fan.airflowCmm > 0 else pfi
        sum_pfi += pfi
        sum_pfci += pfci

    # 2.3 Pumps
    sum_ppi = 0.0
    sum_ppci = 0.0
    for pmp in hvac.pumps:
        qty = max(1, pmp.units)
        ppi = pmp.motorPowerKw * qty
        if pmp.baselinePowerKw and pmp.baselinePowerKw > 0:
            ppci = pmp.baselinePowerKw * qty
        elif pmp.flowLpm > 0 and pmp.headM > 0:
            # Statutory water-side baseline estimate: (LPM/60 * 9.81 * H) / (1000 * 0.62)
            ppci = ((pmp.flowLpm / 60.0) * 9.81 * pmp.headM / (1000.0 * 0.62)) * qty
        else:
            ppci = ppi
        sum_ppi += ppi
        sum_ppci += ppci

    # Table 2-4.8 Saving Technologies Rm = Σ(α_k * r_k)
    rm_credit = 0.0
    for sel in hvac.savingTechs:
        if not sel.enabled:
            continue
        rule = SAVING_TECH_MAP.get(sel.code)
        alpha = sel.customAlpha if sel.customAlpha is not None else (rule.alpha if rule else 0.0)
        rm_credit += alpha * max(0.0, min(1.0, sel.areaRatio))
    rm_credit = round(min(rm_credit, 0.25), 4)
    out.rm_credit = rm_credit

    central_area = hvac.centralServedAreaM2
    if central_area <= 0 and hvac.chillers:
        served_ids = {sid for ch in hvac.chillers for sid in ch.servedSpaceIds}
        central_area = sum(space_area_map.get(sid, 0.0) for sid in served_ids)

    if hvac.chillers and sum_hc_cop_ht > 0:
        chiller_ratio = sum_hc_copci / sum_hc_cop_ht
        fan_ratio = (sum_pfi / sum_pfci) if sum_pfci > 0 else 1.0
        pump_ratio = (sum_ppi / sum_ppci) if sum_ppci > 0 else 1.0
        p_tot = ps_kw + sum_pfi + sum_ppi + pt_kw
        if p_tot > 0:
            prs = ps_kw / p_tot
            prf = sum_pfi / p_tot
            prp = sum_ppi / p_tot
            prt = pt_kw / p_tot
        else:
            prs, prf, prp, prt = 1.0, 0.0, 0.0, 0.0

        raw_central = (prs * chiller_ratio + prf * fan_ratio + prp * pump_ratio + prt) - rm_credit
        eac_central = round(max(floor_min, raw_central), 3)
        out.eac_central = eac_central
        out.chiller_ratio = round(chiller_ratio, 3)
        out.fan_ratio = round(fan_ratio, 3)
        out.pump_ratio = round(pump_ratio, 3)

        out.provenance.append(
            FormulaProvenance(
                metric="eacCentral",
                label="中央冰水空調 EAC",
                value=eac_central,
                formula="max(0.40, PRs×[Σ(HCi×COPci)/Σ(HCi×COPi×HTi)] + PRf×[ΣPFi/ΣPFci] + PRp×[ΣPPi/ΣPPci] + PRt - Rm)",
                substituted=(
                    f"max(0.40, {prs:.3f}×{chiller_ratio:.3f} + {prf:.3f}×{fan_ratio:.3f} "
                    f"+ {prp:.3f}×{pump_ratio:.3f} + {prt:.3f} - {rm_credit:.3f}) = {eac_central:.3f}"
                ),
                citation=f"{citation}（2.1 主機 / 2.2 風機 / 2.3 水泵 / 表 2-4.8）",
            )
        )

    # ------------------------------------------------------------------
    # 2. VRF Multi-Split Systems
    # ------------------------------------------------------------------
    vrf_area = 0.0
    vrf_weighted_sum = 0.0
    vrf_power_kw = 0.0
    for vrf in hvac.vrfSystems:
        if vrf.outdoorCapacityKw <= 0 or vrf.cspf <= 0:
            out.diagnostics.append(
                DiagnosticItem(
                    id=f"diag_vrf_{vrf.id}",
                    severity="error",
                    module="hvac",
                    targetId=vrf.id,
                    field="outdoorCapacityKw",
                    message=f"VRF 系統 {vrf.tag}：外機能力與 CSPF 須大於 0。",
                )
            )
            continue
        if vrf.indoorTotalCapacityKw > 0:
            conn_pct = (vrf.indoorTotalCapacityKw / vrf.outdoorCapacityKw) * 100.0
            if conn_pct < 50.0 or conn_pct > 130.0:
                out.diagnostics.append(
                    DiagnosticItem(
                        id=f"diag_vrf_conn_{vrf.id}",
                        severity="warning",
                        module="hvac",
                        targetId=vrf.id,
                        field="indoorTotalCapacityKw",
                        message=f"VRF 系統 {vrf.tag}：連結率 {conn_pct:.1f}% 超出建議範圍（50%～130%）。",
                    )
                )
        eq_len, pipe_corr = _vrf_pipe_loss_factor(
            vrf.horizontalPipeM, vrf.verticalPipeM, vrf.bendCount, vrf.branchCount
        )
        cspf_base = (
            vrf.cspfBaseOverride
            if (vrf.cspfBaseOverride and vrf.cspfBaseOverride > 0)
            else lookup_vrf_cspf_base(vrf.outdoorCapacityKw)
        )
        eff_cspf = vrf.cspf * pipe_corr
        unit_eac = max(floor_min, cspf_base / eff_cspf)
        area = vrf.servedAreaM2
        if area <= 0 and vrf.servedSpaceIds:
            area = sum(space_area_map.get(sid, 0.0) for sid in vrf.servedSpaceIds)
        weight = area if area > 0 else vrf.outdoorCapacityKw
        vrf_area += area
        vrf_weighted_sum += unit_eac * weight
        total_usrt += vrf.outdoorCapacityKw / 3.517
        vrf_power_kw += vrf.inputPowerKw if vrf.inputPowerKw > 0 else (vrf.outdoorCapacityKw / max(vrf.cspf, 1.0))

        out.provenance.append(
            FormulaProvenance(
                metric=f"vrf_{vrf.tag}",
                label=f"VRF {vrf.tag} 配管修正 EAC",
                value=round(unit_eac, 3),
                formula="CSPF_base / (CSPF × F_pipe), F_pipe 依等效管長與高低差修正",
                substituted=f"{cspf_base:.2f} / ({vrf.cspf:.2f} × {pipe_corr:.4f}) [Leq={eq_len}m] = {unit_eac:.3f}",
                citation=f"{citation}（VRF 多聯式空調配管修正）",
            )
        )

    if hvac.vrfSystems:
        denom = vrf_area if vrf_area > 0 else sum(v.outdoorCapacityKw for v in hvac.vrfSystems if v.outdoorCapacityKw > 0)
        if denom > 0:
            out.eac_vrf = round(max(floor_min, vrf_weighted_sum / denom), 3)

    # ------------------------------------------------------------------
    # 3. Individual / Packaged AC (EEWH 2023 Table 2-4.14a / 2-4.16)
    # ------------------------------------------------------------------
    tier_areas = {1: 0.0, 2: 0.0, 3: 0.0, 4: 0.0, 5: 0.0}
    ind_power_kw = 0.0
    for unit in hvac.individualUnits:
        qty = max(1, unit.units)
        area = unit.servedAreaM2
        if area <= 0 and unit.servedSpaceIds:
            area = sum(space_area_map.get(sid, 0.0) for sid in unit.servedSpaceIds)
        if area <= 0:
            # Fallback estimate ~12 m2 per kW when user has not entered served area yet
            area = unit.capacityKw * qty * 12.0
        tier = 5 if unit.acCategory == "ducted_exempt" else int(unit.efficiencyTier)
        tier_areas[tier] += area
        total_usrt += (unit.capacityKw * qty) / 3.517
        ind_power_kw += (unit.inputPowerKw * qty) if unit.inputPowerKw > 0 else (unit.capacityKw * qty / max(unit.cspf, 1.0))

    area_1_4 = tier_areas[1] + tier_areas[2] + tier_areas[3] + tier_areas[4]
    area_5 = tier_areas[5]
    ind_total_area = area_1_4 + area_5
    if ind_total_area > 0:
        is_res = meta.buildingType == "residential"
        eac_1_4 = 0.0
        if area_1_4 > 0:
            ar1 = tier_areas[1] / area_1_4
            ar2 = tier_areas[2] / area_1_4
            ar3 = tier_areas[3] / area_1_4
            ar4 = tier_areas[4] / area_1_4
            credit_sum = (0.39 * ar1 + 0.29 * ar2 + 0.25 * ar3 + 0.12 * ar4) * hvac.inacFactor
            base_val = max(0.40, 1.0 - credit_sum)
            eac_1_4 = base_val if is_res else (0.90 * base_val)
        eac_5 = 0.90 if is_res else 0.80
        eac_ind = round(max(floor_min, (eac_1_4 * area_1_4 + eac_5 * area_5) / ind_total_area), 3)
        out.eac_individual = eac_ind
        out.provenance.append(
            FormulaProvenance(
                metric="eacIndividual",
                label="個別空調加權 EAC",
                value=eac_ind,
                formula=(
                    "非住宅: 0.9×[1 - (0.39Ar1+0.29Ar2+0.25Ar3+0.12Ar4)×INAC] 與五級(0.8)面積加權"
                    if not is_res
                    else "住宅: [1 - (0.39Ar1+0.29Ar2+0.25Ar3+0.12Ar4)×INAC] 與五級(0.9)面積加權"
                ),
                substituted=f"1~4級面積 {area_1_4:.1f}m² (EAC={eac_1_4:.3f}) + 5級/吊隱 {area_5:.1f}m² (EAC={eac_5:.2f}) → {eac_ind:.3f}",
                citation=f"{citation}（表 2-4.14a / 2-4.16 個別空調 EAC）",
            )
        )

    # ------------------------------------------------------------------
    # 4. Hybrid Weighted Building EAC
    # ------------------------------------------------------------------
    parts: list[tuple[str, float, float]] = []
    if out.eac_central is not None:
        w_c = central_area if central_area > 0 else max(1.0, total_ac_area - vrf_area - ind_total_area)
        parts.append(("中央冰水", out.eac_central, w_c))
    if out.eac_vrf is not None:
        w_v = vrf_area if vrf_area > 0 else max(1.0, sum(v.outdoorCapacityKw for v in hvac.vrfSystems) * 12.0)
        parts.append(("VRF", out.eac_vrf, w_v))
    if out.eac_individual is not None:
        parts.append(("個別空調", out.eac_individual, ind_total_area))

    if not parts:
        out.eac_final = 1.0
        out.eac_pass = False
        out.diagnostics.append(
            DiagnosticItem(
                id="diag_hvac_empty",
                severity="error",
                module="hvac",
                message="尚未輸入任何空調系統（冰水主機、VRF 或個別空調），暫以 EAC = 1.00 估算。",
            )
        )
    else:
        total_w = sum(w for _, _, w in parts)
        weighted = sum(val * w for _, val, w in parts) / total_w
        out.eac_final = round(max(floor_min, weighted), 3)
        out.eac_pass = out.eac_final <= pass_limit
        parts_desc = " + ".join(f"{name} {val:.3f}×{w:.1f}m²" for name, val, w in parts)
        out.provenance.append(
            FormulaProvenance(
                metric="eacFinal",
                label="建築物總空調系統節能效率 EAC",
                value=out.eac_final,
                formula="Σ(EAC_sys × A_sys) / Σ(A_sys)",
                substituted=f"({parts_desc}) / {total_w:.1f}m² = {out.eac_final:.3f}（合格門檻 ≤ {pass_limit:.2f}）",
                citation=citation,
            )
        )

    out.total_chiller_usrt = round(total_usrt, 2)
    out.total_hvac_power_kw = round(ps_kw + sum_pfi + sum_ppi + pt_kw + vrf_power_kw + ind_power_kw, 2)
    return out
