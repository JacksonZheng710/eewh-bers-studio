"""EEWH-2023 hybrid EAC calculation engine (chiller + fan + pump + VRF + individual + Table 2-4.8)."""

from __future__ import annotations

from dataclasses import dataclass, field
import math

from eewh_bers.models import BuildingMeta, DiagnosticItem, FormulaProvenance, HvacConfig, SpaceItem
from eewh_bers.rulesets.registry import (
    EEWH_RS42_RULES,
    FAN_SUBTYPE_COEFFS,
    HSC_LIMITS,
    LEGACY_SAVING_TECH_RULES,
    SAVING_TECH_RULES,
    get_climate_zone_index,
    get_pd_table,
    get_ruleset,
    get_saving_tech_rules,
    lookup_chiller_copci,
    lookup_vrf_cspf_base,
)
from eewh_bers.suite.engine.efficiency import motor_eff as lookup_motor_eff_table7
from eewh_bers.suite.engine.equipment import hr_pd as calc_hr_pd, sa_design as calc_sa11_design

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

    # 1. Central chilled-water plant (2.1 chillers + 2.2 fans + 2.3 pumps + Table 2-4.8/2-4.10)
    sum_hc_copci = sum_hc_cop_ht = ps_kw = pt_kw = total_usrt = central_usrt = running_usrt = water_cooled_running_usrt = 0.0
    for ch in hvac.chillers:
        qty = max(1, ch.units)
        run_qty = max(0, qty - max(0, ch.backupUnits))
        hc = ch.capacityUsrt * qty
        run_hc = ch.capacityUsrt * run_qty
        total_usrt += hc
        central_usrt += hc
        running_usrt += run_hc
        if "氣冷" not in (ch.chillerType or "") and "air" not in (ch.chillerType or "").lower():
            water_cooled_running_usrt += run_hc
        copci = ch.copciOverride if (ch.copciOverride and ch.copciOverride > 0) else lookup_chiller_copci(ch.chillerType, ch.capacityUsrt)
        if ch.cop < MIN_VALID_COP or not math.isfinite(ch.cop):
            out.diagnostics.append(DiagnosticItem(id=f"diag_ch_cop_{ch.id}", severity="error", module="hvac", targetId=ch.id, field="cop", message=f"冰水主機 {ch.tag}：COP 須 ≥ {MIN_VALID_COP}（避免無效數值或溢位）。"))
            continue
        if ch.cop < copci:
            out.diagnostics.append(DiagnosticItem(id=f"diag_ch_low_{ch.id}", severity="warning", module="hvac", targetId=ch.id, field="cop", message=f"冰水主機 {ch.tag}：COP ({ch.cop:.2f}) 低於法定基準 COPci ({copci:.2f})。"))
        sum_hc_copci += hc * copci
        sum_hc_cop_ht += hc * ch.cop * ch.htFactor * ch.heatRejFactor
        ps_kw += (ch.inputPowerKw if ch.inputPowerKw > 0 else (ch.capacityUsrt * 3.517 / ch.cop)) * run_qty
        pt_kw += ch.towerPowerKw * run_qty

    # 2.2 Fans: PFci is strictly computed by backend per eq. (2-4.13b) & (2-4.14)
    pd_map = {item.code: item.pd_pa for item in get_pd_table(ruleset_id)}
    pd_table_ref = "2019 表 2-4.9" if is_2019 else "2023 表 2-4.7"
    sum_pfi = sum_pfci = 0.0
    for f in hvac.fans:
        q = max(1, f.units)
        pfi = f.motorPowerKw * q
        sub_type = f.fanSubType
        if sub_type == "ahu" and f.systemType == "FCU":
            sub_type = "fcu_concealed"
        coeff_info = FAN_SUBTYPE_COEFFS.get(sub_type, FAN_SUBTYPE_COEFFS["ahu"])
        sai_raw_lps = f.airflowCmm * 1000.0 / 60.0  # 1 CMM = 1000/60 L/s
        sai_lps = calc_sa11_design(sai_raw_lps, f.coolingCapacityKw) if (f.useSa11Correction and f.coolingCapacityKw > 0) else sai_raw_lps
        if sai_lps > 0:
            if sub_type == "ahu":
                pd_pa = sum(pd_map.get(c, 0.0) for c in f.pdItems) + max(0.0, f.pdCustomPa) + calc_hr_pd(f.heatRecoveryEff)
                pwi = sai_lps * 0.0021 + (pd_pa * sai_lps / 650000.0)
                if f.autoMotorEff and f.motorPowerKw > 0:
                    fme = lookup_motor_eff_table7(f.motorPowerKw, f.motorPoles)
                else:
                    fme = max(0.5, min(1.0, f.fmeEfficiency if f.fmeEfficiency > 0 else float(coeff_info["defaultFme"])))
            else:
                pwi = sai_lps * float(coeff_info["coeff"])
                fme = max(0.5, min(1.0, f.fmeEfficiency if f.fmeEfficiency > 0 else 1.0))
            pfci = (pwi / fme) * q
        elif f.baselinePowerKw and f.baselinePowerKw > 0:
            # Backward compatibility only for legacy/imported summary rows with airflowCmm == 0
            pfci = f.baselinePowerKw * q
        else:
            pfci = pfi
        sum_pfi += pfi
        sum_pfci += pfci

    # 2.3 Pumps: PPci is strictly computed by backend per eq. (2-4.13a)
    # PPci = 0.698 × SWci + 0.372 × SWhi (SWci = 0.0379 L/s/kW, SWhi = 0.0427 L/s/kW)
    # Note: backup chillers are included in HC, NOT in running pump capacity PPc.
    sum_ppi = 0.0
    chilled_pumps = [p for p in hvac.pumps if p.pumpRole in ("chilled", "secondary")]
    cond_pumps = [p for p in hvac.pumps if p.pumpRole == "condenser"]
    for p in hvac.pumps:
        sum_ppi += p.motorPowerKw * max(1, p.units)

    swci_lps = swhi_lps = ppci_c = ppci_h = 0.0
    legacy_pump_summary = bool(hvac.pumps) and all((p.baselinePowerKw and p.baselinePowerKw > 0 and p.flowLpm == 0 and p.servedCapacityUsrt is None) for p in hvac.pumps)
    if legacy_pump_summary:
        sum_ppci = sum((p.baselinePowerKw or 0.0) * max(1, p.units) for p in hvac.pumps)
    else:
        eff_run_rt = running_usrt if running_usrt > 0 else central_usrt
        eff_cw_rt = water_cooled_running_usrt if water_cooled_running_usrt > 0 else eff_run_rt
        if chilled_pumps:
            explicit_ch_rt = sum((p.servedCapacityUsrt or 0.0) * max(1, p.units) for p in chilled_pumps if (p.servedCapacityUsrt or 0.0) > 0)
            ch_kw = (explicit_ch_rt if explicit_ch_rt > 0 else eff_run_rt) * 3.516
            if ch_kw > 0:
                swci_lps = ch_kw * 0.0379
                ppci_c = 0.698 * swci_lps
        if cond_pumps:
            explicit_cw_rt = sum((p.servedCapacityUsrt or 0.0) * max(1, p.units) for p in cond_pumps if (p.servedCapacityUsrt or 0.0) > 0)
            cw_kw = (explicit_cw_rt if explicit_cw_rt > 0 else eff_cw_rt) * 3.516
            if cw_kw > 0:
                swhi_lps = cw_kw * 0.0427
                ppci_h = 0.372 * swhi_lps
        sum_ppci = (ppci_c + ppci_h) if (ppci_c + ppci_h) > 0 else sum_ppi

    # Table 2-4.8 (2023) / Table 2-4.10 (2019) saving techs with α3~α5 dependency (*1), BEMS 60% (*4), & exist opStatus
    active_tech_rules = {r.code: r for r in get_saving_tech_rules(ruleset_id)}
    climate_idx = get_climate_zone_index(meta.city)
    dep_group_sums: dict[str, float] = {"a3": 0.0, "a4": 0.0, "a5": 0.0}
    non_dep_rm = 0.0
    for s in hvac.savingTechs:
        if not s.enabled:
            continue
        rule = active_tech_rules.get(s.code) or LEGACY_SAVING_TECH_RULES.get(s.code)
        if rule is None and s.customAlpha is None:
            continue
        if s.customAlpha is not None:
            eff_alpha = s.customAlpha
        elif rule is not None:
            if rule.is_climate_a5 and rule.climate_alphas:
                eff_alpha = rule.climate_alphas[climate_idx]
            elif s.systemKind == "fcu" and rule.alpha_fcu is not None:
                eff_alpha = rule.alpha_fcu
            elif s.systemKind == "vrf" and rule.alpha_vrf is not None:
                eff_alpha = rule.alpha_vrf
            elif s.systemKind == "ahu" and rule.alpha_ahu is not None:
                eff_alpha = rule.alpha_ahu
            else:
                eff_alpha = rule.alpha
            if rule.is_bems and s.bemsHeatSourceOnly:
                eff_alpha *= 0.60
            if rule.code in ("A8_B", "A8_A"):
                out.diagnostics.append(DiagnosticItem(
                    id=f"diag_bems_cx_{rule.code}", severity="info", module="hvac", field="savingTechs",
                    message=f"{rule.label}：依手冊 *4 規定，採用 B 級或 A 級 BEMS 須檢附 Cx 報告確認具該等級功能始得計分。",
                ))
        else:
            eff_alpha = 0.0
        contrib = eff_alpha * max(0.0, min(1.0, s.areaRatio)) * max(0.0, min(1.0, s.opStatusFactor))
        if rule is not None and rule.dep_group in dep_group_sums:
            dep_group_sums[rule.dep_group] += contrib
        else:
            non_dep_rm += contrib

    active_dep_groups = [k for k, v in dep_group_sums.items() if v > 0]
    dep_mult = 0.80 if len(active_dep_groups) >= 3 else (0.90 if len(active_dep_groups) == 2 else 1.0)
    dep_raw = sum(dep_group_sums.values())
    dep_final = dep_raw * dep_mult
    r_max = 0.40 if ruleset_id in ("bersn_2024", "eberse_2024", "eewh_2026_bc", "eewh_2026_rs") else 0.30
    rm = min(r_max, non_dep_rm + dep_final)
    out.rm_credit = round(rm, 4)
    if len(active_dep_groups) >= 2:
        out.provenance.append(FormulaProvenance(
            metric="rmCredit", label="表 2-4.8 節能優惠 Rm（含 α3~α5 相依折減）", value=out.rm_credit,
            formula=f"Rm = min({r_max:.2f}, 其他項 + (α3γ3 + α4γ4 + α5γ5) × 相依係數[兩項0.9 / 三項0.8])",
            substituted=f"其他 {non_dep_rm:.4f} + 相依組({','.join(active_dep_groups)}) {dep_raw:.4f} × {dep_mult:.1f} = {out.rm_credit:.4f}",
            citation=f"{citation}（{'2019 表 2-4.10' if is_2019 else '2023/2024 表 2-4.8'} 附註 *1）",
        ))

    # BW facade window-load penalty factor (2024 BERS Appendix 2 eq. 7: TOR >= 50%)
    if hvac.bwFactorOverride is not None and hvac.bwFactorOverride >= 1.0:
        bw = hvac.bwFactorOverride
    elif hvac.bwTorRatio >= 0.50:
        bw = max(1.0, 1.0 + (hvac.bwTorRatio - 0.50) / 1.5 + hvac.bwHorRatio / max(1, hvac.bwFloors))
    else:
        bw = 1.0

    chiller_area_sum = sum(ch.servedAreaM2 for ch in hvac.chillers if ch.servedAreaM2 > 0)
    central_area = chiller_area_sum or hvac.centralServedAreaM2 or sum(space_area.get(sid, 0.0) for ch in hvac.chillers for sid in set(ch.servedSpaceIds))
    if hvac.chillers and sum_hc_cop_ht > 0:
        cr = _finite(sum_hc_copci / sum_hc_cop_ht, 1.0, 0.0, 5.0)
        fr = _finite(sum_pfi / sum_pfci, 1.0, 0.0, 5.0) if sum_pfci > 0 else 1.0
        pr = _finite(sum_ppi / sum_ppci, 1.0, 0.0, 5.0) if sum_ppci > 0 else 1.0
        ptot = ps_kw + sum_pfi + sum_ppi + pt_kw
        prs, prf, prp, prt = (ps_kw / ptot, sum_pfi / ptot, sum_ppi / ptot, pt_kw / ptot) if ptot > 0 else (1.0, 0.0, 0.0, 0.0)

        use_small_50rt = (hvac.smallCentralMode == "force_small") or (hvac.smallCentralMode == "auto" and 0 < central_usrt <= 50.0)
        if use_small_50rt:
            ee_val = hvac.smallCentralEe if hvac.smallCentralEe > 0 else round(max(0.0, min(0.60, (1.0 - cr) + rm)), 4)
            ec = round(_finite(1.0 - ee_val, 1.0, floor_min, 3.0), eac_digits)
            out.eac_central, out.chiller_ratio, out.fan_ratio, out.pump_ratio = ec, round(cr, 3), round(fr, 3), round(pr, 3)
            out.diagnostics.append(DiagnosticItem(
                id="diag_small_50rt", severity="info", module="hvac", field="chillers",
                message=f"中央冰水主機總容量 {central_usrt:.1f} USRT ≤ 50 USRT，依式 (2-4.15) 採用簡易式 EAC = 1.0 - EE（EE={ee_val:.3f}），無須另計大於 50RT 之送風／送水功率比。",
            ))
            out.provenance.append(FormulaProvenance(
                metric="eacCentral", label="中央冰水空調 EAC（≤ 50 USRT 簡易式）", value=ec,
                formula="EAC = max(0.40, 1.0 - EE)  [式 2-4.15：主機總容量 ≤ 50 USRT]",
                substituted=f"max(0.40, 1.0 - {ee_val:.3f}) = {ec:.3f}（總噸位 {central_usrt:.1f} USRT）",
                citation=f"{citation}（式 2-4.15：低於 50RT 中央空調計算方法）",
            ))
        else:
            ace = bw * (prs * cr + prf * fr + prp * pr + prt)
            ec = round(_finite(ace - rm, 1.0, floor_min, 3.0), eac_digits)
            out.eac_central, out.chiller_ratio, out.fan_ratio, out.pump_ratio = ec, round(cr, 3), round(fr, 3), round(pr, 3)
            bw_prefix = f"{bw:.3f}×" if bw > 1.0 else ""
            out.provenance.append(FormulaProvenance(
                metric="eacCentral", label="中央冰水空調 EAC", value=ec,
                formula="max(0.40, BW×(PRs×[Σ(HCi×COPci)/Σ(HCi×COPi×HTi×散熱)] + PRf×[ΣPFi/ΣPFci] + PRp×[ΣPPi/ΣPPci] + PRt) - Rm)",
                substituted=f"max(0.40, {bw_prefix}({prs:.3f}×{cr:.3f} + {prf:.3f}×{fr:.3f} + {prp:.3f}×{pr:.3f} + {prt:.3f}) - {rm:.3f}) = {ec:.3f}",
                citation=f"{citation}（2.1 主機 / 2.2 風機式 2-4.13b·{pd_table_ref} / 2.3 水泵式 2-4.13a / {'表 2-4.10' if is_2019 else '表 2-4.8'}）",
            ))
            if hvac.fans:
                out.provenance.append(FormulaProvenance(
                    metric="fanRatio", label="2.2 送風系統效率比 ΣPFi / ΣPFci", value=round(fr, 3),
                    formula="PFci = PWi / FMe（式 2-4.13b & 2-4.14，AHU 含 PD 壓降調整值）",
                    substituted=f"ΣPFi={sum_pfi:.2f} kW / ΣPFci={sum_pfci:.2f} kW = {fr:.3f}",
                    citation=f"{citation}（式 2-4.13b、2-4.14、{pd_table_ref}）",
                ))
            if hvac.pumps:
                out.provenance.append(FormulaProvenance(
                    metric="pumpRatio", label="2.3 送水系統效率比 ΣPPi / ΣPPci", value=round(pr, 3),
                    formula="PPci = 0.698×SWci + 0.372×SWhi（式 2-4.13a，SWci=0.0379, SWhi=0.0427 L/s/kW）",
                    substituted=f"ΣPPi={sum_ppi:.2f} kW / ΣPPci=({ppci_c:.2f}+{ppci_h:.2f}={sum_ppci:.2f} kW) = {pr:.3f}",
                    citation=f"{citation}（式 2-4.13a）",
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
