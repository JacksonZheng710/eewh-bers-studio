"""Official-aligned Excel (.xlsx) calculation workbook exporter with live formulas."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from eewh_bers.calc.bers import calculate_all_scenarios, compare_scenarios
from eewh_bers.models import Project, Scenario
from eewh_bers.rulesets.registry import SAVING_TECH_RULES, ZONE_BENCHMARKS, lookup_chiller_copci


HEADER_FILL = PatternFill("solid", fgColor="047857")
SUBHEADER_FILL = PatternFill("solid", fgColor="ECFDF5")
TOTAL_FILL = PatternFill("solid", fgColor="F1F5F9")
HEADER_FONT = Font(name="Microsoft JhengHei", size=10, bold=True, color="FFFFFF")
TITLE_FONT = Font(name="Microsoft JhengHei", size=13, bold=True, color="0F172A")
SECTION_FONT = Font(name="Microsoft JhengHei", size=11, bold=True, color="047857")
BODY_FONT = Font(name="Microsoft JhengHei", size=10, color="0F172A")
BOLD_FONT = Font(name="Microsoft JhengHei", size=10, bold=True, color="0F172A")

THIN_SIDE = Side(style="thin", color="CBD5E1")
CELL_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)


def _style_header_row(ws, row_idx: int, col_count: int) -> None:
    ws.row_dimensions[row_idx].height = 24
    for c in range(1, col_count + 1):
        cell = ws.cell(row_idx, c)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = CELL_BORDER


def _style_data_row(ws, row_idx: int, col_count: int, bold: bool = False, fill=None) -> None:
    ws.row_dimensions[row_idx].height = 20
    for c in range(1, col_count + 1):
        cell = ws.cell(row_idx, c)
        cell.font = BOLD_FONT if bold else BODY_FONT
        if fill is not None:
            cell.fill = fill
        cell.border = CELL_BORDER
        if isinstance(cell.value, (int, float)) or (isinstance(cell.value, str) and cell.value.startswith("=")):
            cell.alignment = Alignment(horizontal="right", vertical="center")
        else:
            cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)


def _autofit(ws) -> None:
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    for col in ws.columns:
        max_len = 10
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            v = str(cell.value or "")
            if v.startswith("="):
                v = "123456.78"
            max_len = max(max_len, min(42, len(v) + 4))
        ws.column_dimensions[col_letter].width = max_len


def build_excel_bytes(project: Project, scenario_id: str | None = None) -> bytes:
    calc_prj = calculate_all_scenarios(project)
    scn: Scenario = next(
        (s for s in calc_prj.scenarios if s.id == (scenario_id or calc_prj.activeScenarioId)),
        calc_prj.scenarios[0],
    )
    res = scn.result
    assert res is not None

    wb = openpyxl.Workbook()
    # ------------------------------------------------------------------
    # Sheet 1: EAC 評估總表（含簽證欄）
    # ------------------------------------------------------------------
    ws1 = wb.active
    ws1.title = "EAC評估總表"
    ws1["A1"] = f"EEWH 空調系統節能效率（EAC）評估表 — {calc_prj.meta.projectName}"
    ws1["A1"].font = TITLE_FONT
    ws1.merge_cells("A1:F1")

    meta_rows = [
        ("申請編號", calc_prj.meta.applicationNo or "-", "評估制度", calc_prj.rulesetId, "方案名稱", scn.name),
        ("建築地址", calc_prj.meta.address or "-", "縣市／UR", f"{calc_prj.meta.city} (UR={calc_prj.meta.ur})", "版次階段", calc_prj.meta.revisionLabel),
        ("申請單位", calc_prj.meta.applicant or "-", "評估人員", calc_prj.meta.assessor or "-", "總空調面積(m²)", res.acAreaM2),
    ]
    for idx, row in enumerate(meta_rows, start=3):
        for c, val in enumerate(row, start=1):
            ws1.cell(idx, c, val)
        _style_data_row(ws1, idx, 6)

    ws1["A7"] = "一、空調系統節能效率 EAC 彙總"
    ws1["A7"].font = SECTION_FONT
    headers = ["分項指標", "數值", "單位／門檻", "判定／說明"]
    for c, h in enumerate(headers, start=1):
        ws1.cell(8, c, h)
    _style_header_row(ws1, 8, 4)

    summary_rows = [
        ("中央冰水系統 EAC", res.eacCentral if res.eacCentral is not None else "-", "下限 0.40", "含 2.1主機 / 2.2風機 / 2.3水泵 / 表2-4.8"),
        ("VRF 多聯式系統 EAC", res.eacVrf if res.eacVrf is not None else "-", "配管修正後", "含等效管長與高低差修正"),
        ("個別／箱型空調 EAC", res.eacIndividual if res.eacIndividual is not None else "-", "表2-4.14a/16", f"INAC = {scn.hvac.inacFactor}"),
        ("主機效率比 Σ(HCi·COPci)/Σ(HCi·COPi·HTi)", res.eacChillerRatio if res.eacChillerRatio is not None else "-", "越低越佳", "詳 2.1_空調主機"),
        ("送風機效率比 ΣPFi/ΣPFci", res.eacFanRatio if res.eacFanRatio is not None else "-", "越低越佳", "詳 2.2_風機與2.3_水泵"),
        ("水泵效率比 ΣPPi/ΣPPci", res.eacPumpRatio if res.eacPumpRatio is not None else "-", "越低越佳", "詳 2.2_風機與2.3_水泵"),
        ("節能技術優惠總計 Rm", res.eacRmCredit, "表 2-4.8", "詳 表2-4.8_節能技術"),
        ("總空調冷凍噸數", res.totalChillerUsrt, "USRT", "中央＋VRF＋個別折算合計"),
        ("空調設備總用電功率 APC", res.totalHvacPowerKw, "kW", "主機＋風機＋水泵＋水塔＋DX"),
        ("建築物最終 EAC", res.eacFinal, "合格 ≤ 0.80", "合格（PASS）" if res.eacPass else "未達基準（需改善）"),
    ]
    for i, rdata in enumerate(summary_rows, start=9):
        for c, val in enumerate(rdata, start=1):
            ws1.cell(i, c, val)
        is_last = i == 9 + len(summary_rows) - 1
        _style_data_row(ws1, i, 4, bold=is_last, fill=SUBHEADER_FILL if is_last else None)

    ws1["A21"] = "專業技師／評估人員簽證欄：＿＿＿＿＿＿＿＿＿＿　日期：＿＿＿＿＿＿＿＿＿＿"
    ws1["A21"].font = BOLD_FONT
    _autofit(ws1)

    # ------------------------------------------------------------------
    # Sheet 2: 2.1 空調主機 (with live Excel formulas)
    # ------------------------------------------------------------------
    ws2 = wb.create_sheet("2.1_空調主機")
    ws2["A1"] = "2.1 冰水主機設備與效率比計算表"
    ws2["A1"].font = TITLE_FONT
    h2 = ["設備編號", "廠牌型號", "主機型式", "台數", "單台冷凍噸(USRT)", "總冷凍噸 HCi", "法定基準 COPci", "實測/型錄 COPi", "修正係數 HTi", "HCi×COPci", "HCi×COPi×HTi", "輸入功率(kW)"]
    for c, h in enumerate(h2, start=1):
        ws2.cell(3, c, h)
    _style_header_row(ws2, 3, len(h2))

    r_idx = 4
    for ch in scn.hvac.chillers:
        copci = ch.copciOverride or lookup_chiller_copci(ch.chillerType, ch.capacityUsrt)
        vals = [
            ch.tag,
            ch.brandModel,
            ch.chillerType,
            ch.units,
            ch.capacityUsrt,
            f"=D{r_idx}*E{r_idx}",
            copci,
            ch.cop,
            ch.htFactor,
            f"=F{r_idx}*G{r_idx}",
            f"=F{r_idx}*H{r_idx}*I{r_idx}",
            ch.inputPowerKw * ch.units,
        ]
        for c, v in enumerate(vals, start=1):
            ws2.cell(r_idx, c, v)
        _style_data_row(ws2, r_idx, len(h2))
        r_idx += 1

    if scn.hvac.chillers:
        ws2.cell(r_idx, 1, "合計 / 主機效率比")
        ws2.cell(r_idx, 6, f"=SUM(F4:F{r_idx-1})")
        ws2.cell(r_idx, 10, f"=SUM(J4:J{r_idx-1})")
        ws2.cell(r_idx, 11, f"=SUM(K4:K{r_idx-1})")
        ws2.cell(r_idx, 12, f"=SUM(L4:L{r_idx-1})")
        _style_data_row(ws2, r_idx, len(h2), bold=True, fill=TOTAL_FILL)
        ws2.cell(r_idx + 1, 1, "主機效率比 Σ(HCi×COPci)/Σ(HCi×COPi×HTi)")
        ws2.cell(r_idx + 1, 10, f"=IF(K{r_idx}=0,0,ROUND(J{r_idx}/K{r_idx},4))")
        _style_data_row(ws2, r_idx + 1, len(h2), bold=True, fill=SUBHEADER_FILL)
    _autofit(ws2)

    # ------------------------------------------------------------------
    # Sheet 3: 2.2 風機與 2.3 水泵 (with live Excel formulas)
    # ------------------------------------------------------------------
    ws3 = wb.create_sheet("2.2_風機與2.3_水泵")
    ws3["A1"] = "2.2 送風機效率比 Σ(PFi)÷Σ(PFci)"
    ws3["A1"].font = SECTION_FONT
    hf = ["編號", "類型", "模式", "台數", "風量(CMM)", "靜壓(Pa)", "設計功率 PFi(kW)", "基準功率 PFci(kW)", "PFi/PFci"]
    for c, h in enumerate(hf, start=1):
        ws3.cell(2, c, h)
    _style_header_row(ws3, 2, len(hf))

    rf = 3
    for f in scn.hvac.fans:
        pfci = f.baselinePowerKw or (round((f.airflowCmm / 60.0) * f.staticPressurePa / 550.0, 2) if f.staticPressurePa > 0 else round(f.motorPowerKw, 2))
        row_v = [f.tag, f.systemType, f.mode, f.units, f.airflowCmm, f.staticPressurePa, f.motorPowerKw * f.units, pfci * f.units, f"=IF(H{rf}=0,1,ROUND(G{rf}/H{rf},3))"]
        for c, v in enumerate(row_v, start=1):
            ws3.cell(rf, c, v)
        _style_data_row(ws3, rf, len(hf))
        rf += 1
    if scn.hvac.fans:
        ws3.cell(rf, 1, "風機合計")
        ws3.cell(rf, 7, f"=SUM(G3:G{rf-1})")
        ws3.cell(rf, 8, f"=SUM(H3:H{rf-1})")
        ws3.cell(rf, 9, f"=IF(H{rf}=0,1,ROUND(G{rf}/H{rf},4))")
        _style_data_row(ws3, rf, len(hf), bold=True, fill=TOTAL_FILL)
        rf += 2

    ws3.cell(rf, 1, "2.3 水泵效率比 Σ(PPi)÷Σ(PPci)").font = SECTION_FONT
    rf += 1
    hp = ["編號", "用途", "台數", "流量(LPM)", "揚程(m)", "設計功率 PPi(kW)", "基準功率 PPci(kW)", "PPi/PPci"]
    for c, h in enumerate(hp, start=1):
        ws3.cell(rf, c, h)
    _style_header_row(ws3, rf, len(hp))
    p_start = rf + 1
    rf = p_start
    for p in scn.hvac.pumps:
        ppci = p.baselinePowerKw or (round((p.flowLpm / 60.0) * 9.81 * p.headM / 620.0, 2) if p.headM > 0 else round(p.motorPowerKw, 2))
        row_v = [p.tag, p.pumpRole, p.units, p.flowLpm, p.headM, p.motorPowerKw * p.units, ppci * p.units, f"=IF(G{rf}=0,1,ROUND(F{rf}/G{rf},3))"]
        for c, v in enumerate(row_v, start=1):
            ws3.cell(rf, c, v)
        _style_data_row(ws3, rf, len(hp))
        rf += 1
    if scn.hvac.pumps:
        ws3.cell(rf, 1, "水泵合計")
        ws3.cell(rf, 6, f"=SUM(F{p_start}:F{rf-1})")
        ws3.cell(rf, 7, f"=SUM(G{p_start}:G{rf-1})")
        ws3.cell(rf, 8, f"=IF(G{rf}=0,1,ROUND(F{rf}/G{rf},4))")
        _style_data_row(ws3, rf, len(hp), bold=True, fill=TOTAL_FILL)
    _autofit(ws3)

    # ------------------------------------------------------------------
    # Sheet 4: VRF 與個別空調 + 表 2-4.8
    # ------------------------------------------------------------------
    ws4 = wb.create_sheet("VRF個別與表2-4.8")
    ws4["A1"] = "VRF 多聯式空調設備表"
    ws4["A1"].font = SECTION_FONT
    hv = ["編號", "廠牌型號", "外機能力(kW)", "內機合計(kW)", "CSPF", "水平管長(m)", "垂直落差(m)", "服務面積(m²)"]
    for c, h in enumerate(hv, start=1):
        ws4.cell(2, c, h)
    _style_header_row(ws4, 2, len(hv))
    rv = 3
    for v in scn.hvac.vrfSystems:
        vals = [v.tag, v.brandModel, v.outdoorCapacityKw, v.indoorTotalCapacityKw, v.cspf, v.horizontalPipeM, v.verticalPipeM, v.servedAreaM2]
        for c, val in enumerate(vals, start=1):
            ws4.cell(rv, c, val)
        _style_data_row(ws4, rv, len(hv))
        rv += 1

    rv += 1
    ws4.cell(rv, 1, "個別／箱型空調設備表（表 2-4.14a / 2-4.16）").font = SECTION_FONT
    rv += 1
    hi = ["編號", "廠牌型號", "類別", "能效等級", "單台能力(kW)", "CSPF", "數量", "服務面積(m²)"]
    for c, h in enumerate(hi, start=1):
        ws4.cell(rv, c, h)
    _style_header_row(ws4, rv, len(hi))
    rv += 1
    for u in scn.hvac.individualUnits:
        vals = [u.tag, u.brandModel, u.acCategory, f"{u.efficiencyTier} 級", u.capacityKw, u.cspf, u.units, u.servedAreaM2]
        for c, val in enumerate(vals, start=1):
            ws4.cell(rv, c, val)
        _style_data_row(ws4, rv, len(hi))
        rv += 1

    rv += 1
    ws4.cell(rv, 1, "表 2-4.8 空調節能技術優惠 Rm").font = SECTION_FONT
    rv += 1
    ht = ["代碼", "節能技術項目", "是否採用", "優惠係數 α", "適用面積比 r", "優惠得分 α×r"]
    for c, h in enumerate(ht, start=1):
        ws4.cell(rv, c, h)
    _style_header_row(ws4, rv, len(ht))
    t_start = rv + 1
    rv = t_start
    sel_map = {s.code: s for s in scn.hvac.savingTechs}
    for rule in SAVING_TECH_RULES:
        sel = sel_map.get(rule.code)
        enabled = bool(sel and sel.enabled)
        alpha = (sel.customAlpha if (sel and sel.customAlpha is not None) else rule.alpha)
        ratio = sel.areaRatio if enabled else 0.0
        vals = [rule.code, rule.label, "✓ 採用" if enabled else "未採用", alpha, ratio, f"=D{rv}*E{rv}"]
        for c, val in enumerate(vals, start=1):
            ws4.cell(rv, c, val)
        _style_data_row(ws4, rv, len(ht))
        rv += 1
    ws4.cell(rv, 1, "總節能優惠 Rm")
    ws4.cell(rv, 6, f"=MIN(0.25,SUM(F{t_start}:F{rv-1}))")
    _style_data_row(ws4, rv, len(ht), bold=True, fill=SUBHEADER_FILL)
    _autofit(ws4)

    # ------------------------------------------------------------------
    # Sheet 5: 空間分區與照明 EL 清單 (live formulas)
    # ------------------------------------------------------------------
    ws5 = wb.create_sheet("空間分區與照明EL")
    ws5["A1"] = "建築空間耗能分區面積表"
    ws5["A1"].font = SECTION_FONT
    hs = ["樓層", "空間名稱", "間數", "單間面積(m²)", "合計面積(m²)", "耗能分區", "空調區", "免評估", "AEUI", "LEUI", "EEUI", "基準LPD"]
    for c, h in enumerate(hs, start=1):
        ws5.cell(2, c, h)
    _style_header_row(ws5, 2, len(hs))
    rs = 3
    for s in calc_prj.spaces:
        zb = ZONE_BENCHMARKS.get(s.zoneCode, ZONE_BENCHMARKS["B2_OFFICE"])
        vals = [
            s.floor, s.name, s.count, s.areaM2, f"=C{rs}*D{rs}", zb.label,
            "是" if s.isAirConditioned else "否", "是" if s.isExempt else "否",
            zb.aeui, zb.leui, zb.eeui, zb.lpd_base,
        ]
        for c, val in enumerate(vals, start=1):
            ws5.cell(rs, c, val)
        _style_data_row(ws5, rs, len(hs))
        rs += 1
    if calc_prj.spaces:
        ws5.cell(rs, 1, "總樓地板面積")
        ws5.cell(rs, 5, f"=SUM(E3:E{rs-1})")
        _style_data_row(ws5, rs, len(hs), bold=True, fill=TOTAL_FILL)
        rs += 2

    ws5.cell(rs, 1, "照明燈具清單與 EL 計算").font = SECTION_FONT
    rs += 1
    hl = ["空間名稱", "燈具型號規格", "單盞瓦數(W)", "數量(盞)", "總瓦數(W)", "控制係數", "有效瓦數(W)"]
    for c, h in enumerate(hl, start=1):
        ws5.cell(rs, c, h)
    _style_header_row(ws5, rs, len(hl))
    l_start = rs + 1
    rs = l_start
    for lgt in scn.lighting:
        vals = [lgt.spaceName, lgt.fixtureModel, lgt.wattsPerUnit, lgt.quantity, f"=C{rs}*D{rs}", lgt.controlFactor, f"=E{rs}*F{rs}"]
        for c, val in enumerate(vals, start=1):
            ws5.cell(rs, c, val)
        _style_data_row(ws5, rs, len(hl))
        rs += 1
    if scn.lighting:
        ws5.cell(rs, 1, "照明合計")
        ws5.cell(rs, 5, f"=SUM(E{l_start}:E{rs-1})")
        ws5.cell(rs, 7, f"=SUM(G{l_start}:G{rs-1})")
        _style_data_row(ws5, rs, len(hl), bold=True, fill=TOTAL_FILL)
    _autofit(ws5)

    # ------------------------------------------------------------------
    # Sheet 6: 建築能效 BERS 計算表 (with live Taiwan BERS formulas!)
    # ------------------------------------------------------------------
    ws6 = wb.create_sheet("建築能效BERS計算表")
    ws6["A1"] = f"建築能效評估計算總表（{calc_prj.rulesetId}）— {scn.name}"
    ws6["A1"].font = TITLE_FONT
    ws6.merge_cells("A1:E1")
    hb = ["評估項目", "數值", "單位", "公式說明"]
    for c, h in enumerate(hb, start=1):
        ws6.cell(3, c, h)
    _style_header_row(ws6, 3, 4)

    bers_rows = [
        ("評估分區總面積 AFe", res.evaluatedAreaM2, "m²", "不含免評估分區面積"),
        ("空調節能效率 EAC", res.eacFinal, "-", "來自 EAC評估總表"),
        ("照明節能效率 EL", res.elFinal, "-", f"平均 LPD {res.averageLpd} / 基準 {res.baselineLpd} W/m²"),
        ("外殼節能效率 EEV", res.eevFinal, "-", f"模式：{res.eevModeUsed}"),
        ("空調權重 a", calc_prj.meta.weightA, "-", "非住宅預設 0.50"),
        ("照明權重 b", calc_prj.meta.weightB, "-", "非住宅預設 0.50"),
        ("外殼最大空調節能效率 Es", calc_prj.meta.es, "-", "預設 0.06"),
        ("簡易能效指標 SI*", "=B8*(B5-B7*B10)+B9*B6", "-", "a×(EAC - EEV×Es) + b×EL"),
        ("再生能源加分", scn.extras.renewableBonusScore, "分", "太陽光電或其他再生能源"),
        ("建築能效得分 SCORE", "=MIN(100,MAX(0,IF(B11<=0.8,50+40*(0.8-B11)/0.3,50*(2-B11)/1.2)+B12))", "分", "SI*≤0.8: 50+40×(0.8-SI*)/0.3"),
        ("城鄉係數 UR", calc_prj.meta.ur, "-", calc_prj.meta.city),
        ("空調耗電密度 AEUI", res.aeui, "kWh/(m²·yr)", "Σ(AEUIi×Afi)/AFe"),
        ("照明耗電密度 LEUI", res.leui, "kWh/(m²·yr)", "Σ(LEUIi×Afi)/AFe"),
        ("電器耗電密度 EEUI", res.eeui, "kWh/(m²·yr)", "Σ(EEUIi×Afi)/AFe"),
        ("NZCB 基準值 EUIn", "=B14*(0.5*(B15+B16)+B17)", "kWh/(m²·yr)", "UR×[0.5×(AEUI+LEUI)+EEUI]"),
        ("GB 基準值 EUIg", "=B14*(0.8*(B15+B16)+B17)", "kWh/(m²·yr)", "UR×[0.8×(AEUI+LEUI)+EEUI]"),
        ("最大值 EUImax", "=B14*(2.0*(B15+B16)+B17)", "kWh/(m²·yr)", "UR×[2.0×(AEUI+LEUI)+EEUI]"),
        ("太陽光電抵減密度 PV_EUI", res.pvOffsetEui, "kWh/(m²·yr)", f"年發電量 {scn.extras.pvAnnualKwh} kWh / AFe"),
        ("耗電密度指標 EUI*", "=MAX(0,IF(B13<=50,B19+(50-B13)*(B20-B19)/50,B19-(B13-50)*(B19-B18)/40)-B21)", "kWh/(m²·yr)", "依 SCORE 內插並扣 PV"),
        ("電力排碳係數 β1", calc_prj.meta.beta1, "kgCO2e/kWh", "年度電力排碳係數"),
        ("碳排密度指標 CEI*", "=B22*B23", "kgCO2e/(m²·yr)", "EUI* × β1"),
        ("總耗電密度指標 TEUI", f"=B22/{calc_prj.meta.cfe}", "kWh/(m²·yr)", f"EUI* / CFe ({calc_prj.meta.cfe})"),
        ("建築能效等級", res.gradeLabel, f"({res.grade} 級)", f"距離上一級尚差 {res.pointsToNextGrade} 分" if res.pointsToNextGrade is not None else "已達最高 1+ 級"),
    ]
    for idx, rdata in enumerate(bers_rows, start=4):
        for c, val in enumerate(rdata, start=1):
            ws6.cell(idx, c, val)
        highlight = idx in (13, 22, 26)
        _style_data_row(ws6, idx, 4, bold=highlight, fill=SUBHEADER_FILL if highlight else None)

    # Multi-scenario diff section if >= 2 scenarios
    if len(calc_prj.scenarios) >= 2:
        diff = compare_scenarios(calc_prj.scenarios[0], scn if scn.id != calc_prj.scenarios[0].id else calc_prj.scenarios[1])
        if diff.get("ready"):
            ws6["A28"] = f"多方案能效改善對照（{diff['baseName']} → {diff['targetName']}）"
            ws6["A28"].font = SECTION_FONT
            diff_rows = [
                ("能效等級變化", f"{diff['baseGrade']} 級 → {diff['targetGrade']} 級", "SCORE 變化", f"{diff['scoreDelta']:+.1f} 分"),
                ("EAC 變化", f"{diff['eacDelta']:+.3f}", "EL 變化", f"{diff['elDelta']:+.3f}"),
                ("EUI* 變化", f"{diff['euiDelta']:+.2f} kWh/(m²·yr)", "整體節能率", f"{diff['energySavingPct']:.1f} %"),
                ("預估年節電量", f"{diff['annualKwhSaved']:,.0f} kWh/yr", "預估年減碳量", f"{diff['annualCo2SavedKg']:,.0f} kgCO2e/yr"),
            ]
            for i, drow in enumerate(diff_rows, start=29):
                for c, val in enumerate(drow, start=1):
                    ws6.cell(i, c, val)
                _style_data_row(ws6, i, 4)
    _autofit(ws6)

    # ------------------------------------------------------------------
    # Sheet 7: 公式來源與檢核警示
    # ------------------------------------------------------------------
    ws7 = wb.create_sheet("公式來源與檢核")
    ws7["A1"] = "計算公式來源追溯與檢核警示"
    ws7["A1"].font = SECTION_FONT
    hp7 = ["指標", "計算值", "數學公式", "代入計算過程", "法規依據"]
    for c, h in enumerate(hp7, start=1):
        ws7.cell(2, c, h)
    _style_header_row(ws7, 2, len(hp7))
    rp = 3
    for prov in res.provenance:
        vals = [prov.label, f"{prov.value} {prov.unit}".strip(), prov.formula, prov.substituted, prov.citation]
        for c, val in enumerate(vals, start=1):
            ws7.cell(rp, c, val)
        _style_data_row(ws7, rp, len(hp7))
        rp += 1
    _autofit(ws7)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_excel_file(project: Project, output_path: Path, scenario_id: str | None = None) -> Path:
    data = build_excel_bytes(project, scenario_id=scenario_id)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(data)
    return output_path
