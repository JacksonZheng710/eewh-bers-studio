"""Unified BERS (EL + dual-track EEV + BERSn / E-BERSe 2024) engine with fast streaming hash & memoization."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from typing import Any

from eewh_bers import ENGINE_VERSION
from eewh_bers.calc.eac import calculate_eac
from eewh_bers.models import (
    DiagnosticItem,
    EnvelopeConfig,
    FormulaProvenance,
    LightingEntry,
    Project,
    Scenario,
    ScenarioCalculationResult,
    SpaceItem,
)
from eewh_bers.rulesets.registry import BERS_RATING_TIERS, EEWH_RS42_RULES, ZONE_BENCHMARKS, get_ruleset


def _hash_shared(project: Project) -> bytes:
    m = project.meta
    shared = (
        ENGINE_VERSION, project.assessmentMode, project.rulesetId,
        m.projectName, m.city, m.buildingType, m.ur, m.cfe, m.beta1,
        m.weightA, m.weightB, m.weightC, m.es, m.elevatorEf, m.hotWaterHpcKw, m.ehwe,
        m.eewhCategory, m.designCoolingLoadKw, m.hscBuildingClass,
        [(s.id, s.floor, s.name, s.count, s.areaM2, s.zoneCode, s.isAirConditioned, s.isExempt, s.aeuiOverride, s.leuiOverride, s.eeuiOverride, s.designCoolingLoadKw) for s in project.spaces],
    )
    return hashlib.blake2b(repr(shared).encode("utf-8"), digest_size=8).digest()


def compute_scenario_input_hash(project: Project, scenario: Scenario, *, shared_digest: bytes | None = None) -> str:
    """Fast C-level tuple repr blake2b fingerprint (shares building digest across scenarios)."""
    hv, env = scenario.hvac, scenario.envelope
    payload = (
        shared_digest if shared_digest is not None else _hash_shared(project),
        hv.centralServedAreaM2, hv.inacFactor, hv.eewh2019TFactor, hv.eewh2019RsFactor,
        [(c.id, c.tag, c.chillerType, c.capacityUsrt, c.cop, c.copciOverride, c.htFactor, c.inputPowerKw, c.towerPowerKw, c.units, tuple(c.servedSpaceIds)) for c in hv.chillers],
        [(f.id, f.tag, f.systemType, f.mode, f.airflowCmm, f.staticPressurePa, f.motorPowerKw, f.baselinePowerKw, f.units) for f in hv.fans],
        [(p.id, p.tag, p.pumpRole, p.flowLpm, p.headM, p.motorPowerKw, p.baselinePowerKw, p.units) for p in hv.pumps],
        [(v.id, v.tag, v.outdoorCapacityKw, v.indoorTotalCapacityKw, v.cspf, v.cspfBaseOverride, v.inputPowerKw, v.horizontalPipeM, v.verticalPipeM, v.bendCount, v.branchCount, v.pipeLossOverride, v.servedAreaM2, tuple(v.servedSpaceIds)) for v in hv.vrfSystems],
        [(u.id, u.tag, u.acCategory, u.capacityKw, u.cspf, u.inputPowerKw, u.efficiencyTier, u.units, u.servedAreaM2, tuple(u.servedSpaceIds)) for u in hv.individualUnits],
        [(t.code, t.enabled, t.areaRatio, t.customAlpha) for t in hv.savingTechs],
        [(l.id, l.spaceId, l.wattsPerUnit, l.quantity, l.controlFactor, l.sampledAreaM2, l.lpdBaseOverride) for l in scenario.lighting],
        env.mode, env.direct.eevValue, env.direct.envload, env.direct.req, env.direct.sourceNote,
        env.simplified.roofAreaM2, env.simplified.roofUValue, env.simplified.wallAreaM2,
        env.simplified.windowAreaM2, env.simplified.windowShgc, env.simplified.shadingFactorKi,
        scenario.extras.pvAnnualKwh, scenario.extras.renewableBonusFactor, scenario.extras.renewableBonusScore,
    )
    return hashlib.blake2b(repr(payload).encode("utf-8"), digest_size=8).hexdigest()


def _calc_lighting(entries: list[LightingEntry], eval_area: float, baseline_watts: float, citation: str):
    diags: list[DiagnosticItem] = []
    provs: list[FormulaProvenance] = []
    sampled_area = sum(e.sampledAreaM2 for e in entries if e.sampledAreaM2 and e.sampledAreaM2 > 0)
    if sampled_area > 0:
        eff_area = sampled_area
        eff_base_w = sum(e.sampledAreaM2 * (e.lpdBaseOverride if (e.lpdBaseOverride and e.lpdBaseOverride > 0) else 15.0) for e in entries if e.sampledAreaM2 and e.sampledAreaM2 > 0)
    else:
        eff_area, eff_base_w = eval_area, baseline_watts
    if eff_area <= 0:
        diags.append(DiagnosticItem(id="diag_lgt_no_area", severity="warning", module="spaces", message="尚未輸入有效的評估樓地板面積，照明 EL 暫以 1.00 估算。"))
        return 0.0, 0.0, 12.0, 1.0, provs, diags
    base_lpd = round(eff_base_w / eff_area, 2)
    if not entries:
        diags.append(DiagnosticItem(id="diag_lgt_empty", severity="warning", module="lighting", message="尚未輸入燈具清單，照明效率 EL 暫以 1.00 估算。"))
        return 0.0, 0.0, base_lpd, 1.0, provs, diags
    total_w = sum(e.wattsPerUnit * e.quantity for e in entries)
    eff_w = sum(e.wattsPerUnit * e.quantity * e.controlFactor for e in entries)
    avg_lpd = round(total_w / eff_area, 2)
    el = round(max(0.40, min(2.0, eff_w / eff_base_w)), 3) if eff_base_w > 0 else 1.0
    if el > 1.0:
        diags.append(DiagnosticItem(id="diag_lgt_high", severity="warning", module="lighting", message=f"目前照明效率 EL = {el:.3f} 高於基準 1.00（平均 LPD {avg_lpd:.2f} vs 基準 {base_lpd:.2f} W/m²）。"))
    provs.append(FormulaProvenance(
        metric="elFinal", label="照明系統節能效率 EL", value=el,
        formula="EL = Σ(燈具瓦數 × 數量 × 控制係數) / Σ(取樣或評估面積 × 基準 LPD)",
        substituted=f"{eff_w:.1f} W / {eff_base_w:.1f} W (平均 LPD {avg_lpd:.2f} / 基準 {base_lpd:.2f} W/m²) = {el:.3f}",
        citation=f"{citation}（照明系統節能效率 EL）",
    ))
    return round(total_w, 1), avg_lpd, base_lpd, el, provs, diags


def _calc_envelope(env: EnvelopeConfig, citation: str):
    diags: list[DiagnosticItem] = []
    if env.mode == "direct_input":
        v = round(env.direct.eevValue, 3)
        return v, [FormulaProvenance(metric="eevFinal", label="建築外殼節能效率 EEV（外部直接輸入）", value=v, formula="直接採用外部／建築師提供之 EEV", substituted=f"EEV = {v:.3f}（來源：{env.direct.sourceNote or '直接輸入'}）", citation=f"{citation}（外殼雙軌模式）")], diags
    s = env.simplified
    if s.wallAreaM2 <= 0 and s.roofAreaM2 <= 0:
        diags.append(DiagnosticItem(id="diag_env_empty", severity="warning", module="envelope", message="簡易外殼計算尚未輸入屋頂或外牆面積，暫以預設 EEV = 0.20 估算。"))
        return 0.20, [], diags
    roof_sc = max(0.0, min(1.0, (0.80 - s.roofUValue) / 0.80)) if s.roofAreaM2 > 0 else 0.0
    wwr = (s.windowAreaM2 / s.wallAreaM2) if s.wallAreaM2 > 0 else 0.0
    if wwr > 1.0:
        diags.append(DiagnosticItem(id="diag_env_wwr", severity="error", module="envelope", field="windowAreaM2", message=f"開窗面積 ({s.windowAreaM2:.1f} m²) 大於外牆總面積 ({s.wallAreaM2:.1f} m²)。"))
        wwr = 1.0
    facade_sc = max(0.0, min(1.0, (0.1575 - wwr * s.windowShgc * s.shadingFactorKi) / 0.1575)) if s.wallAreaM2 > 0 else 0.0
    eev = round(max(0.0, min(0.80, 0.20 + 0.60 * (0.30 * roof_sc + 0.70 * facade_sc))), 3)
    return eev, [FormulaProvenance(metric="eevFinal", label="建築外殼節能效率 EEV（簡易自算）", value=eev, formula="EEV = 0.20 + 0.60×[0.30×屋頂隔熱比 + 0.70×立面日射遮陽比]", substituted=f"U_roof={s.roofUValue:.2f}, WWR={wwr:.2f}, SHGC×Ki={s.windowShgc*s.shadingFactorKi:.2f} → EEV={eev:.3f}", citation=f"{citation}（簡易外殼估算）")], diags


def calculate_scenario(project: Project, scenario: Scenario, *, precomputed_hash: str | None = None) -> ScenarioCalculationResult:
    input_hash = precomputed_hash or compute_scenario_input_hash(project, scenario)
    if scenario.result is not None and not scenario.stale and scenario.result.inputHash == input_hash:
        return scenario.result

    citation = get_ruleset(project.rulesetId)["reference"]
    diags: list[DiagnosticItem] = []
    provs: list[FormulaProvenance] = []

    # Single-pass area & zoning benchmark aggregation
    total_area = exempt_area = eval_area = ac_area = 0.0
    aeui_sum = leui_sum = eeui_sum = base_lgt_w = 0.0
    default_zb = ZONE_BENCHMARKS["B2_OFFICE"]
    for s in project.spaces:
        a = s.areaM2 * s.count
        total_area += a
        if s.areaM2 <= 0:
            diags.append(DiagnosticItem(id=f"diag_spc_area_{s.id}", severity="error", module="spaces", targetId=s.id, field="areaM2", message=f"空間「{s.name}」樓地板面積須大於 0 m²。"))
        if s.isExempt:
            exempt_area += a
        else:
            eval_area += a
            if s.isAirConditioned:
                ac_area += a
            zb = ZONE_BENCHMARKS.get(s.zoneCode)
            if zb is None:
                diags.append(DiagnosticItem(id=f"diag_spc_zone_{s.id}", severity="error", module="spaces", targetId=s.id, field="zoneCode", message=f"空間「{s.name}」尚未指定有效耗能分區。"))
                zb = default_zb
            aeui_sum += a * (s.aeuiOverride if s.aeuiOverride is not None else zb.aeui)
            leui_sum += a * (s.leuiOverride if s.leuiOverride is not None else zb.leui)
            eeui_sum += a * (s.eeuiOverride if s.eeuiOverride is not None else zb.eeui)
            base_lgt_w += a * zb.lpd_base

    if eval_area <= 0:
        diags.append(DiagnosticItem(id="diag_no_eval_area", severity="error", module="spaces", message="專案尚未有任何非免評估空間面積。"))

    eac = calculate_eac(scenario.hvac, project.meta, project.spaces, project.rulesetId)
    tot_lgt_w, avg_lpd, base_lpd, el_final, lgt_provs, lgt_diags = _calc_lighting(scenario.lighting, eval_area, base_lgt_w, citation)
    eev_final, env_provs, env_diags = _calc_envelope(scenario.envelope, citation)

    diags.extend(eac.diagnostics)
    provs.extend(eac.provenance)
    if project.assessmentMode == "bers_full":
        diags.extend(lgt_diags)
        diags.extend(env_diags)
    provs.extend(lgt_provs)
    provs.extend(env_provs)

    aeui, leui, eeui = (aeui_sum / eval_area, leui_sum / eval_area, eeui_sum / eval_area) if eval_area > 0 else (33.6, 28.2, 18.8)
    m = project.meta
    ht_eui = (m.elevatorEf * (aeui + leui + eeui) / 0.9) if m.elevatorEf > 0 else 0.0
    hp_eui = (m.hotWaterHpcKw * 8.0 * 365.0 * 0.7 / eval_area) if (m.hotWaterHpcKw > 0 and eval_area > 0) else 0.0

    active = aeui + leui + ht_eui + hp_eui
    euin, euig, euimax = m.ur * (0.5 * active + eeui), m.ur * (0.8 * active + eeui), m.ur * (2.0 * active + eeui)

    eac_eff = max(0.0, eac.eac_final - eev_final * m.es)
    if m.weightC > 0 and (m.weightA + m.weightB + m.weightC) > 0:
        ws = m.weightA + m.weightB + m.weightC
        si_star = (m.weightA / ws) * eac_eff + (m.weightB / ws) * el_final + (m.weightC / ws) * m.ehwe
        si_formula = "(a/(a+b+c))×(EAC - EEV×Es) + (b/(a+b+c))×EL + (c/(a+b+c))×EHWe"
    else:
        si_star = m.weightA * eac_eff + m.weightB * el_final
        si_formula = "a×(EAC - EEV×Es) + b×EL"

    base_score = (50.0 + 40.0 * (0.8 - si_star) / 0.3) if si_star <= 0.8 else (50.0 * (2.0 - si_star) / 1.2)
    score = max(0.0, min(100.0, base_score * (1.0 + scenario.extras.renewableBonusFactor) + scenario.extras.renewableBonusScore))
    eui_raw = (euig + (50.0 - score) * (euimax - euig) / 50.0) if score <= 50.0 else (euig - (score - 50.0) * (euig - euin) / 40.0)
    pv_offset = (scenario.extras.pvAnnualKwh / eval_area) if (scenario.extras.pvAnnualKwh > 0 and eval_area > 0) else 0.0
    eui_star = max(0.0, eui_raw - pv_offset)
    cei_star = eui_star * m.beta1
    teui = (eui_star / m.cfe) if m.cfe > 0 else eui_star

    tier = next((t for t in BERS_RATING_TIERS if score >= t["min_score"]), BERS_RATING_TIERS[-1])
    pts_next = round(max(0.0, tier["next_score"] - score), 1) if tier["next_score"] is not None else None

    # 2026 EEWH RS3 (BERS SCORE -> Green Building energy indicator score)
    is_rs_2026 = (m.eewhCategory in ("RS_DETACHED", "RS_APARTMENT")) or (m.buildingType == "residential") or (project.rulesetId == "eewh_2026_rs")
    rs3_rule = EEWH_RS42_RULES["RS_APARTMENT"] if is_rs_2026 else EEWH_RS42_RULES["BC"]
    rs3_coeff, rs3_max = float(rs3_rule["rs3_coeff"]), float(rs3_rule["rs3_max"])
    rs3_score = round(max(0.0, min(rs3_max, rs3_coeff * (score - 50.0))), 2)

    provs.extend([
        FormulaProvenance(metric="siStar", label="簡易能效指標 SI*", value=round(si_star, 4), formula=si_formula, substituted=f"{m.weightA:.2f}×({eac.eac_final:.3f}-{eev_final:.3f}×{m.es:.2f})+{m.weightB:.2f}×{el_final:.3f} = {si_star:.4f}", citation=citation),
        FormulaProvenance(metric="score", label="建築能效得分 SCORE", value=round(score, 1), unit="分", formula="SI*≤0.8: 50+40×(0.8-SI*)/0.3；SI*>0.8: 50×(2-SI*)/1.2", substituted=f"{base_score:.2f}×(1+{scenario.extras.renewableBonusFactor:.3f}) + {scenario.extras.renewableBonusScore:.1f} = {score:.1f} 分（{tier['label']}）", citation=citation),
        FormulaProvenance(metric="rs3Bers2026", label="2026 綠建築能效指標得分 RS3", value=rs3_score, unit="分", formula=f"clamp({rs3_coeff:.2f} × (SCORE - 50), 0, {rs3_max:.0f})", substituted=f"clamp({rs3_coeff:.2f} × ({score:.1f} - 50), 0, {rs3_max:.0f}) = {rs3_score:.2f} 分", citation="2026年版綠建築評估手冊（BC 非住宅 34 分 / RS 住宅 30 分）"),
        FormulaProvenance(metric="euiStar", label="耗電密度指標 EUI*", value=round(eui_star, 2), unit="kWh/(m²·yr)", formula="依 SCORE 內插 EUIn/EUIg/EUImax 並扣除 PV", substituted=f"EUIn={euin:.1f}, EUIg={euig:.1f}, EUImax={euimax:.1f}, 原始={eui_raw:.2f} - PV={pv_offset:.2f} = {eui_star:.2f}", citation=citation),
        FormulaProvenance(metric="ceiStar", label="碳排密度指標 CEI*", value=round(cei_star, 2), unit="kgCO2e/(m²·yr)", formula="CEI* = EUI* × β1", substituted=f"{eui_star:.2f} × {m.beta1:.3f} = {cei_star:.2f}", citation=citation),
    ])

    return ScenarioCalculationResult(
        engineVersion=ENGINE_VERSION, rulesetId=project.rulesetId, inputHash=input_hash, calculatedAt=datetime.now(timezone.utc).isoformat(),
        totalFloorAreaM2=round(total_area, 2), evaluatedAreaM2=round(eval_area, 2), exemptAreaM2=round(exempt_area, 2), acAreaM2=round(ac_area, 2),
        eacCentral=eac.eac_central, eacVrf=eac.eac_vrf, eacIndividual=eac.eac_individual, eacFinal=eac.eac_final, eacPass=eac.eac_pass,
        eacChillerRatio=eac.chiller_ratio, eacFanRatio=eac.fan_ratio, eacPumpRatio=eac.pump_ratio, eacRmCredit=eac.rm_credit,
        totalChillerUsrt=eac.total_chiller_usrt, totalHvacPowerKw=eac.total_hvac_power_kw,
        rs42Central=eac.rs42_central, rs42Vrf=eac.rs42_vrf, rs42Individual=eac.rs42_individual,
        rs42ByEac=eac.rs42_by_eac, rs42Weighted=eac.rs42_weighted, rs42Max=eac.rs42_max,
        gfRen2=eac.gf_ren2, gfIsCentralDominant=eac.gf_is_central_dominant,
        rs3Bers2026=rs3_score, rs3Max=rs3_max,
        acsM2PerUsrt=eac.acs_m2_per_usrt, hscRatio=eac.hsc_ratio, hscLimit=eac.hsc_limit, hscPass=eac.hsc_pass,
        totalLightingWatts=tot_lgt_w, averageLpd=avg_lpd, baselineLpd=base_lpd, elFinal=el_final,
        eevFinal=eev_final, eevModeUsed=scenario.envelope.mode,
        siStar=round(si_star, 4), score=round(score, 1), grade=tier["grade"], gradeLabel=tier["label"], nextGrade=tier["next_grade"], pointsToNextGrade=pts_next,
        aeui=round(aeui, 2), leui=round(leui, 2), eeui=round(eeui, 2), htEui=round(ht_eui, 2), hpEui=round(hp_eui, 2),
        euin=round(euin, 2), euig=round(euig, 2), euimax=round(euimax, 2),
        euiStar=round(eui_star, 2), ceiStar=round(cei_star, 2), teui=round(teui, 2), pvOffsetEui=round(pv_offset, 2),
        provenance=provs, diagnostics=diags,
    )


def calculate_all_scenarios(project: Project) -> Project:
    shared = _hash_shared(project)
    out: list[Scenario] = []
    changed = False
    for s in project.scenarios:
        h = compute_scenario_input_hash(project, s, shared_digest=shared)
        if s.result is not None and not s.stale and s.result.inputHash == h:
            out.append(s)
        else:
            changed = True
            out.append(s.model_copy(update={"result": calculate_scenario(project, s, precomputed_hash=h), "stale": False}))
    return project if not changed else project.model_copy(update={"scenarios": out})


def compare_scenarios(base: Scenario, target: Scenario) -> dict[str, Any]:
    if not base.result or not target.result:
        return {"ready": False, "message": "兩個方案皆需完成計算才可並排比較。"}
    b, t = base.result, target.result
    return {
        "ready": True, "baseName": base.name, "targetName": target.name, "baseGrade": b.grade, "targetGrade": t.grade,
        "scoreDelta": round(t.score - b.score, 1), "eacDelta": round(t.eacFinal - b.eacFinal, 3),
        "elDelta": round(t.elFinal - b.elFinal, 3), "eevDelta": round(t.eevFinal - b.eevFinal, 3),
        "euiDelta": round(t.euiStar - b.euiStar, 2), "ceiDelta": round(t.ceiStar - b.ceiStar, 2),
        "energySavingPct": round(((b.euiStar - t.euiStar) / b.euiStar) * 100.0, 1) if b.euiStar > 0 else 0.0,
        "annualKwhSaved": round(max(0.0, (b.euiStar - t.euiStar) * t.evaluatedAreaM2), 0),
        "annualCo2SavedKg": round(max(0.0, (b.ceiStar - t.ceiStar) * t.evaluatedAreaM2), 0),
    }
