"""BERS (BERSn / E-BERSe 2024) master calculation & multi-scenario diff engine."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from eewh_bers import ENGINE_VERSION
from eewh_bers.calc.eac import calculate_eac
from eewh_bers.calc.envelope import calculate_envelope
from eewh_bers.calc.lighting import calculate_lighting
from eewh_bers.models import (
    DiagnosticItem,
    FormulaProvenance,
    Project,
    Scenario,
    ScenarioCalculationResult,
)
from eewh_bers.rulesets.registry import BERS_RATING_TIERS, ZONE_BENCHMARKS, get_ruleset


def compute_scenario_input_hash(project: Project, scenario: Scenario) -> str:
    payload = {
        "engineVersion": ENGINE_VERSION,
        "assessmentMode": project.assessmentMode,
        "rulesetId": project.rulesetId,
        "meta": project.meta.model_dump(mode="json"),
        "spaces": [s.model_dump(mode="json") for s in project.spaces],
        "hvac": scenario.hvac.model_dump(mode="json"),
        "lighting": [l.model_dump(mode="json") for l in scenario.lighting],
        "envelope": scenario.envelope.model_dump(mode="json"),
        "extras": scenario.extras.model_dump(mode="json"),
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def _resolve_rating(score: float) -> dict[str, Any]:
    for tier in BERS_RATING_TIERS:
        if score >= tier["min_score"]:
            return tier
    return BERS_RATING_TIERS[-1]


def calculate_scenario(project: Project, scenario: Scenario) -> ScenarioCalculationResult:
    ruleset = get_ruleset(project.rulesetId)
    citation = ruleset.get("reference", "BERS 2024")
    input_hash = compute_scenario_input_hash(project, scenario)

    diagnostics: list[DiagnosticItem] = []
    provenance: list[FormulaProvenance] = []

    # 1. Area totals & zoning EUI anchors
    total_floor_area = sum(s.areaM2 * s.count for s in project.spaces)
    exempt_area = sum(s.areaM2 * s.count for s in project.spaces if s.isExempt)
    eval_spaces = [s for s in project.spaces if not s.isExempt]
    evaluated_area = sum(s.areaM2 * s.count for s in eval_spaces)
    ac_area = sum(s.areaM2 * s.count for s in eval_spaces if s.isAirConditioned)

    for s in project.spaces:
        if s.areaM2 <= 0:
            diagnostics.append(
                DiagnosticItem(
                    id=f"diag_spc_area_{s.id}",
                    severity="error",
                    module="spaces",
                    targetId=s.id,
                    field="areaM2",
                    message=f"空間「{s.name}」樓地板面積須大於 0 m²。",
                )
            )
        if not s.isExempt and s.zoneCode not in ZONE_BENCHMARKS:
            diagnostics.append(
                DiagnosticItem(
                    id=f"diag_spc_zone_{s.id}",
                    severity="error",
                    module="spaces",
                    targetId=s.id,
                    field="zoneCode",
                    message=f"空間「{s.name}」尚未指定有效的耗能分區類別。",
                )
            )

    if evaluated_area <= 0:
        diagnostics.append(
            DiagnosticItem(
                id="diag_no_eval_area",
                severity="error",
                module="spaces",
                message="專案尚未有任何非免評估空間面積，無法正確計算分區耗電密度。",
            )
        )

    # 2. Sub-engines
    eac_res = calculate_eac(scenario.hvac, project.meta, project.spaces, project.rulesetId)
    lgt_res = calculate_lighting(scenario.lighting, project.spaces, project.rulesetId)
    env_res = calculate_envelope(scenario.envelope, project.rulesetId)

    diagnostics.extend(eac_res.diagnostics)
    provenance.extend(eac_res.provenance)
    if project.assessmentMode == "bers_full":
        diagnostics.extend(lgt_res.diagnostics)
        diagnostics.extend(env_res.diagnostics)
    provenance.extend(lgt_res.provenance)
    provenance.extend(env_res.provenance)

    # 3. Zone-weighted AEUI / LEUI / EEUI / HtEUI / HpEUI
    if evaluated_area > 0:
        aeui = sum(s.areaM2 * s.count * ZONE_BENCHMARKS.get(s.zoneCode, ZONE_BENCHMARKS["B2_OFFICE"]).aeui for s in eval_spaces) / evaluated_area
        leui = sum(s.areaM2 * s.count * ZONE_BENCHMARKS.get(s.zoneCode, ZONE_BENCHMARKS["B2_OFFICE"]).leui for s in eval_spaces) / evaluated_area
        eeui = sum(s.areaM2 * s.count * ZONE_BENCHMARKS.get(s.zoneCode, ZONE_BENCHMARKS["B2_OFFICE"]).eeui for s in eval_spaces) / evaluated_area
    else:
        aeui, leui, eeui = 33.6, 28.2, 18.8

    ht_eui = project.meta.elevatorEf * (aeui + leui + eeui) / 0.9 if project.meta.elevatorEf > 0 else 0.0
    hp_eui = (project.meta.hotWaterHpcKw * 8.0 * 365.0 * 0.7 / evaluated_area) if (project.meta.hotWaterHpcKw > 0 and evaluated_area > 0) else 0.0

    # 4. Scaling anchors: EUIn / EUIg / EUImax
    ur = project.meta.ur
    active_eui_sum = aeui + leui + ht_eui + hp_eui
    euin = ur * (0.5 * active_eui_sum + eeui)
    euig = ur * (0.8 * active_eui_sum + eeui)
    euimax = ur * (2.0 * active_eui_sum + eeui)

    # 5. SI* & SCORE (exact Taiwan BERS / E-BERSe 2024 equations)
    a = project.meta.weightA
    b = project.meta.weightB
    c = project.meta.weightC
    es = project.meta.es
    eac_eff = max(0.0, eac_res.eac_final - env_res.eev_final * es)
    if c > 0 and (a + b + c) > 0:
        wsum = a + b + c
        si_star = (a / wsum) * eac_eff + (b / wsum) * lgt_res.el_final + (c / wsum) * project.meta.ehwe
        si_formula = "(a/(a+b+c))×(EAC - EEV×Es) + (b/(a+b+c))×EL + (c/(a+b+c))×EHWe"
    else:
        si_star = a * eac_eff + b * lgt_res.el_final
        si_formula = "a×(EAC - EEV×Es) + b×EL"

    if si_star <= 0.8:
        base_score = 50.0 + 40.0 * (0.8 - si_star) / 0.3
        score_formula = "SI* ≤ 0.8: 50 + 40 × (0.8 - SI*) / 0.3"
    else:
        base_score = 50.0 * (2.0 - si_star) / 1.2
        score_formula = "SI* > 0.8: 50 × (2.0 - SI*) / 1.2"

    score = max(0.0, min(100.0, base_score + scenario.extras.renewableBonusScore))

    # 6. EUI*, PV offset, CEI*, TEUI
    if score <= 50.0:
        eui_raw = euig + (50.0 - score) * (euimax - euig) / 50.0
    else:
        eui_raw = euig - (score - 50.0) * (euig - euin) / 40.0

    pv_offset_eui = (scenario.extras.pvAnnualKwh / evaluated_area) if (scenario.extras.pvAnnualKwh > 0 and evaluated_area > 0) else 0.0
    eui_star = max(0.0, eui_raw - pv_offset_eui)
    cei_star = eui_star * project.meta.beta1
    teui = eui_star / project.meta.cfe if project.meta.cfe > 0 else eui_star

    tier = _resolve_rating(score)
    pts_next = round(max(0.0, tier["next_score"] - score), 1) if tier["next_score"] is not None else None

    provenance.extend(
        [
            FormulaProvenance(
                metric="siStar",
                label="簡易能效指標 SI*",
                value=round(si_star, 4),
                formula=si_formula,
                substituted=f"{a:.2f}×({eac_res.eac_final:.3f} - {env_res.eev_final:.3f}×{es:.2f}) + {b:.2f}×{lgt_res.el_final:.3f} = {si_star:.4f}",
                citation=citation,
            ),
            FormulaProvenance(
                metric="score",
                label="建築能效得分 SCORE",
                value=round(score, 1),
                unit="分",
                formula=score_formula + (" + 再生能源加分" if scenario.extras.renewableBonusScore > 0 else ""),
                substituted=f"基準得分 {base_score:.2f} + 再生能源 {scenario.extras.renewableBonusScore:.1f} = {score:.1f} 分（{tier['label']}）",
                citation=citation,
            ),
            FormulaProvenance(
                metric="euiStar",
                label="耗電密度指標 EUI*",
                value=round(eui_star, 2),
                unit="kWh/(m²·yr)",
                formula="依 SCORE 與 EUIn / EUIg / EUImax 內插，扣除太陽光電發電密度",
                substituted=f"EUIn={euin:.1f}, EUIg={euig:.1f}, EUImax={euimax:.1f}, 原始={eui_raw:.2f} - PV={pv_offset_eui:.2f} = {eui_star:.2f}",
                citation=citation,
            ),
            FormulaProvenance(
                metric="ceiStar",
                label="碳排密度指標 CEI*",
                value=round(cei_star, 2),
                unit="kgCO2e/(m²·yr)",
                formula="CEI* = EUI* × β1",
                substituted=f"{eui_star:.2f} × {project.meta.beta1:.3f} = {cei_star:.2f}",
                citation=citation,
            ),
        ]
    )

    return ScenarioCalculationResult(
        engineVersion=ENGINE_VERSION,
        rulesetId=project.rulesetId,
        inputHash=input_hash,
        calculatedAt=datetime.now(timezone.utc).isoformat(),
        totalFloorAreaM2=round(total_floor_area, 2),
        evaluatedAreaM2=round(evaluated_area, 2),
        exemptAreaM2=round(exempt_area, 2),
        acAreaM2=round(ac_area, 2),
        eacCentral=eac_res.eac_central,
        eacVrf=eac_res.eac_vrf,
        eacIndividual=eac_res.eac_individual,
        eacFinal=eac_res.eac_final,
        eacPass=eac_res.eac_pass,
        eacChillerRatio=eac_res.chiller_ratio,
        eacFanRatio=eac_res.fan_ratio,
        eacPumpRatio=eac_res.pump_ratio,
        eacRmCredit=eac_res.rm_credit,
        totalChillerUsrt=eac_res.total_chiller_usrt,
        totalHvacPowerKw=eac_res.total_hvac_power_kw,
        totalLightingWatts=lgt_res.total_watts,
        averageLpd=lgt_res.average_lpd,
        baselineLpd=lgt_res.baseline_lpd,
        elFinal=lgt_res.el_final,
        eevFinal=env_res.eev_final,
        eevModeUsed=scenario.envelope.mode,
        siStar=round(si_star, 4),
        score=round(score, 1),
        grade=tier["grade"],
        gradeLabel=tier["label"],
        nextGrade=tier["next_grade"],
        pointsToNextGrade=pts_next,
        aeui=round(aeui, 2),
        leui=round(leui, 2),
        eeui=round(eeui, 2),
        htEui=round(ht_eui, 2),
        hpEui=round(hp_eui, 2),
        euin=round(euin, 2),
        euig=round(euig, 2),
        euimax=round(euimax, 2),
        euiStar=round(eui_star, 2),
        ceiStar=round(cei_star, 2),
        teui=round(teui, 2),
        pvOffsetEui=round(pv_offset_eui, 2),
        provenance=provenance,
        diagnostics=diagnostics,
    )


def calculate_all_scenarios(project: Project) -> Project:
    updated_scenarios: list[Scenario] = []
    for scn in project.scenarios:
        res = calculate_scenario(project, scn)
        updated_scenarios.append(scn.model_copy(update={"result": res, "stale": False}))
    return project.model_copy(update={"scenarios": updated_scenarios})


def compare_scenarios(base: Scenario, target: Scenario) -> dict[str, Any]:
    if not base.result or not target.result:
        return {"ready": False, "message": "兩個方案皆需完成計算才可並排比較。"}
    b, t = base.result, target.result
    eui_delta = round(t.euiStar - b.euiStar, 2)
    saving_pct = round(((b.euiStar - t.euiStar) / b.euiStar) * 100.0, 1) if b.euiStar > 0 else 0.0
    return {
        "ready": True,
        "baseName": base.name,
        "targetName": target.name,
        "baseGrade": b.grade,
        "targetGrade": t.grade,
        "scoreDelta": round(t.score - b.score, 1),
        "eacDelta": round(t.eacFinal - b.eacFinal, 3),
        "elDelta": round(t.elFinal - b.elFinal, 3),
        "eevDelta": round(t.eevFinal - b.eevFinal, 3),
        "euiDelta": eui_delta,
        "ceiDelta": round(t.ceiStar - b.ceiStar, 2),
        "energySavingPct": saving_pct,
        "annualKwhSaved": round(max(0.0, (b.euiStar - t.euiStar) * t.evaluatedAreaM2), 0),
        "annualCo2SavedKg": round(max(0.0, (b.ceiStar - t.ceiStar) * t.evaluatedAreaM2), 0),
    }
