"""Dual-track Building Envelope Efficiency (EEV) calculation engine.

Mode A (direct_input): uses architect/external ENVLOAD/EEV directly.
Mode B (simplified_calc): transparent simplified calculation from roof U, WWR, SHGC, shading Ki.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from eewh_bers.models import (
    DiagnosticItem,
    EnvelopeConfig,
    FormulaProvenance,
)
from eewh_bers.rulesets.registry import get_ruleset


@dataclass
class EnvelopeOutput:
    eev_final: float = 0.20
    mode_used: str = "direct_input"
    provenance: list[FormulaProvenance] = field(default_factory=list)
    diagnostics: list[DiagnosticItem] = field(default_factory=list)


def calculate_envelope(envelope: EnvelopeConfig, ruleset_id: str) -> EnvelopeOutput:
    out = EnvelopeOutput(mode_used=envelope.mode)
    ruleset = get_ruleset(ruleset_id)
    citation = ruleset.get("reference", "BERS 2024")

    if envelope.mode == "direct_input":
        val = round(envelope.direct.eevValue, 3)
        out.eev_final = val
        note = envelope.direct.sourceNote or "外部直接輸入"
        out.provenance.append(
            FormulaProvenance(
                metric="eevFinal",
                label="建築外殼節能效率 EEV（外部直接輸入）",
                value=val,
                formula="直接採用外部／建築師提供之 EEV 評估結果",
                substituted=f"EEV = {val:.3f}（來源：{note}）",
                citation=f"{citation}（外殼雙軌模式：直接輸入）",
            )
        )
        return out

    # Simplified self-calculation mode
    s = envelope.simplified
    if s.wallAreaM2 <= 0 and s.roofAreaM2 <= 0:
        out.eev_final = 0.20
        out.diagnostics.append(
            DiagnosticItem(
                id="diag_env_empty",
                severity="warning",
                module="envelope",
                message="簡易外殼計算尚未輸入屋頂或外牆面積，暫以預設 EEV = 0.20 估算。",
            )
        )
        return out

    # Roof thermal saving ratio vs Taiwan statutory baseline U_roof = 0.80 W/(m2·K)
    roof_score = max(0.0, min(1.0, (0.80 - s.roofUValue) / 0.80)) if s.roofAreaM2 > 0 else 0.0
    # Window solar gain ratio vs baseline (WWR=0.35, SHGC*Ki=0.45)
    wwr = (s.windowAreaM2 / s.wallAreaM2) if s.wallAreaM2 > 0 else 0.0
    if wwr > 1.0:
        out.diagnostics.append(
            DiagnosticItem(
                id="diag_env_wwr",
                severity="error",
                module="envelope",
                field="windowAreaM2",
                message=f"開窗面積 ({s.windowAreaM2:.1f} m²) 大於外牆總面積 ({s.wallAreaM2:.1f} m²)。",
            )
        )
        wwr = 1.0
    solar_index = wwr * s.windowShgc * s.shadingFactorKi
    base_solar = 0.35 * 0.45
    facade_score = max(0.0, min(1.0, (base_solar - solar_index) / base_solar)) if s.wallAreaM2 > 0 else 0.0

    # Blend roof (30%) + facade solar (70%), mapped to BERS EEV saving efficiency range [0.0, 0.80]
    eev = round(max(0.0, min(0.80, 0.20 + 0.60 * (0.30 * roof_score + 0.70 * facade_score))), 3)
    out.eev_final = eev
    out.provenance.append(
        FormulaProvenance(
            metric="eevFinal",
            label="建築外殼節能效率 EEV（簡易自算）",
            value=eev,
            formula="EEV = 0.20 + 0.60 × [0.30×屋頂隔熱比 + 0.70×立面日射遮陽比]",
            substituted=(
                f"U_roof={s.roofUValue:.2f} (score={roof_score:.2f}), WWR={wwr:.2f}, "
                f"SHGC×Ki={s.windowShgc * s.shadingFactorKi:.2f} (score={facade_score:.2f}) → EEV={eev:.3f}"
            ),
            citation=f"{citation}（外殼雙軌模式：簡易估算，正式送審建議核對 ENVLOAD）",
        )
    )
    return out
