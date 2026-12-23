"""Excel 匯出：內容和評定書一樣的表格（不是只放數字）。

做法：先用 docs.py 產生評定書 Word 文件（在記憶體中），再把每一頁（Word 的節）轉成一個工作表：
表格的欄寬、合併儲存格、框線、粗體、紅字、螢光（人工填寫處）、對齊方式都照 Word；段落放成跨整列的合併列。
沒有範本的方法另外產生「計算結果」格式化表格（摘要、檢核、計算明細、附註）。每個方法再附一張「輸入資料」表。
"""
from __future__ import annotations

import io
import math
import re

from docx import Document
from docx.oxml.ns import qn
from openpyxl import Workbook
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from eewh_bers.suite import methods as M

UNIT_CM = 0.5                      # 一欄 0.5 cm，表格邊界四捨五入到此格線
TWIP_PER_CM = 567.0
COL_WIDTH = 2.45                   # Excel 欄寬（字元）≈ 0.5 cm
THIN = Side(style="thin", color="000000")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
YELLOW = PatternFill("solid", fgColor="FFFF00")
FONT = "標楷體"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


# ------------------------------------------------------------------ Word 讀取
def _runs(p):
    """段落中的 (文字, 粗體, 紅字, 螢光, 字級pt)。"""
    out = []
    for r in p.iter(qn("w:r")):
        if r.getparent().tag == qn("w:p") or r.getparent().tag == qn("w:hyperlink"):
            pass
        else:
            continue
        txt = "".join((t.text or "") for t in r.iter(qn("w:t")))
        if r.find(qn("w:tab")) is not None:
            txt = "\t" + txt
        if r.find(qn("w:br")) is not None:
            txt += "\n"
        if not txt:
            continue
        rpr = r.find(qn("w:rPr"))
        b = red = hl = False
        sz = None
        if rpr is not None:
            e = rpr.find(qn("w:b"))
            b = e is not None and e.get(qn("w:val")) not in ("0", "false")
            e = rpr.find(qn("w:color"))
            red = e is not None and (e.get(qn("w:val")) or "").upper() in ("FF0000", "C00000", "E00000")
            e = rpr.find(qn("w:highlight"))
            hl = e is not None and e.get(qn("w:val")) not in (None, "none")
            e = rpr.find(qn("w:sz"))
            if e is not None:
                try:
                    sz = int(e.get(qn("w:val"))) / 2
                except (TypeError, ValueError):
                    sz = None
        out.append((txt, b, red, hl, sz))
    return out


def _align(p):
    jc = p.find(qn("w:pPr") + "/" + qn("w:jc"))
    v = jc.get(qn("w:val")) if jc is not None else None
    return {"center": "center", "right": "right", "end": "right", "both": "left", "distribute": "distributed"}.get(v, "left")


def _cell_paras(tc):
    return [p for p in tc if p.tag == qn("w:p")] + [p for t in tc if t.tag == qn("w:tbl") for p in t.iter(qn("w:p"))]


def _section_info(sect, doc_part):
    """回傳 (標籤, 前綴, 有頁碼欄位, 起始頁, 橫向, 可用寬cm)。"""
    pgsz = sect.find(qn("w:pgSz"))
    pgmar = sect.find(qn("w:pgMar"))
    wcm = int(pgsz.get(qn("w:w"))) / TWIP_PER_CM if pgsz is not None else 21.0
    landscape = pgsz is not None and pgsz.get(qn("w:orient")) == "landscape" or wcm > 25
    usable = wcm
    if pgmar is not None:
        usable -= (int(pgmar.get(qn("w:left")) or 0) + int(pgmar.get(qn("w:right")) or 0)) / TWIP_PER_CM
    start = None
    pg = sect.find(qn("w:pgNumType"))
    if pg is not None and pg.get(qn("w:start")):
        start = int(pg.get(qn("w:start")))
    text, field = "", False
    for ref in sect.findall(qn("w:footerReference")):
        if ref.get(qn("w:type")) not in (None, "default"):
            continue
        part = doc_part.related_parts[ref.get(qn("r:id"))]
        el = part.element
        field = any((t.text or "").strip().upper().startswith("PAGE") for t in el.iter(qn("w:instrText")))
        text = _footer_text(el)
    return text.strip(), field, start, landscape, usable


def _footer_text(el):
    """頁尾固定文字（略過頁碼欄位的快取結果，官方格式的「A-」＋PAGE 才不會讀成「A-1」）。"""
    out, depth, in_result = [], 0, []
    for x in el.iter(qn("w:fldChar"), qn("w:t"), qn("w:fldSimple")):
        if x.tag == qn("w:fldChar"):
            kind = x.get(qn("w:fldCharType"))
            if kind == "begin":
                depth += 1
                in_result.append(False)
            elif kind == "separate" and in_result:
                in_result[-1] = True
            elif kind == "end" and in_result:
                depth -= 1
                in_result.pop()
        elif x.tag == qn("w:t"):
            if any(in_result) or any(a.tag == qn("w:fldSimple") for a in x.iterancestors()):
                continue
            out.append(x.text or "")
    return "".join(out)


# ------------------------------------------------------------------ 工作表寫入
class Sheet:
    def __init__(self, ws, usable_cm, landscape, footer):
        self.ws = ws
        self.ncols = max(10, int(round(usable_cm / UNIT_CM)))
        self.row = 1
        self.footer = footer
        for c in range(1, self.ncols + 1):
            ws.column_dimensions[get_column_letter(c)].width = COL_WIDTH
        ps = ws.page_setup
        ps.paperSize = ws.PAPERSIZE_A4
        ps.orientation = "landscape" if landscape else "portrait"
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ps.fitToWidth, ps.fitToHeight = 1, 0
        ps.firstPageNumber, ps.useFirstPageNumber = 1, True    # 每張表頁碼從 1 起（整本列印時才不會接續）
        ws.page_margins.left = ws.page_margins.right = 0.79
        ws.page_margins.top = ws.page_margins.bottom = 0.79
        ws.page_margins.footer = 0.59
        ws.sheet_view.showGridLines = False
        if footer:
            ws.oddFooter.center.text = footer
            ws.oddFooter.center.font = FONT
            ws.oddFooter.center.size = 10

    # 文字（含紅字、螢光）
    @staticmethod
    def _content(paras):
        blocks, any_hl, sizes, bold_all, red_all = [], False, [], True, True
        for k, p in enumerate(paras):
            rs = _runs(p)
            if k and blocks:
                blocks.append(("\n", False, False, False, None))
            blocks += rs
        blocks = [b for b in blocks if b[0]]
        text = "".join(b[0] for b in blocks).replace("\t", "　")
        while text.endswith("\n"):
            text = text[:-1]
        for t, b, red, hl, sz in blocks:
            if t.strip():
                any_hl |= hl
                bold_all &= b
                red_all &= red
                if sz:
                    sizes.append(sz)
        size = max(set(sizes), key=sizes.count) if sizes else 10
        mixed = any(b[2] for b in blocks if b[0].strip()) and not red_all
        mixed |= any(b[1] for b in blocks if b[0].strip()) and not bold_all
        if mixed and text:
            parts = []                  # 只有半形空白／換行的片段併入前後片段（否則 Excel 判定檔案損毀）
            for t, b, red, hl, sz in blocks:
                t = t.replace("\t", "　")
                if not t:
                    continue
                if not t.strip(" \n\r") and parts:
                    parts[-1][0] += t
                elif parts and not parts[-1][0].strip(" \n\r"):
                    parts[-1] = [parts[-1][0] + t, b, red, sz]
                else:
                    parts.append([t, b, red, sz])
            rt = CellRichText()
            for t, b, red, sz in parts:
                rt.append(TextBlock(InlineFont(rFont=FONT, sz=sz or size, b=b or None,
                                               color="FF0000" if red else None), t))
            value = rt
        else:
            value = text
        font = Font(name=FONT, size=size, bold=bold_all and bool(blocks), color="FF0000" if red_all and blocks else None)
        return value, text, font, any_hl, size

    def _height(self, text, width_cols, size):
        chars = max(1.0, width_cols * UNIT_CM / (size * 0.0353))   # 每行可放的全形字數（1pt=0.0353cm）
        lines = 0
        for ln in (text or "").split("\n"):
            w = sum(1 if ord(ch) > 0x2E80 else 0.6 for ch in ln)
            lines += max(1, math.ceil(w * 1.08 / chars))
        return lines * size * 1.45 + 4

    def _toc_para(self, p, rs):
        """目錄行（點線前導的靠右定位點）：名稱＋「…」在左、頁碼在最右欄靠右，同 Word 版面。"""
        tabs = p.find(qn("w:pPr") + "/" + qn("w:tabs"))
        if tabs is None or not any(t.get(qn("w:leader")) == "dot" for t in tabs):
            return False
        full = "".join(r[0] for r in rs)
        if "	" not in full:
            return False
        name, page = full.rsplit("	", 1)
        name = name.replace("	", " ")                 # 「1.⇥評定申請書」→「1. 評定申請書」
        size = next((r[4] for r in rs if r[4]), 12)
        ws, r, pc = self.ws, self.row, 3          # 頁碼佔最右 3 欄
        chars = (self.ncols - pc) * UNIT_CM / (size * 0.0353)
        used = sum(1 if ord(ch) > 0x2E80 else 0.5 for ch in name)
        name = name + "…" * max(2, int((chars - used) * 0.85) - 1)
        _merge(ws, start_row=r, start_column=1, end_row=r, end_column=self.ncols - pc)
        _merge(ws, start_row=r, start_column=self.ncols - pc + 1, end_row=r, end_column=self.ncols)
        a = ws.cell(r, 1, name)
        page = page.strip()
        b = ws.cell(r, self.ncols - pc + 1, "" if page == "○" else page)   # ○＝Word 開檔才算的頁碼，Excel 不顯示
        for c, h in ((a, "left"), (b, "right")):
            c.font = Font(name=FONT, size=size)
            c.alignment = Alignment(horizontal=h, vertical="center", shrink_to_fit=(h == "left"))
        ws.row_dimensions[r].height = size * 1.45 + 4
        self.row += 1
        return True

    def para(self, p):
        rs = _runs(p)
        if not "".join(r[0] for r in rs).strip():
            if self.row > 1 and not getattr(self, "_last_empty", False):
                self.ws.row_dimensions[self.row].height = 8
                self.row += 1
            self._last_empty = True
            return
        self._last_empty = False
        if self._toc_para(p, rs):
            return
        value, text, font, hl, size = self._content([p])
        ws, r = self.ws, self.row
        _merge(ws, start_row=r, start_column=1, end_row=r, end_column=self.ncols)
        c = ws.cell(r, 1, value)
        c.font = font
        c.alignment = Alignment(horizontal=_align(p), vertical="center", wrap_text=True)
        if hl:
            c.fill = YELLOW
        ws.row_dimensions[r].height = self._height(text, self.ncols, size)
        self.row += 1

    def table(self, tbl):
        self._last_empty = False
        widths = [int(g.get(qn("w:w")) or 0) for g in tbl.iter(qn("w:gridCol"))]
        total = sum(widths) or 1
        scale = min(1.0, (self.ncols * UNIT_CM * TWIP_PER_CM) / total)
        edges, acc = [0], 0
        for w in widths:
            acc += w * scale
            edges.append(int(round(acc / TWIP_PER_CM / UNIT_CM)))
        for i in range(1, len(edges)):
            edges[i] = max(edges[i], edges[i - 1] + 1)
        edges = [min(e, max(self.ncols, edges[-1])) for e in edges]
        ws = self.ws
        rows = [tr for tr in tbl if tr.tag == qn("w:tr")]
        open_v = {}                                          # 起始格線 → (起始列, 欄起, 欄迄)
        r0 = self.row
        heights = {}
        for k, tr in enumerate(rows):
            r = r0 + k
            gi = 0
            trpr = tr.find(qn("w:trPr"))
            gb = trpr.find(qn("w:gridBefore")) if trpr is not None else None
            if gb is not None:
                gi += int(gb.get(qn("w:val")) or 0)
            hmin = 0
            if trpr is not None:
                th = trpr.find(qn("w:trHeight"))
                if th is not None and th.get(qn("w:val")):
                    hmin = int(th.get(qn("w:val"))) / 20
            row_h = max(hmin, 14)
            for tc in tr.findall(qn("w:tc")):
                tcpr = tc.find(qn("w:tcPr"))
                span = 1
                vm = None
                shade = None
                if tcpr is not None:
                    gs = tcpr.find(qn("w:gridSpan"))
                    if gs is not None:
                        span = int(gs.get(qn("w:val")) or 1)
                    v = tcpr.find(qn("w:vMerge"))
                    if v is not None:
                        vm = v.get(qn("w:val")) or "continue"
                    sh = tcpr.find(qn("w:shd"))
                    if sh is not None and (sh.get(qn("w:fill")) or "auto") not in ("auto", "FFFFFF"):
                        shade = sh.get(qn("w:fill"))
                c1 = edges[min(gi, len(edges) - 1)] + 1
                c2 = edges[min(gi + span, len(edges) - 1)]
                c2 = max(c1, c2)
                gi += span
                for rr in (r,):
                    for cc in range(c1, c2 + 1):
                        ws.cell(rr, cc).border = BOX
                if vm == "continue":
                    if c1 in open_v:
                        open_v[c1] = (open_v[c1][0], c1, c2, r)
                    continue
                if c1 in open_v:
                    self._close_v(open_v.pop(c1))
                paras = _cell_paras(tc)
                value, text, font, hl, size = self._content(paras)
                cell = ws.cell(r, c1, value if text else None)
                cell.font = font
                al = _align(paras[0]) if paras else "center"
                vt = tcpr.find(qn("w:vAlign")) if tcpr is not None else None
                va = {"top": "top", "bottom": "bottom"}.get(vt.get(qn("w:val")) if vt is not None else "", "center")
                cell.alignment = Alignment(horizontal=al, vertical=va, wrap_text=True)
                if hl:
                    for cc in range(c1, c2 + 1):
                        ws.cell(r, cc).fill = YELLOW
                elif shade:
                    for cc in range(c1, c2 + 1):
                        ws.cell(r, cc).fill = PatternFill("solid", fgColor=shade)
                if c2 > c1 and vm != "restart":              # 垂直合併的格子在 _close_v 一次合併
                    _merge(ws, start_row=r, start_column=c1, end_row=r, end_column=c2)
                if vm == "restart":
                    open_v[c1] = (r, c1, c2, r)
                    row_h = max(row_h, 14)
                else:
                    row_h = max(row_h, self._height(text, c2 - c1 + 1, size))
            heights[r] = row_h
        for v in open_v.values():
            self._close_v(v)
        for r, h in heights.items():
            ws.row_dimensions[r].height = min(h, 400)
        self.row = r0 + len(rows) + 1

    def _close_v(self, v):
        r1, c1, c2, r2 = v
        if r2 > r1 or c2 > c1:
            _merge(self.ws, start_row=r1, start_column=c1, end_row=r2, end_column=c2)

    def body(self, elements):
        for el in elements:
            if el.tag == qn("w:p"):
                self.para(el)
            elif el.tag == qn("w:tbl"):
                self.table(el)


# ------------------------------------------------------------------ 文件 → 活頁簿
_BAD = re.compile(r"[\\/*?:\[\]]")


def _sheet_name(wb, name):
    name = _BAD.sub("_", name).strip() or "頁"
    name = name[:31]
    base, i = name, 2
    while name in wb.sheetnames:
        suf = f"({i})"
        name = base[:31 - len(suf)] + suf
        i += 1
    return name


def doc_to_sheets(doc, wb, prefix="", default_title="文件", first_name="封面"):
    """把 Word 文件每一節轉成工作表；回傳建立的工作表名稱。連續頁碼的節（計算書）合併成同一張表。"""
    body = doc.element.body
    sections, cur = [], []
    for el in body:
        if el.tag == qn("w:sectPr"):
            sections.append((cur, el))
            cur = []
            continue
        cur.append(el)
        sp = el.find(qn("w:pPr") + "/" + qn("w:sectPr")) if el.tag == qn("w:p") else None
        if sp is not None:
            sections.append((cur, sp))
            cur = []
    if cur:
        sections.append((cur, None))
    names, sheet, last_prefix = [], None, None
    for k, (els, sp) in enumerate(sections):
        if sp is None:
            text, field, start, land, usable = "", False, None, False, 17.0
        else:
            text, field, start, land, usable = _section_info(sp, doc.part)
        if not text:                                         # 直排頁碼（D-1）
            for t in els:
                for tb in t.iter(qn("w:txbxContent")):
                    text = "".join((x.text or "") for x in tb.iter(qn("w:t"))).strip()
        label = text
        if field:                                            # 「A-」＋頁碼 → A-1；長前綴（計算書）只留名稱
            label = f"{text}{start}" if start is not None and 0 < len(text) <= 3 else text.rstrip("-－ ")
        cont = field and start is None and text and text == last_prefix and sheet is not None
        if cont:                                             # 計算書等連續頁碼：接在同一張表
            sheet.body(els)
            continue
        if not label and k == 0:
            label = first_name
        if not label:
            first = next(("".join(r[0] for r in _runs(e)).strip() for e in els
                          if e.tag == qn("w:p") and "".join(r[0] for r in _runs(e)).strip()), "")
            if not first:
                first = next(("".join((x.text or "") for x in e.iter(qn("w:t"))).strip()[:12] for e in els
                              if e.tag == qn("w:tbl")), "") or default_title
            label = re.sub(r"\s+", "", first)[:14]
        short = start is not None and 0 < len(text) <= 3
        # 「C-」＋頁碼且從 1 起算：一張表印成多頁時 C-1、C-2…；其餘（B-2 起算等）用固定標籤
        footer = f"{text}&P" if field and (not short or start == 1) else (label if text else "")
        ws = wb.create_sheet(_sheet_name(wb, (prefix + label).replace("建築能效評估系統計算書", "計算書")))
        sheet = Sheet(ws, usable, land, footer if footer else "")
        sheet.body(els)
        last_prefix = text if field else None
        names.append(ws.title)
    return names


# ------------------------------------------------------------------ 沒有範本的方法：格式化計算結果
def _generic_doc(m, rep, info):
    from eewh_bers.suite.gui import docs as D
    from eewh_bers.suite.gui.calcbook import _para
    bk = D.Book()
    doc = bk.doc
    bk.page(prefix="")
    D.title(doc, rep.title or m.name)
    _para(doc, f"{m.edition} ／ {m.btype} ／ {m.name}", 11, align=D.C, space_after=8)
    proj = [(k, v) for k, v in (info or {}).items() if v and k in ("案名", "申請人", "建築物名稱", "地址", "建築物地址",
                                                                     "設計人", "評定日期")]
    if proj:
        D.grid(doc, (4.5, 12.5), [[k, (str(v), D.L)] for k, v in proj], 11, 0.7)
        _para(doc, "", space_after=6)
    if rep.summary:
        _para(doc, "一、計算結果", 13, bold=True, space_after=4)
        D.grid(doc, (8.5, 8.5), [["項目", "結果"]] + [[str(k), str(v)] for k, v in rep.summary], 11, 0.7)
        _para(doc, "", space_after=6)
    if rep.checks:
        _para(doc, "二、檢核", 13, bold=True, space_after=4)
        D.grid(doc, (6.0, 2.5, 8.5), [["檢核項目", "結果", "說明"]] +
               [[str(n), "合格" if ok else "不合格", (str(d or ""), D.L)] for n, ok, d in rep.checks], 10, 0.7)
        _para(doc, "", space_after=6)
    for k, sec in enumerate(rep.sections or []):
        ttl, rows, heads = (list(sec) + [None])[:3]
        _para(doc, str(ttl), 12, bold=True, space_after=4)
        if heads:
            n = len(heads)
            w = [17.0 / n] * n
            body = [[str(h) for h in heads]]
            for row in rows:
                row = list(row)[:n] + [""] * (n - len(row))
                body.append(["" if c is None else str(c) for c in row])
        else:
            w = [8.0, 6.0, 3.0]
            body = [["項目", "數值", "單位"]]
            for row in rows:
                a, b, c = (list(row) + ["", ""])[:3]
                body.append([(str(a), D.L), "" if b is None else str(b), "" if c is None else str(c)])
        D.grid(doc, tuple(w), body, 10, 0.65)
        _para(doc, "", space_after=6)
    if rep.notes:
        _para(doc, "附註", 12, bold=True, space_after=4)
        for n in rep.notes:
            _para(doc, f"‧{n}", 10, space_after=2)
    return doc


def _inputs_doc(m, v):
    from eewh_bers.suite.gui import docs as D
    from eewh_bers.suite.gui.calcbook import _para
    bk = D.Book()
    doc = bk.doc
    bk.page(prefix="輸入資料-")
    D.title(doc, f"輸入資料　{m.name}")
    rows = [["項目", "輸入值", "單位"]]
    for f in m.fields:
        if f.kind == "header":
            if len(rows) > 1:
                D.grid(doc, (9.0, 5.0, 3.0), rows, 10, 0.6)
                _para(doc, "", space_after=4)
            _para(doc, f.label, 12, bold=True, space_after=4)
            rows = [["項目", "輸入值", "單位"]]
        elif f.kind == "table":
            if len(rows) > 1:
                D.grid(doc, (9.0, 5.0, 3.0), rows, 10, 0.6)
                _para(doc, "", space_after=4)
            rows = [["項目", "輸入值", "單位"]]
            cols = list(f.options)[:8]
            data = v.get(f.key) or []
            _para(doc, f.label, 11, bold=True, space_after=4)
            if cols and data:
                w = [17.0 / len(cols)] * len(cols)
                D.grid(doc, tuple(w), [[c.label for c in cols]] +
                       [["" if r.get(c.key) is None else str(r.get(c.key)) for c in cols] for r in data], 9, 0.55)
            else:
                _para(doc, "（無資料）", 10, space_after=4)
            _para(doc, "", space_after=4)
        else:
            val = v.get(f.key)
            if isinstance(val, bool):
                val = "是" if val else "否"
            rows.append([(f.label, D.L), "" if val is None else str(val), f.unit or ""])
    if len(rows) > 1:
        D.grid(doc, (9.0, 5.0, 3.0), rows, 10, 0.6)
    return doc


# ------------------------------------------------------------------ 進入點
def _merge(ws, start_row, start_column, end_row, end_column):
    """合併儲存格但不經過 openpyxl 的 merge_cells：它會替範圍內每一格重設框線，一份評定書要多花好幾秒；
    表格各格的框線已經自己設好，內部格也沒有寫值。"""
    from openpyxl.worksheet.cell_range import CellRange
    from openpyxl.worksheet.merge import MergedCellRange
    ws.merged_cells.add(MergedCellRange(ws, CellRange(min_row=start_row, min_col=start_column,
                                                      max_row=end_row, max_col=end_column).coord))


def export_xlsx(path, items, project: dict):
    """items = [(method, inputs, report)]；每個方法輸出和評定書相同的表格（沒有範本者輸出格式化計算結果）。"""
    from eewh_bers.suite.gui import docs as D
    wb = Workbook()
    idx = wb.active
    idx.title = "目錄"
    idx.column_dimensions["A"].width = 6
    idx.column_dimensions["B"].width = 46
    idx.column_dimensions["C"].width = 30
    idx.column_dimensions["D"].width = 70
    idx.sheet_view.showGridLines = False
    idx.page_setup.paperSize = idx.PAPERSIZE_A4
    idx.page_setup.orientation = "landscape"
    idx.sheet_properties.pageSetUpPr.fitToPage = True
    idx.page_setup.fitToWidth, idx.page_setup.fitToHeight = 1, 0
    idx.cell(1, 1, (project or {}).get("案名") or "日常節能計算").font = Font(name=FONT, size=16, bold=True)
    idx.merge_cells("A1:D1")
    heads = ("No.", "評定方法", "輸出格式", "工作表")
    for c, h in enumerate(heads, 1):
        x = idx.cell(3, c, h)
        x.font = Font(name=FONT, bold=True)
        x.fill = PatternFill("solid", fgColor="E8F0F7")
        x.border = BOX
        x.alignment = Alignment(horizontal="center")
    r = 4
    multi = len(items) > 1
    for n, (m, v, rep) in enumerate(items, 1):
        pre = f"{n}_" if multi else ""
        key = D.template_for(m, rep)
        if key:
            buf = io.BytesIO()
            D.export_document(buf, m, v, rep, project or {})
            buf.seek(0)
            doc = Document(buf)
            kind = D.template_name(key) if hasattr(D, "template_name") else key
        else:
            doc = _generic_doc(m, rep, project)
            kind = "計算結果表（此方法無評定書範本）"
        names = doc_to_sheets(doc, wb, pre, first_name="封面" if key else "計算結果")
        extra = D.extra_for(m, rep)
        if extra:                                   # 評定書附錄二：空調系統節能計算書
            buf = io.BytesIO()
            D.export_document(buf, m, v, rep, project or {}, key=extra)
            buf.seek(0)
            names += doc_to_sheets(Document(buf), wb, pre)
            kind += "＋" + D.TEMPLATES[extra][0]
        vv = {**M.defaults(m.fields), **(v or {})}
        names += doc_to_sheets(_inputs_doc(m, vv), wb, pre)
        vals = (n, f"{m.edition} {m.btype} {m.name}", kind, "、".join(names))
        for c, val in enumerate(vals, 1):
            x = idx.cell(r, c, val)
            x.font = Font(name=FONT, size=11)
            x.border = BOX
            x.alignment = Alignment(vertical="top", wrap_text=True)
        if names:
            idx.cell(r, 4).hyperlink = f"#'{names[0]}'!A1"
        idx.row_dimensions[r].height = max(18, 15 * max(math.ceil(len(vals[3]) / 34), math.ceil(len(vals[1]) / 22),
                                                          math.ceil(len(vals[2]) / 14)))
        r += 1
    idx.cell(r + 1, 1, "紅字＋黃色底＝需要人工填寫或補附的部分；各工作表版面同評定書，可直接列印（A4、符合頁寬）。").font = \
        Font(name=FONT, size=10, color="FF0000")
    idx.merge_cells(start_row=r + 1, start_column=1, end_row=r + 1, end_column=4)
    r += 3
    for k in ("地址", "起造人", "設計／申請單位", "審查人", "備註"):     # 專案資料（審查紀錄）
        val = str((project or {}).get(k) or "").strip()
        if not val:
            continue
        idx.cell(r, 1, k).font = Font(name=FONT, bold=True)
        x = idx.cell(r, 2, val)
        x.alignment = Alignment(wrap_text=True, vertical="top")
        idx.merge_cells(start_row=r, start_column=2, end_row=r, end_column=4)
        idx.row_dimensions[r].height = max(18, 15 * (val.count(chr(10)) + 1 + len(val) // 70))
        r += 1
    from eewh_bers.suite.gui.fonts import unify_xlsx
    unify_xlsx(wb)                                  # 中文標楷體、英數 Times New Roman
    wb.save(path)
