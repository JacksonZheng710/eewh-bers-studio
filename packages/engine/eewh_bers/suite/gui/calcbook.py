"""空調節能計算書（Word）：版面仿照使用者提供之田尾鄉公所「建築能效計算表」範本。

1. 空調設備規格表（主機 COP、熱源、送風、送水、冷卻水塔；列數隨設備增加）
   冰水系統送風／送水系統效率計算（PFci、PPci）
2. 中央空調系統節能計算表（中央、個別、系統加權）
3. 中央空調節能技術簡易評估表（全表列出，採用項目填入採用率）
4. 空調節能技術優惠計算申請表（每項採用技術一頁橫向，中間留白貼圖說）
"""
from __future__ import annotations

import re

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from eewh_bers.suite.data import bers2024_app2 as A
from eewh_bers.suite.engine import efficiency as X
from eewh_bers.suite.engine import equipment as Q

KAI = "標楷體"
TNR = "Times New Roman"
RED = RGBColor(0xFF, 0x00, 0x00)
TITLE = "空調節能計算書"


# ------------------------------------------------------------------ 基本排版
def _font(run, size=10, bold=False, color=None, italic=False):
    run.font.name = TNR
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    if color is not None:
        run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.insert(0, rf)
    rf.set(qn("w:eastAsia"), KAI)
    rf.set(qn("w:ascii"), TNR)
    rf.set(qn("w:hAnsi"), TNR)
    return run


MANUAL = re.compile("⟦(.*?)⟧", re.S)


def manual(text="（待填）"):
    """標記需要人工填寫的文字：輸出時紅字＋黃色螢光。"""
    return f"⟦{text}⟧"


def _add_text(p, text, size=10, bold=False, color=None, italic=False):
    """加入文字；⟦…⟧ 內為人工填寫處（紅字＋螢光）。回傳最後一個 run。"""
    from docx.enum.text import WD_COLOR_INDEX
    run = None
    for i, part in enumerate(MANUAL.split(str(text))):
        if not part:
            continue
        run = _font(p.add_run(part), size, bold, RED if i % 2 else color, italic)
        if i % 2:
            run.font.highlight_color = WD_COLOR_INDEX.YELLOW
    return run


def _para(doc_or_cell, text="", size=10, bold=False, color=None, italic=False, align=None, space_after=0):
    p = doc_or_cell.add_paragraph()
    if id(doc_or_cell) in _PENDING:
        _PENDING.discard(id(doc_or_cell))
        p.paragraph_format.page_break_before = True
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.space_before = Pt(0)
    if align is not None:
        p.alignment = align
    if text:
        _add_text(p, text, size, bold, color, italic)
    return p


def _split_lines(text):
    """依換行切行；人工填寫標記 ⟦…⟧ 跨行時每行各自補上開關符號。"""
    out, open_ = [], False
    for line in str(text).split("\n"):
        s = ("⟦" if open_ else "") + line
        open_ = s.count("⟦") > s.count("⟧")
        out.append(s + ("⟧" if open_ else ""))
    return out


def _cell(c, text, size=10, bold=False, color=None, italic=False, align=WD_ALIGN_PARAGRAPH.CENTER):
    """寫入儲存格（取代原內容）；text 可含換行。"""
    c.text = ""
    p = c.paragraphs[0]
    p.alignment = align
    p.paragraph_format.space_after = Pt(0)
    for i, line in enumerate(_split_lines(text)):
        if i:
            p = c.add_paragraph()
            p.alignment = align
            p.paragraph_format.space_after = Pt(0)
        _add_text(p, line, size, bold, color, italic)
    c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    return c


def _lines(c, items, align=WD_ALIGN_PARAGRAPH.LEFT):
    """items：[(文字, 紅色斜體粗體?)]，每項一行。"""
    c.text = ""
    first = True
    for text, red in items:
        p = c.paragraphs[0] if first else c.add_paragraph()
        first = False
        p.alignment = align
        p.paragraph_format.space_after = Pt(0)
        _add_text(p, text, 10, bold=red, italic=red, color=RED if red else None)
    c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def _table(doc, ncols, widths=None):
    t = doc.add_table(rows=0, cols=ncols)
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t._widths = widths
    if widths:      # 固定欄寬：長算式不會把其他欄擠窄
        t.autofit = False
        for gc, w in zip(t._tbl.tblGrid.findall(qn("w:gridCol")), widths):
            gc.set(qn("w:w"), str(int(Cm(w).twips)))
    return t


def _row(t, values, size=10, bold=False, color=None, heights=None):
    r = t.add_row()
    for c, v in zip(r.cells, values):
        _cell(c, v, size, bold, color)
    if heights:
        r.height = Cm(heights)
    if t._widths:
        for c, w in zip(r.cells, t._widths):
            c.width = Cm(w)
    return r


def _merged(t, text, size=10, color=None, align=WD_ALIGN_PARAGRAPH.LEFT, bold=False):
    r = t.add_row()
    c = r.cells[0].merge(r.cells[-1])
    _cell(c, text, size, bold, color, align=align)
    return c


def _boxed(doc, title, headers, rows, footer, widths=None):
    """範本 p2～p3 的設備方框表：紅色置中標題、欄名、資料列、合併的計算式列。"""
    t = _table(doc, len(headers), widths)
    _merged(t, title, 14, RED, WD_ALIGN_PARAGRAPH.CENTER)
    _row(t, headers, 9.5, heights=0.9)
    for r in rows:
        _row(t, r, 10, heights=0.75)
    if footer:
        _merged(t, footer, 9.5)
    _para(doc, "", space_after=6)
    return t


def _no_restart(sec):
    """add_section() 會複製上一節的 sectPr（含 pgNumType start=1），導致新節頁碼又從 1 起；移除之。"""
    pg = sec._sectPr.find(qn("w:pgNumType"))
    if pg is not None and pg.get(qn("w:start")) is not None:
        del pg.attrib[qn("w:start")]
    return sec


def _footer(section, text=TITLE):
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if text:
        _font(p.add_run(text + "-"), 10)
    r = _font(p.add_run(), 10)
    for tag, txt in (("begin", None), (None, " PAGE "), ("end", None)):
        if tag:
            e = OxmlElement("w:fldChar")
            e.set(qn("w:fldCharType"), tag)
        else:
            e = OxmlElement("w:instrText")
            e.set(qn("xml:space"), "preserve")
            e.text = txt
        r._element.append(e)


def _heading(doc, text, size=20):
    p = _para(doc, "", space_after=6)
    _font(p.add_run(text), size, bold=True)
    return p


_PENDING = set()


def _page_break(doc):
    """下一段落設「段落前分頁」，避免內容剛好滿頁時多出空白頁。"""
    _PENDING.add(id(doc))


def g(x, d=2):
    """範本風格數字：去除多餘的 0（527.4、87.9、0.114）。"""
    if x is None:
        return ""
    s = f"{x:,.{d}f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def _eid(o, i, pre):
    return o.no or o.model or f"{pre}-{i + 1:02d}"


def _year(edition: str) -> str:
    m = re.search(r"(20\d\d)", edition or "")
    return f"{m.group(1)} 年版" if m else ""


# ------------------------------------------------------------------ 1. 設備規格表
def _equipment(doc, c, ver, title="1.空調設備規格表"):
    if title:
        _heading(doc, title)
    units = c["units"]
    rows, num, den = [], [], []
    for i, (u, e) in enumerate(units):
        run = max(u.count - u.backup, 1)
        cap = u.rt * Q.RT_KW
        rows.append([_eid(u, i, "CH"), f"{u.count}" + (f"（備用{u.backup}）" if u.backup else ""), g(cap, 2),
                     g(e["ps"] / run, 2) if e["ps"] else "—", g(e["cop"], 2), g(e["copc"], 2)])
        num.append(f"{g(e['hc'] * Q.RT_KW, 2)}*{g(e['copc'], 2)}")
        den.append(f"({g(e['hc'] * Q.RT_KW, 2)}*{g(e['cop'], 2)})*{g(e['ht'] * e['rej'], 2)}")
    foot = (f"主機效率：Σ(HCi×COPci)/Σ(HCi×COPi×HTi)=({'+'.join(num)})/({'+'.join(den)})={c['rs']:.2f}")
    _boxed(doc, "中央空調主機性能係數COP", ["主機型號", "台數", "製冷容量 kW", "總耗電輸入功率\nkW", "性能係數\nCOPi",
                                    "性能係數基準\nCOPci"], rows, foot)
    rows = [[_eid(u, i, "CH"), max(u.count - u.backup, 0), g(e["ps"] / max(u.count - u.backup, 1), 2), g(e["ps"], 2)]
            for i, (u, e) in enumerate(units)]
    _boxed(doc, "熱源系統", ["設備型號", "台數", "耗電量(kW)", "小計(kW)"], rows,
           f"熱源系統之設計功率(kW)：Ps={g(c['ps'], 2)}kW" + ("（備用設備不採計耗電）" if any(u.backup for u, _ in units) else ""))
    big = [f for f in c["fans"] if f.kind.startswith(("AHU", "MAU", "全熱"))]
    small = [f for f in c["fans"] if not f.kind.startswith(("AHU", "MAU", "全熱"))]
    for title, grp, pre in (("送風系統(空調箱)", big, "AH"), ("送風系統(冰水送風機)", small, "FC")):
        if not grp:
            continue
        rows = [[_eid(f, i, pre), f.count, g(f.cap_kw, 3) if f.cap_kw else "—", g(f.kw, 3), g(f.kw * f.count, 3)]
                for i, f in enumerate(grp)]
        pf = sum(f.kw * f.count for f in grp)
        cap_t = "+".join(f"{g(f.cap_kw, 3)}*{f.count}" for f in grp if f.cap_kw)
        cap = sum(f.cap_kw * f.count for f in grp)
        foot = f"送風系統之設計功率(kW)：Pf={g(pf, 3)} kW"
        if cap:
            foot += f"\n總冷凍能力(kW)={cap_t}={g(cap, 3)}kW" if len(grp) > 1 or grp[0].count > 1 else f"\n總冷凍能力(kW)={g(cap, 3)} kW"
        _boxed(doc, title, ["設備型號", "台數", "冷凍能力(kW)", "耗電 (kW)", "小計 (kW)"], rows, foot)
    if c["pumps"]:
        rows = [[_eid(p, i, "P"), p.count, g(p.kw, 2), g(p.kw * p.count, 2)] for i, p in enumerate(c["pumps"])]
        _boxed(doc, "送水系統", ["設備型號", "台數", "耗電 (kW)", "小計 (kW)"], rows,
               f"送水系統之設計功率(kW)：Pp={g(c['pp'], 2)}kW(備用設備不採計耗電)")
    if c["towers"]:
        rows = [[_eid(t, i, "CT"), t.count, g(t.kw, 2), g(t.kw * t.count, 2)] for i, t in enumerate(c["towers"])]
        _boxed(doc, "冷卻水塔系統", ["設備型號", "台數", "耗電 (kw)", "小計 (kw)"], rows,
               f"冷卻水塔系統之設計功率(kW)：Pt={g(c['pt'], 2)} kW")


def _fan_pump_eff(doc, c):
    big = [f for f in c["fans"] if f.kind.startswith(("AHU", "MAU", "全熱"))]
    small = [f for f in c["fans"] if not f.kind.startswith(("AHU", "MAU", "全熱"))]
    if big or small:
        _para(doc, "冰水系統送風系統效率計算", 11, bold=True, space_after=4)
        for s in ("隱藏式小型送風機 PWi=SAi x0.000841", "露明式小型送風機 PWi=SAi x0.000663",
                  "隱藏式分離式室內機 PWi=SAi x0.000448", "露明式分離式室內機 PWi=SAi x0.000194",
                  "空調箱系統 PWi=SAi x0.0021+A", "A=Σ(PD x Fd / 650100)",
                  "送風系統為小型送風機(FCU)或分離式室內機則可令 FMe=1"):
            _para(doc, s, 10)
        _para(doc, "", space_after=4)
    def sa_cols(grp):
        """有填冷凍能力時 SAi 分兩欄：設備表設計風量、11℃溫差修正後採用值（計算過程列在表下）。"""
        if any(f.sa11 and f.cap_kw for f in grp):
            return ["SAi(L/S)", "11℃溫差修正\nSAi(L/S)"], lambda f: [g(f.sa_in or f.sa, 0), g(f.sa, 0)]
        return ["SAi(L/S)"], lambda f: [g(f.sa, 0)]

    if small:
        hs, sv = sa_cols(small)
        n = 6 + len(hs)
        t = _table(doc, n)
        _merged(t, "PFci 送風系統統計(吊隱式送風機)", 14, RED, WD_ALIGN_PARAGRAPH.CENTER)
        _row(t, ["設備編號", *hs, "常數", "台數", "PWi", "FMe(%)", "PFci"], 10)
        tot = 0.0
        for i, f in enumerate(small):
            one = X.pfc(f.kind, f.sa)
            tot += one * f.count
            _row(t, [_eid(f, i, "FC"), *sv(f), f"{one / f.sa:.6f}" if f.sa else "", f.count, g(one, 3), "100", g(one, 3)])
        r = _row(t, [""] * n)
        r.cells[0].merge(r.cells[n - 2])
        _cell(r.cells[0], "ΣPFci(FCU)=", 10, True, align=WD_ALIGN_PARAGRAPH.RIGHT)
        _cell(r.cells[n - 1], g(tot, 2), 10)
        _para(doc, "", space_after=6)
    if big:
        hs, sv = sa_cols(big)
        n = 8 + len(hs)
        t = _table(doc, n)
        _merged(t, "PFci 送風系統統計(空調箱)", 14, RED, WD_ALIGN_PARAGRAPH.CENTER)
        _row(t, ["設備編號", *hs, "常數", "台數", "PD", "A", "PWi", "FMe(%)", "PFci"], 10)
        tot = 0.0
        for i, f in enumerate(big):
            fme = X.motor_eff(f.kw, f.poles)
            aa = f.pd * f.sa / 650000
            pw = f.sa * 0.0021 + aa
            tot += pw / fme * f.count
            _row(t, [_eid(f, i, "AH"), *sv(f), "0.0021", f.count, g(f.pd, 0), g(aa, 3), g(pw, 2), g(fme * 100, 1), g(pw / fme, 2)])
        r = _row(t, [""] * n)
        r.cells[0].merge(r.cells[n - 2])
        _cell(r.cells[0], "ΣPFci(AHU)=", 10, True, align=WD_ALIGN_PARAGRAPH.RIGHT)
        _cell(r.cells[n - 1], g(tot, 2), 10)
        _para(doc, "", space_after=6)
    r11 = Q.sa11_rows(big, lambda f, i: _eid(f, i, "AH")) + Q.sa11_rows(small, lambda f, i: _eid(f, i, "FC"))
    if r11:
        t = _table(doc, 5)
        _merged(t, "11℃溫差修正 SAi 計算", 14, RED, WD_ALIGN_PARAGRAPH.CENTER)
        _merged(t, Q.sa11_formula(), 10)
        _row(t, ["設備編號", "冷凍能力 Qs\n(kW，全顯熱)", "SA=Qs×1000÷(ρ×cp×ΔT)\n(L/S)",
                 "設計風量\n(L/S)", "採用 SAi\n(L/S)"], 9.5)
        for a, cap, expr, s11, sa0, sa in r11:
            if cap is None:
                r = _row(t, [a, "", "", g(sa0, 0), g(sa, 0)], 9.5)
                r.cells[1].merge(r.cells[2])
                _cell(r.cells[1], expr, 9.5, color=RED)
                continue
            _row(t, [a, g(cap, 3), f"{expr}={g(s11, 0)}", g(sa0, 0), g(sa, 0)], 9.5)
        if any(x[1] is None for x in r11):
            _para(doc, "註：未填冷凍能力的送風機無法做 11℃ 溫差修正，SAi 暫採設計風量；"
                       "請在送風系統設備表填「冷凍能力 kW」後重新輸出。", 9.5, color=RED)
        _para(doc, "", space_after=6)
    if c["pumps"]:
        _para(doc, "冰水系統送水系統效率計算", 11, bold=True, space_after=4)
        chw = "、".join(p.no or p.model for p in c["pumps"] if p.use == "冰水泵" and (p.no or p.model)) or "冰水泵"
        cw = "、".join(p.no or p.model for p in c["pumps"] if p.use == "冷卻水泵" and (p.no or p.model)) or "冷卻水泵"
        t = _table(doc, 5)
        _merged(t, "PPci 送水系統(水泵)", 14, RED, WD_ALIGN_PARAGRAPH.CENTER)
        _merged(t, "(1)冰水系統設計耗電值\nSWci 以每kW 冷凍能力 0.0379L/S 送水量計算", 10)
        _row(t, ["設備編號", "台數", "冷凍能力 kW", "常數L/S", "SWci"], 10)
        units = c["units"]
        for i, (u, e) in enumerate(units):
            if e["cap_kw"]:
                run = max(u.count - u.backup, 0)
                _row(t, [chw if len(units) == 1 else f"{_eid(u, i, 'CH')}（{chw}）", run, g(e["cap_kw"], 2), "0.0379",
                         g(0.0379 * e["cap_kw"], 2)])
        if c["cond_kw"]:
            _merged(t, "(2)冷卻水系統設計耗電值\nSWhi 以每kW 冷凍能力 0.0427L/S 送水量運算", 10)
            _row(t, ["設備編號", "台數", "冷凍能力 kW", "常數L/S", "SWci"], 10)
            for i, (u, e) in enumerate(units):
                if e["cap_kw"] and e["water"]:
                    _row(t, [cw if len(units) == 1 else f"{_eid(u, i, 'CH')}（{cw}）", max(u.count - u.backup, 0),
                             g(e["cap_kw"], 2), "0.0427", g(0.0427 * e["cap_kw"], 2)])
        _para(doc, "", space_after=4)
        swc, swh = 0.0379 * c["cool_kw"], 0.0427 * c["cond_kw"]
        _para(doc, f"PPci=0.698* SWci+0.372* SWhi=0.698*{g(swc, 2)}+0.372*{g(swh, 2)}", 11)
        _para(doc, f"      ={g(c['ppc'], 2)}", 11)


# ------------------------------------------------------------------ 2. 節能計算表
def _calc_table(doc, title):
    t = _table(doc, 3, (3.0, 11.5, 2.2))
    r = _row(t, ["項目", "", "檢附佐證\n圖說頁碼"], 9.5)
    _lines(r.cells[1], [(title, False), ("(檢附計算過程)", True)], WD_ALIGN_PARAGRAPH.CENTER)
    return t


def _group(t, name, entries):
    """entries：[(說明, 紅字值)]；項目欄合併。"""
    first = None
    for text, val in entries:
        r = t.add_row()
        for c, w in zip(r.cells, t._widths):
            c.width = Cm(w)
        _lines(r.cells[1], [(text, False), (val, True)])
        _cell(r.cells[2], manual("　　"), 9)      # 檢附佐證圖說頁碼：人工填寫
        if first is None:
            first = r.cells[0]
        else:
            first = first.merge(r.cells[0])
    _cell(first, name, 10)


def _central_calc(doc, c, book, ver, title=None):
    _heading(doc, title or f"2.中央空調系統節能計算表（{ver}）", 20 if not title else 14)
    _para(doc, "（1） 中央空調系統部分節能評估法", 10.5, space_after=2)
    t = _calc_table(doc, "中央空調系統節能計算式")
    afc = book.get("c_area") or (c["hsc"] or {}).get("afc") or 0
    hc = c["hc"]
    _group(t, "冰水主機設計\n面積", [("冰水主機總容量：ΣHCi", f"ΣHCi = {g(hc, 1)}USRT"),
                                ("總空調面積：Afc", f"Afc= {g(afc, 4)} m²" if afc else f"Afc={manual()} m²"),
                                ("冰水主機設計面積：Acs=AFc÷ΣHCi", f"Acs={afc / hc:.2f}" if afc and hc else "Acs=")])
    h = c["hsc"]
    ld = h.get("load") if h else None
    if ld:          # 有逐時負荷（查核表3）：ACsc = AFc ÷ 尖峰負荷冷凍噸
        _group(t, "冰水主機設計最\n大供應面積", [
            ("最大空調熱負荷（查核表3）：Qmax", f"Qmax={ld['peak_kw']:,.1f} kW={ld['peak_rt']:.2f} USRT"),
            ("冰水主機設計最大供應面積：ACsc=AFc÷Qmax", f"ACsc={g(h['afc'], 2)}÷{ld['peak_rt']:.2f}={h['acsc']:.2f}")])
    else:
        _group(t, "冰水主機設計最\n大供應面積", [("外周區總面積：AFp", f"AFp={manual()} m²"), ("內部區總面積：AFi", f"AFi={manual()} m²"),
                                         ("空調系統之外週區係數：γ=(AFp)÷(AFp＋AFi)", f"γ={manual()}"),
                                         ("冰水主機設計最大供應面積：ACsc= a0＋a1×ENv＋a2×γ", f"ACsc={g(h['acsc'], 2)}" if h else "ACsc=")])
    _group(t, "主機容量設計\nHSC", [("主機容量設計：HSC=ACsc÷Acs",
                                 f"HSC={h['hsc']:.3f} {'≦' if h['hsc'] <= h['hscc'] + 1e-9 else '＞'}{g(h['hscc'], 2)}" if h
                                 else f"HSC={manual('?')} ≦1.35")])
    _group(t, "主機效率", [("主機效率：Σ(HCi×COPci)÷((HCi×COPi)× Hti)", f"={c['rs']:.2f}")])
    _group(t, "設計功率", [("熱源系統之設計功率(kw)：Ps", f"Ps={g(c['ps'], 2)}"), ("送風系統之設計功率(kw)：Pf", f"Pf={g(c['pf'], 2)}"),
                       ("送水系統之設計功率(kw)：Pp", f"Pp={g(c['pp'], 2)}"), ("冷卻水塔系統之設計功率(kw)：Pt", f"Pt={g(c['pt'], 2)}")])
    s = f"{g(c['ps'], 2)}+{g(c['pf'], 2)}+{g(c['pp'], 2)}+{g(c['pt'], 2)}"
    _group(t, "設計效率比", [
        ("熱源系統之設計功率比：PRs=Ps÷(Ps＋Pf＋Pp＋Pt)", f"PRs={g(c['ps'], 2)}/({s})={c['prs']:.3f}"),
        ("送風系統之設計功率比：PRf=Pf÷(Ps＋Pf＋Pp＋Pt)", f"PRf={g(c['pf'], 2)}/({s})={c['prf']:.3f}"),
        ("送水系統之設計功率比：PRp=Pp÷(Ps＋Pf＋Pp＋Pt)", f"PRp={g(c['pp'], 2)}/({s})={c['prp']:.3f}"),
        ("冷卻水塔系統之設計功率比：PRt=Pt÷(Ps＋Pf＋Pp＋Pt)", f"PRt={g(c['pt'], 2)}/({s})={c['prt']:.3f}")])
    old19 = c["rule"] in ("2019orig", "2019rs")
    if old19:
        _group(t, "節能效率", [("空調節能技術：R=1－(Rs＋Rf＋Rp＋Rt＋Rm)", c["r_text"].split("= ", 1)[-1] if "=" in c["r_text"] else c["r_text"])])
    else:
        _group(t, "節能效率", [("熱源系統節能效率:R=Σ(αj×rj)", f"R={c['r_sum']:.3g}")])
    pfs = sum(f.kw * f.count for f in c["fans"])
    terms = (f"({c['prs']:.3f}*[{g(sum(e['hc'] * e['copc'] for _, e in c['units']), 1)}/"
             f"({'+'.join(g(e['hc'] * e['cop'], 1) + '*' + g(e['ht'] * e['rej'], 2) for _, e in c['units'])})])"
             f"+({c['prf']:.3f}*{c['rf']:.3f})+({c['prp']:.3f}*{c['rp']:.3f})+({c['prt']:.3f}*1)")
    bw = f"{c['bw']:.3f}×" if abs(c["bw"] - 1) > 1e-9 else ""
    if old19:
        formula = ("EAC={ PRs ×【Σ(HCi×COPci)÷Σ(HCi×COPi×HTi)】＋\n          PRf ×【Σ(PFi)÷Σ(PFci)】＋\n"
                   "          PRp×【Σ(PPi)÷Σ(PPci)】＋\n          PRt ×【Σ(PTi)÷Σ(PTci)】 }×R")
        val = f"EAC={bw}{{ {terms} }}×{1 - c['r_sum']:.3f}={c['eac']:.2f}"
    else:
        cap = " ≦0.80" if c["rule"] in Q.OLD_REV else ""
        formula = (("EAC={ " if not bw else "EAC=BW×{ ") + "PRs ×【Σ(HCi×COPci)÷Σ(HCi×COPi)x Hti)】＋\n          PRf ×【Σ(PFi)÷Σ(PFci)】＋\n"
                   "          PRp×【Σ(PPi)÷Σ(PPci)】＋\n          PRt ×【Σ(PTi)÷Σ(PTci)】 }-R" + cap)
        val = f"EAC={bw}{{ {terms} }}-{c['r_sum']:.3g}={c['eac']:.2f}" + cap
        if c["rule"] in ("2024", "exist"):
            formula += "（下限 0.4）"
    _group(t, "空調系統節能\n效率", [(formula, val)])
    _ = pfs


def _indiv_calc(doc, ind, book):
    _para(doc, "", space_after=4)
    _para(doc, "（2） 個別空調系統部分節能評估法", 10.5, space_after=2)
    t = _calc_table(doc, "個別空調系統節能計算式")
    area = ind["area"] or sum(u.kw * u.count for u, _ in ind["units"])
    unit = "m2" if ind["area"] else "kW"
    _group(t, "個別空調面積", [(f"個別空調面積({unit})：AFc2", f"AFc2={g(area, 2)}")])
    ar = ind["ratios"]
    _group(t, "能源效率空調\n設備面積比例", [(f"採用{n}級能源效率空調設備採用面積比例　Ar{i}", f"Ar{i}={g(ar.get(i, 0), 3)}")
                                     for i, n in ((1, "一"), (2, "二"), (3, "三"), (4, "四"))])
    _group(t, "空調系統節能\n效率", [(("住宅類建築" if ind["residential"] else "非住宅類建築") + f"\nEAC2＝{ind['formula']}",
                                f"EAC2={ind['eac']:.2f}")])
    tab = _table(doc, 6)
    _para(doc, "", space_after=2)
    _row(tab, ["設備編號／空間", "機種", "冷氣能力 kW", "台數", "服務面積 m²", "能效等級"], 9.5)
    for u, gr in ind["units"]:
        _row(tab, [u.name or "—", u.kind, g(u.kw, 2), u.count, g(u.area, 2) if u.area else "—",
                   f"{gr} 級" if gr <= 4 else "無標示"], 10)


def _total_calc(doc, book, summary):
    _para(doc, "", space_after=4)
    _para(doc, "（3） 空調系統節能系統得分", 10.5, space_after=2)
    t = _table(doc, 2, (3.0, 13.7))
    parts = book.get("parts") or []
    if len(parts) > 1:
        sub = "+".join(f"{x:.3f}×{g(a, 1)}" for _, x, a in parts)
        val = f"EAC=({sub})÷{g(sum(a for _, _, a in parts), 1)}={book['eac']:.2f}"
    else:
        val = f"EAC={book['eac']:.2f}"
    r = _row(t, ["空調系統節能\n效率", ""], 10)
    _lines(r.cells[1], [("EAC=Σ(EACi×AFci)÷ΣAFci，i=1~n", False), (val, True)])
    if summary:
        r = _row(t, ["系統得分", ""], 10)
        _lines(r.cells[1], [("、".join(f"{k}" for k, _ in summary), False),
                            ("；".join(f"{k}={v}" for k, v in summary), True)])


# ------------------------------------------------------------------ 3. 節能技術簡易評估表
TECH_GROUPS = [
    ("空氣側變風量\n系統", "α1", [("AHU 變風量且獨立空間溫度或壓力控制者，FCU、VRF 室內機，空間溫度感測自動變風量者", "a1")]),
    ("冰水 VWV 系\n統", "α2", [("一次定頻/二次變頻冰水系統(含二次以上)", "a2_1"), ("一次變頻/二次變頻冰水系統(含二次以上)", "a2_2"),
                         ("一次變頻冰水系統", "a2_3")]),
    ("全熱交換器系\n統*1", "α3", [("無外氣旁通自動控制", "a3_1"), ("有外氣旁通自動控制", "a3_2")]),
    ("CO2 濃度控制\n外氣系統*1", "α4", [("-", "a4")]),
    ("外氣冷房系統\n*1*2", "α5", [("日間空調:FCU(PAH)/VRF 外氣處理器", "a5_day_fcu"), ("日間空調:AHU 附回風機及排氣控制功能", "a5_day_ahu"),
                             ("24hr 空調:FCU(PAH)/VRF 外氣處理器", "a5_24_fcu"), ("24hr 空調:AHU 附回風機及排氣控制功能", "a5_24_ahu")]),
    ("冷卻水VWV 系\n統", "α6", [("一次變頻冷卻水系統", "a6")]),
    ("冷卻散熱系統\n*3", "α7", [("出水溫度控制", "a7_1"), ("濕球溫度及水溫變頻控制", "a7_2"), ("最佳趨近溫度變頻控制", "a7_3")]),
    ("BEMS*4", "α8", [("C 級 BEMS*2", "a8_C"), ("B 級 BEMS*2", "a8_B"), ("A 級 BEMS*2", "a8_A")]),
    ("TAB*5", "α9", [("-", "a9")]),
    ("CX*5", "α10", [("-", "a10")]),
    ("空調儲冰系統\n*6", "α11", [("優惠係數 α11=0.4×融冰使用率(%)", None)]),
    ("自薦節能系統", "α12", [("自薦", "a12")]),
]
SYS_COL = {"AHU": 0, "FCU": 1, "VRF": 2}
FOOTNOTES = [
    "*1: 由於α3、α4、α5(AHU 附回風機及排氣控制功能除外)優惠係數有相依關係，若同時使用其中任兩項時，兩係數應以90%計算，同時使用其中任三項時，三係數應以 80%計算，"
    "其採用率 r3、r4、r5(AHU 附回風機及排氣控制功能除外)計算依系統之外氣佔空調所有總外氣風量之比。外氣冷房需設有焓值感測控制。CO2 濃度感測器應置於人數密集或排氣處以控制外氣系統。",
    "*2: 外氣冷房系統採用率 r5(AHU 附回風機及排氣控制功能)，依外氣冷房系統可達到之外氣佔空調所有總送風量之比乘以四。外氣冷房需設有焓值感測控制，利用春、秋季外氣溫度低時當 free cooling 用。",
    "*3: 依冷卻能力比計算採用率 r7。採用出水溫度控制節能技術者，需設自動控制出水溫度設定 28℃以下越低越好；採用變頻濕球溫度及水溫控制及變頻最佳趨近溫度控制者，"
    "安裝之冰機必須可運轉在冷卻水入口溫 18℃(含)以下並提供規格圖說或控制說明。",
    "*4: C 級 BEMS 應具 1.具監視、警報、運轉控制(至少應包含冰水主機台數控制)、計測(所有空調熱源設備每台電力)、2.設備啟停時程管理、3.空調系統運轉資料之紀錄及存檔等功能。"
    "B 級 BEMS 應具前述 C 級功能之外，應再具 1.空調所有設備用電量、能源使用、運轉效率、設備維護紀錄等大部分之設備運轉狀況監視功能、2.計算製冷量及耗電機制功能、"
    "3.資料處理功能，將各設備之用電情形及運轉狀態，以報表（月報、季報、年報等）及各類圖形之方式作比較分析功能、冰水機房之 KW/RT 或 VRF 製冷耗電值。"
    "A 級 BEMS 應具前述 B 級功能之外，應再具最佳化運轉控制功能(至少應包含冰水主機冰水出水溫重置)，針對建築室內外環境及使用條件，有效調整設備之運轉狀態，"
    "以達到降低尖峰負載及節能之目標。要有空氣側所有空調設備之電力及空氣側之 KW/RT。α8 為同時控制熱源與送水送風系統之數值，若只控制熱源系統時只能以α8 之 60%計。"
    "本項得分採用 B 級 BEMS 或 A 級 BEMS 需要做 Cx 報告確認有該等級功能才能取得該項之得分。",
    "*5: TAB 與 CX 技術於申請綠建築候選證書時提供承諾書即可，於申請綠建築標章時，應該提出以下成果報告書內容，以利檢核。\n"
    "α9 TAB 報告：\n1. TAB 報告應含空氣側風量調整平衡，水側流量調整平衡。\n"
    "2. 空調設備運轉量測資料：冰水主機、水泵、空調箱、冷卻水塔及 VRF 系統等主要設備。水泵、空調箱風機要有性能曲線並做運轉點標示。\n"
    "3. 終端設備設有溫度控制之比例二通閥者，不必做個別水量調整與量測。為節能應減少不必要的平衡閥。\n"
    "α10 CX 報告 :\n1. α1~7 節能技術性能確認報告：各項節能技術控制設定值確認，確認節能控制是否可依要求自動控制節能，查看設定值變更時，自動控制可否配合操作。\n"
    "2. α8 節能技術性能確認報告：各項節能技術控制設定值確認，確認節能控制是否可依要求自動控制節能，查看監控系統有無規定功能報表圖控資料。\n"
    "3. 空調系統 VRF 運轉性能確認報告：測試系統是否可正常運轉，並提交測試報告書。\n4. 冰機效率證明或 IPLV 測試報告。\n"
    "5. 水泵要有 5%數量之 TAF 實驗室或第三方測試報告(依據 CNS659 系列)，但該個案廠商全部符合 ISO 9906 第 1 及 2 級並檢附證明者，不用另外做第三方測試報告。\n"
    "6. 空調箱要有 5%數量之測試報告，只要風量測試報告，測試方式由製造廠自行規定，但要有用電功率、風量、機外靜壓量測位置圖及數據報告。\n"
    "7. 分離式(含 VRF)驗證登錄證書或認證的節能標章。\n8. FCU 及其他空調設備不用出廠測試報告。",
    "*6: 空調儲冰系統在候選證書階段需檢附融冰使用率(非儲冰時間內可使用的融冰能力與該時段整棟建築逐時空調負荷量輸出量之比)，及耗能概算書與型錄說明，"
    "並同時依據建築能源管理系統 BEMS、TAB 及 Cx 才能成立(此項為必要條件)。",
    "*7: 採用率 r1、r2、r6 以技術供應噸位除以總噸位，或該採用技術設備耗電除以此項設備之總耗電計算。",
    "*8: 自薦節能系統: (例如:採用廢熱加熱式吸收式冷凍機、熱泵供熱水同時供冷、熱回收冷凍機，固態、液態除濕，應提送依據全年製熱、製冷所回收之冷熱能量，"
    "與所獲致之空調系統總節能率之節能計算書、規格書、系統流程及控制規範。",
]


def _alpha_cell(v):
    if v is None:
        return "無"
    if isinstance(v, dict):
        return "\n".join(f"{k} {x:.2f}" for k, x in v.items())
    return f"{v:.2f}"


def adopted(c):
    """回傳 [(Technique, α, α×r)]（表9 制）。"""
    out = []
    for t in c["techs"]:
        if not hasattr(t, "region"):
            continue
        a = X.alpha_of(t, old=c["rule"] in Q.OLD_REV)
        if a is not None:
            out.append((t, a, a * t.r * t.status))
    return out


def _tech_table(doc, c, ver, title=None):
    _heading(doc, title or f"3.中央空調節能技術簡易評估表（{ver}）", 20 if not title else 14)
    if c["rule"] in ("2019orig", "2019rs"):
        _tech_table_19(doc, c)
        return
    old = c["rule"] in Q.OLD_REV
    used = {}
    for t, a, ar in adopted(c):
        used.setdefault(t.key, []).append((t, a))
    t = _table(doc, 8, (2.5, 1.5, 3.9, 1.9, 1.6, 1.6, 1.5, 2.4))
    r1 = _row(t, ["空調節能技術", "效率", "次系統", "效率標準值", "", "", "採用率", "要求條件及\n送審設計圖\n說"], 9.5)
    r2 = _row(t, ["", "", "", "冰水\nAHU\n系統", "冰水\nFCU\n系統", "直膨\nVRF\n系統", "", ""], 9.5)
    for j in (0, 1, 2, 6, 7):
        r1.cells[j].merge(r2.cells[j])
    _cell(r1.cells[3].merge(r1.cells[5]), "效率標準值", 9.5)
    for j, txt in ((0, "空調節能技術"), (1, "效率"), (2, "次系統"), (6, "採用率"), (7, "要求條件及\n送審設計圖\n說")):
        _cell(t.rows[0].cells[j], txt, 9.5)
    req_first = None
    for name, eff, subs in TECH_GROUPS:
        rows = []
        n = eff[1:]
        grp_used = [x for _, k in subs if k for x in used.get(k, [])]
        for sub, key in subs:
            r = t.add_row()
            for cc, w in zip(r.cells, t._widths):
                cc.width = Cm(w)
            _cell(r.cells[2], sub, 9.5, align=WD_ALIGN_PARAGRAPH.LEFT)
            if key is None:
                _cell(r.cells[3].merge(r.cells[5]), "優惠係數 α11=0.4×融冰使用率(%)", 9.5)
                _cell(r.cells[2], "", 9.5)
            else:
                vals = ((A.ALPHA_OLD.get(key) if old else None) or A.ALPHA[key])[1:]
                on = {SYS_COL.get(tt.system, 0) for tt, _ in used.get(key, [])}
                if key == "a12":
                    _cell(r.cells[3].merge(r.cells[5]), "自薦", 9.5)
                else:                                   # 相鄰相同值合併（同範本）
                    j = 0
                    while j < 3:
                        k = j
                        while k + 1 < 3 and vals[k + 1] == vals[j]:
                            k += 1
                        cell = r.cells[3 + j] if k == j else r.cells[3 + j].merge(r.cells[3 + k])
                        _cell(cell, _alpha_cell(vals[j]), 8 if isinstance(vals[j], dict) and k == j else 9.5,
                              bold=any(x in on for x in range(j, k + 1)))
                        j = k + 1
            rows.append(r)
        c0 = rows[0].cells[0]
        c1 = rows[0].cells[1]
        c6 = rows[0].cells[6]
        for r in rows[1:]:
            c0 = c0.merge(r.cells[0])
            c1 = c1.merge(r.cells[1])
            c6 = c6.merge(r.cells[6])
        _cell(c0, name.replace("\n", ""), 9.5, align=WD_ALIGN_PARAGRAPH.LEFT)
        if eff == "α11" and c.get("ice"):
            _cell(c1, "α11", 9.5)
            _cell(c6, f"r11={c['ice']:g}", 9.5)
        elif grp_used:
            a = grp_used[0][1]
            _cell(c1, f"{eff}={g(a, 2)}" if len({x[1] for x in grp_used}) == 1 else eff, 9.5)
            _cell(c6, f"r{n}=" + "+".join(g(tt.r, 3) for tt, _ in grp_used), 9.5)
        else:
            _cell(c1, eff, 9.5)
            _cell(c6, f"r{n}=", 9.5)
        for r in rows:
            req_first = r.cells[7] if req_first is None else req_first.merge(r.cells[7])
    _cell(req_first, "應檢附該項技術設計系統圖、系統功能說明。若有採用率，應附採用率計算表。", 9.5, align=WD_ALIGN_PARAGRAPH.LEFT)
    req_first.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
    for fn in FOOTNOTES:
        _para(doc, fn, 8)
    lst = adopted(c)
    if lst:
        _para(doc, "", space_after=2)
        _para(doc, "本案採用：" + "；".join(f"{A.ALPHA[t.key][0]}（{t.system}）α={g(a, 3)}×r={g(t.r, 3)}"
                                         + (f"×營運現況{g(t.status, 2)}" if t.status != 1 else "") for t, a, _ in lst)
              + f"；R={c['r_sum']:.3g}", 10, bold=True)


def _tech_table_19(doc, c):
    t = _table(doc, 6, (6.0, 1.4, 2.2, 2.2, 2.2, 2.6))
    _row(t, ["空調節能技術（表2-4.10）", "分類", "冰水 AHU", "冰水 FCU", "直膨 VRF", "採用率／係數"], 9.5)
    used = {}
    for x in c["techs"]:
        used.setdefault(getattr(x, "key", ""), []).append(x)
    for key, (grp, cells) in Q.TECH19.items():
        if key in (Q.TECH19_NONE, Q.TECH19_DIRECT):
            continue
        vals = []
        for cell in cells:
            if cell is None:
                vals.append("無")
            elif cell == "自填":
                vals.append("自填")
            else:
                k, c0 = cell
                vals.append(f"{k:g}" if not c0 else (f"{c0:g}" if not k else f"{c0:g}+{k:g}b"))
        u = used.get(key)
        _row(t, [key, grp] + vals + ["、".join(f"{x.system[:2]} {g(x.r, 3)}" for x in u) if u else ""], 9.5, bold=False)
    if c.get("tech_tab"):
        _para(doc, "", space_after=2)
        _para(doc, "本案：" + c["r_text"], 10, bold=True)


# ------------------------------------------------------------------ 4. 優惠計算申請表
def apply_list(c):
    """[(代號 α1、名稱, α, 採用率, 營運現況係數, 貢獻)]；表9 與 2019 原規定表2-4.10 共用。"""
    out = []
    if c["rule"] in ("2019orig", "2019rs"):
        for t in c["techs"]:
            key = getattr(t, "key", "")
            if key in (Q.TECH19_NONE, Q.TECH19_DIRECT, ""):
                continue
            grp, val = Q.tech19_value(key, t.system, t.r, getattr(t, "alpha", 0.0))
            if val is None:
                continue
            code, _, name = key.partition(" ")
            k1 = Q.tech19_value(key, t.system, 1.0, getattr(t, "alpha", 0.0))[1] - Q.tech19_value(key, t.system, 0.0, getattr(t, "alpha", 0.0))[1]
            out.append((code, f"{name}（{t.system}）", k1 if k1 else val, t.r, 1.0, val, getattr(t, "desc", "")))
        return out
    for t, a, ar in adopted(c):
        n = re.sub(r"\D", "", t.key.split("_")[0])
        out.append((f"α{n}", A.ALPHA[t.key][0], a, t.r, t.status, ar, getattr(t, "desc", "")))
    return out


def _apply_pages(doc, c, title="4.空調節能技術優惠計算申請表"):
    lst = apply_list(c)
    if not lst:
        return
    _PENDING.discard(id(doc))
    sec = _no_restart(doc.add_section())
    sec.footer_distance = Cm(1.5)
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = Cm(29.7), Cm(21.0)
    for m in ("left_margin", "right_margin"):
        setattr(sec, m, Cm(2.0))
    sec.top_margin = sec.bottom_margin = Cm(1.8)
    _heading(doc, title, 20 if title.startswith("4.") else 14)
    for i, (code, name, a, r_, st, ar, desc) in enumerate(lst):
        if i:
            _page_break(doc)
            _para(doc, "")
        n = re.sub(r"\D", "", code)
        tb = _table(doc, 3, (3.6, 17.0, 5.0))
        r = _row(tb, ["", "", ""], 10)
        r.height = Cm(15.5)
        _cell(r.cells[0], f"{name}\n{code}={g(a, 3)}", 10, align=WD_ALIGN_PARAGRAPH.LEFT)
        _cell(r.cells[1], manual("（請貼上該項技術之設計系統圖、控制說明或照片）"), 10)
        _lines(r.cells[2], [(f"{code}{name}說明：", False), (f"本案{desc or manual('（請說明採用情形）')}", False), ("", False), ("故其採用率為：", False), ("", False),
                            (f"r{n}={g(r_, 3)}", False), ("", False), (f"∴{code}* r{n}", False), ("", False),
                            (f"={g(a, 3)}*{g(r_, 3)}" + (f"*{g(st, 2)}（營運現況）" if st != 1 else "") + f"={g(ar, 3)}", False)])
        r.cells[2].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP


# ------------------------------------------------------------------ 主程式
def _contents(doc, ver, has_c, has_tech):
    _para(doc, "", space_after=6)
    _heading(doc, f"附錄、中央空調系統節能計算書（{ver}）", 16)
    _para(doc, "", space_after=6)
    items = []
    if has_c:
        items += ["1、空調設備規格表", "    ➢ 熱源系統", "    ➢ 送風系統", "    ➢ 送水系統", "    ➢ 冷卻水塔系統"]
    items += ["2、中央空調系統節能計算表" if has_c else "2、空調系統節能計算表"]
    if has_c:
        items += ["3、中央空調節能技術簡易評估表"]
    if has_tech:
        items += ["4、空調節能技術優惠計算申請表"]
    for s in items:
        _para(doc, s, 12, space_after=6)


def books_of(items):
    """items：[(method, values, report)] → [(method, report, book)]"""
    out = []
    for m, _, rep in items:
        for b in getattr(rep, "books", []) or []:
            if b.get("central") or b.get("indiv") or b.get("small"):
                out.append((m, rep, b))
    return out


def export_calcbook(path: str, items, info: dict) -> int:
    """寫出 Word 計算書；回傳寫入的空調系統數（0 表示沒有可輸出的 EAC 計算資料）。"""
    bks = books_of(items)
    if not bks:
        return 0
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = TNR
    st.font.size = Pt(10)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), KAI)
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.0)
    sec.top_margin, sec.bottom_margin = Cm(2.0), Cm(1.8)
    _footer(sec)
    for bi, (m, rep, b) in enumerate(bks):
        ver = _year(m.edition)
        c = b.get("central")
        if bi:
            _PENDING.discard(id(doc))
            ns = _no_restart(doc.add_section())
            ns.orientation = WD_ORIENT.PORTRAIT
            ns.page_width, ns.page_height = Cm(21.0), Cm(29.7)
            ns.left_margin = ns.right_margin = Cm(2.0)
            ns.top_margin, ns.bottom_margin = Cm(2.0), Cm(1.8)
        if info.get("案名"):
            _para(doc, f"{info['案名']}　{m.name}" + (f"　{b['label']}" if b["label"] != "空調" else ""), 10,
                  align=WD_ALIGN_PARAGRAPH.RIGHT)
        _contents(doc, ver, bool(c), bool(c and apply_list(c)))
        _page_break(doc)
        if c:
            _equipment(doc, c, ver)
            _page_break(doc)
            _fan_pump_eff(doc, c)
            _page_break(doc)
            _central_calc(doc, c, b, ver)
            if b.get("indiv"):
                _page_break(doc)
        else:
            _heading(doc, f"2.空調系統節能計算表（{ver}）")
        if b.get("indiv"):
            _indiv_calc(doc, b["indiv"], b)
        for s, e in b.get("small") or []:
            _para(doc, f"小型中央空調 {s.name}：服務面積 {g(s.area, 1)} m²，{s.grade}，EAC={e:.3f}", 10)
        _total_calc(doc, b, rep.summary)
        if c:
            _page_break(doc)
            _tech_table(doc, c, ver)
            _apply_pages(doc, c)
    _PENDING.discard(id(doc))
    doc.save(path)
    from eewh_bers.suite.gui.fonts import unify_docx
    unify_docx(path)
    return len(bks)
