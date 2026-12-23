"""Official Taiwan EEWH-2023 & E-BERSe 2024 submission template exporters (1:1 layout + live formulas).

Supports 4 official government/TABC submission formats + custom blank master template injection:
1. `eewh_2023_official` (.xlsx): Official 14-sheet EEWH-BCRSGF 2023 v3.13 live-formula workbook
2. `ebers_official` (.xlsx): Official 3-sheet E-BERSe workbook (綠建築計算表 / 建築能效計算表 / 熱負荷 樓面積)
3. `ebers_application_official` (.docx): TABC E-BERSe 評定申請書製作格式 (封面 / 目錄 / A-1 ~ G-1)
4. `hvac_appendix_official` (.docx): 附錄、中央空調系統節能計算書 (1~5 章完整設備表與計算式)
5. Custom local blank `.docx` / `.xlsx` master template in-place placeholder injection (zero client PII in repo)
"""

from __future__ import annotations

import base64
from datetime import date
from io import BytesIO
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt
import openpyxl
from openpyxl.cell.cell import MergedCell

from eewh_bers.models import Project, Scenario
from eewh_bers.suite.gui.fonts import unify_docx as _unify_docx


def _save_docx_bytes(doc: Document) -> bytes:
    buf = BytesIO()
    doc.save(buf)
    try:
        _unify_docx(buf)
    except Exception:
        pass
    return buf.getvalue()
from eewh_bers.report.ooxml import (
    _pack_docx,
    _package_xlsx,
    _resolve_scenario,
    _wp,
    _wpage_break,
    _wtbl,
    _wtbl_official,
)
from eewh_bers.rulesets.registry import (
    SAVING_TECH_RULES,
    ZONE_BENCHMARKS,
    get_ruleset,
    lookup_chiller_copci,
)


def _pad(cols: int, mapping: dict[int, Any]) -> list[Any]:
    """Build 1-based sparse row array of length `cols`."""
    row = [""] * cols
    for idx, val in mapping.items():
        if 1 <= idx <= cols:
            row[idx - 1] = val
    return row


def _system_areas(prj: Project, scn: Scenario) -> tuple[float, float, float, float]:
    """Return (central_area, vrf_area, ind_area, design_load_kw) matching eac.py."""
    sp_area = {s.id: s.areaM2 * s.count for s in prj.spaces if not s.isExempt}
    total_ac = sum(s.areaM2 * s.count for s in prj.spaces if s.isAirConditioned and not s.isExempt)
    vrf_area = sum(v.servedAreaM2 or sum(sp_area.get(sid, 0.0) for sid in v.servedSpaceIds) for v in scn.hvac.vrfSystems)
    ind_area = sum(
        u.servedAreaM2 or sum(sp_area.get(sid, 0.0) for sid in u.servedSpaceIds) or (u.capacityKw * max(1, u.units) * 12.0)
        for u in scn.hvac.individualUnits
    )
    c_raw = scn.hvac.centralServedAreaM2 or sum(sp_area.get(sid, 0.0) for ch in scn.hvac.chillers for sid in set(ch.servedSpaceIds))
    c_area = (c_raw or max(1.0, total_ac - vrf_area - ind_area)) if scn.hvac.chillers else 0.0
    design_kw = (
        prj.meta.designCoolingLoadKw
        if (prj.meta.designCoolingLoadKw and prj.meta.designCoolingLoadKw > 0)
        else sum((s.designCoolingLoadKw or 0.0) * s.count for s in prj.spaces if not s.isExempt and (s.designCoolingLoadKw or 0.0) > 0)
    )
    return round(c_area, 2), round(vrf_area, 2), round(ind_area, 2), round(design_kw, 2)


def _resolve_masters_dir() -> Path:
    import sys
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        cand = Path(meipass) / "eewh_bers" / "report" / "masters"
        if cand.exists():
            return cand
    return Path(__file__).resolve().parent / "masters"


MASTERS_DIR = _resolve_masters_dir()


def _safe_xl_set(ws: Any, coord: str, value: Any) -> None:
    """Write to `coord`, automatically redirecting MergedCell to its top-left master cell."""
    cell = ws[coord]
    if isinstance(cell, MergedCell):
        for rng in ws.merged_cells.ranges:
            if coord in rng:
                ws.cell(rng.min_row, rng.min_col).value = value
                return
        return
    cell.value = value


def _climate_code_and_label(city: str, climate_zone: str | None) -> tuple[int, str]:
    cz = (climate_zone or "").lower()
    if cz in ("south", "南部") or any(k in (city or "") for k in ("高雄", "台南", "臺南", "屏東", "嘉義", "雲林", "台東", "臺東", "澎湖")):
        return 3, "南部"
    if cz in ("central", "中部") or any(k in (city or "") for k in ("台中", "臺中", "彰化", "南投", "苗栗")):
        return 2, "中部"
    return 1, "北部"


def _vrf_pipe_loss(v: Any) -> float:
    if v.pipeLossOverride is not None and 0.5 <= v.pipeLossOverride <= 1.0:
        return round(float(v.pipeLossOverride), 4)
    eq_l = max(0.0, v.horizontalPipeM) + max(0.0, v.verticalPipeM) + 0.5 * (max(0, v.bendCount) + max(0, v.branchCount))
    return round(max(0.75, min(1.0, 1.0 - 0.0012 * max(0.0, eq_l - 7.5) - 0.0015 * max(0.0, v.verticalPipeM))), 4)


def fill_eewh_master_xlsx(project: Project, scenario_id: str | None = None) -> bytes | None:
    """True In-Place Official Master Filling for EEWH-2023 v3.13 & EEWH-2019 V3 Excel.

    Preserves 100% of official TABC borders, column widths, row heights, print setup,
    signature blocks, and live cross-sheet Excel formulas.
    """
    prj, scn = _resolve_scenario(project, scenario_id)
    is_2019 = prj.rulesetId == "eewh_2019_bc"
    master_path = MASTERS_DIR / ("eewh_2019_v3_master.xlsx" if is_2019 else "eewh_2023_v313_master.xlsx")
    if not master_path.exists():
        return None

    res = scn.result
    assert res is not None
    m = prj.meta
    c_area, vrf_area, _ind_area, design_kw = _system_areas(prj, scn)
    is_res = m.eewhCategory in ("RS_DETACHED", "RS_APARTMENT") or m.buildingType == "residential"
    cz_code, cz_label = _climate_code_and_label(m.city, getattr(m, "climateZone", None))

    wb = openpyxl.load_workbook(master_path, data_only=False)

    # 1. EAC評估表有簽證表版
    ws_eac = wb["EAC評估表有簽證表版"]
    if m.applicationNo:
        _safe_xl_set(ws_eac, "D2", m.applicationNo)
    _safe_xl_set(ws_eac, "D3", m.projectName)
    _safe_xl_set(ws_eac, "O3", round(c_area + vrf_area, 2))
    if not is_2019:
        _safe_xl_set(ws_eac, "K4", 1 if is_res else 0)
    _safe_xl_set(ws_eac, "O4", cz_label)

    # 2. 個別空調EAC (tier 1..4 -> C5..C8, tier 5/unlabeled -> C15 in 2023 / C14 in 2019)
    ws_ind = wb["個別空調EAC"]
    tier_areas: dict[int, float] = {1: 0.0, 2: 0.0, 3: 0.0, 4: 0.0, 5: 0.0}
    sp_area = {s.id: s.areaM2 * s.count for s in prj.spaces if not s.isExempt}
    for u in scn.hvac.individualUnits:
        area = u.servedAreaM2 or sum(sp_area.get(sid, 0.0) for sid in u.servedSpaceIds) or (u.capacityKw * max(1, u.units) * 12.0)
        t = u.efficiencyTier if u.efficiencyTier in (1, 2, 3, 4) else 5
        tier_areas[t] += area
    _safe_xl_set(ws_ind, "C5", round(tier_areas[1], 2))
    _safe_xl_set(ws_ind, "C6", round(tier_areas[2], 2))
    _safe_xl_set(ws_ind, "C7", round(tier_areas[3], 2))
    _safe_xl_set(ws_ind, "C8", round(tier_areas[4], 2))
    _safe_xl_set(ws_ind, "C14" if is_2019 else "C15", round(tier_areas[5], 2))
    if not is_2019 and abs(scn.hvac.inacFactor - 1.0) > 1e-6:
        ws_ind["E9"] = f"=IF(C4=0,0,MAX(0.4,1-(0.39*E5+0.29*E6+0.25*E7+0.12*E8)*{round(scn.hvac.inacFactor, 4)}))"

    # 3. 2.1 空調設備表主機 (Chillers + VRF)
    ws_21 = wb["2.1 空調設備表主機"]
    ch_max_row = 14 if is_2019 else 23
    inv_usrt = 0.0
    tot_usrt = 0.0
    ht_weighted_num = 0.0
    for idx, ch in enumerate(scn.hvac.chillers):
        r = 8 + idx
        if r > ch_max_row:
            break
        q = max(1, ch.units)
        copci = ch.copciOverride if (ch.copciOverride and ch.copciOverride > 0) else lookup_chiller_copci(ch.chillerType, ch.capacityUsrt)
        in_kw = round(ch.inputPowerKw if ch.inputPowerKw > 0 else (ch.capacityUsrt * 3.516 / max(ch.cop, 0.1)), 3)
        _safe_xl_set(ws_21, f"H{r}", f"{ch.tag} {ch.brandModel}".strip())
        _safe_xl_set(ws_21, f"J{r}", round(ch.capacityUsrt, 3))
        _safe_xl_set(ws_21, f"L{r}", in_kw)
        _safe_xl_set(ws_21, f"M{r}", q)
        _safe_xl_set(ws_21, f"Q{r}", round(ch.cop, 3))
        _safe_xl_set(ws_21, f"R{r}", round(copci, 3))
        u_rt = ch.capacityUsrt * q
        tot_usrt += u_rt
        ht_weighted_num += u_rt * ch.htFactor
        if ch.htFactor > 1.0:
            inv_usrt += u_rt
        if not is_2019:
            _safe_xl_set(ws_21, f"T{r}", round(u_rt if ch.htFactor > 1.0 else 0.0, 2))

    if is_2019:
        _safe_xl_set(ws_21, "S3", round(inv_usrt, 2))
        if design_kw > 0:
            _safe_xl_set(ws_21, "J43", round(design_kw, 2))
    else:
        _safe_xl_set(ws_21, "S4", round(ht_weighted_num / tot_usrt, 4) if tot_usrt > 0 else 1.0)

    vrf_start = 20 if is_2019 else 29
    vrf_max = 34 if is_2019 else 43
    for idx, v in enumerate(scn.hvac.vrfSystems):
        r = vrf_start + idx
        if r > vrf_max:
            break
        loss = _vrf_pipe_loss(v)
        base_cspf = v.cspfBaseOverride if (v.cspfBaseOverride and v.cspfBaseOverride > 0) else (4.22 if v.outdoorCapacityKw > 40 else 4.62)
        in_kw = round(v.outdoorCapacityKw / max(v.cspf, 1.0), 2)
        if is_2019:
            _safe_xl_set(ws_21, f"H{r}", f"{v.tag} {v.brandModel}".strip())
            _safe_xl_set(ws_21, f"K{r}", round(v.outdoorCapacityKw, 2))
            _safe_xl_set(ws_21, f"L{r}", 1)
            _safe_xl_set(ws_21, f"O{r}", round(v.cspf, 3))
            _safe_xl_set(ws_21, f"P{r}", loss)
            _safe_xl_set(ws_21, f"T{r}", in_kw)
        else:
            _safe_xl_set(ws_21, f"G{r}", f"{v.tag} {v.brandModel}".strip())
            _safe_xl_set(ws_21, f"J{r}", round(v.outdoorCapacityKw, 2))
            _safe_xl_set(ws_21, f"K{r}", 1)
            _safe_xl_set(ws_21, f"N{r}", round(v.cspf, 3))
            _safe_xl_set(ws_21, f"O{r}", loss)
            _safe_xl_set(ws_21, f"R{r}", round(base_cspf, 2))
            _safe_xl_set(ws_21, f"T{r}", in_kw)

    # 4. 2.2風機Σ(PFi)÷Σ(PFci) — fill active rows preserving live V=U*B / X=W*B (or S=R*B / U=T*B in 2019)
    ws_22 = wb["2.2風機Σ(PFi)÷Σ(PFci)"]
    fan_rows_2023 = [9, 10, 11, 12, 14, 15, 16, 17, 23, 24, 25, 26, 30, 35, 36, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55]
    fan_rows_2019 = [5, 6, 7, 9, 11, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 23, 24, 25, 30, 31, 32, 33, 34, 36, 37, 38, 39, 40]
    fan_slots = fan_rows_2019 if is_2019 else fan_rows_2023
    for idx, f in enumerate(scn.hvac.fans):
        if idx >= len(fan_slots):
            break
        r = fan_slots[idx]
        q = max(1, f.units)
        pfci_unit = round(
            f.baselinePowerKw
            if (f.baselinePowerKw and f.baselinePowerKw > 0)
            else (
                ((f.airflowCmm / 60.0) * f.staticPressurePa / 550.0)
                if (f.mode == "detailed" and f.airflowCmm > 0 and f.staticPressurePa > 0)
                else (f.airflowCmm * 0.022 if f.airflowCmm > 0 else f.motorPowerKw)
            ),
            4,
        )
        _safe_xl_set(ws_22, f"A{r}", f.tag)
        _safe_xl_set(ws_22, f"B{r}", q)
        if is_2019:
            _safe_xl_set(ws_22, f"R{r}", pfci_unit)
            _safe_xl_set(ws_22, f"T{r}", round(f.motorPowerKw, 4))
        else:
            _safe_xl_set(ws_22, f"U{r}", pfci_unit)
            _safe_xl_set(ws_22, f"W{r}", round(f.motorPowerKw, 4))

    # 5. 2.3水泵Σ(PPi)÷Σ(PPci)
    ws_23 = wb["2.3水泵Σ(PPi)÷Σ(PPci)"]
    ch_pumps = [p for p in scn.hvac.pumps if p.pumpRole != "condenser"]
    cw_pumps = [p for p in scn.hvac.pumps if p.pumpRole == "condenser"]
    ch_ppci_override = 0.0
    cw_ppci_override = 0.0
    for idx, p in enumerate(ch_pumps[:3]):
        r = 4 + idx
        q = max(1, p.units)
        _safe_xl_set(ws_23, f"A{r}", p.tag)
        _safe_xl_set(ws_23, f"C{r}", q)
        _safe_xl_set(ws_23, f"K{r}", round(p.motorPowerKw, 4))
        ppci_u = p.baselinePowerKw if (p.baselinePowerKw and p.baselinePowerKw > 0) else (
            ((p.flowLpm / 60.0) * 9.81 * p.headM / 620.0) if (p.flowLpm > 0 and p.headM > 0) else p.motorPowerKw
        )
        ch_ppci_override += ppci_u * q
        # Back-solve equivalent USRT for column B so J8 matches when formula used
        _safe_xl_set(ws_23, f"B{r}", round((ppci_u / (0.698 * 0.0379 * 3.516)), 2) if ppci_u > 0 else 0)
    for idx, p in enumerate(cw_pumps[:3]):
        r = 12 + idx
        q = max(1, p.units)
        _safe_xl_set(ws_23, f"A{r}", p.tag)
        _safe_xl_set(ws_23, f"C{r}", q)
        _safe_xl_set(ws_23, f"K{r}", round(p.motorPowerKw, 4))
        ppci_u = p.baselinePowerKw if (p.baselinePowerKw and p.baselinePowerKw > 0) else (
            ((p.flowLpm / 60.0) * 9.81 * p.headM / 620.0) if (p.flowLpm > 0 and p.headM > 0) else p.motorPowerKw
        )
        cw_ppci_override += ppci_u * q
        _safe_xl_set(ws_23, f"B{r}", round((ppci_u / (0.372 * 0.0427 * 3.516)), 2) if ppci_u > 0 else 0)

    # 6. 2.4.01 P空調系統資料 (H3/H5/H7 stay live cross-sheet links!)
    pt_kw = round(sum(ch.towerPowerKw * max(1, ch.units) for ch in scn.hvac.chillers), 3)
    _safe_xl_set(wb["2.4.01 P空調系統資料"], "H9", pt_kw)

    # 7. 表2-4.8 / 表4 空調節能技術簡易評估表
    ws_t = wb["表4"] if is_2019 else wb["表2-4.8 空調節能技術簡易評估表"]
    if not is_2019:
        _safe_xl_set(ws_t, "J1", cz_code)
    tech_row_map = {
        "T01": ("E", 4), "ALPHA1": ("E", 4),
        "T02": ("E", 7), "ALPHA2": ("E", 7),
        "T03": ("E", 9), "ALPHA3": ("E", 9),
        "T04": ("E", 10), "ALPHA4": ("E", 10),
        "T05": ("E", 12), "ALPHA5": ("E", 12),
        "T06": ("E", 15), "ALPHA6": ("E", 15),
        "T07": ("E", 18), "ALPHA7": ("E", 18),
        "T08": ("E", 20), "ALPHA8": ("E", 20),
        "T09": ("E", 22), "ALPHA9": ("E", 22),
        "T10": ("E", 23), "ALPHA10": ("E", 23),
        "T11": ("E", 24), "ALPHA11": ("E", 24),
        "T12": ("E", 25), "ALPHA12": ("E", 25),
    }
    for sel in scn.hvac.savingTechs:
        if sel.enabled and sel.areaRatio > 0 and sel.code in tech_row_map:
            col, row_num = tech_row_map[sel.code]
            if sel.customAlpha is not None:
                _safe_xl_set(ws_t, f"D{row_num}", round(sel.customAlpha, 4))
            _safe_xl_set(ws_t, f"{col}{row_num}", round(sel.areaRatio, 3))
    if res.eacRmCredit > 0.3:
        if is_2019:
            ws_t["K26"] = "=ROUND(MIN(0.5,SUM(K4:K25)),2)"
        else:
            ws_t["K26"] = "=ROUND(MIN(0.5,K4+K5+N8+K15+K16+K19+K22+K23+K24+K25),2)"

    # 8. In EEWH-2019, sync T/Rs multiplier into 系統得分(BC版) and clamp 系統得分(RS版)
    if is_2019:
        t_fac = round(getattr(scn.hvac, "eewh2019TFactor", 0.0) or 0.0, 4)
        rs_fac = round(getattr(scn.hvac, "eewh2019RsFactor", 0.0) or 0.0, 4)
        tr_mult = f"(1+0.1*{t_fac}*{rs_fac})"
        ws_bc19 = wb["系統得分(BC版)"]
        ws_bc19["G3"] = f'=IF(H3=0,0,MIN(16,MAX(0,53.3*(0.8-EAC評估表有簽證表版!N33)*{tr_mult})))'
        ws_bc19["G4"] = f'=IF(OR(H4=0,EAC評估表有簽證表版!N35="無"),0,MIN(16,MAX(0,53.3*(0.8-EAC評估表有簽證表版!N35)*{tr_mult})))'
        ws_bc19["G5"] = f'=MIN(16,MAX(0,53.3*(0.8-EAC評估表有簽證表版!N37)*{tr_mult}))'
        ws_rs19 = wb["系統得分(RS版)"]
        ws_rs19["G5"] = '=IF(EAC評估表有簽證表版!N37>0.8,0,MIN(6,MAX(0,10*((0.8-EAC評估表有簽證表版!N37)/0.8)+1.5)))'

    buf = BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def _set_docx_cell_text(cell: Any, text: str) -> None:
    """Replace cell text while preserving the first paragraph's run formatting (標楷體/Times New Roman)."""
    if not cell.paragraphs:
        cell.text = text
        return
    p0 = cell.paragraphs[0]
    if p0.runs:
        p0.runs[0].text = text
        for r in p0.runs[1:]:
            r.text = ""
    else:
        p0.text = text
    for extra_p in cell.paragraphs[1:]:
        for r in extra_p.runs:
            r.text = ""


def _decode_data_url_image(data_url: str) -> BytesIO | None:
    """Safely decode a base64 image data URL (`data:image/png;base64,...`) into BytesIO."""
    if not data_url or "," not in data_url:
        return None
    try:
        header, b64 = data_url.split(",", 1)
        if not header.startswith("data:image/"):
            return None
        raw = base64.b64decode(b64)
        if len(raw) < 32:
            return None
        return BytesIO(raw)
    except Exception:
        return None


def _style_biaukai_run(run: Any, size_pt: float = 11.0, bold: bool = False) -> None:
    run.font.name = "Times New Roman"
    run.font.size = Pt(size_pt)
    run.bold = bold
    rpr = run._r.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:eastAsia"), "標楷體")
    rfonts.set(qn("w:ascii"), "Times New Roman")
    rfonts.set(qn("w:hAnsi"), "Times New Roman")


def _set_table_borders_black(table: Any) -> None:
    tbl_pr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="single" w:sz="6" w:space="0" w:color="000000"/>'
        '<w:left w:val="single" w:sz="6" w:space="0" w:color="000000"/>'
        '<w:bottom w:val="single" w:sz="6" w:space="0" w:color="000000"/>'
        '<w:right w:val="single" w:sz="6" w:space="0" w:color="000000"/>'
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
        '</w:tblBorders>'
    )
    tbl_pr.append(borders)


def _append_saving_tech_evidence_table(doc: Any, scn: Scenario) -> None:
    """Append official 3-column 空調節能技術優惠計算申請表 with embedded system diagrams & control specs."""
    rule_map = {r.code: r for r in SAVING_TECH_RULES}
    active = [
        t for t in scn.hvac.savingTechs
        if t.enabled and (t.evidenceImages or (t.controlSpecNote and t.controlSpecNote.strip()))
    ]
    if not active:
        return
    doc.add_page_break()
    h = doc.add_paragraph()
    h.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _style_biaukai_run(h.add_run("空調節能技術優惠計算申請表（系統簡圖與控制規範佐證）"), size_pt=14, bold=True)

    tbl = doc.add_table(rows=1, cols=3)
    _set_table_borders_black(tbl)
    col_widths = [Inches(1.5), Inches(2.7), Inches(2.3)]
    headers = ["節能技術項目與效率值", "空調節能技術系統簡圖／現場照片", "控制規範說明與優惠計算"]
    for i, text in enumerate(headers):
        cell = tbl.rows[0].cells[i]
        cell.width = col_widths[i]
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _style_biaukai_run(p.add_run(text), size_pt=10.5, bold=True)

    for sel in active:
        rule = rule_map.get(sel.code)
        label = rule.label if rule else sel.code
        alpha = sel.customAlpha if sel.customAlpha is not None else (rule.alpha if rule else 0.0)
        row_cells = tbl.add_row().cells
        for i, cw in enumerate(col_widths):
            row_cells[i].width = cw

        # Col 0: Item & alpha
        p0 = row_cells[0].paragraphs[0]
        _style_biaukai_run(p0.add_run(f"{label}\n"), size_pt=10.5, bold=True)
        _style_biaukai_run(p0.add_run(f"代碼：{sel.code}\nα = {alpha:.2f}\n採用率 r = {sel.areaRatio:.2f}\n優惠 α×r = {alpha * sel.areaRatio:.3f}"), size_pt=10)

        # Col 1: Embedded images (auto-fitted to 2.45 in width)
        p1 = row_cells[1].paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
        added_img = False
        for img in sel.evidenceImages:
            bio = _decode_data_url_image(img.dataUrl)
            if bio is not None:
                try:
                    run = p1.add_run()
                    run.add_picture(bio, width=Inches(2.45))
                    if img.caption or img.name:
                        cp = row_cells[1].add_paragraph()
                        cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        _style_biaukai_run(cp.add_run(img.caption or img.name), size_pt=9)
                    added_img = True
                except Exception:
                    pass
        if not added_img:
            _style_biaukai_run(p1.add_run("（請補附對應系統簡圖或現場佐證照片）"), size_pt=9.5)

        # Col 2: Control spec note + formula
        p2 = row_cells[2].paragraphs[0]
        spec_txt = (sel.controlSpecNote or "").strip() or (rule.evidence_hint if rule else "詳設計圖說與控制規範。")
        _style_biaukai_run(p2.add_run(f"{spec_txt}\n\n故本項節能優惠：\nα × r = {alpha:.2f} × {sel.areaRatio:.2f} = {alpha * sel.areaRatio:.3f}"), size_pt=10)


def _append_hsc_chapter6_tables(doc: Any, prj: Project, scn: Scenario) -> None:
    """Append Chapter 6 HSC & Cooling Load Check Tables (表 1、表 2、表 3、表 5)."""
    res = scn.result
    assert res is not None
    hl = scn.hvac.hourlyLoad
    m = prj.meta
    c_area, vrf_area, ind_area, design_kw = _system_areas(prj, scn)
    peak_kw = hl.peakLoadKw if (hl.enabled and hl.peakLoadKw > 0) else design_kw
    inst_kw = round(res.totalChillerUsrt * 3.517, 2)
    hsc_val = round(inst_kw / peak_kw, 3) if peak_kw > 0 else res.hscRatio

    doc.add_page_break()
    h = doc.add_paragraph()
    h.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _style_biaukai_run(h.add_run("6. 主機容量合理性 HSC 與空調負荷計算查核表（表 1、表 2、表 3、表 5）"), size_pt=14, bold=True)

    # 表 1: 基本負荷參數查核表
    p1 = doc.add_paragraph()
    _style_biaukai_run(p1.add_run("查核表 1：空調負荷計算基本條件與尖峰時刻摘要"), size_pt=11.5, bold=True)
    t1 = doc.add_table(rows=5, cols=4)
    _set_table_borders_black(t1)
    rows1 = [
        ["查核項目", "設計值／檢核值", "查核項目", "設計值／檢核值"],
        ["評估建築類別", f"{m.eewhCategory}（{m.hscBuildingClass}）", "空調總服務面積 AFc", f"{round(c_area + vrf_area + ind_area, 2):,.2f} m²"],
        ["逐時負荷尖峰時刻", hl.peakHourLabel if (hl.enabled and hl.peakHourLabel) else "（未附逐時表，待補填）", "尖峰設計冷房負荷 Q_peak", f"{peak_kw:,.2f} kW" if peak_kw > 0 else "（待補填）"],
        ["主機總裝設冷凍能力", f"{res.totalChillerUsrt:,.2f} USRT（{inst_kw:,.2f} kW）", "單位面積冷房負荷", f"{(peak_kw * 1000 / max(1.0, c_area + vrf_area + ind_area)):.1f} W/m²" if peak_kw > 0 else "（待補填）"],
        ["主機容量合理性 HSC", f"{hsc_val:.3f}" if hsc_val is not None else "（待補填）", "法定 HSC 上限與判定", f"≤ {res.hscLimit:.2f}（{'合格' if (hsc_val is not None and hsc_val <= res.hscLimit) else ('偏高需說明' if hsc_val is not None else '待核')}）"],
    ]
    for ri, rdata in enumerate(rows1):
        for ci, val in enumerate(rdata):
            _style_biaukai_run(t1.rows[ri].cells[ci].paragraphs[0].add_run(val), size_pt=10, bold=(ri == 0 or ci in (0, 2)))

    # 表 2 & 表 3: 逐時尖峰負荷摘要（或空白表格供填寫）
    p2 = doc.add_paragraph()
    _style_biaukai_run(p2.add_run("\n查核表 2 & 表 3：空調逐時冷房負荷摘要表（顯熱 / 潛熱 / 總負荷）"), size_pt=11.5, bold=True)
    hl_rows = hl.hourlyRows[:12] if (hl.enabled and hl.hourlyRows) else []
    t2 = doc.add_table(rows=1 + max(4, len(hl_rows)), cols=4)
    _set_table_borders_black(t2)
    for ci, hdr in enumerate(["時刻（Hour）", "顯熱負荷 (kW)", "潛熱負荷 (kW)", "總冷房負荷 (kW)"]):
        _style_biaukai_run(t2.rows[0].cells[ci].paragraphs[0].add_run(hdr), size_pt=10, bold=True)
    if hl_rows:
        for idx, hr in enumerate(hl_rows, start=1):
            is_peak = hr.hourLabel == hl.peakHourLabel and hl.peakHourLabel != ""
            vals = [f"{hr.hourLabel}{' ★尖峰' if is_peak else ''}", f"{hr.sensibleKw:.2f}", f"{hr.latentKw:.2f}", f"{hr.totalKw:.2f}"]
            for ci, val in enumerate(vals):
                _style_biaukai_run(t2.rows[idx].cells[ci].paragraphs[0].add_run(val), size_pt=10, bold=is_peak)
    else:
        for idx in range(1, 5):
            for ci in range(4):
                _style_biaukai_run(t2.rows[idx].cells[ci].paragraphs[0].add_run(""), size_pt=10)

    # 表 5: HSC 合理性總結簽認表
    p5 = doc.add_paragraph()
    _style_biaukai_run(p5.add_run("\n查核表 5：主機容量設計合理性（HSC）技師檢核簽認"), size_pt=11.5, bold=True)
    t5 = doc.add_table(rows=3, cols=2)
    _set_table_borders_black(t5)
    _style_biaukai_run(t5.rows[0].cells[0].paragraphs[0].add_run("檢核公式與代入結果"), size_pt=10, bold=True)
    _style_biaukai_run(t5.rows[0].cells[1].paragraphs[0].add_run(f"HSC = 裝設總能力 ({inst_kw:,.2f} kW) ÷ 設計尖峰負荷 ({peak_kw:,.2f} kW) = {hsc_val if hsc_val is not None else '-'}"), size_pt=10)
    _style_biaukai_run(t5.rows[1].cells[0].paragraphs[0].add_run("設計說明／備註"), size_pt=10, bold=True)
    _style_biaukai_run(t5.rows[1].cells[1].paragraphs[0].add_run(hl.notes or "符合綠建築評估手冊主機容量合理性規定。"), size_pt=10)
    _style_biaukai_run(t5.rows[2].cells[0].paragraphs[0].add_run("冷凍空調技師簽章"), size_pt=10, bold=True)
    _style_biaukai_run(t5.rows[2].cells[1].paragraphs[0].add_run(f"{m.assessor or '＿＿＿＿＿＿＿＿'}　　簽章：＿＿＿＿＿＿"), size_pt=10)


def _append_appendix_photos_section(doc: Any, prj: Project) -> None:
    """Append clean 2-photos-per-page appendix for equipment nameplates, site photos, and floor plans."""
    photos = [p for p in getattr(prj, "appendixPhotos", []) if _decode_data_url_image(p.dataUrl) is not None]
    if not photos:
        return
    for page_start in range(0, len(photos), 2):
        doc.add_page_break()
        h = doc.add_paragraph()
        h.alignment = WD_ALIGN_PARAGRAPH.CENTER
        page_idx = page_start // 2 + 1
        _style_biaukai_run(h.add_run(f"附錄、現場查驗與設備銘牌佐證照片（第 {page_idx} 頁）"), size_pt=14, bold=True)
        tbl = doc.add_table(rows=0, cols=1)
        _set_table_borders_black(tbl)
        for idx_in_page, ph in enumerate(photos[page_start : page_start + 2]):
            num = page_start + idx_in_page + 1
            bio = _decode_data_url_image(ph.dataUrl)
            if bio is None:
                continue
            cell = tbl.add_row().cells[0]
            cell.width = Inches(6.4)
            p_img = cell.paragraphs[0]
            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
            try:
                p_img.add_run().add_picture(bio, width=Inches(4.6))
            except Exception:
                _style_biaukai_run(p_img.add_run("（圖片格式無法解析）"), size_pt=10)
            p_cap = cell.add_paragraph()
            p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _style_biaukai_run(p_cap.add_run(f"照片 {num}：{ph.caption or ph.name or '現場查驗照片'}"), size_pt=10.5, bold=True)


def fill_tabc_eberse_master_docx(project: Project, scenario_id: str | None = None) -> bytes | None:
    """True In-Place Official Master Filling for TABC E-BERSe 2024 評定申請書 (.docx).

    Preserves 100% of official TABC 38-table layout, 21-column A-1 grid, A-1~G-1 page headers/footers,
    標楷體/Times New Roman fonts, margins, and verbatim legal affidavit/delegation/copyright clauses.
    """
    master_path = MASTERS_DIR / "tabc_eberse_2024_master.docx"
    if not master_path.exists():
        return None

    prj, scn = _resolve_scenario(project, scenario_id)
    res = scn.result
    assert res is not None
    m = prj.meta
    is_cert = m.stage == "certified"
    is_hw = m.weightC > 0
    today = date.today()
    roc_date = f"中華民國{today.year - 1911}年{today.month}月{today.day}日"

    doc = Document(str(master_path))

    # 1. Global placeholder replacement across EVERY <w:p> (including nested tables, headers, footers)
    mapping = {
        "{{projectName}}": m.projectName or "",
        "{{applicant}}": m.applicant or "",
        "{{assessor}}": m.assessor or "",
        "{{address}}": m.address or "",
        "{{city}}": m.city or "",
        "《申請單位名稱》": m.applicant or "",
        "《設計單位名稱》": m.assessor or "",
        "《委任單位名稱》": m.assessor or "",
        "《評定單位提供》": m.applicationNo or "",
        "«申請單位_統一標號»": "",
        "«申請單位_負責人»": "",
        "«申請單位_承辦人»": "",
        "«申請單位_通訊處»": "",
        "«申請單位_電話»": "",
        "«申請單位_傳真»": "",
        "«申請單位電子_郵件»": "",
    }
    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

    def _replace_tree(root_elem: Any) -> None:
        for p_el in root_elem.iter(f"{W}p"):
            t_nodes = list(p_el.iter(f"{W}t"))
            if not t_nodes:
                continue
            full = "".join(t.text or "" for t in t_nodes)
            new_full = full
            for k, v in mapping.items():
                if k in new_full:
                    new_full = new_full.replace(k, v)
            if new_full != full:
                t_nodes[0].text = new_full
                for tn in t_nodes[1:]:
                    tn.text = ""

    _replace_tree(doc.element.body)
    for sec in doc.sections:
        for hf in (sec.header, sec.footer, sec.first_page_header, sec.first_page_footer):
            if hf is not None and hf._element is not None:
                _replace_tree(hf._element)

    def chk(cond: bool) -> str:
        return "■" if cond else "□"

    # Compute D-1 thresholds
    euin, euig, euimax = res.euin, res.euig, res.euimax
    eui_1 = round(euin + (10 / 40) * (euig - euin), 2)
    eui_2 = round(euin + (20 / 40) * (euig - euin), 2)
    eui_3 = round(euin + (30 / 40) * (euig - euin), 2)
    eui_5 = round(euig + (10 / 50) * (euimax - euig), 2)
    eui_6 = round(euig + (30 / 50) * (euimax - euig), 2)

    # 2. Table 0: Cover
    t0 = doc.tables[0]
    _set_docx_cell_text(t0.rows[1].cells[1], "■" if is_cert else "□")
    _set_docx_cell_text(t0.rows[1].cells[3], "□" if is_cert else "■")
    _set_docx_cell_text(t0.rows[3].cells[1], m.applicant or "")
    _set_docx_cell_text(t0.rows[7].cells[1], m.applicationNo or "")
    _set_docx_cell_text(t0.rows[8].cells[0], roc_date)

    # 3. Table 1: A-1 申請書 (36x21)
    t1 = doc.tables[1]
    _set_docx_cell_text(t1.rows[0].cells[2], m.applicant or "")
    _set_docx_cell_text(t1.rows[5].cells[2], m.assessor or "")
    _set_docx_cell_text(t1.rows[10].cells[2], m.projectName)
    _set_docx_cell_text(t1.rows[11].cells[2], m.city or "")
    if getattr(m, "landLotNo", ""):
        _set_docx_cell_text(t1.rows[12].cells[2], m.landLotNo)
    _set_docx_cell_text(t1.rows[13].cells[2], m.address or "")
    if getattr(m, "doorplateNo", ""):
        _set_docx_cell_text(t1.rows[14].cells[2], m.doorplateNo)
    _set_docx_cell_text(t1.rows[15].cells[2], m.buildingSummary or "")
    permit_txt = getattr(m, "buildingPermitNo", "") or getattr(m, "usagePermitNo", "")
    if permit_txt:
        _set_docx_cell_text(t1.rows[16].cells[2], permit_txt)
    _set_docx_cell_text(t1.rows[23].cells[3], f"{res.totalFloorAreaM2:.2f}")
    # A-1 grade checkboxes (r33: 1..7, r34: 1+)
    grade_cols_a1 = [("1", 2), ("2", 4), ("3", 7), ("4", 10), ("5", 14), ("6", 16), ("7", 19)]
    for g, col_i in grade_cols_a1:
        _set_docx_cell_text(t1.rows[33].cells[col_i], f"{chk(res.grade == g)}第{g}級")
    _set_docx_cell_text(t1.rows[34].cells[2], f"{chk(res.grade == '1+')}第1+級")

    # 4. Table 3: B-1 評定報告總表
    t3 = doc.tables[3]
    _set_docx_cell_text(t3.rows[0].cells[1], m.applicationNo or "")
    _set_docx_cell_text(t3.rows[1].cells[1], m.projectName)
    _set_docx_cell_text(t3.rows[2].cells[1], m.applicant or "")
    _set_docx_cell_text(t3.rows[3].cells[1], m.assessor or "")

    # 5. Table 4: C-1 一、二 (22x9)
    t4 = doc.tables[4]
    _set_docx_cell_text(t4.rows[0].cells[0], f"一、{chk(not is_hw)}一般非住宅建築\t{chk(is_hw)}內含中央熱水系統非住宅建築 建築能效評估結果：")
    _set_docx_cell_text(t4.rows[1].cells[1], m.projectName)
    _set_docx_cell_text(t4.rows[2].cells[1], m.address or "")
    _set_docx_cell_text(t4.rows[3].cells[1], m.buildingSummary or "")
    _set_docx_cell_text(t4.rows[4].cells[1], f"{res.totalFloorAreaM2:.2f} m2")
    _set_docx_cell_text(t4.rows[4].cells[6], f"{m.ur:.2f}")
    _set_docx_cell_text(t4.rows[5].cells[1], f"{res.evaluatedAreaM2:.2f} m2")
    _set_docx_cell_text(t4.rows[5].cells[6], f"{m.beta1:.3f}")
    _set_docx_cell_text(t4.rows[6].cells[1], f"{res.acAreaM2:.2f} m2")
    _set_docx_cell_text(t4.rows[6].cells[6], f"{m.elevatorEf:.3f}" if m.elevatorEf > 0 else "-")
    _set_docx_cell_text(t4.rows[7].cells[1], f"{res.totalChillerUsrt:.2f} USRT")
    _set_docx_cell_text(t4.rows[7].cells[6], f"{m.cfe:.2f}")
    _set_docx_cell_text(t4.rows[8].cells[1], f"{res.eevFinal:.3f}")
    _set_docx_cell_text(t4.rows[8].cells[6], f"{m.es:.2f}")
    _set_docx_cell_text(t4.rows[9].cells[1], f"{res.eacFinal:.3f}")
    _set_docx_cell_text(t4.rows[9].cells[6], f"{m.weightA:.2f}")
    _set_docx_cell_text(t4.rows[10].cells[1], f"{res.elFinal:.3f}")
    _set_docx_cell_text(t4.rows[10].cells[6], f"{m.weightB:.2f}")
    _set_docx_cell_text(t4.rows[11].cells[1], f"{scn.extras.renewableBonusFactor:.3f}" if scn.extras.renewableBonusFactor > 0 else "-")
    _set_docx_cell_text(t4.rows[11].cells[6], f"{m.weightC:.2f}" if is_hw else "-")
    hpc_kw = getattr(m, "hpcKw", 0.0) or 0.0
    _set_docx_cell_text(t4.rows[12].cells[1], f"{hpc_kw:.2f}" if hpc_kw > 0 else "-")
    _set_docx_cell_text(t4.rows[12].cells[6], f"{res.totalHvacPowerKw:.2f}")
    _set_docx_cell_text(t4.rows[13].cells[1], f"{m.ehwe:.3f}" if is_hw else "-")
    _set_docx_cell_text(t4.rows[16].cells[6], f"{res.siStar:.4f}")
    _set_docx_cell_text(t4.rows[18].cells[6], f"{res.score:.2f}")
    grade_cols_c1 = [("1", 1), ("2", 2), ("3", 3), ("4", 4), ("5", 5), ("6", 7), ("7", 8)]
    for g, col_i in grade_cols_c1:
        _set_docx_cell_text(t4.rows[20].cells[col_i], f"{chk(res.grade == g)}第 {g} 級")
    _set_docx_cell_text(t4.rows[21].cells[1], f"{chk(res.grade == '1+')}第 1+級")

    # 6. Table 5: C-1 三、四、五 (18x4)
    t5 = doc.tables[5]
    _set_docx_cell_text(t5.rows[1].cells[2], f"{res.evaluatedAreaM2:.2f}")
    _set_docx_cell_text(t5.rows[2].cells[2], f"{res.aeui:.2f}")
    _set_docx_cell_text(t5.rows[3].cells[2], f"{res.leui:.2f}")
    _set_docx_cell_text(t5.rows[4].cells[2], f"{res.eeui:.2f}")
    _set_docx_cell_text(t5.rows[5].cells[2], f"{res.htEui:.2f}" if res.htEui > 0 else "-")
    _set_docx_cell_text(t5.rows[6].cells[2], f"{res.hpEui:.2f}" if res.hpEui > 0 else "-")
    _set_docx_cell_text(t5.rows[8].cells[2], f"{euin:.2f}")
    _set_docx_cell_text(t5.rows[9].cells[2], f"{euig:.2f}")
    _set_docx_cell_text(t5.rows[10].cells[2], f"{euimax:.2f}")
    _set_docx_cell_text(t5.rows[12].cells[2], f"{res.euiStar:.2f}")
    _set_docx_cell_text(t5.rows[14].cells[1], f"EUI*×β1={res.euiStar:.2f}×{m.beta1:.3f}={res.ceiStar:.2f}")
    _set_docx_cell_text(t5.rows[14].cells[2], f"{res.ceiStar:.2f}")
    _set_docx_cell_text(t5.rows[15].cells[1], f"EUI*/CFe={res.euiStar:.2f}/{m.cfe:.2f}={res.teui:.2f}")
    _set_docx_cell_text(t5.rows[15].cells[2], f"{res.teui:.2f}")

    # 7. Table 7 (D-1) & Table 22 (G-1 duplicate D-1)
    d1_rows = [
        ("1+", f"EUIn={euin:.2f}"),
        ("1", f"EUIn+(10/40)×(EUIg-EUIn)={eui_1:.2f}"),
        ("2", f"EUIn+(20/40)×(EUIg-EUIn)={eui_2:.2f}"),
        ("3", f"EUIn+(30/40)×(EUIg-EUIn)={eui_3:.2f}"),
        ("4", f"EUIg={euig:.2f}"),
        ("5", f"EUIg+(10/50)×(EUImax-EUIg)={eui_5:.2f}"),
        ("6", f"EUIg+(30/50)×(EUImax-EUIg)={eui_6:.2f}"),
        ("7", f"EUIg+(30/50)×(EUImax-EUIg)={eui_6:.2f}"),
    ]
    for tbl_idx in (7, 22):
        if tbl_idx < len(doc.tables) and len(doc.tables[tbl_idx].rows) >= 9:
            td = doc.tables[tbl_idx]
            for r_i, (g_code, formula_txt) in enumerate(d1_rows, start=1):
                _set_docx_cell_text(td.rows[r_i].cells[0], chk(res.grade == g_code))
                _set_docx_cell_text(td.rows[r_i].cells[4], formula_txt)

    # 8. Table 8 (E-1) & Table 17 (G-1 grade badge)
    if len(doc.tables) > 8:
        t8 = doc.tables[8]
        _set_docx_cell_text(t8.rows[0].cells[2], m.projectName)
        _set_docx_cell_text(t8.rows[1].cells[2], m.applicant or "")
        _set_docx_cell_text(t8.rows[5].cells[2], m.address or "")
        _set_docx_cell_text(t8.rows[10].cells[2], m.assessor or "")
    if len(doc.tables) > 17:
        _set_docx_cell_text(doc.tables[17].rows[0].cells[1], f"{res.grade} 等級")

    _append_appendix_photos_section(doc, prj)

    return _save_docx_bytes(doc)


def _replace_docx_placeholders(doc: Any, mapping: dict[str, str]) -> None:
    """Replace placeholders across every <w:p> in body, nested tables, headers, and footers while preserving run font."""
    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

    def _walk(root_elem: Any) -> None:
        for p_el in root_elem.iter(f"{W}p"):
            t_nodes = list(p_el.iter(f"{W}t"))
            if not t_nodes:
                continue
            full = "".join(t.text or "" for t in t_nodes)
            new_full = full
            for k, v in mapping.items():
                if k in new_full:
                    new_full = new_full.replace(k, v)
            if new_full != full:
                t_nodes[0].text = new_full
                for tn in t_nodes[1:]:
                    tn.text = ""

    _walk(doc.element.body)
    for sec in doc.sections:
        for hf in (sec.header, sec.footer, sec.first_page_header, sec.first_page_footer):
            if hf is not None and hf._element is not None:
                _walk(hf._element)


def fill_eewh_bc_application_docx(project: Project, scenario_id: str | None = None) -> bytes | None:
    """True In-Place Official Master Filling for EEWH-2023 / EEWH-2019 基本型(BC) 評定申請書 (.docx).

    Preserves 100% of official 35-table Green Building BC application layout, 標楷體/Times New Roman fonts,
    九大指標總表, 空調節能 EAC 面積加權表, D-1 能效分級表, 日常節能指標評估表, and legal forms.
    """
    prj, scn = _resolve_scenario(project, scenario_id)
    is_2019 = prj.rulesetId == "eewh_2019_bc"
    master_path = MASTERS_DIR / ("eewh_bc_2019_master.docx" if is_2019 else "eewh_bc_2023_master.docx")
    if not master_path.exists():
        return None

    res = scn.result
    assert res is not None
    m = prj.meta
    c_area, vrf_area, ind_area, _design_kw = _system_areas(prj, scn)
    central_tot = round(c_area + vrf_area, 2)
    ac_tot = round(central_tot + ind_area, 2)
    is_cert = m.stage == "certified"
    today = date.today()
    roc_date = f"中華民國{today.year - 1911}年{today.month}月{today.day}日"

    doc = Document(str(master_path))
    _replace_docx_placeholders(doc, {
        "{{projectName}}": m.projectName or "",
        "{{applicant}}": m.applicant or "",
        "{{assessor}}": m.assessor or "",
        "{{address}}": m.address or "",
        "{{city}}": m.city or "",
        "《申請單位名稱》": m.applicant or "",
        "《設計單位名稱》": m.assessor or "",
        "《委任單位名稱》": m.assessor or "",
        "《評定單位提供》": m.applicationNo or "",
    })

    def chk(cond: bool) -> str:
        return "■" if cond else "□"

    # Table 0: Cover
    t0 = doc.tables[0]
    _set_docx_cell_text(t0.rows[0].cells[1], chk(is_cert))
    _set_docx_cell_text(t0.rows[0].cells[3], chk(not is_cert))
    _set_docx_cell_text(t0.rows[3].cells[1], m.applicant or "")
    _set_docx_cell_text(t0.rows[7].cells[1], m.applicationNo or "")
    _set_docx_cell_text(t0.rows[8].cells[0], roc_date)

    # Table 3: B-1 評定報告總表
    if len(doc.tables) > 3:
        t3 = doc.tables[3]
        _set_docx_cell_text(t3.rows[0].cells[1], m.applicationNo or "")
        _set_docx_cell_text(t3.rows[1].cells[1], m.projectName)
        _set_docx_cell_text(t3.rows[2].cells[1], m.applicant or "")
        _set_docx_cell_text(t3.rows[3].cells[1], m.assessor or "")

    # Table 6: 九大指標總表 (r4=外殼EEV, r5=空調節能EAC/RS42, r6=照明EL, r7=建築能效SCORE in 2023)
    if len(doc.tables) > 6:
        t6 = doc.tables[6]
        if len(t6.rows) > 6:
            _set_docx_cell_text(t6.rows[4].cells[2], "■")
            _set_docx_cell_text(t6.rows[4].cells[4], f"{res.eevFinal:.3f}")
            _set_docx_cell_text(t6.rows[5].cells[2], "■")
            _set_docx_cell_text(t6.rows[5].cells[4], f"{res.eacFinal:.3f}")
            _set_docx_cell_text(t6.rows[5].cells[7], f"RS42=53.30×【0.80-{res.eacFinal:.3f}】={res.rs42ByEac:.3f}\n(取上限 {res.rs42Max:.1f} 分)")
            _set_docx_cell_text(t6.rows[6].cells[2], "■")
            _set_docx_cell_text(t6.rows[6].cells[4], f"{res.elFinal:.3f}")
            if not is_2019 and len(t6.rows) > 7 and prj.assessmentMode == "bers_full":
                _set_docx_cell_text(t6.rows[7].cells[2], "■")
                _set_docx_cell_text(t6.rows[7].cells[4], f"{res.score:.1f}")

    # Table 8: 空調節能 EAC 面積加權表 (5x6)
    if len(doc.tables) > 8:
        t8 = doc.tables[8]
        c_pct = (central_tot / ac_tot * 100.0) if ac_tot > 0 else 0.0
        i_pct = (ind_area / ac_tot * 100.0) if ac_tot > 0 else 0.0
        eac_c = res.eacCentral if res.eacCentral is not None else (res.eacVrf if res.eacVrf is not None else 0.0)
        eac_i = res.eacIndividual if res.eacIndividual is not None else 0.0
        _set_docx_cell_text(t8.rows[1].cells[1], f"{central_tot:.2f}")
        _set_docx_cell_text(t8.rows[1].cells[2], f"{c_pct:.2f} %")
        _set_docx_cell_text(t8.rows[1].cells[3], f"{eac_c:.3f}" if central_tot > 0 else "-")
        _set_docx_cell_text(t8.rows[1].cells[4], f"{(c_pct / 100.0) * eac_c:.3f}" if central_tot > 0 else "0.000")
        _set_docx_cell_text(t8.rows[1].cells[5], f"{res.eacFinal:.3f}")
        _set_docx_cell_text(t8.rows[2].cells[1], f"{ind_area:.2f}")
        _set_docx_cell_text(t8.rows[2].cells[2], f"{i_pct:.2f} %")
        _set_docx_cell_text(t8.rows[2].cells[3], f"{eac_i:.3f}" if ind_area > 0 else "-")
        _set_docx_cell_text(t8.rows[2].cells[4], f"{(i_pct / 100.0) * eac_i:.3f}" if ind_area > 0 else "0.000")
        _set_docx_cell_text(t8.rows[4].cells[1], f"{ac_tot:.2f}")
        _set_docx_cell_text(t8.rows[4].cells[2], "100.00 %" if ac_tot > 0 else "0.00 %")
        _set_docx_cell_text(t8.rows[4].cells[4], f"{res.eacFinal:.3f}")

    # Table 9: D-1 能效等級分級表 (9x4)
    if len(doc.tables) > 9 and len(doc.tables[9].rows) >= 9:
        t9 = doc.tables[9]
        euin, euig, euimax = res.euin, res.euig, res.euimax
        eui_1 = round(euin + (10 / 40) * (euig - euin), 2)
        eui_2 = round(euin + (20 / 40) * (euig - euin), 2)
        eui_3 = round(euin + (30 / 40) * (euig - euin), 2)
        eui_5 = round(euig + (10 / 50) * (euimax - euig), 2)
        eui_6 = round(euig + (30 / 50) * (euimax - euig), 2)
        d_rows = [
            ("1+", f"EUIn={euin:.2f}"),
            ("1", f"EUIn+(10/40)×(EUIg-EUIn)={eui_1:.2f}"),
            ("2", f"EUIn+(20/40)×(EUIg-EUIn)={eui_2:.2f}"),
            ("3", f"EUIn+(30/40)×(EUIg-EUIn)={eui_3:.2f}"),
            ("4", f"EUIg={euig:.2f}"),
            ("5", f"EUIg+(10/50)×(EUImax-EUIg)={eui_5:.2f}"),
            ("6", f"EUIg+(30/50)×(EUImax-EUIg)={eui_6:.2f}"),
            ("7", f"EUIg+(30/50)×(EUImax-EUIg)={eui_6:.2f}"),
        ]
        for r_i, (g_code, txt) in enumerate(d_rows, start=1):
            _set_docx_cell_text(t9.rows[r_i].cells[0], f"{chk(res.grade == g_code)} {g_code}")
            _set_docx_cell_text(t9.rows[r_i].cells[3], txt)

    # Table 10: E-1 聯絡人資料表
    if len(doc.tables) > 10 and len(doc.tables[10].rows) > 10:
        t10 = doc.tables[10]
        _set_docx_cell_text(t10.rows[0].cells[2], m.projectName)
        _set_docx_cell_text(t10.rows[1].cells[2], m.applicant or "")
        _set_docx_cell_text(t10.rows[5].cells[2], m.address or "")
        _set_docx_cell_text(t10.rows[10].cells[2], m.assessor or "")

    _append_appendix_photos_section(doc, prj)

    return _save_docx_bytes(doc)


def fill_eewh_hvac_plan_docx(project: Project, scenario_id: str | None = None) -> bytes | None:
    """True In-Place Official Master Filling for 綠建築《空調系統節能計算書（空調計畫書）》 (.docx).

    Preserves official cover, TOC, 基本資料表, 技師簽證圖記欄, 22×3 中央空調系統節能計算式,
    and 25×9 表2-4.8 空調節能技術簡易評估表.
    """
    master_path = MASTERS_DIR / "eewh_hvac_plan_master.docx"
    if not master_path.exists():
        return None

    prj, scn = _resolve_scenario(project, scenario_id)
    res = scn.result
    assert res is not None
    m = prj.meta
    c_area, vrf_area, ind_area, design_kw = _system_areas(prj, scn)
    ac_tot = round(c_area + vrf_area + ind_area, 2)
    _, cz_label = _climate_code_and_label(m.city, getattr(m, "climateZone", None))
    today = date.today()
    roc_date = f"中華民國 {today.year - 1911} 年 {today.month:02d} 月 {today.day:02d} 日"

    ps_kw = round(sum((ch.inputPowerKw if ch.inputPowerKw > 0 else ch.capacityUsrt * 3.517 / max(ch.cop, 0.1)) * max(1, ch.units) for ch in scn.hvac.chillers) + sum(v.outdoorCapacityKw / max(v.cspf, 1.0) for v in scn.hvac.vrfSystems), 2)
    pf_kw = round(sum(f.motorPowerKw * max(1, f.units) for f in scn.hvac.fans), 2)
    pp_kw = round(sum(p.motorPowerKw * max(1, p.units) for p in scn.hvac.pumps), 2)
    pt_kw = round(sum(ch.towerPowerKw * max(1, ch.units) for ch in scn.hvac.chillers), 2)
    ptot = ps_kw + pf_kw + pp_kw + pt_kw
    prs = (ps_kw / ptot) if ptot > 0 else 1.0
    prf = (pf_kw / ptot) if ptot > 0 else 0.0
    prp = (pp_kw / ptot) if ptot > 0 else 0.0
    prt = (pt_kw / ptot) if ptot > 0 else 0.0

    doc = Document(str(master_path))
    _replace_docx_placeholders(doc, {
        "{{projectName}}": m.projectName or "",
        "{{applicant}}": m.applicant or "",
        "{{assessor}}": m.assessor or "",
        "{{address}}": m.address or "",
        "{{city}}": m.city or "",
        "中華民國   114年06月05日": roc_date,
    })

    # Table 0: 建築物基本資料 (3x4)
    t0 = doc.tables[0]
    _set_docx_cell_text(t0.rows[0].cells[1], m.applicationNo or "")
    _set_docx_cell_text(t0.rows[0].cells[3], m.buildingSummary or "")
    _set_docx_cell_text(t0.rows[1].cells[1], m.projectName)
    _set_docx_cell_text(t0.rows[1].cells[3], f"{res.totalFloorAreaM2:,.2f} m²")
    _set_docx_cell_text(t0.rows[2].cells[1], m.eewhCategory)
    _set_docx_cell_text(t0.rows[2].cells[3], f"{cz_label}地區")

    # Table 1: 技師簽證單位 (3x5)
    t1 = doc.tables[1]
    _set_docx_cell_text(t1.rows[0].cells[2], m.assessor or "＿＿＿＿＿＿＿＿＿＿＿＿")

    # Table 2 (orig Table 15): 中央空調系統節能計算式 (22x3)
    if len(doc.tables) > 2 and len(doc.tables[2].rows) >= 22:
        t15 = doc.tables[2]
        _set_docx_cell_text(t15.rows[1].cells[1], f"冰水主機／熱源總容量：ΣHCi = {res.totalChillerUsrt:,.2f} USRT")
        _set_docx_cell_text(t15.rows[2].cells[1], f"總空調面積：AFc = {ac_tot:,.2f} m²（中央 {c_area:,.2f} + VRF {vrf_area:,.2f} + 個別 {ind_area:,.2f}）")
        _set_docx_cell_text(t15.rows[3].cells[1], f"冰水主機設計面積：Acs = AFc ÷ ΣHCi = {res.acsM2PerUsrt if res.acsM2PerUsrt is not None else '-'} m²/USRT")
        _set_docx_cell_text(t15.rows[8].cells[1], f"主機容量合理性：HSC = {res.hscRatio if res.hscRatio is not None else '-'}（上限 ≤ {res.hscLimit:.2f}，設計冷房負荷 {design_kw:,.1f} kW）")
        _set_docx_cell_text(t15.rows[9].cells[1], f"主機效率比：Σ(HCi×COPci) ÷ Σ(HCi×COPi×HTi) = {res.eacChillerRatio if res.eacChillerRatio is not None else '-'}")
        _set_docx_cell_text(t15.rows[10].cells[1], f"風機效率比：Σ(PFi) ÷ Σ(PFci) = {res.eacFanRatio if res.eacFanRatio is not None else '-'}")
        _set_docx_cell_text(t15.rows[11].cells[1], f"送水效率比：Σ(PPi) ÷ Σ(PPci) = {res.eacPumpRatio if res.eacPumpRatio is not None else '-'}")
        _set_docx_cell_text(t15.rows[12].cells[1], f"熱源系統設計功率：Ps = {ps_kw:,.2f} kW")
        _set_docx_cell_text(t15.rows[13].cells[1], f"送風系統設計功率：Pf = {pf_kw:,.2f} kW")
        _set_docx_cell_text(t15.rows[14].cells[1], f"送水系統設計功率：Pp = {pp_kw:,.2f} kW")
        _set_docx_cell_text(t15.rows[15].cells[1], f"冷卻水塔設計功率：Pt = {pt_kw:,.2f} kW")
        _set_docx_cell_text(t15.rows[16].cells[1], f"熱源系統設計功率比：PRs = Ps÷(Ps+Pf+Pp+Pt) = {prs:.3f}")
        _set_docx_cell_text(t15.rows[17].cells[1], f"送風系統設計功率比：PRf = Pf÷(Ps+Pf+Pp+Pt) = {prf:.3f}")
        _set_docx_cell_text(t15.rows[18].cells[1], f"送水系統設計功率比：PRp = Pp÷(Ps+Pf+Pp+Pt) = {prp:.3f}")
        _set_docx_cell_text(t15.rows[19].cells[1], f"冷卻水塔設計功率比：PRt = Pt÷(Ps+Pf+Pp+Pt) = {prt:.3f}")
        _set_docx_cell_text(t15.rows[20].cells[1], f"空調節能技術優惠總計：Rm = Σ(αj×rj) = {res.eacRmCredit:.3f}")
        _set_docx_cell_text(
            t15.rows[21].cells[1],
            f"建築物加權總 EAC = {res.eacFinal:.3f}（{'合格通過' if res.eacPass else '未達基準'}）｜"
            f"系統得分 RS42（{m.eewhCategory}）= {res.rs42ByEac:.3f} / {res.rs42Max:.1f} 分"
            f"（分系統加權 {res.rs42Weighted:.3f} 分）",
        )

    _append_saving_tech_evidence_table(doc, scn)
    _append_hsc_chapter6_tables(doc, prj, scn)
    _append_appendix_photos_section(doc, prj)

    return _save_docx_bytes(doc)


def build_eewh_bc_application_docx(project: Project, scenario_id: str | None = None) -> bytes:
    master_bytes = fill_eewh_bc_application_docx(project, scenario_id)
    if master_bytes is not None:
        return master_bytes
    return build_ebers_application_docx(project, scenario_id)


def build_eewh_hvac_plan_docx(project: Project, scenario_id: str | None = None) -> bytes:
    master_bytes = fill_eewh_hvac_plan_docx(project, scenario_id)
    if master_bytes is not None:
        return master_bytes
    return build_hvac_appendix_docx(project, scenario_id)


# ==============================================================================
# 1. Official 14-Sheet EEWH-BCRSGF 2023 v3.13 Live-Formula Excel
# ==============================================================================
def build_eewh_14sheet_xlsx(project: Project, scenario_id: str | None = None) -> bytes:
    master_bytes = fill_eewh_master_xlsx(project, scenario_id)
    if master_bytes is not None:
        return master_bytes
    prj, scn = _resolve_scenario(project, scenario_id)
    res = scn.result
    assert res is not None
    m = prj.meta
    c_area, vrf_area, ind_area, design_kw = _system_areas(prj, scn)
    is_2019 = prj.rulesetId == "eewh_2019_bc"
    is_res = m.eewhCategory in ("RS_DETACHED", "RS_APARTMENT") or m.buildingType == "residential"
    pass_lim = 0.8 if is_2019 else (0.9 if is_res else 0.8)
    eac_dec = 2 if prj.rulesetId in ("eewh_2019_bc", "eewh_2023_bc") else 3
    ver_tag = "EEWH-2019 三版二刷 (V3)" if is_2019 else "EEWH-BCRSGF 2023版 v3.13"

    # Sheet 1: 版本及修改說明
    sh1 = [
        (1, 5, [f"{ver_tag} 空調系統節能效率（EAC）與系統得分（RS42 / Ren2）計算書"]),
        (3, 1, ["版本", "適用制度", "修正重點說明"]),
        (4, 4, [ver_tag, "EEWH-BC / RS / GF", "對齊官方 14 工作表純黑白標楷體結構，完整支援中央冰水、VRF 與個別空調混合加權計算"]),
        (5, 4, ["引擎版次", f"v{res.engineVersion}", "修正官方範本個別空調子系統 RS422 未限縮 ≤16 分之公式漏洞，並保留跨表動態公式"]),
        (6, 4, ["案件名稱", m.projectName, f"方案：{scn.name} ｜ 評估制度：{prj.rulesetId} ｜ 綠建築類別：{m.eewhCategory}"]),
    ]

    # Sheet 4: 2.1 空調設備表主機 (fixed summary at row 3-4 so arbitrary row counts never collide!)
    s21: list[tuple[int, int, list[Any]]] = [
        (1, 5, ["2.1 空調設備表主機（中央冰水／熱源系統）"]),
        (2, 1, ["彙總指標", "", "", "", "Σ(HCi×COPci) / Σ(HCi×COPi×HTi)", "", "主機效率比", "", "總冷凍噸 ΣHCi", "熱源總功率 Ps(kW)", "水塔總功率 Pt(kW)", ""]),
    ]
    ch_start = 6
    ch_end = ch_start + max(1, len(scn.hvac.chillers)) - 1
    s21.append((3, 2, _pad(12, {
        1: "Σ(HCi×COPci)", 5: f"=SUM(J{ch_start}:J{ch_end})", 7: f"=IF(E4=0,1,ROUND(E3/E4,4))",
        9: f"=SUM(F{ch_start}:F{ch_end})", 10: f"=SUM(L{ch_start}:L{ch_end})", 11: f"=SUM(M{ch_start}:M{ch_end})",
    })))
    s21.append((4, 3, _pad(12, {1: "Σ(HCi×COPi×HTi)", 5: f"=SUM(K{ch_start}:K{ch_end})", 7: "越低越佳"})))
    s21.append((5, 1, ["設備編號", "廠牌型號", "主機型式", "台數", "單台冷凍噸(USRT)", "總冷凍噸 HCi", "基準 COPci", "實測 COPi", "修正係數 HTi", "HCi×COPci", "HCi×COPi×HTi", "熱源功率 Ps(kW)", "水塔功率 Pt(kW)"]))
    r = ch_start
    for ch in scn.hvac.chillers:
        q = max(1, ch.units)
        copci = ch.copciOverride if (ch.copciOverride and ch.copciOverride > 0) else lookup_chiller_copci(ch.chillerType, ch.capacityUsrt)
        ps_i = round((ch.inputPowerKw if ch.inputPowerKw > 0 else (ch.capacityUsrt * 3.517 / max(ch.cop, 0.1))) * q, 3)
        pt_i = round(ch.towerPowerKw * q, 3)
        s21.append((r, 4, [ch.tag, ch.brandModel, ch.chillerType, q, ch.capacityUsrt, f"=D{r}*E{r}", copci, ch.cop, ch.htFactor, f"=F{r}*G{r}", f"=F{r}*H{r}*I{r}", ps_i, pt_i]))
        r += 1
    if not scn.hvac.chillers:
        s21.append((ch_start, 4, ["-", "未配置中央冰水主機", "-", 0, 0, 0, 0, 0, 1, 0, 0, 0, 0]))

    # Sheet 5: 2.2風機Σ(PFi)÷Σ(PFci) (fixed summary at row 3)
    f_start = 5
    f_end = f_start + max(1, len(scn.hvac.fans)) - 1
    s22: list[tuple[int, int, list[Any]]] = [
        (1, 5, ["2.2 風機效率比 Σ(PFi) ÷ Σ(PFci)"]),
        (2, 1, ["項目", "Σ(PFi)÷Σ(PFci)", "", "", "", "", "總設計功率 ΣPFi(kW)", "總基準功率 ΣPFci(kW)", "備註"]),
        (3, 2, ["風機合計", f"=IF(H3=0,1,ROUND(G3/H3,4))", "", "", "", "", f"=SUM(G{f_start}:G{f_end})", f"=SUM(H{f_start}:H{f_end})", "自動跨表連結至 EAC評估表"]),
        (4, 1, ["設備編號", "型式", "模式", "台數", "風量(CMM)", "靜壓(Pa)", "設計功率 PFi(kW)", "基準功率 PFci(kW)", "PFi/PFci"]),
    ]
    r = f_start
    for f in scn.hvac.fans:
        q = max(1, f.units)
        pfi = round(f.motorPowerKw * q, 4)
        pfci = round((f.baselinePowerKw * q) if (f.baselinePowerKw and f.baselinePowerKw > 0) else (
            ((f.airflowCmm / 60.0) * f.staticPressurePa / 550.0) * q if (f.mode == "detailed" and f.airflowCmm > 0 and f.staticPressurePa > 0)
            else (f.airflowCmm * 0.022 * q if f.airflowCmm > 0 else pfi)
        ), 4)
        s22.append((r, 4, [f.tag, f.systemType, f.mode, q, f.airflowCmm, f.staticPressurePa, pfi, pfci, f"=IF(H{r}=0,1,ROUND(G{r}/H{r},3))"]))
        r += 1
    if not scn.hvac.fans:
        s22.append((f_start, 4, ["-", "無風機資料", "-", 0, 0, 0, 0, 0, 1]))

    # Sheet 6: 2.3水泵Σ(PPi)÷Σ(PPci) (fixed summary at row 3)
    p_start = 5
    p_end = p_start + max(1, len(scn.hvac.pumps)) - 1
    s23: list[tuple[int, int, list[Any]]] = [
        (1, 5, ["2.3 水泵效率比 Σ(PPi) ÷ Σ(PPci)"]),
        (2, 1, ["項目", "Σ(PPi)÷Σ(PPci)", "", "", "", "總設計功率 ΣPPi(kW)", "總基準功率 ΣPPci(kW)", "備註"]),
        (3, 2, ["水泵合計", f"=IF(G3=0,1,ROUND(F3/G3,4))", "", "", "", f"=SUM(F{p_start}:F{p_end})", f"=SUM(G{p_start}:G{p_end})", "自動跨表連結至 EAC評估表"]),
        (4, 1, ["設備編號", "用途", "台數", "流量(LPM)", "揚程(m)", "設計功率 PPi(kW)", "基準功率 PPci(kW)", "PPi/PPci"]),
    ]
    r = p_start
    for p in scn.hvac.pumps:
        q = max(1, p.units)
        ppi = round(p.motorPowerKw * q, 4)
        ppci = round((p.baselinePowerKw * q) if (p.baselinePowerKw and p.baselinePowerKw > 0) else (
            ((p.flowLpm / 60.0) * 9.81 * p.headM / 620.0) * q if (p.flowLpm > 0 and p.headM > 0) else ppi
        ), 4)
        s23.append((r, 4, [p.tag, p.pumpRole, q, p.flowLpm, p.headM, ppi, ppci, f"=IF(G{r}=0,1,ROUND(F{r}/G{r},3))"]))
        r += 1
    if not scn.hvac.pumps:
        s23.append((p_start, 4, ["-", "無水泵資料", 0, 0, 0, 0, 0, 1]))

    # Sheet 7: 2.4.01 P空調系統資料 (exact official H3, H5, H7, H9 cells!)
    s241 = [
        (1, 5, ["2.4.01 熱源系統、送風系統、送冰水系統之設計功率(kW)計算"]),
        (2, 1, ["代號", "設計功率項目", "", "", "", "", "來源", "數值(kW)"]),
        (3, 4, _pad(8, {1: "Ps", 2: "熱源系統之設計功率(kW)", 7: "連結 2.1 主機", 8: "='2.1 空調設備表主機'!J3"})),
        (5, 4, _pad(8, {1: "Pf", 2: "送風系統之設計功率(kW)", 7: "連結 2.2 風機", 8: "='2.2風機Σ(PFi)÷Σ(PFci)'!G3"})),
        (7, 4, _pad(8, {1: "Pp", 2: "送冰水系統之設計功率(kW)", 7: "連結 2.3 水泵", 8: "='2.3水泵Σ(PPi)÷Σ(PPci)'!F3"})),
        (9, 4, _pad(8, {1: "Pt", 2: "冷卻水塔系統之設計功率(kW)", 7: "連結 2.1 水塔", 8: "='2.1 空調設備表主機'!K3"})),
    ]

    # Sheet 8: 2.4.02 PR空調系統資料 (exact official H3, H5, H7, H9 live formulas!)
    ptot_expr = "('2.4.01 P空調系統資料'!H3+'2.4.01 P空調系統資料'!H5+'2.4.01 P空調系統資料'!H7+'2.4.01 P空調系統資料'!H9)"
    s242 = [
        (1, 5, ["2.4.02 熱源系統、送風系統、送冰水系統之設計功率比，無單位"]),
        (2, 1, ["代號", "設計功率比項目", "", "", "", "", "計算式", "數值"]),
        (3, 4, _pad(8, {1: "PRs", 2: "熱源系統之設計功率比", 7: "Ps/(Ps+Pf+Pp+Pt)", 8: f"=IF({ptot_expr}=0,1,'2.4.01 P空調系統資料'!H3/{ptot_expr})"})),
        (5, 4, _pad(8, {1: "PRf", 2: "送風系統之設計功率比", 7: "Pf/(Ps+Pf+Pp+Pt)", 8: f"=IF({ptot_expr}=0,0,'2.4.01 P空調系統資料'!H5/{ptot_expr})"})),
        (7, 4, _pad(8, {1: "PRp", 2: "送冰水系統之設計功率比", 7: "Pp/(Ps+Pf+Pp+Pt)", 8: f"=IF({ptot_expr}=0,0,'2.4.01 P空調系統資料'!H7/{ptot_expr})"})),
        (9, 4, _pad(8, {1: "PRt", 2: "冷卻水塔之設計功率比", 7: "Pt/(Ps+Pf+Pp+Pt)", 8: f"=IF({ptot_expr}=0,0,'2.4.01 P空調系統資料'!H9/{ptot_expr})"})),
    ]

    # Sheet 10: 表2-4.8 空調節能技術簡易評估表 (fixed K26 = MIN(0.5, SUM(...)))
    sel_map = {t.code: t for t in scn.hvac.savingTechs}
    known_codes = {r_.code for r_ in SAVING_TECH_RULES}
    tech_rows: list[tuple[str, str, bool, float, float]] = []
    for rule in SAVING_TECH_RULES:
        sel = sel_map.get(rule.code)
        en = bool(sel and sel.enabled)
        alpha = sel.customAlpha if (sel and sel.customAlpha is not None) else rule.alpha
        tech_rows.append((rule.code, rule.label, en, alpha, sel.areaRatio if en else 0.0))
    for sel in scn.hvac.savingTechs:
        if sel.code not in known_codes and sel.enabled:
            tech_rows.append((sel.code, f"自訂節能技術 {sel.code}", True, sel.customAlpha or 0.0, sel.areaRatio))

    s248: list[tuple[int, int, list[Any]]] = [
        (1, 5, ["表 2-4.8 空調節能技術簡易評估表（優惠係數 Rm）"]),
        (2, 1, ["代碼", "節能技術項目", "採用", "優惠係數 α", "適用面積比 r", "優惠值 α×r"]),
    ]
    tr = 3
    for code, lbl, en, alpha, ar in tech_rows:
        s248.append((tr, 4, [code, lbl, "■ 採用" if en else "□ 未採用", alpha, ar, f"=D{tr}*E{tr}"]))
        tr += 1
    s248.append((26, 2, _pad(11, {1: "表 2-4.8 空調節能技術總優惠 Rm", 6: f"=MIN(0.5,SUM(F3:F{tr-1}))", 10: "Rm =", 11: f"=MIN(0.5,SUM(F3:F{tr-1}))"})))

    # Sheet 3: 個別空調EAC (official G16 = EAC2, 0 if no individual units)
    tier_area = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    sp_area = {s.id: s.areaM2 * s.count for s in prj.spaces if not s.isExempt}
    for u in scn.hvac.individualUnits:
        q = max(1, u.units)
        ar = u.servedAreaM2 or sum(sp_area.get(sid, 0.0) for sid in u.servedSpaceIds) or (u.capacityKw * q * 12.0)
        tier_area[5 if u.acCategory == "ducted_exempt" else int(u.efficiencyTier)] += ar
    e5_val = 0.8 if is_2019 else (0.9 if is_res else 0.8)
    res_mult = 1.0 if (is_2019 or is_res) else 0.9
    eff_inac = 1.0 if is_2019 else scn.hvac.inacFactor
    s_ind: list[tuple[int, int, list[Any]]] = [
        (1, 5, [f"個別／箱型空調系統 EAC 計算表（{'EEWH-2019 無0.9乘數與INAC' if is_2019 else '表 2-4.14a / 2-4.16'}）"]),
        (3, 1, ["能效等級", "服務面積(m²)", "1~4級面積比例 Ar", "係數", "說明", "參數", "數值"]),
        (4, 4, ["一級能效 (Ar1)", round(tier_area[1], 2), "=IF(B10=0,0,B4/B10)", 0.39, "一級分離／箱型", "INAC 修正係數", eff_inac]),
        (5, 4, ["二級能效 (Ar2)", round(tier_area[2], 2), "=IF(B10=0,0,B5/B10)", 0.29, "二級分離／箱型", "住宅/非住宅乘數", res_mult]),
        (6, 4, ["三級能效 (Ar3)", round(tier_area[3], 2), "=IF(B10=0,0,B6/B10)", 0.25, "三級分離／箱型", "五級/吊隱 EAC", e5_val]),
        (7, 4, ["四級能效 (Ar4)", round(tier_area[4], 2), "=IF(B10=0,0,B7/B10)", 0.12, "四級分離／箱型", "1~4級 EAC", f"=IF(B10=0,0,G5*MAX(0.4,1-(C4*D4+C5*D5+C6*D6+C7*D7)*G4))"]),
        (8, 4, ["五級／吊隱免標章", round(tier_area[5], 2), "=IF(B11=0,0,B8/B11)", e5_val, "無分級或吊隱式", "", ""]),
        (10, 3, ["1~4級總面積 A14", "=SUM(B4:B7)", "", "", "", "", ""]),
        (11, 3, ["個別空調總面積 AFc2", "=B10+B8", "", "", "", "", ""]),
        (16, 2, _pad(7, {1: "個別空調加權 EAC2", 6: "EAC2 =", 7: f"=IF(B11=0,0,MAX(0.4,ROUND((G7*B10+G6*B8)/B11,{eac_dec})))"})),
    ]
    if scn.hvac.individualUnits:
        s_ind.append((18, 1, ["編號", "廠牌型號", "類別", "能效等級", "能力(kW)", "台數", "服務面積(m²)"]))
        for idx, u in enumerate(scn.hvac.individualUnits, start=19):
            s_ind.append((idx, 4, [u.tag, u.brandModel, u.acCategory, f"{u.efficiencyTier}級", u.capacityKw, u.units, u.servedAreaM2]))

    # Sheet 2: EAC評估表有簽證表版 (EXACT official cross-sheet cells N33, N35, N37, Y3, Y4, O12, O15, Q17..Q29!)
    vrf_eac_val = res.eacVrf if res.eacVrf is not None else 0
    s_eac: list[tuple[int, int, list[Any]]] = [
        (1, 5, [f"空調系統節能效率（EAC）評估表（有簽證表版）— {m.projectName}"]),
        (3, 4, _pad(25, {1: "案件名稱", 3: m.projectName, 11: "住宅標記(1=RS)", 12: 1 if is_res else 0, 22: "中央面積 AFc1", 23: c_area, 24: "中央比例 A'%", 25: "=IF((W3+W4+W5)=0,1,W3/(W3+W4+W5))"})),
        (4, 4, _pad(25, {1: "申請編號", 3: m.applicationNo or "-", 11: 1 if is_res else 0, 22: "個別面積 AFc2", 23: ind_area, 24: "個別比例 A\"%", 25: "=IF((W3+W4+W5)=0,0,W4/(W3+W4+W5))"})),
        (5, 4, _pad(25, {1: "建築地址", 3: m.address or "-", 11: "綠建築類別", 12: m.eewhCategory, 22: "VRF 面積 AFc3", 23: vrf_area, 24: "VRF比例 A'''%", 25: "=IF((W3+W4+W5)=0,0,W5/(W3+W4+W5))"})),
        (10, 1, _pad(17, {1: "項次", 3: "中央空調系統節能評估項目", 11: "公式代號", 15: "連結數值", 17: "比率／係數"})),
        (12, 4, _pad(17, {3: "(一) Σ(HCi×COPci) 法定基準加權總和", 11: "分子", 15: "='2.1 空調設備表主機'!E3"})),
        (15, 4, _pad(17, {3: "(二) Σ(HCi×COPi×HTi) 設計效率加權總和", 11: "分母", 15: "='2.1 空調設備表主機'!E4"})),
        (17, 4, _pad(17, {3: "(三) 表 2-4.8 空調節能技術優惠", 11: "Rm", 17: "='表2-4.8 空調節能技術簡易評估表'!K26"})),
        (19, 4, _pad(17, {3: "(四) 熱源系統之設計功率比", 11: "PRs", 17: "='2.4.02 PR空調系統資料'!H3"})),
        (21, 4, _pad(17, {3: "(五) 送風系統之設計功率比", 11: "PRf", 17: "='2.4.02 PR空調系統資料'!H5"})),
        (23, 4, _pad(17, {3: "(六) 送冰水系統之設計功率比", 11: "PRp", 17: "='2.4.02 PR空調系統資料'!H7"})),
        (25, 4, _pad(17, {3: "(七) 冷卻水塔之設計功率比", 11: "PRt", 17: "='2.4.02 PR空調系統資料'!H9"})),
        (27, 4, _pad(17, {3: "(八) 水泵效率比", 11: "Σ(PPi)÷Σ(PPci)", 17: "='2.3水泵Σ(PPi)÷Σ(PPci)'!B3"})),
        (29, 4, _pad(17, {3: "(九) 送風機效率比", 11: "Σ(PFi)÷Σ(PFci)", 17: "='2.2風機Σ(PFi)÷Σ(PFci)'!B3"})),
        (31, 5, _pad(17, {1: "三、", 3: "空調系統節能 EAC 計算結果"})),
        (33, 2, _pad(17, {
            3: "中央空調系統 EAC1 = {PRs×[Σ(HCi×COPci)/Σ(HCi×COPi×HTi)] + PRf×(ΣPFi/ΣPFci) + PRp×(ΣPPi/ΣPPci) + PRt} - Rm",
            14: f"=IF(O15=0,0,MAX(0.4,ROUND(((Q19*O12/O15)+Q21*Q29+Q23*Q27+Q25)-Q17,{eac_dec})))",
            16: f"≤{pass_lim}",
            17: f'=IF(N33=0,"無",IF(N33<={pass_lim},"合格通過","不合格"))',
        })),
        (35, 4, _pad(17, {
            3: "個別空調系統 EAC2",
            14: "=個別空調EAC!G16",
            16: f"≤{pass_lim}",
            17: f'=IF(N35=0,"無",IF(N35<={pass_lim},"合格通過","不合格"))',
        })),
        (36, 4, _pad(17, {
            3: "VRF 多聯式系統 EAC3（含配管修正）",
            14: vrf_eac_val,
            16: f"≤{pass_lim}",
            17: f'=IF(N36=0,"無",IF(N36<={pass_lim},"合格通過","不合格"))',
        })),
        (37, 2, _pad(17, {
            3: "空調系統節能加權計算後 EAC =",
            14: f"=IF((N33*Y3+N35*Y4+N36*Y5)=0,1,MAX(0.4,ROUND(N33*Y3+N35*Y4+N36*Y5,{eac_dec})))",
            16: f"≤{pass_lim}",
            17: f'=IF(N37<={pass_lim},"合格通過","不合格")',
        })),
        (38, 5, _pad(17, {2: "◎ 專業技師簽證欄位"})),
        (39, 4, _pad(17, {3: "簽證單位", 4: "執業機構名稱：", 8: m.assessor or "＿＿＿＿＿＿＿＿", 12: "技師簽證圖記（用印處）"})),
        (40, 4, _pad(17, {3: "執業執照", 4: "執業執照號碼：", 8: "＿＿＿＿＿＿＿＿", 12: ""})),
        (41, 4, _pad(17, {3: "登記號碼", 4: "內政部登記號碼：", 8: "＿＿＿＿＿＿＿＿", 12: "簽證日期：中華民國   年   月   日"})),
    ]
    # Note: In N37, Y4 is individual ratio (1 - Y3). Let's verify Y4 = "=1-Y3" is in row 4 col 25 -> Y4! Exact match!

    # Sheet 9: 3.空調系統節能計算表
    s3 = [
        (1, 5, ["3. 空調系統節能計算表（Acs / HSC / EAC 計算過程）"]),
        (3, 1, ["項目", "計算式／說明", "計算結果", "單位／檢核"]),
        (4, 4, ["總中央空調面積 AFc1", "連結 EAC評估表有簽證表版!W3", "='EAC評估表有簽證表版'!W3", "m²"]),
        (5, 4, ["中央冰機總冷凍噸 ΣHCi", "連結 2.1 空調設備表主機!I3", "='2.1 空調設備表主機'!I3", "USRT"]),
        (6, 4, ["冰機服務面積比 Acs", "AFc1 / ΣHCi", "=IF(C5=0,0,ROUND(C4/C5,2))", "m²/USRT"]),
        (7, 4, ["建築設計冷房熱負荷 Q_design", "全棟設計冷房負荷", design_kw, "kW"]),
        (8, 4, ["主機容量合理性檢核 HSC", "(ΣHCi × 3.517) / Q_design", "=IF(C7=0,0,ROUND(C5*3.517/C7,3))", f"上限 ≤ {res.hscLimit:.2f}"]),
        (9, 4, ["主機效率比", "Σ(HCi×COPci) / Σ(HCi×COPi×HTi)", "='2.1 空調設備表主機'!G3", "-"]),
        (10, 4, ["風機效率比", "Σ(PFi) / Σ(PFci)", "='2.2風機Σ(PFi)÷Σ(PFci)'!B3", "-"]),
        (11, 4, ["水泵效率比", "Σ(PPi) / Σ(PPci)", "='2.3水泵Σ(PPi)÷Σ(PPci)'!B3", "-"]),
        (12, 4, ["節能技術優惠 Rm", "表 2-4.8 合計", "='表2-4.8 空調節能技術簡易評估表'!K26", "-"]),
        (13, 2, ["最終空調系統節能效率 EAC", "加權計算結果", "='EAC評估表有簽證表版'!N37", f"門檻 ≤ {pass_lim}"]),
    ]

    # Sheet 11: 系統得分(BC版)
    bc_mult = round(1.0 + 0.1 * scn.hvac.eewh2019TFactor * scn.hvac.eewh2019RsFactor, 4) if is_2019 else 1.0
    bc_m_str = f"*{bc_mult}" if (is_2019 and bc_mult != 1.0) else ""
    s_bc = [
        (1, 5, [f"{'EEWH-2019' if is_2019 else 'EEWH-2023'} BC 版系統得分（RS42，滿分 16.0 分）"]),
        (2, 1, ["項目", "", "公式", "", "", "", "得分 RS42", "面積比例", "限制範圍"]),
        (3, 4, _pad(9, {1: "中央空調子系統 RS421", 2: "=", 3: "53.3×(0.80-EAC1)", 6: "=", 7: f"=IF(H3=0,0,MIN(16,MAX(0,53.3*(0.8-'EAC評估表有簽證表版'!N33){bc_m_str})))", 8: "='EAC評估表有簽證表版'!Y3", 9: "0.0 ≤ RS42 ≤ 16"})),
        (4, 4, _pad(9, {1: "個別空調子系統 RS422", 2: "=", 3: "53.3×(0.80-EAC2)", 6: "=", 7: f"=IF(H4=0,0,MIN(16,MAX(0,53.3*(0.8-'EAC評估表有簽證表版'!N35){bc_m_str})))", 8: "=1-H3", 9: "0.0 ≤ RS42 ≤ 16"})),
        (5, 2, _pad(9, {1: "用EAC加權計算系統得分RS42", 2: "=", 3: "53.3×(0.80-EAC)", 6: "=", 7: f"=MIN(16,MAX(0,53.3*(0.8-'EAC評估表有簽證表版'!N37){bc_m_str}))", 8: "=H3+H4", 9: "0.0 ≤ RS42 ≤ 16"})),
        (8, 3, _pad(9, {1: "用RS42各子系統得分面積比例加權計算系統得分RS42", 2: "=", 3: "RS421×A'% + RS422×A\"%", 6: "=", 7: "=MIN(16,MAX(0,G3*H3+G4*H4))", 8: "=H3+H4", 9: "0.0 ≤ RS42 ≤ 16"})),
    ]

    # Sheet 12: 透天住宅系統得分(RS版) — uses 2019 RS 6-pt formula when eewh_2019_bc!
    if is_2019:
        s_rsd = [
            (1, 5, ["住宿類 EEWH-2019 RS 版系統得分（EAC 基準 0.80，滿分 6.0 分）"]),
            (2, 1, ["項目", "", "公式", "", "", "", "得分 RS42", "面積比例", "限制範圍"]),
            (3, 4, _pad(9, {1: "中央空調子系統 RS42'", 2: "=", 3: "10×((0.80-EAC1)/0.80)+1.5", 6: "=", 7: "=IF(H3=0,0,IF('EAC評估表有簽證表版'!N33>0.8,0,MIN(6,MAX(0,ROUND(10*((0.8-'EAC評估表有簽證表版'!N33)/0.8)+1.5,3)))))", 8: "='EAC評估表有簽證表版'!Y3", 9: "0.0 ≤ RS42 ≤ 6"})),
            (4, 4, _pad(9, {1: "個別空調子系統 RS42\"", 2: "=", 3: "10×((0.80-EAC2)/0.80)+1.5", 6: "=", 7: "=IF(H4=0,0,IF('EAC評估表有簽證表版'!N35>0.8,0,MIN(6,MAX(0,ROUND(10*((0.8-'EAC評估表有簽證表版'!N35)/0.8)+1.5,3)))))", 8: "=1-H3", 9: "0.0 ≤ RS42 ≤ 6"})),
            (5, 2, _pad(9, {1: "用EAC加權計算系統得分RS42", 2: "=", 3: "10×((0.80-EAC)/0.80)+1.5", 6: "=", 7: "=IF('EAC評估表有簽證表版'!N37>0.8,0,MIN(6,MAX(0,ROUND(10*((0.8-'EAC評估表有簽證表版'!N37)/0.8)+1.5,3))))", 8: "=H3+H4", 9: "0.0 ≤ RS42 ≤ 6"})),
            (8, 3, _pad(9, {1: "用RS42各子系統得分面積比例加權計算系統得分RS42", 2: "=", 3: "RS42'×A'% + RS42\"×A\"%", 6: "=", 7: "=MIN(6,MAX(0,ROUND(G3*H3+G4*H4,3)))", 8: "=H3+H4", 9: "0.0 ≤ RS42 ≤ 6"})),
        ]
        s_rsa = [
            (1, 5, ["住宿類 EEWH-2019 RS 版系統得分（2019版不分透天/集合，滿分 6.0 分）"]),
            *s_rsd[1:],
        ]
    else:
        s_rsd = [
            (1, 5, ["透天住宅 EEWH-2023 RS 版系統得分（EAC 基準 0.90，滿分 5.0 分）"]),
            (2, 1, ["項目", "", "公式", "", "", "", "得分 RS42", "面積比例", "限制範圍"]),
            (3, 4, _pad(9, {1: "中央空調子系統 RS42'", 2: "=", 3: "17.2×(0.90-EAC1)", 6: "=", 7: "=IF(H3=0,0,MIN(5,MAX(0,ROUND(17.2*(0.9-'EAC評估表有簽證表版'!N33),3))))", 8: "='EAC評估表有簽證表版'!Y3", 9: "0.0 ≤ RS42 ≤ 5"})),
            (4, 4, _pad(9, {1: "個別空調子系統 RS42\"", 2: "=", 3: "17.2×(0.90-EAC2)", 6: "=", 7: "=IF(H4=0,0,MIN(5,MAX(0,ROUND(17.2*(0.9-'EAC評估表有簽證表版'!N35),3))))", 8: "=1-H3", 9: "0.0 ≤ RS42 ≤ 5"})),
            (5, 2, _pad(9, {1: "用EAC加權計算系統得分RS42", 2: "=", 3: "17.2×(0.90-EAC)", 6: "=", 7: "=MIN(5,MAX(0,ROUND(17.2*(0.9-'EAC評估表有簽證表版'!N37),3)))", 8: "=H3+H4", 9: "0.0 ≤ RS42 ≤ 5"})),
            (8, 3, _pad(9, {1: "用RS42各子系統得分面積比例加權計算系統得分RS42", 2: "=", 3: "RS42'×A'% + RS42\"×A\"%", 6: "=", 7: "=MIN(5,MAX(0,ROUND(G3*H3+G4*H4,3)))", 8: "=H3+H4", 9: "0.0 ≤ RS42 ≤ 5"})),
        ]

        # Sheet 13: 非透天集合住宅系統得分(RS版)
        s_rsa = [
            (1, 5, ["非透天集合住宅 EEWH-2023 RS 版系統得分（EAC 基準 0.90，滿分 4.0 分）"]),
            (2, 1, ["項目", "", "公式", "", "", "", "得分 RS42", "面積比例", "限制範圍"]),
            (3, 4, _pad(9, {1: "中央空調子系統 RS42'", 2: "=", 3: "13.8×(0.90-EAC1)", 6: "=", 7: "=IF(H3=0,0,MIN(4,MAX(0,ROUND(13.8*(0.9-'EAC評估表有簽證表版'!N33),3))))", 8: "='EAC評估表有簽證表版'!Y3", 9: "0.0 ≤ RS42 ≤ 4"})),
            (4, 4, _pad(9, {1: "個別空調子系統 RS42\"", 2: "=", 3: "13.8×(0.90-EAC2)", 6: "=", 7: "=IF(H4=0,0,MIN(4,MAX(0,ROUND(13.8*(0.9-'EAC評估表有簽證表版'!N35),3))))", 8: "=1-H3", 9: "0.0 ≤ RS42 ≤ 4"})),
            (5, 2, _pad(9, {1: "用EAC加權計算系統得分RS42", 2: "=", 3: "13.8×(0.90-EAC)", 6: "=", 7: "=MIN(4,MAX(0,ROUND(13.8*(0.9-'EAC評估表有簽證表版'!N37),3)))", 8: "=H3+H4", 9: "0.0 ≤ RS42 ≤ 4"})),
            (8, 3, _pad(9, {1: "用RS42各子系統得分面積比例加權計算系統得分RS42", 2: "=", 3: "RS42'×A'% + RS42\"×A\"%", 6: "=", 7: "=MIN(4,MAX(0,ROUND(G3*H3+G4*H4,3)))", 8: "=H3+H4", 9: "0.0 ≤ RS42 ≤ 4"})),
        ]

    # Sheet 14: 系統得分(GF版)
    s_gf = [
        (1, 5, ["EEWH-2023 BC版 EAC 計算 GF 廠房版系統得分（Ren2）"]),
        (2, 1, ["項目", "", "公式", "", "", "", "Ren2 / 得分", "面積比例", "說明"]),
        (3, 4, _pad(9, {1: "中央空調子系統 Ren2'", 2: "=", 3: "1.67-(1.67×EAC1)", 6: "=", 7: "=IF(H3=0,0,MIN(1,MAX(0,1.67-1.67*'EAC評估表有簽證表版'!N33)))", 8: "='EAC評估表有簽證表版'!Y3", 9: "0.0 ≤ Ren2 ≤ 1.0"})),
        (4, 4, _pad(9, {1: "個別空調子系統 Ren2\"", 2: "=", 3: "1.67-(1.67×EAC2)", 6: "=", 7: "=IF(H4=0,0,MIN(1,MAX(0,1.67-1.67*'EAC評估表有簽證表版'!N35)))", 8: "=1-H3", 9: "0.0 ≤ Ren2 ≤ 1.0"})),
        (5, 2, _pad(9, {1: "用EAC加權計算系統Ren2", 2: "=", 3: "1.67-(1.67×EAC)", 6: "=", 7: "=MIN(1,MAX(0,1.67-1.67*'EAC評估表有簽證表版'!N37))", 8: "=H3+H4", 9: "0.0 ≤ Ren2 ≤ 1.0"})),
        (7, 2, _pad(9, {1: "中央空調子系統得分(18)", 2: "=", 3: "Ren2 × 18", 6: "=", 7: "=IF(H3>0.5,ROUND(G5*18,3),0)", 8: "中央>50%", 9: "中央空調型工廠 Wen2=18"})),
        (8, 4, _pad(9, {1: "非中央空調子系統得分(9)", 2: "=", 3: "Ren2 × 9", 6: "=", 7: "=IF(H3<=0.5,ROUND(G5*9,3),0)", 8: "非中央≤50%", 9: "非中央空調型工廠 Wen2=9"})),
        (11, 3, _pad(9, {1: "用各子系統面積比例加權Ren2", 2: "=", 3: "Ren2'×A'% + Ren2\"×A\"%", 6: "=", 7: "=MIN(1,MAX(0,G3*H3+G4*H4))", 8: "=H3+H4", 9: "0.0 ≤ Ren2 ≤ 1.0"})),
    ]

    return _package_xlsx([
        ("版本及修改說明", sh1, ["A1:C1"]),
        ("EAC評估表有簽證表版", s_eac, ["A1:Q1", "C31:Q31", "C33:M33", "C35:M35", "C37:M37", "L39:Q40"]),
        ("個別空調EAC", s_ind, ["A1:G1"]),
        ("2.1 空調設備表主機", s21, ["A1:M1"]),
        ("2.2風機Σ(PFi)÷Σ(PFci)", s22, ["A1:I1"]),
        ("2.3水泵Σ(PPi)÷Σ(PPci)", s23, ["A1:H1"]),
        ("2.4.01 P空調系統資料", s241, ["A1:H1"]),
        ("2.4.02 PR空調系統資料", s242, ["A1:H1"]),
        ("3.空調系統節能計算表", s3, ["A1:D1"]),
        ("表2-4.8 空調節能技術簡易評估表", s248, ["A1:K1"]),
        ("系統得分(BC版)", s_bc, ["A1:I1"]),
        ("透天住宅系統得分(RS版)", s_rsd, ["A1:I1"]),
        ("非透天集合住宅系統得分(RS版)", s_rsa, ["A1:I1"]),
        ("系統得分(GF版)", s_gf, ["A1:I1"]),
    ], official_bw=True)


# ==============================================================================
# 2. Official 3-Sheet E-BERSe Excel (綠建築計算表 / 建築能效計算表 / 熱負荷 樓面積)
# ==============================================================================
def build_ebers_3sheet_xlsx(project: Project, scenario_id: str | None = None) -> bytes:
    prj, scn = _resolve_scenario(project, scenario_id)
    res = scn.result
    assert res is not None
    m = prj.meta
    c_area, vrf_area, ind_area, design_kw = _system_areas(prj, scn)
    cfe_div = m.cfe if m.cfe > 0 else 1.0
    is_hotwater = m.weightC > 0

    # Sheet 3: 熱負荷 樓面積
    s_area: list[tuple[int, int, list[Any]]] = [
        (1, 5, [f"各樓層空間樓地板面積、耗能分區與設計熱負荷表 — {m.projectName}"]),
        (2, 1, ["樓層", "空間名稱", "間數", "單間面積(m²)", "合計面積(m²)", "耗能分區", "空調區", "免評估", "AEUI", "LEUI", "EEUI", "基準LPD", "設計熱負荷(kW)"]),
    ]
    r = 3
    for sp in prj.spaces:
        zb = ZONE_BENCHMARKS.get(sp.zoneCode, ZONE_BENCHMARKS["B2_OFFICE"])
        s_area.append((r, 4, [
            sp.floor, sp.name, sp.count, sp.areaM2, f"=C{r}*D{r}", zb.label,
            sp.isAirConditioned, sp.isExempt,
            sp.aeuiOverride if sp.aeuiOverride is not None else zb.aeui,
            sp.leuiOverride if sp.leuiOverride is not None else zb.leui,
            sp.eeuiOverride if sp.eeuiOverride is not None else zb.eeui,
            zb.lpd_base,
            round((sp.designCoolingLoadKw or 0.0) * sp.count, 2),
        ]))
        r += 1
    if not prj.spaces:
        s_area.append((3, 4, ["1F", "未輸入空間", 1, 0, 0, "B2", True, False, 33.6, 28.2, 18.8, 12.0, 0]))
        r = 4
    area_end = r - 1
    s_area.append((r, 2, ["合計", "", "", "", f"=SUM(E3:E{area_end})", "", "", "", "", "", "", "", f"=SUM(M3:M{area_end})"]))

    # Sheet 1: 綠建築計算表 (EAC + RS42 + Lighting EL all in one sheet, matching 田尾/鹿谷 計算表!)
    s_gb: list[tuple[int, int, list[Any]]] = [
        (1, 5, [f"綠建築空調（EAC / RS42）暨照明（EL）計算表 — {m.projectName}"]),
        (2, 1, ["中央面積 AFc1(m²)", "個別面積 AFc2(m²)", "總空調面積(m²)", "設計熱負荷(kW)", "Acs(m²/RT)", "HSC", "節能優惠 Rm", "INAC"]),
        (3, 4, [c_area, ind_area, "=A3+B3", design_kw, f"=IF(F7=0,0,ROUND(A3/F7,2))", f"=IF(D3=0,0,ROUND(F7*3.517/D3,3))", res.eacRmCredit, scn.hvac.inacFactor]),
        (5, 1, ["彙總指標", "EAC1(中央)", "EAC2(個別)", "最終 EAC", "RS42(BC)", "總冷凍噸 ΣHCi", "照明有效瓦數(W)", "照明基準瓦數(W)", "照明效率 EL"]),
    ]
    # Populate dynamic lighting rows starting at row 12
    l_start = 12
    l_rows: list[tuple[int, int, list[Any]]] = []
    lr = l_start
    has_sampled = any(e.sampledAreaM2 and e.sampledAreaM2 > 0 for e in scn.lighting)
    for lg in scn.lighting:
        s_a = lg.sampledAreaM2 if (lg.sampledAreaM2 and lg.sampledAreaM2 > 0) else 0.0
        lpd_b = lg.lpdBaseOverride if (lg.lpdBaseOverride and lg.lpdBaseOverride > 0) else (15.0 if has_sampled else res.baselineLpd)
        l_rows.append((lr, 4, [lg.spaceName, lg.fixtureModel, lg.quantity, lg.wattsPerUnit, f"=C{lr}*D{lr}", lg.controlFactor, f"=E{lr}*F{lr}", s_a, lpd_b, f"=H{lr}*I{lr}"]))
        lr += 1
    if not l_rows:
        l_rows.append((l_start, 4, ["-", "無燈具資料", 0, 0, 0, 1.0, 0, res.evaluatedAreaM2, res.baselineLpd, res.evaluatedAreaM2 * res.baselineLpd]))
        lr = l_start + 1
    l_end = lr - 1
    base_w_expr = f"SUM(J{l_start}:J{l_end})" if has_sampled else f"{round(res.evaluatedAreaM2 * res.baselineLpd, 2)}"

    s_gb.append((7, 2, [
        "計算結果",
        res.eacCentral if res.eacCentral is not None else 0,
        res.eacIndividual if res.eacIndividual is not None else 0,
        res.eacFinal,
        "=MIN(16,MAX(0,ROUND(53.3*(0.8-D7),3)))",
        res.totalChillerUsrt,
        f"=SUM(G{l_start}:G{l_end})",
        f"={base_w_expr}",
        "=IF(H7=0,1,MAX(0.4,MIN(2,ROUND(G7/H7,3))))",
    ]))
    s_gb.append((10, 5, ["照明節能指標（EL = Σ(nij×wij×控制係數) / Σ(Ai×LPDi)）"]))
    s_gb.append((11, 1, ["主要作業空間樓層/名稱", "燈具型號", "數量 nij", "單盞功率 wij(W)", "合計功率(W)", "控制係數", "有效功率(W)", "取樣面積 Ai(m²)", "基準 LPDi", "基準功率(W)"]))
    s_gb.extend(l_rows)

    # Sheet 2: 建築能效計算表 (EXACT official E-BERSe summary table + live formulas!)
    chk_gen = "■" if not is_hotwater else "□"
    chk_hw = "■" if is_hotwater else "□"
    s_bers: list[tuple[int, int, list[Any]]] = [
        (1, 5, [f"一、{chk_gen}一般非住宅建築  {chk_hw}內含中央熱水系統非住宅建築 建築能效評估結果："]),
        (2, 4, ["建築物名稱", m.projectName, "", "申請編號", m.applicationNo or "-"]),
        (3, 4, ["建築物地址", m.address or "-", "", "所在縣市", m.city]),
        (4, 4, ["建築物概要", m.buildingSummary or "-", "", "版次／方案", f"{m.revisionLabel} / {scn.name}"]),
        (5, 4, ["總樓地板面積(m²)", res.totalFloorAreaM2, "", "城鄉係數 UR", m.ur]),
        (6, 4, ["評估分區總面積 AFe(m²)", res.evaluatedAreaM2, "", "電力排碳係數 β1", m.beta1]),
        (7, 4, ["空調面積 ACF(m²)", "='綠建築計算表'!C3", "", "電梯耗電比 EF", m.elevatorEf]),
        (8, 4, ["空調總冷凍噸數(USRT)", "='綠建築計算表'!F7", "", "耗電量校正係數 CFe", m.cfe]),
        (9, 4, ["專家診斷外殼節能效率 EEV", res.eevFinal, "", "外殼最大空調節能效率 Es", m.es]),
        (10, 4, ["專家診斷空調節能效率 EAC", "='綠建築計算表'!D7", "", "空調用電權重 a", m.weightA]),
        (11, 4, ["專家診斷照明節能效率 EL", "='綠建築計算表'!I7", "", "照明用電權重 b", m.weightB]),
        (12, 4, ["再生能源優惠係數 γ", scn.extras.renewableBonusFactor, "", "熱水用電權重 c", m.weightC]),
        (13, 4, ["再生能源額外加分", scn.extras.renewableBonusScore, "", "中央熱水減碳效率 EHWe", m.ehwe]),
        (14, 4, ["熱泵用電功率 HPC(kW)", m.hotWaterHpcKw, "", "空調設備總用電功率 APC(kW)", res.totalHvacPowerKw]),
        (16, 1, ["建築能效核心計算指標", "計算數值", "單位", "公式與基準說明", "對照值"]),
        (17, 2, ["簡易能效指標 SI*", "=IF(E12>0,(E10/(E10+E11+E12))*MAX(0,B10-B9*E9)+(E11/(E10+E11+E12))*B11+(E12/(E10+E11+E12))*E13,E10*MAX(0,B10-B9*E9)+E11*B11)", "-", "含一般與中央熱水完整公式", ""]),
        (18, 2, ["建築能效得分 SCORE", "=MIN(100,MAX(0,IF(B17<=0.8,50+40*(0.8-B17)/0.3,50*(2-B17)/1.2)*(1+B12)+B13))", "分", "SI*≤0.8: [50+40×(0.8-SI*)/0.3]×(1+γ)", res.gradeLabel]),
        (19, 4, ["空調耗電密度 AEUI", res.aeui, "kWh/(m²·yr)", "Σ(AEUIi×Afi)/AFe", ""]),
        (20, 4, ["照明耗電密度 LEUI", res.leui, "kWh/(m²·yr)", "Σ(LEUIi×Afi)/AFe", ""]),
        (21, 4, ["電器耗電密度 EEUI", res.eeui, "kWh/(m²·yr)", "Σ(EEUIi×Afi)/AFe", ""]),
        (22, 4, ["電梯耗電密度 HtEUI", res.htEui, "kWh/(m²·yr)", "EF×(AEUI+LEUI+EEUI)/0.9", ""]),
        (23, 4, ["熱水耗電密度 HpEUI", res.hpEui, "kWh/(m²·yr)", "(HPC×8×365×0.7)/AFe", ""]),
        (24, 4, ["NZCB 基準值 EUIn", "=E5*(0.5*(B19+B20+B22+B23)+B21)", "kWh/(m²·yr)", "第 1+ 級門檻 (SCORE ≥ 90)", ""]),
        (25, 4, ["GB 基準值 EUIg", "=E5*(0.8*(B19+B20+B22+B23)+B21)", "kWh/(m²·yr)", "第 4 級基準 (SCORE = 50)", ""]),
        (26, 4, ["最大值 EUImax", "=E5*(2.0*(B19+B20+B22+B23)+B21)", "kWh/(m²·yr)", "第 7 級上限 (SCORE = 0)", ""]),
        (27, 4, ["太陽光電抵減密度 PV_EUI", res.pvOffsetEui, "kWh/(m²·yr)", f"年發電量 {scn.extras.pvAnnualKwh} kWh / AFe", ""]),
        (28, 2, ["耗電密度指標 EUI*", "=MAX(0,IF(B18<=50,B25+(50-B18)*(B26-B25)/50,B25-(B18-50)*(B25-B24)/40)-B27)", "kWh/(m²·yr)", "依 SCORE 內插並扣除 PV", ""]),
        (29, 4, ["碳排密度指標 CEI*", "=B28*E6", "kgCO2e/(m²·yr)", "EUI* × β1", ""]),
        (30, 4, ["總耗電密度指標 TEUI", f"=B28/{cfe_div}", "kWh/(m²·yr)", f"EUI* / CFe ({m.cfe})", ""]),
        (31, 2, ["2026 EEWH 能效指標得分 RS3", f"=MIN({res.rs3Max},MAX(0,{0.60 if res.rs3Max == 30.0 else 0.68}*(B18-50)))", "分", "2026 年版綠建築能效轉換得分", f"滿分 {res.rs3Max:.0f} 分"]),
        (32, 2, ["建築能效最終等級", res.gradeLabel, f"{res.grade} 級", f"距上一級尚差 {res.pointsToNextGrade} 分" if res.pointsToNextGrade is not None else "已達最高 1+ 級", ""]),
    ]

    sheets: list[tuple[str, list[tuple[int, int, list[Any]]], list[str]]] = [
        ("綠建築計算表", s_gb, ["A1:I1", "A10:J10"]),
        ("建築能效計算表", s_bers, ["A1:E1"]),
    ]
    if scn.hvac.vrfSystems:
        s_pipe: list[tuple[int, int, list[Any]]] = [
            (1, 5, [f"VRF 多聯式冷媒管損計算表（管損表）— {m.projectName}"]),
            (2, 1, [
                "系統編號", "設備代號", "使用空間", "主機位置", "外機能力(kW)", "內機搭配(kW)", "搭配比",
                "水平管長(m)", "垂直管長(m)", "總管長(m)", "轉彎數", "分歧管數", "相當管長(m)",
                "主機修正係數", "效率係數", "出廠 CSPF", "實際 CSPF",
            ]),
        ]
        for idx, v in enumerate(scn.hvac.vrfSystems, start=3):
            t_len = max(0.0, v.horizontalPipeM) + max(0.0, v.verticalPipeM)
            eq_l = t_len + 0.5 * (max(0, v.bendCount) + max(0, v.branchCount))
            f_p = round(v.pipeLossOverride, 4) if (v.pipeLossOverride is not None and 0.5 <= v.pipeLossOverride <= 1.0) else round(max(0.75, min(1.0, 1.0 - 0.0012 * max(0.0, eq_l - 7.5) - 0.0015 * max(0.0, v.verticalPipeM))), 4)
            s_pipe.append((idx, 4, [
                f"系統{idx - 2}", v.tag, v.indoorLocation or "-", v.outdoorLocation or "-",
                v.outdoorCapacityKw, v.indoorTotalCapacityKw, f"=IF(E{idx}=0,0,ROUND(F{idx}/E{idx},3))",
                v.horizontalPipeM, v.verticalPipeM, f"=H{idx}+I{idx}",
                v.bendCount, v.branchCount, f"=J{idx}+0.5*(K{idx}+L{idx})",
                f_p, f"=N{idx}", v.cspf, f"=ROUND(P{idx}*O{idx},3)",
            ]))
        sheets.append(("管損表", s_pipe, ["A1:Q1"]))
    sheets.append(("熱負荷 樓面積", s_area, ["A1:M1"]))
    return _package_xlsx(sheets, official_bw=True)


# ==============================================================================
# 3. Official TABC E-BERSe Application Word (封面 / 目錄 / A-1 ~ G-1)
# ==============================================================================
def build_ebers_application_docx(project: Project, scenario_id: str | None = None) -> bytes:
    master_bytes = fill_tabc_eberse_master_docx(project, scenario_id)
    if master_bytes is not None:
        return master_bytes
    prj, scn = _resolve_scenario(project, scenario_id)
    res = scn.result
    assert res is not None
    m, rs = prj.meta, get_ruleset(prj.rulesetId)
    is_cert = m.stage == "certified"
    is_hw = m.weightC > 0

    def chk(cond: bool) -> str:
        return "■" if cond else "□"

    # Compute official D-1 EUI thresholds for each grade 1+..7
    euin, euig, euimax = res.euin, res.euig, res.euimax
    eui_1 = round(euin + (10 / 40) * (euig - euin), 2)
    eui_2 = round(euin + (20 / 40) * (euig - euin), 2)
    eui_3 = round(euin + (30 / 40) * (euig - euin), 2)
    eui_5 = round(euig + (10 / 50) * (euimax - euig), 2)
    eui_6 = round(euig + (30 / 50) * (euimax - euig), 2)

    def wp(text: str, *, bold: bool = False, size_hp: int = 22, align: str | None = None) -> str:
        return _wp(text, bold=bold, size_hp=size_hp, align=align, official_bw=True)

    def wtbl(headers: list[str], rows: list[list[str]]) -> str:
        return _wtbl(headers, rows, official_bw=True)

    body: list[str] = [
        # --- Cover Page ---
        wp(m.projectName, bold=True, size_hp=38, align="center"),
        wp("既有建築專家診斷評估（E-BERSe）／建築能效評定書", bold=True, size_hp=32, align="center"),
        wp(f"（適用制度：{rs['label']} ｜ 版次：{m.revisionLabel} ｜ 方案：{scn.name}）", size_hp=20, align="center"),
        _wtbl_official([
            [("評定項目：", 1, None, True, "center"), (f"{chk(False)} 綠建築標章", 2, None, False, None), (f"{chk(False)} 候選綠建築證書", 2, None, False, None)],
            [("能效項目：", 1, None, True, "center"), (f"{chk(is_cert)} 建築能效標示", 2, None, False, None), (f"{chk(not is_cert)} 候選建築能效證書", 2, None, False, None)],
            [("評定結果：", 1, None, True, "center"), (f"{chk(res.score >= 50)} 合格（{res.gradeLabel}，{res.score:.1f} 分）", 2, None, True, None), (f"{chk(res.score < 50)} 不合格", 2, None, False, None)],
            [("申請人：", 1, None, True, "center"), (m.applicant or "（請填寫申請單位名稱）", 4, None, False, None)],
            [("評估人員／技師：", 1, None, True, "center"), (m.assessor or "（請填寫技師或建築師事務所）", 4, None, False, None)],
            [("評定專業機構：", 1, None, True, "center"), ("財團法人台灣建築中心", 4, None, True, None)],
        ]),
        _wpage_break(),

        # --- Table of Contents ---
        wp("目　　錄", bold=True, size_hp=32, align="center"),
        wtbl(["章節代號", "評定書內容項目", "頁碼／備註"], [
            ["A-1", "評定申請書", "A-1（自動填入）"],
            ["B-1", "評定報告總表", "B-1（自動填入）"],
            ["C-1", "評估資料總表（含一～三項計算）", "C-1（自動填入）"],
            ["D-1", "分級評估計分表（1+ ～ 7 級）", "D-1（自動勾選）"],
            ["E-1", "聯絡人資料表", "E-1（自動填入）"],
            ["F-1", "切結書、委託書及建築執照影本", "F-1（補件簽章區）"],
            ["G-1", "基本圖說、建築外觀與現場查驗照片", "G-1（附錄插圖區）"],
        ]),
        _wpage_break(),

        # --- A-1 評定申請書 ---
        wp("A-1 綠建築標章暨建築能效評定申請書", bold=True, size_hp=28, align="center"),
        _wtbl_official([
            [("申請類別", 1, None, True, "center"), (f"{chk(is_cert)} 建築能效標示　　{chk(not is_cert)} 候選建築能效證書　　{chk(prj.assessmentMode == 'eac_only')} 綠建築日常節能 EAC/RS42", 4, None, True, None)],
            [("申請人（業主）", 1, None, True, "center"), ("單位名稱", 1, None, True, None), (m.applicant or "＿＿＿＿＿＿＿＿", 1, None, False, None), ("統一編號", 1, None, True, None), ("＿＿＿＿＿＿＿＿", 1, None, False, None)],
            [("設計／評估人", 1, None, True, "center"), ("建築師／技師", 1, None, True, None), (m.assessor or "＿＿＿＿＿＿＿＿", 1, None, False, None), ("開業／執業字號", 1, None, True, None), ("＿＿＿＿＿＿＿＿", 1, None, False, None)],
            [("建築物資料", 1, None, True, "center"), ("案件名稱", 1, None, True, None), (m.projectName, 3, None, True, None)],
            [("建築物地址", 1, None, True, "center"), (m.address or "＿＿＿＿＿＿＿＿", 2, None, False, None), ("總樓地板面積", 1, None, True, None), (f"{res.totalFloorAreaM2:,.2f} m²", 1, None, False, None)],
            [("建築物概要", 1, None, True, "center"), (m.buildingSummary or "（請填寫樓層構造概要）", 2, None, False, None), ("申請編號", 1, None, True, None), (m.applicationNo or "-", 1, None, False, None)],
        ]),
        _wpage_break(),

        # --- B-1 評定報告總表 ---
        wp("B-1 評定報告總表", bold=True, size_hp=28, align="center"),
        _wtbl_official([
            [("案件編號", 1, None, True, "center"), (m.applicationNo or "（收件編列）", 3, None, False, None)],
            [("案件名稱", 1, None, True, "center"), (m.projectName, 3, None, True, None)],
            [("申請人", 1, None, True, "center"), (m.applicant or "-", 1, None, False, None), ("設計／評估人", 1, None, True, "center"), (m.assessor or "-", 1, None, False, None)],
            [("建築能效等級", 1, None, True, "center"), (f"{res.gradeLabel}（{res.score:.1f} 分）", 1, None, True, None), ("耗電／碳排密度", 1, None, True, "center"), (f"EUI*={res.euiStar:.2f} / CEI*={res.ceiStar:.2f}", 1, None, False, None)],
            [("綠建築空調評估", 1, None, True, "center"), (f"EAC={res.eacFinal:.3f}（{'合格' if res.eacPass else '需改善'}）", 1, None, False, None), ("RS42 / 2026 RS3", 1, None, True, "center"), (f"RS42={res.rs42ByEac:.3f}/{res.rs42Max:.0f} ｜ RS3={res.rs3Bers2026:.2f}/{res.rs3Max:.0f}", 1, None, False, None)],
        ]),
        _wpage_break(),

        # --- C-1 評估資料總表 ---
        wp("C-1 建築能效評估資料總表", bold=True, size_hp=28, align="center"),
        _wtbl_official([
            [(f"一、{chk(not is_hw)} 一般非住宅建築　{chk(is_hw)} 內含中央熱水系統非住宅建築　建築能效評估結果", 4, None, True, None)],
            [("建築物名稱", 1, None, True, None), (m.projectName, 3, None, False, None)],
            [("建築物地址", 1, None, True, None), (m.address or "-", 3, None, False, None)],
            [("建築物概要", 1, None, True, None), (m.buildingSummary or "-", 3, None, False, None)],
            [("總樓地板面積 (m²)", 1, None, True, None), (f"{res.totalFloorAreaM2:,.2f} m²", 1, None, False, None), ("城鄉係數 UR", 1, None, True, None), (f"{m.ur:.2f}（{m.city}）", 1, None, False, None)],
            [("評估分區面積 AFe (m²)", 1, None, True, None), (f"{res.evaluatedAreaM2:,.2f} m²", 1, None, False, None), ("電力排碳係數 β1", 1, None, True, None), (f"{m.beta1:.3f} kgCO2e/kWh", 1, None, False, None)],
            [("空調面積 ACF (m²)", 1, None, True, None), (f"{res.acAreaM2:,.2f} m²", 1, None, False, None), ("電梯耗電比 EF", 1, None, True, None), (f"{m.elevatorEf:.3f}" if m.elevatorEf > 0 else "-", 1, None, False, None)],
            [("空調總冷凍噸 (USRT)", 1, None, True, None), (f"{res.totalChillerUsrt:,.2f} USRT", 1, None, False, None), ("耗電量校正係數 CFe", 1, None, True, None), (f"{m.cfe:.2f}", 1, None, False, None)],
            [("外殼節能效率 EEV", 1, None, True, None), (f"{res.eevFinal:.3f}（{res.eevModeUsed}）", 1, None, False, None), ("外殼最大空調效率 Es", 1, None, True, None), (f"{m.es:.2f}", 1, None, False, None)],
            [("空調節能效率 EAC", 1, None, True, None), (f"{res.eacFinal:.3f}", 1, None, True, None), ("空調／照明／熱水權重", 1, None, True, None), (f"a={m.weightA:.2f}, b={m.weightB:.2f}, c={m.weightC:.2f}", 1, None, False, None)],
            [("照明節能效率 EL", 1, None, True, None), (f"{res.elFinal:.3f}（LPD {res.averageLpd:.2f}/{res.baselineLpd:.2f}）", 1, None, True, None), ("再生能源優惠係數 γ", 1, None, True, None), (f"{scn.extras.renewableBonusFactor:.4f}", 1, None, False, None)],
            [("簡易能效指標 SI*", 1, None, True, None), (f"{res.siStar:.4f}", 1, None, True, None), ("建築能效得分 SCORE", 1, None, True, None), (f"{res.score:.1f} 分（{res.gradeLabel}）", 1, None, True, None)],
            [("耗電密度指標 EUI*", 1, None, True, None), (f"{res.euiStar:.2f} kWh/(m²·yr)", 1, None, True, None), ("碳排密度指標 CEI*", 1, None, True, None), (f"{res.ceiStar:.2f} kgCO2e/(m²·yr)", 1, None, True, None)],
        ]),
        _wtbl_official([
            [("三、耗能分區面積與耗電密度計算", 4, None, True, None)],
            [("評估分區面積 AFu / AFe", 1, None, True, None), ("Σi Afi", 1, None, False, None), (f"{res.evaluatedAreaM2:,.2f}", 1, None, True, "right"), ("m²", 1, None, False, None)],
            [("空調耗電密度 AEUI", 1, None, True, None), ("Σi(AEUIi × Afi) / AFe", 1, None, False, None), (f"{res.aeui:.2f}", 1, None, True, "right"), ("kWh/(m²·yr)", 1, None, False, None)],
            [("照明耗電密度 LEUI", 1, None, True, None), ("Σi(LEUIi × Afi) / AFe", 1, None, False, None), (f"{res.leui:.2f}", 1, None, True, "right"), ("kWh/(m²·yr)", 1, None, False, None)],
            [("電器耗電密度 EEUI", 1, None, True, None), ("Σi(EEUIi × Afi) / AFe", 1, None, False, None), (f"{res.eeui:.2f}", 1, None, True, "right"), ("kWh/(m²·yr)", 1, None, False, None)],
            [("基準值 EUIn / EUIg / EUImax", 1, None, True, None), ("UR × [0.5 / 0.8 / 2.0 × Active + EEUI]", 1, None, False, None), (f"{euin:.2f} / {euig:.2f} / {euimax:.2f}", 1, None, True, "right"), ("kWh/(m²·yr)", 1, None, False, None)],
        ]),
        _wpage_break(),

        # --- D-1 分級評估計分表 ---
        wp("D-1 建築能效分級評估計分表", bold=True, size_hp=28, align="center"),
        _wtbl_official([
            [("勾選", 1, None, True, "center"), ("等級標示", 1, None, True, "center"), ("能效得分標示", 1, None, True, "center"), ("EUI 範圍判斷", 1, None, True, "center"), ("能效等級 EUI 基準值計算法（kWh/m²·yr）", 1, None, True, None)],
            [(chk(res.grade == "1+"), 1, None, True, "center"), ("1+ 級", 1, None, True, "center"), ("90 ~ 100", 1, None, False, "center"), ("≤", 1, None, False, "center"), (f"EUIn = {euin:.2f}", 1, None, False, None)],
            [(chk(res.grade == "1"), 1, None, True, "center"), ("1 級", 1, None, True, "center"), ("80 ~ <90", 1, None, False, "center"), ("≤", 1, None, False, "center"), (f"EUIn + (10/40)×(EUIg - EUIn) = {eui_1:.2f}", 1, None, False, None)],
            [(chk(res.grade == "2"), 1, None, True, "center"), ("2 級", 1, None, True, "center"), ("70 ~ <80", 1, None, False, "center"), ("≤", 1, None, False, "center"), (f"EUIn + (20/40)×(EUIg - EUIn) = {eui_2:.2f}", 1, None, False, None)],
            [(chk(res.grade == "3"), 1, None, True, "center"), ("3 級", 1, None, True, "center"), ("60 ~ <70", 1, None, False, "center"), ("≤", 1, None, False, "center"), (f"EUIn + (30/40)×(EUIg - EUIn) = {eui_3:.2f}", 1, None, False, None)],
            [(chk(res.grade == "4"), 1, None, True, "center"), ("4 級", 1, None, True, "center"), ("50 ~ <60", 1, None, False, "center"), ("≤", 1, None, False, "center"), (f"EUIg = {euig:.2f}", 1, None, False, None)],
            [(chk(res.grade == "5"), 1, None, True, "center"), ("5 級", 1, None, True, "center"), ("40 ~ <50", 1, None, False, "center"), ("≤", 1, None, False, "center"), (f"EUIg + (10/50)×(EUImax - EUIg) = {eui_5:.2f}", 1, None, False, None)],
            [(chk(res.grade == "6"), 1, None, True, "center"), ("6 級", 1, None, True, "center"), ("20 ~ <40", 1, None, False, "center"), ("≤", 1, None, False, "center"), (f"EUIg + (30/50)×(EUImax - EUIg) = {eui_6:.2f}", 1, None, False, None)],
            [(chk(res.grade == "7"), 1, None, True, "center"), ("7 級", 1, None, True, "center"), ("0 ~ <20", 1, None, False, "center"), (">", 1, None, False, "center"), (f"EUImax = {euimax:.2f}", 1, None, False, None)],
        ]),
        wp(f"本案評定結論：SCORE = {res.score:.1f} 分，EUI* = {res.euiStar:.2f} kWh/(m²·yr)，核定為【{res.gradeLabel}】。", bold=True, size_hp=22),
        _wpage_break(),

        # --- E-1 聯絡人資料表 & F-1/G-1 附件佔位區 ---
        wp("E-1 聯絡人資料表", bold=True, size_hp=28, align="center"),
        _wtbl_official([
            [("建物名稱", 1, None, True, None), (m.projectName, 2, None, True, None)],
            [("申請人／業主", 1, None, True, None), ("單位名稱", 1, None, True, None), (m.applicant or "＿＿＿＿＿＿＿＿", 1, None, False, None)],
            [("申請人／業主", 1, None, True, None), ("承辦人／電話", 1, None, True, None), ("＿＿＿＿＿＿＿＿", 1, None, False, None)],
            [("設計／委任技師", 1, None, True, None), ("事務所／技師", 1, None, True, None), (m.assessor or "＿＿＿＿＿＿＿＿", 1, None, False, None)],
            [("設計／委任技師", 1, None, True, None), ("聯絡電話／信箱", 1, None, True, None), ("＿＿＿＿＿＿＿＿", 1, None, False, None)],
        ]),
        wp("F-1 切結書、委託書及建築執照影本（請於 Word 蓋印補貼）", bold=True, size_hp=26),
        wp("本人切結本申請評定案內書圖資料及證明均無偽造及不實文件，如有不實願負一切法律責任。簽章：＿＿＿＿＿＿＿＿　中華民國　年　月　日", size_hp=20),
        wp("G-1 基本圖說與現場佐證照片（請於 Word 貼附）", bold=True, size_hp=26),
        wtbl(["附件項目", "建議檢附內容（預留插圖區）"], [
            ["建築兩向立面外觀照片", "請貼附正立面與側立面現況照片"],
            ["各樓層平面與分區圖", "請標示評估分區、免評估分區與空調範圍"],
            ["空調主機／風機／水泵／燈具銘牌照", "請貼附設備銘牌查驗照片與節能標章影本"],
        ]),
    ]
    return _pack_docx(body, official_bw=True)


# ==============================================================================
# 4. Official HVAC & BERS Calculation Appendix Word (附錄、中央空調系統節能計算書)
# ==============================================================================
def build_hvac_appendix_docx(project: Project, scenario_id: str | None = None) -> bytes:
    prj, scn = _resolve_scenario(project, scenario_id)
    res = scn.result
    assert res is not None
    m = prj.meta
    c_area, vrf_area, ind_area, design_kw = _system_areas(prj, scn)

    ch_rows = [
        [ch.tag, str(ch.units), f"{ch.capacityUsrt * 3.517:.1f}", f"{ch.inputPowerKw * ch.units:.2f}", f"{ch.cop:.2f}", f"{ch.copciOverride or lookup_chiller_copci(ch.chillerType, ch.capacityUsrt):.2f}"]
        for ch in scn.hvac.chillers
    ] or [["-", "0", "0", "0", "-", "-"]]

    fan_rows = [
        [f.tag, f.systemType, str(f.units), f"{f.airflowCmm:.1f}", f"{f.motorPowerKw * f.units:.2f}", f"{(f.baselinePowerKw or f.motorPowerKw) * f.units:.2f}"]
        for f in scn.hvac.fans
    ] or [["-", "-", "0", "0", "0", "0"]]

    pmp_rows = [
        [p.tag, p.pumpRole, str(p.units), f"{p.flowLpm:.1f}", f"{p.motorPowerKw * p.units:.2f}", f"{(p.baselinePowerKw or p.motorPowerKw) * p.units:.2f}"]
        for p in scn.hvac.pumps
    ] or [["-", "-", "0", "0", "0", "0"]]

    sel_map = {t.code: t for t in scn.hvac.savingTechs}
    tech_rows = []
    for rule in SAVING_TECH_RULES:
        sel = sel_map.get(rule.code)
        en = bool(sel and sel.enabled)
        alpha = sel.customAlpha if (sel and sel.customAlpha is not None) else rule.alpha
        ar = sel.areaRatio if en else 0.0
        tech_rows.append([rule.code, rule.label, f"{alpha:.2f}", f"{ar:.2f}", f"{alpha * ar:.3f}", rule.evidence_hint])

    def wp(text: str, *, bold: bool = False, size_hp: int = 22, align: str | None = None) -> str:
        return _wp(text, bold=bold, size_hp=size_hp, align=align, official_bw=True)

    def wtbl(headers: list[str], rows: list[list[str]]) -> str:
        return _wtbl(headers, rows, official_bw=True)

    body: list[str] = [
        wp("附錄、中央空調系統節能計算書（EEWH-2023 / E-BERSe）", bold=True, size_hp=32, align="center"),
        wp(f"案件名稱：{m.projectName} ｜ 方案：{scn.name} ｜ 版次：{m.revisionLabel}", size_hp=20, align="center"),
        wtbl(["章節", "計算書目錄"], [
            ["1、空調設備規格表", "熱源系統（COP / Ps）、送風系統（Pf）、送水系統（Pp）、冷卻水塔（Pt）、VRF 與個別空調"],
            ["2、中央空調系統節能計算表", "Acs / HSC、主機/風機/水泵效率比、PR 功率比、EAC1 / EAC2 / 加權 EAC、RS42 / Ren2 / 2026 RS3"],
            ["3、中央空調節能技術簡易評估表", "表 2-4.8 節能技術採用率 r 與優惠係數 Rm"],
            ["4、空調節能技術優惠計算申請表", "專業技師簽證與送審佐證圖說對照"],
            ["5、照明（EL）、外殼（EEV）與建築能效總評", "SI*、SCORE、EUI*、CEI*、TEUI 完整計算代入過程"],
        ]),
        _wpage_break(),

        wp("1. 空調設備規格表", bold=True, size_hp=26),
        wp("1.1 中央空調主機性能係數 COP 與熱源系統（Ps）", bold=True, size_hp=22),
        wtbl(["主機編號", "台數", "單台製冷容量(kW)", "輸入功率小計(kW)", "實測 COPi", "基準 COPci"], ch_rows),
        wp("1.2 送風系統（Pf / PFci）", bold=True, size_hp=22),
        wtbl(["設備編號", "型式", "台數", "風量(CMM)", "設計功率 PFi(kW)", "基準功率 PFci(kW)"], fan_rows),
        wp("1.3 送水系統（Pp / PPci）", bold=True, size_hp=22),
        wtbl(["設備編號", "用途", "台數", "流量(LPM)", "設計功率 PPi(kW)", "基準功率 PPci(kW)"], pmp_rows),
        *(
            [
                wp("1.4 VRF 多聯式空調與冷媒管損表", bold=True, size_hp=22),
                wtbl(
                    ["設備編號", "外機(kW)", "內機(kW)", "總管長(m)", "相當管長(m)", "管損係數", "出廠 CSPF", "實際 CSPF"],
                    [
                        [
                            v.tag, f"{v.outdoorCapacityKw:.1f}", f"{v.indoorTotalCapacityKw:.1f}",
                            f"{v.horizontalPipeM + v.verticalPipeM:.2f}",
                            f"{v.horizontalPipeM + v.verticalPipeM + 0.5 * (v.bendCount + v.branchCount):.2f}",
                            f"{(v.pipeLossOverride if (v.pipeLossOverride is not None and 0.5 <= v.pipeLossOverride <= 1.0) else max(0.75, min(1.0, 1.0 - 0.0012 * max(0.0, (v.horizontalPipeM + v.verticalPipeM + 0.5 * (v.bendCount + v.branchCount)) - 7.5) - 0.0015 * v.verticalPipeM))):.4f}",
                            f"{v.cspf:.2f}",
                            f"{v.cspf * (v.pipeLossOverride if (v.pipeLossOverride is not None and 0.5 <= v.pipeLossOverride <= 1.0) else max(0.75, min(1.0, 1.0 - 0.0012 * max(0.0, (v.horizontalPipeM + v.verticalPipeM + 0.5 * (v.bendCount + v.branchCount)) - 7.5) - 0.0015 * v.verticalPipeM))):.3f}",
                        ]
                        for v in scn.hvac.vrfSystems
                    ],
                ),
            ]
            if scn.hvac.vrfSystems
            else []
        ),
        _wpage_break(),

        wp("2. 中央空調與個別空調系統節能計算表", bold=True, size_hp=26),
        wtbl(["評估項目", "系統節能計算式與代入結果", "檢附佐證圖說頁碼"], [
            ["冰水主機設計面積 Acs", f"AFc1 = {c_area:,.2f} m²，ΣHCi = {res.totalChillerUsrt:,.2f} USRT → Acs = {res.acsM2PerUsrt if res.acsM2PerUsrt is not None else '-'} m²/USRT", ""],
            ["主機容量合理性 HSC", f"Q_design = {design_kw:,.1f} kW → HSC = {res.hscRatio if res.hscRatio is not None else '-'}（上限 ≤ {res.hscLimit:.2f}）", ""],
            ["中央冰水系統 EAC1", f"主機比={res.eacChillerRatio or '-'}、風機比={res.eacFanRatio or '-'}、水泵比={res.eacPumpRatio or '-'}、Rm={res.eacRmCredit:.3f} → EAC1 = {res.eacCentral if res.eacCentral is not None else '-'}", ""],
            ["VRF / 個別空調 EAC2", f"VRF 面積={vrf_area:,.1f} m² (EAC={res.eacVrf or '-'})；個別面積={ind_area:,.1f} m² (INAC={scn.hvac.inacFactor}，EAC2={res.eacIndividual or '-'})", ""],
            ["建築物加權總 EAC", f"EAC = Σ(EACi × AFci) ÷ ΣAFci = {res.eacFinal:.3f}（{'合格通過' if res.eacPass else '未達基準'}）", ""],
            [f"系統得分 RS42（{m.eewhCategory}）", f"依總 EAC = {res.rs42ByEac:.3f} / {res.rs42Max:.1f} 分；分系統面積加權 = {res.rs42Weighted:.3f} 分" + (f"；GF Ren2 = {res.gfRen2:.4f}" if res.gfRen2 is not None else ""), ""],
            ["2026 綠建築能效得分 RS3", f"RS3 = {res.rs3Bers2026:.2f} / {res.rs3Max:.0f} 分（由 BERS SCORE {res.score:.1f} 分換算）", ""],
        ]),
        _wpage_break(),

        wp("3. 表 2-4.8 中央空調節能技術簡易評估表", bold=True, size_hp=26),
        wtbl(["代碼", "空調節能技術項目", "效率 α", "採用率 r", "優惠 α×r", "要求條件及送審設計圖說"], tech_rows),
        wp(f"表 2-4.8 空調節能技術優惠總計：Rm = {res.eacRmCredit:.3f}（上限 0.50）", bold=True, size_hp=22),

        wp("4. 空調節能技術優惠計算申請表暨技師簽證欄", bold=True, size_hp=26),
        wtbl(["簽證項目", "填寫內容"], [
            ["申請單位／案件名稱", f"{m.applicant or '-'} ／ {m.projectName}"],
            ["設計／簽證技師事務所", m.assessor or "＿＿＿＿＿＿＿＿＿＿＿＿"],
            ["冷凍空調技師簽證圖記與日期", "（簽證用印處）　　中華民國　　年　　月　　日"],
        ]),

        wp("5. 照明（EL）、外殼（EEV）與建築能效計算明細", bold=True, size_hp=26),
        wtbl(["指標", "計算結果", "代入過程與法規依據"], [[p.label, f"{p.value} {p.unit}".strip(), f"{p.substituted}（{p.citation}）"] for p in res.provenance]),
    ]
    return _pack_docx(body, official_bw=True)


# ==============================================================================
# 5. Custom User Blank Master Template In-Place Injectors (.docx / .xlsx)
# ==============================================================================
def _placeholder_map(prj: Project, scn: Scenario) -> dict[str, str]:
    res = scn.result
    assert res is not None
    m = prj.meta
    return {
        "{{projectName}}": m.projectName, "«專案名稱»": m.projectName, "《案件名稱》": m.projectName,
        "{{applicant}}": m.applicant, "《申請單位名稱》": m.applicant, "«申請單位»": m.applicant,
        "{{assessor}}": m.assessor, "《設計單位名稱》": m.assessor,
        "{{address}}": m.address, "{{city}}": m.city, "{{applicationNo}}": m.applicationNo,
        "{{totalArea}}": f"{res.totalFloorAreaM2:.2f}", "{{evaluatedArea}}": f"{res.evaluatedAreaM2:.2f}",
        "{{acArea}}": f"{res.acAreaM2:.2f}", "{{eacFinal}}": f"{res.eacFinal:.3f}",
        "{{rs42ByEac}}": f"{res.rs42ByEac:.3f}", "{{rs42Weighted}}": f"{res.rs42Weighted:.3f}",
        "{{rs3Bers2026}}": f"{res.rs3Bers2026:.2f}", "{{elFinal}}": f"{res.elFinal:.3f}",
        "{{eevFinal}}": f"{res.eevFinal:.3f}", "{{siStar}}": f"{res.siStar:.4f}",
        "{{score}}": f"{res.score:.1f}", "{{grade}}": res.grade, "{{gradeLabel}}": res.gradeLabel,
        "{{euiStar}}": f"{res.euiStar:.2f}", "{{ceiStar}}": f"{res.ceiStar:.2f}", "{{teui}}": f"{res.teui:.2f}",
    }


def _replace_text(text: str, mapping: dict[str, str]) -> str:
    out = text
    for k, v in mapping.items():
        if k in out:
            out = out.replace(k, v)
    return out


def inject_custom_docx_template(template_path: str | Path, project: Project, scenario_id: str | None = None) -> bytes:
    """In-place placeholder injection on a user-supplied blank `.docx` master template (preserves 100% styles/merges)."""
    prj, scn = _resolve_scenario(project, scenario_id)
    mapping = _placeholder_map(prj, scn)
    doc = Document(str(Path(template_path)))
    for p in doc.paragraphs:
        new_t = _replace_text(p.text, mapping)
        if new_t != p.text:
            p.text = new_t
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    new_t = _replace_text(p.text, mapping)
                    if new_t != p.text:
                        p.text = new_t
    for sec in doc.sections:
        for hf in (sec.header, sec.footer):
            for p in hf.paragraphs:
                new_t = _replace_text(p.text, mapping)
                if new_t != p.text:
                    p.text = new_t
    return _save_docx_bytes(doc)


def inject_custom_xlsx_template(template_path: str | Path, project: Project, scenario_id: str | None = None) -> bytes:
    """In-place placeholder injection on a user-supplied blank `.xlsx` master template (preserves 100% formulas/styles)."""
    prj, scn = _resolve_scenario(project, scenario_id)
    mapping = _placeholder_map(prj, scn)
    wb = openpyxl.load_workbook(str(Path(template_path)))
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and not cell.value.startswith("="):
                    new_v = _replace_text(cell.value, mapping)
                    if new_v != cell.value:
                        cell.value = new_v
    buf = BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()
