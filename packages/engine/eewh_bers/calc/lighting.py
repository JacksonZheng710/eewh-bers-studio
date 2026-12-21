"""Lighting Energy Efficiency (EL) calculation engine."""

from __future__ import annotations

from dataclasses import dataclass, field

from eewh_bers.models import (
    DiagnosticItem,
    FormulaProvenance,
    LightingEntry,
    SpaceItem,
)
from eewh_bers.rulesets.registry import ZONE_BENCHMARKS, get_ruleset


@dataclass
class LightingOutput:
    total_watts: float = 0.0
    effective_watts: float = 0.0
    average_lpd: float = 0.0
    baseline_lpd: float = 12.0
    el_final: float = 1.0
    provenance: list[FormulaProvenance] = field(default_factory=list)
    diagnostics: list[DiagnosticItem] = field(default_factory=list)


def calculate_lighting(
    entries: list[LightingEntry],
    spaces: list[SpaceItem],
    ruleset_id: str,
) -> LightingOutput:
    out = LightingOutput()
    ruleset = get_ruleset(ruleset_id)
    citation = ruleset.get("reference", "BERS 2024")

    eval_spaces = [s for s in spaces if not s.isExempt and s.areaM2 > 0]
    total_eval_area = sum(s.areaM2 * s.count for s in eval_spaces)

    if total_eval_area <= 0:
        out.diagnostics.append(
            DiagnosticItem(
                id="diag_lgt_no_area",
                severity="warning",
                module="spaces",
                message="尚未輸入有效的評估樓地板面積，照明 EL 暫以 1.00 估算。",
            )
        )
        return out

    baseline_watts = 0.0
    for s in eval_spaces:
        z = ZONE_BENCHMARKS.get(s.zoneCode, ZONE_BENCHMARKS["B2_OFFICE"])
        baseline_watts += s.areaM2 * s.count * z.lpd_base

    out.baseline_lpd = round(baseline_watts / total_eval_area, 2)

    if not entries:
        out.el_final = 1.0
        out.diagnostics.append(
            DiagnosticItem(
                id="diag_lgt_empty",
                severity="warning",
                module="lighting",
                message="尚未輸入燈具清單，照明效率 EL 暫以 1.00 估算。",
            )
        )
        return out

    total_w = 0.0
    eff_w = 0.0
    for item in entries:
        w = item.wattsPerUnit * item.quantity
        total_w += w
        eff_w += w * item.controlFactor

    out.total_watts = round(total_w, 1)
    out.effective_watts = round(eff_w, 1)
    out.average_lpd = round(total_w / total_eval_area, 2)

    if baseline_watts > 0:
        el = max(0.20, min(2.0, eff_w / baseline_watts))
        out.el_final = round(el, 3)

    if out.el_final > 1.0:
        out.diagnostics.append(
            DiagnosticItem(
                id="diag_lgt_high",
                severity="warning",
                module="lighting",
                message=f"目前照明效率 EL = {out.el_final:.3f} 高於基準 1.00（平均 LPD {out.average_lpd:.2f} vs 基準 {out.baseline_lpd:.2f} W/m²）。",
            )
        )

    out.provenance.append(
        FormulaProvenance(
            metric="elFinal",
            label="照明系統節能效率 EL",
            value=out.el_final,
            formula="EL = Σ(燈具瓦數 × 數量 × 控制係數) / Σ(評估面積 × 分區基準 LPD)",
            substituted=f"{eff_w:.1f} W / {baseline_watts:.1f} W (平均 LPD {out.average_lpd:.2f} / 基準 {out.baseline_lpd:.2f} W/m²) = {out.el_final:.3f}",
            citation=f"{citation}（照明系統節能效率 EL）",
        )
    )
    return out
