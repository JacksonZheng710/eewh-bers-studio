"""審查意見表（Excel）：各方法的錯誤、缺少資料、輸入警示，以及申請書數值比對。"""
from __future__ import annotations

import datetime
import math
import re

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

FONT = "標楷體"
THIN = Side(style="thin", color="000000")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEAD = PatternFill("solid", fgColor="E8F0F7")
COLORS = {"無法計算": "A12A1F", "申請書不符": "A12A1F", "檢核不合格": "A12A1F", "不符": "A12A1F", "缺少資料": "334E68"}


def _plain(s):
    return re.sub(r"</?(?:sub|sup|b|i|br)\s*/?>", "", str(s))


def _lines(s, w):
    """估計儲存格要幾行：中文約 2.4 個字寬，英數約 1.3（寧可多留空白，不要切掉字）。"""
    n = 0
    for t in str(s).split("\n"):
        n += max(1, math.ceil(sum(2.4 if ord(ch) > 0x2E7F else 1.3 for ch in t) / (w - 2)))
    return n


def _number(x, val):
    """「95」「100.00」「43.43 %」存成數字（保留小數位數），Excel 才不會標「以文字儲存的數字」。"""
    m = re.fullmatch(r"(-?(?:0|[1-9]\d{0,14})(?:\.(\d+))?)\s*(%?)", val.strip())     # 「007」這類代號、超過 15 位的不轉
    if m:
        num, dec, pct = m.groups()
        x.value = float(num) / 100 if pct else float(num) if dec else int(num)
        x.number_format = ("0." + "0" * len(dec) if dec else "0") + ("%" if pct else "")


def _sheet(ws, title, project, heads, widths, rows, color_col=None, num_cols=()):
    ws.sheet_view.showGridLines = False
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = "landscape"
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.print_title_rows = "4:4"
    last = chr(64 + len(heads))
    ws.cell(1, 1, title).font = Font(name=FONT, size=16, bold=True)
    ws.merge_cells(f"A1:{last}1")
    info = [f"案名：{project.get('案名')}" if project.get("案名") else "",
            f"審查人：{project.get('審查人')}" if project.get("審查人") else "",
            f"日期：{datetime.date.today():%Y/%m/%d}"]
    ws.cell(2, 1, ILLEGAL_CHARACTERS_RE.sub("", "　　".join(x for x in info if x))).font = Font(name=FONT, size=11)
    ws.merge_cells(f"A2:{last}2")
    for c, (h, w) in enumerate(zip(heads, widths), 1):
        x = ws.cell(4, c, h)
        x.font = Font(name=FONT, bold=True)
        x.fill = HEAD
        x.border = BOX
        x.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[chr(64 + c)].width = w
    for r, vals in enumerate(rows, 5):
        for c, val in enumerate(vals, 1):
            if isinstance(val, str):
                val = ILLEGAL_CHARACTERS_RE.sub("", val)
            x = ws.cell(r, c, val)
            if c in num_cols and isinstance(val, str):
                _number(x, val)
            if isinstance(x.value, str) and val[:1] in "=+-@" and val:
                x.data_type = "s"                   # 申請書欄填「=…」不要變成公式
            x.border = BOX
            x.alignment = Alignment(vertical="top", wrap_text=True, horizontal="center" if c == 1 else None)
            x.font = Font(name=FONT, size=11, color=COLORS.get(vals[color_col]) if color_col is not None else None)
        ws.row_dimensions[r].height = min(409, max(18, 16.5 * max(_lines(val, w) for val, w in zip(vals, widths))))
    if not rows:
        ws.cell(5, 1, "沒有發現錯誤或缺少的資料。").font = Font(name=FONT, size=11)
        ws.merge_cells(f"A5:{last}5")


def export_review(path, rows, compares, project: dict):
    """rows = [(方法, 類別, 內容)]；compares = [(方法, 項目, 申請書, 軟體計算, 比對)]。"""
    project = project or {}
    wb = Workbook()
    wb.properties.creator = wb.properties.lastModifiedBy = ILLEGAL_CHARACTERS_RE.sub("", str(project.get("審查人") or ""))
    ws = wb.active
    ws.title = "審查意見"
    _sheet(ws, "審查意見表", project, ("項次", "評定方法", "類別", "內容", "審查意見", "申請人回覆"),
           (6, 28, 12, 60, 36, 36), [(i, m, k, _plain(t), "", "") for i, (m, k, t) in enumerate(rows, 1)], color_col=2)
    if compares:
        _sheet(wb.create_sheet("數值比對"), "申請書數值比對", project, ("項次", "評定方法", "項目", "申請書", "軟體計算", "比對"),
               (6, 28, 30, 18, 18, 12), [(i, *x) for i, x in enumerate(compares, 1)], color_col=5,
               num_cols=(4, 5))
    from eewh_bers.suite.gui.fonts import unify_xlsx
    unify_xlsx(wb)                                  # 中文標楷體、英數 Times New Roman
    wb.save(path)
