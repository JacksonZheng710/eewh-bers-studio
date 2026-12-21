"""Fast offline PDF summary exporter (ReportLab + zero-subsetting CJK CID font)."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from eewh_bers.calc.bers import calculate_all_scenarios, compare_scenarios
from eewh_bers.models import Project
from eewh_bers.rulesets.registry import get_ruleset

_FONT_READY = False
_FONT_NAME = "MSung-Light"
_BIAUKAI_CANDIDATES = [
    Path(r"C:\Windows\Fonts\kaiu.ttf"),
    Path("/System/Library/Fonts/Supplemental/BiauKai.ttf"),
    Path("/System/Library/Fonts/Supplemental/BiauKaiTC.ttf"),
    Path("/Library/Fonts/BiauKai.ttf"),
]


def _ensure_font() -> str:
    global _FONT_READY, _FONT_NAME
    if not _FONT_READY:
        for cand in _BIAUKAI_CANDIDATES:
            if cand.exists():
                try:
                    pdfmetrics.registerFont(TTFont("BiauKai", str(cand)))
                    _FONT_NAME = "BiauKai"
                    _FONT_READY = True
                    return _FONT_NAME
                except Exception:
                    pass
        pdfmetrics.registerFont(UnicodeCIDFont("MSung-Light"))
        _FONT_NAME = "MSung-Light"
        _FONT_READY = True
    return _FONT_NAME


def build_pdf_bytes(project: Project, scenario_id: str | None = None) -> bytes:
    fn = _ensure_font()
    prj = project if all(s.result is not None and not s.stale for s in project.scenarios) else calculate_all_scenarios(project)
    scn = next((s for s in prj.scenarios if s.id == (scenario_id or prj.activeScenarioId)), prj.scenarios[0])
    res = scn.result
    assert res is not None
    rs = get_ruleset(prj.rulesetId)

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=20 * mm, bottomMargin=20 * mm)
    st_title = ParagraphStyle("T", fontName=fn, fontSize=16, leading=22, textColor=colors.black)
    st_h2 = ParagraphStyle("H", fontName=fn, fontSize=12, leading=16, textColor=colors.black, spaceBefore=8, spaceAfter=4)
    st_body = ParagraphStyle("B", fontName=fn, fontSize=10, leading=14, textColor=colors.black)
    tbl_style = TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.white),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.black),
        ("FONTNAME", (0, 0), (-1, -1), fn),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("GRID", (0, 0), (-1, -1), 0.6, colors.black),
        ("LINEBELOW", (0, 0), (-1, 0), 1.2, colors.black),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
    ])

    def mk_table(rows: list[list[str]], widths: list[float], wrap_last: bool = False) -> Table:
        if wrap_last:
            data = [rows[0]] + [[*r[:-1], Paragraph(str(r[-1]), st_body)] for r in rows[1:]]
        else:
            data = rows
        t = Table(data, colWidths=widths, repeatRows=1)
        t.setStyle(tbl_style)
        return t

    story: list = [
        Paragraph(prj.meta.projectName, st_title),
        Paragraph(f"建築能效評估暨綠建築空調 EAC/RS42 計算報告｜{rs['label']}｜方案：{scn.name}（{prj.meta.revisionLabel}）", st_body),
        Spacer(1, 4 * mm),
        Paragraph("一、建築能效與空調 EAC / RS42 核心指標總覽（C-1 摘要）", st_h2),
        mk_table([
            ["核心指標", "計算結果", "基準／說明"],
            ["建築能效等級 / SCORE", f"{res.gradeLabel}（{res.score:.1f} 分）", f"距上一級差 {res.pointsToNextGrade} 分" if res.pointsToNextGrade is not None else "已達最高 1+ 級"],
            ["空調系統節能效率 EAC", f"{res.eacFinal:.3f}", "合格" if res.eacPass else "未達基準"],
            [f"綠建築空調得分 RS42（{prj.meta.eewhCategory}）", f"{res.rs42ByEac:.3f} / {res.rs42Max:.1f} 分", f"分系統加權 {res.rs42Weighted:.3f} 分" + (f"｜2026 RS3 {res.rs3Bers2026:.1f}/{res.rs3Max:.0f}" if prj.assessmentMode == "bers_full" else "")],
            ["照明系統節能效率 EL", f"{res.elFinal:.3f}", f"平均 LPD {res.averageLpd:.2f} / 基準 {res.baselineLpd:.2f} W/m²"],
            ["建築外殼節能效率 EEV", f"{res.eevFinal:.3f}", f"模式：{res.eevModeUsed}"],
            ["耗電密度 EUI* / TEUI", f"{res.euiStar:.2f} / {res.teui:.2f} kWh/(m²·yr)", f"EUIn={res.euin:.1f} / EUIg={res.euig:.1f}"],
            ["碳排密度指標 CEI*", f"{res.ceiStar:.2f} kgCO2e/(m²·yr)", f"排碳係數 β1 = {prj.meta.beta1}"],
            ["評估面積 AFe / 空調面積", f"{res.evaluatedAreaM2:,.1f} / {res.acAreaM2:,.1f} m²", f"總樓地板面積 {res.totalFloorAreaM2:,.1f} m²"],
        ], [50 * mm, 52 * mm, 68 * mm]),
    ]

    if prj.assessmentMode == "bers_full":
        euin, euig, euimax = res.euin, res.euig, res.euimax
        grade_rows = [
            ["勾選", "等級", "能效得分", "EUI 門檻基準值 (kWh/m²·yr)"],
            ["■" if res.grade == "1+" else "□", "1+ 級", "90 ~ 100", f"≤ EUIn = {euin:.2f}"],
            ["■" if res.grade == "1" else "□", "1 級", "80 ~ <90", f"≤ {euin + 0.25*(euig-euin):.2f}"],
            ["■" if res.grade == "2" else "□", "2 級", "70 ~ <80", f"≤ {euin + 0.50*(euig-euin):.2f}"],
            ["■" if res.grade == "3" else "□", "3 級", "60 ~ <70", f"≤ {euin + 0.75*(euig-euin):.2f}"],
            ["■" if res.grade == "4" else "□", "4 級", "50 ~ <60", f"≤ EUIg = {euig:.2f}"],
            ["■" if res.grade == "5" else "□", "5 級", "40 ~ <50", f"≤ {euig + 0.20*(euimax-euig):.2f}"],
            ["■" if res.grade == "6" else "□", "6 級", "20 ~ <40", f"≤ {euig + 0.60*(euimax-euig):.2f}"],
            ["■" if res.grade == "7" else "□", "7 級", "0 ~ <20", f"> EUImax = {euimax:.2f}"],
        ]
        story.extend([
            Paragraph("二、建築能效分級評估計分表（對齊官方 D-1 格式）", st_h2),
            mk_table(grade_rows, [16 * mm, 24 * mm, 35 * mm, 95 * mm]),
        ])

    if len(prj.scenarios) >= 2:
        other = prj.scenarios[0] if scn.id != prj.scenarios[0].id else prj.scenarios[1]
        diff = compare_scenarios(other, scn) if scn.id != other.id else compare_scenarios(prj.scenarios[0], prj.scenarios[1])
        if diff.get("ready"):
            story.extend([
                Paragraph(f"三、多方案改善效益對照（{diff['baseName']} → {diff['targetName']}）", st_h2),
                mk_table([
                    ["項目", "改善成果"],
                    ["等級與得分變化", f"{diff['baseGrade']} 級 → {diff['targetGrade']} 級（SCORE {diff['scoreDelta']:+.1f} 分）"],
                    ["EAC / EL 變化", f"EAC {diff['eacDelta']:+.3f} ｜ EL {diff['elDelta']:+.3f}"],
                    ["EUI* 變化與節能率", f"{diff['euiDelta']:+.2f} kWh/(m²·yr)（整體節能率 {diff['energySavingPct']:.1f}%）"],
                    ["預估年節電／減碳量", f"{diff['annualKwhSaved']:,.0f} kWh/yr ｜ {diff['annualCo2SavedKg']:,.0f} kgCO2e/yr"],
                ], [50 * mm, 120 * mm]),
            ])

    story.extend([
        Paragraph("四、公式來源與代入驗算明細", st_h2),
        mk_table(
            [["指標", "結果", "計算代入與依據"]] + [[p.label, f"{p.value} {p.unit}".strip(), f"{p.substituted}（{p.citation}）"] for p in res.provenance],
            [42 * mm, 28 * mm, 100 * mm],
            wrap_last=True,
        ),
    ])
    doc.build(story)
    return buf.getvalue()


def export_pdf_file(project: Project, output_path: Path, scenario_id: str | None = None) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(build_pdf_bytes(project, scenario_id=scenario_id))
    return output_path
