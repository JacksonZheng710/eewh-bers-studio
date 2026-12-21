"""Editable Word (.docx) BERSn / E-BERSe application report draft exporter."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.shared import Pt, RGBColor

from eewh_bers.calc.bers import calculate_all_scenarios, compare_scenarios
from eewh_bers.models import Project, Scenario
from eewh_bers.rulesets.registry import ZONE_BENCHMARKS, get_ruleset


def _add_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for c, h in enumerate(headers):
        cell = table.rows[0].cells[c]
        cell.text = h
        for p in cell.paragraphs:
            for r in p.runs:
                r.bold = True
                r.font.size = Pt(9.5)
    for r_idx, row in enumerate(rows, start=1):
        for c, val in enumerate(row):
            cell = table.rows[r_idx].cells[c]
            cell.text = str(val)
            for p in cell.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(9.5)
    doc.add_paragraph("")


def build_docx_bytes(project: Project, scenario_id: str | None = None) -> bytes:
    calc_prj = calculate_all_scenarios(project)
    scn: Scenario = next(
        (s for s in calc_prj.scenarios if s.id == (scenario_id or calc_prj.activeScenarioId)),
        calc_prj.scenarios[0],
    )
    res = scn.result
    assert res is not None
    ruleset = get_ruleset(calc_prj.rulesetId)

    doc = Document()
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Microsoft JhengHei"
    normal_style.font.size = Pt(10.5)

    # Title Cover Section
    title = doc.add_heading(f"{calc_prj.meta.projectName}", level=0)
    subtitle = doc.add_paragraph(
        f"建築能效評估暨空調／照明節能計算書草稿（{ruleset['label']}）\n"
        f"方案：{scn.name} ｜ 版次：{calc_prj.meta.revisionLabel} ｜ 引擎版本：v{res.engineVersion}"
    )
    if subtitle.runs:
        subtitle.runs[0].font.color.rgb = RGBColor(0x04, 0x78, 0x57)

    # 1. Basic Metadata
    doc.add_heading("一、建築物基本資料與評估摘要", level=1)
    _add_table(
        doc,
        ["項目", "內容", "項目", "內容"],
        [
            ["案件名稱", calc_prj.meta.projectName, "申請編號", calc_prj.meta.applicationNo or "-"],
            ["建築地址", calc_prj.meta.address or "-", "所在縣市 / UR", f"{calc_prj.meta.city}（UR={calc_prj.meta.ur}）"],
            ["申請單位", calc_prj.meta.applicant or "-", "評估人員", calc_prj.meta.assessor or "-"],
            ["建物概要", calc_prj.meta.buildingSummary or "-", "總樓地板面積", f"{res.totalFloorAreaM2:,.2f} m²"],
            ["評估分區面積 AFe", f"{res.evaluatedAreaM2:,.2f} m²", "免評估分區面積", f"{res.exemptAreaM2:,.2f} m²"],
            ["最終能效等級", res.gradeLabel, "建築能效得分 SCORE", f"{res.score:.1f} 分"],
        ],
    )

    # 2. Multi-scenario comparison (if present)
    if len(calc_prj.scenarios) >= 2:
        other = calc_prj.scenarios[0] if scn.id != calc_prj.scenarios[0].id else calc_prj.scenarios[1]
        diff = compare_scenarios(other, scn) if scn.id != other.id else compare_scenarios(calc_prj.scenarios[0], calc_prj.scenarios[1])
        if diff.get("ready"):
            doc.add_heading(f"二、方案改善效益對照（{diff['baseName']} → {diff['targetName']}）", level=1)
            _add_table(
                doc,
                ["比較指標", "變化量／成果"],
                [
                    ["能效等級躍升", f"{diff['baseGrade']} 級 → {diff['targetGrade']} 級（SCORE {diff['scoreDelta']:+.1f} 分）"],
                    ["空調節能效率 EAC 變化", f"{diff['eacDelta']:+.3f}"],
                    ["照明節能效率 EL 變化", f"{diff['elDelta']:+.3f}"],
                    ["耗電密度 EUI* 變化", f"{diff['euiDelta']:+.2f} kWh/(m²·yr)（整體節能率 {diff['energySavingPct']:.1f}%）"],
                    ["預估年節電量 / 年減碳量", f"{diff['annualKwhSaved']:,.0f} kWh/yr ｜ {diff['annualCo2SavedKg']:,.0f} kgCO2e/yr"],
                ],
            )

    # 3. Spaces & Zoning
    doc.add_heading("三、空間樓地板面積與耗能分區表", level=1)
    space_rows = []
    for s in calc_prj.spaces:
        zb = ZONE_BENCHMARKS.get(s.zoneCode, ZONE_BENCHMARKS["B2_OFFICE"])
        space_rows.append([
            s.floor,
            s.name,
            f"{s.areaM2 * s.count:,.2f}",
            zb.label,
            "是" if s.isAirConditioned else "否",
            "免評估" if s.isExempt else "納入評估",
        ])
    _add_table(doc, ["樓層", "空間名稱", "合計面積(m²)", "耗能分區類別", "空調區", "評估狀態"], space_rows or [["-", "尚無空間資料", "0", "-", "-", "-"]])

    # 4. HVAC EAC Summary
    doc.add_heading("四、空調系統節能效率（EAC）彙總", level=1)
    _add_table(
        doc,
        ["分項", "計算結果", "備註"],
        [
            ["中央冰水系統 EAC", f"{res.eacCentral:.3f}" if res.eacCentral is not None else "未配置", f"主機比 {res.eacChillerRatio or '-'} / 風機比 {res.eacFanRatio or '-'} / 水泵比 {res.eacPumpRatio or '-'}"],
            ["VRF 多聯式系統 EAC", f"{res.eacVrf:.3f}" if res.eacVrf is not None else "未配置", f"共 {len(scn.hvac.vrfSystems)} 組 VRF 系統"],
            ["個別／箱型空調 EAC", f"{res.eacIndividual:.3f}" if res.eacIndividual is not None else "未配置", f"共 {len(scn.hvac.individualUnits)} 項個別設備"],
            ["表 2-4.8 節能優惠 Rm", f"{res.eacRmCredit:.3f}", "已採計之空調節能技術優惠"],
            ["建築物最終 EAC", f"{res.eacFinal:.3f}", "合格（≤ 0.80）" if res.eacPass else "未達基準（> 0.80）"],
        ],
    )

    # 5. Lighting EL & Envelope EEV & BERS Rating
    doc.add_heading("五、照明（EL）、外殼（EEV）與建築能效總評", level=1)
    _add_table(
        doc,
        ["指標名稱", "數值", "單位／說明"],
        [
            ["照明總裝設瓦數", f"{res.totalLightingWatts:,.1f}", "W"],
            ["平均照明功率密度 LPD / 基準 LPD", f"{res.averageLpd:.2f} / {res.baselineLpd:.2f}", "W/m²"],
            ["照明節能效率 EL", f"{res.elFinal:.3f}", "越低越佳"],
            ["建築外殼節能效率 EEV", f"{res.eevFinal:.3f}", f"評估模式：{res.eevModeUsed}"],
            ["簡易能效指標 SI*", f"{res.siStar:.4f}", "a×(EAC - EEV×Es) + b×EL"],
            ["建築能效得分 SCORE", f"{res.score:.1f}", f"{res.gradeLabel}"],
            ["耗電密度指標 EUI* / TEUI", f"{res.euiStar:.2f} / {res.teui:.2f}", "kWh/(m²·yr)"],
            ["碳排密度指標 CEI*", f"{res.ceiStar:.2f}", "kgCO2e/(m²·yr)"],
        ],
    )

    # 6. Formula Provenance
    doc.add_heading("六、公式計算過程與法規依據", level=1)
    prov_rows = [[p.label, f"{p.value} {p.unit}".strip(), p.substituted, p.citation] for p in res.provenance]
    _add_table(doc, ["指標", "結果", "代入過程", "法規依據"], prov_rows)

    # 7. Editable Attachment Placeholders (for photos, drawings, stamped sheets)
    doc.add_heading("七、送審附件與現場佐證（請於 Word 補貼）", level=1)
    for box_title in (
        "【附件 1】建築平面圖、空調分區與免評估分區標示圖（請於此貼圖）",
        "【附件 2】現場空調主機、風機、水泵與燈具銘牌查驗照片（請於此貼圖）",
        "【附件 3】設備型錄、節能標章證明與專業技師簽章頁（請於此補件）",
    ):
        p = doc.add_paragraph()
        r = p.add_run(box_title)
        r.bold = True
        r.font.color.rgb = RGBColor(0x47, 0x55, 0x69)
        doc.add_paragraph("（預留空白區塊，供送審前直接插入圖片或掃描檔）\n")

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_docx_file(project: Project, output_path: Path, scenario_id: str | None = None) -> Path:
    data = build_docx_bytes(project, scenario_id=scenario_id)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(data)
    return output_path
