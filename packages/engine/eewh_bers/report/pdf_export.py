"""Offline PDF calculation & BERS rating summary exporter (ReportLab + CJK support)."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from eewh_bers.calc.bers import calculate_all_scenarios, compare_scenarios
from eewh_bers.models import Project, Scenario
from eewh_bers.rulesets.registry import get_ruleset


_CJK_FONT_NAME: str | None = None


def _ensure_cjk_font() -> str:
    global _CJK_FONT_NAME
    if _CJK_FONT_NAME:
        return _CJK_FONT_NAME
    # Cross-platform Traditional Chinese font candidates (Windows -> macOS -> Linux -> CID fallback)
    candidates = [
        ("MSJH", Path(r"C:\Windows\Fonts\msjh.ttc")),
        ("MingLiU", Path(r"C:\Windows\Fonts\mingliu.ttc")),
        ("PingFangTC", Path("/System/Library/Fonts/PingFang.ttc")),
        ("STHeitiTC", Path("/System/Library/Fonts/STHeiti Medium.ttc")),
        ("NotoSansCJK", Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")),
    ]
    for name, path in candidates:
        if path.exists():
            try:
                pdfmetrics.registerFont(TTFont(name, str(path), subfontIndex=0))
                _CJK_FONT_NAME = name
                return name
            except Exception:
                pass
    pdfmetrics.registerFont(UnicodeCIDFont("MSung-Light"))
    _CJK_FONT_NAME = "MSung-Light"
    return _CJK_FONT_NAME


def build_pdf_bytes(project: Project, scenario_id: str | None = None) -> bytes:
    font_name = _ensure_cjk_font()
    calc_prj = calculate_all_scenarios(project)
    scn: Scenario = next(
        (s for s in calc_prj.scenarios if s.id == (scenario_id or calc_prj.activeScenarioId)),
        calc_prj.scenarios[0],
    )
    res = scn.result
    assert res is not None
    ruleset = get_ruleset(calc_prj.rulesetId)

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("CJKTitle", parent=styles["Title"], fontName=font_name, fontSize=16, leading=22, textColor=colors.HexColor("#0F172A"))
    h2_style = ParagraphStyle("CJKH2", parent=styles["Heading2"], fontName=font_name, fontSize=12, leading=16, textColor=colors.HexColor("#047857"), spaceBefore=10, spaceAfter=4)
    body_style = ParagraphStyle("CJKBody", parent=styles["Normal"], fontName=font_name, fontSize=9.5, leading=14, textColor=colors.HexColor("#0F172A"))

    story = [
        Paragraph(f"{calc_prj.meta.projectName}", title_style),
        Paragraph(
            f"建築能效評估暨空調 EAC 計算報告 ｜ {ruleset['label']} ｜ 方案：{scn.name}（{calc_prj.meta.revisionLabel}）",
            body_style,
        ),
        Spacer(1, 6 * mm),
    ]

    def styled_table(data: list[list[str]], col_widths=None) -> Table:
        wrapped = [[Paragraph(str(cell), body_style) for cell in row] for row in data]
        t = Table(wrapped, colWidths=col_widths, repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#047857")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, -1), font_name),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        return t

    # Highlight KPI summary table
    story.append(Paragraph("一、建築能效與空調 EAC 核心指標總覽", h2_style))
    kpi_table = [
        ["核心指標", "計算結果", "基準／說明"],
        ["建築能效等級 / SCORE", f"{res.gradeLabel}（{res.score:.1f} 分）", f"距離上一級尚差 {res.pointsToNextGrade} 分" if res.pointsToNextGrade is not None else "已達最高 1+ 級"],
        ["空調系統節能效率 EAC", f"{res.eacFinal:.3f}", "合格（≤ 0.80）" if res.eacPass else "未達基準（> 0.80）"],
        ["照明系統節能效率 EL", f"{res.elFinal:.3f}", f"平均 LPD {res.averageLpd:.2f} / 基準 {res.baselineLpd:.2f} W/m²"],
        ["建築外殼節能效率 EEV", f"{res.eevFinal:.3f}", f"模式：{res.eevModeUsed}"],
        ["耗電密度指標 EUI* / TEUI", f"{res.euiStar:.2f} / {res.teui:.2f} kWh/(m²·yr)", f"EUIn={res.euin:.1f} / EUIg={res.euig:.1f}"],
        ["碳排密度指標 CEI*", f"{res.ceiStar:.2f} kgCO2e/(m²·yr)", f"排碳係數 β1 = {calc_prj.meta.beta1}"],
        ["評估分區面積 AFe / 空調面積", f"{res.evaluatedAreaM2:,.1f} / {res.acAreaM2:,.1f} m²", f"總樓地板面積 {res.totalFloorAreaM2:,.1f} m²"],
    ]
    story.append(styled_table(kpi_table, col_widths=[55 * mm, 55 * mm, 68 * mm]))
    story.append(Spacer(1, 4 * mm))

    if len(calc_prj.scenarios) >= 2:
        other = calc_prj.scenarios[0] if scn.id != calc_prj.scenarios[0].id else calc_prj.scenarios[1]
        diff = compare_scenarios(other, scn) if scn.id != other.id else compare_scenarios(calc_prj.scenarios[0], calc_prj.scenarios[1])
        if diff.get("ready"):
            story.append(Paragraph(f"二、多方案改善效益對照（{diff['baseName']} → {diff['targetName']}）", h2_style))
            diff_data = [
                ["項目", "改善成果"],
                ["等級與得分變化", f"{diff['baseGrade']} 級 → {diff['targetGrade']} 級（SCORE {diff['scoreDelta']:+.1f} 分）"],
                ["EAC / EL 變化", f"EAC {diff['eacDelta']:+.3f} ｜ EL {diff['elDelta']:+.3f}"],
                ["EUI* 變化與節能率", f"{diff['euiDelta']:+.2f} kWh/(m²·yr)（整體節能率 {diff['energySavingPct']:.1f}%）"],
                ["預估年節電量 / 年減碳量", f"{diff['annualKwhSaved']:,.0f} kWh/yr ｜ {diff['annualCo2SavedKg']:,.0f} kgCO2e/yr"],
            ]
            story.append(styled_table(diff_data, col_widths=[58 * mm, 120 * mm]))
            story.append(Spacer(1, 4 * mm))

    story.append(Paragraph("三、公式來源與代入驗算明細", h2_style))
    prov_data = [["指標", "結果", "計算代入與依據"]]
    for p in res.provenance:
        prov_data.append([p.label, f"{p.value} {p.unit}".strip(), f"{p.substituted}（{p.citation}）"])
    story.append(styled_table(prov_data, col_widths=[45 * mm, 30 * mm, 103 * mm]))

    doc.build(story)
    return buf.getvalue()


def export_pdf_file(project: Project, output_path: Path, scenario_id: str | None = None) -> Path:
    data = build_pdf_bytes(project, scenario_id=scenario_id)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(data)
    return output_path
