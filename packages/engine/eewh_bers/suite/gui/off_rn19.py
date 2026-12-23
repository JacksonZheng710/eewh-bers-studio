"""2019 EEWH-RN 減碳效益評估法評定書：填官方製作格式
2019版-舊建築改善類(EEWH-RN)-減碳效益評估，官方檔 RN2019減碳.docx。

軟體採方法1（空調簡易評估法），方法2（能源成本評估法）一節刪除；沒有的減碳措施，該小節說明改為「本案無此項。」並刪除空白計算表。
"""
from __future__ import annotations

import copy

from docx.oxml import OxmlElement
from docx.text.paragraph import Paragraph
from docx.oxml.ns import qn

from eewh_bers.suite.engine import rn2019 as RN
from eewh_bers.suite.gui import off_green as G
from eewh_bers.suite.gui import official as O
from eewh_bers.suite.gui.off_berse import _drop_from
from eewh_bers.suite.gui.off_bersn import fill_mark
from eewh_bers.suite.gui.off_eberse import tidy_breaks
from eewh_bers.suite.gui.official import cell, cells, ensure_rows, fill_place, manual, put, replace, rows, text, tick, tick_cell

GL = ["合格級", "銅級", "銀級", "黃金級", "鑽石級"]
TH = {"全建築改善案": (13, 25, 35, 43, 50), "局部空間改善案": (18, 30, 40, 48, 55)}
# 空調設備 → 官方計算表的設備列（主機 Hs/Ls、冷卻塔 CT/Lf、送風 F/Lf、送水 P/Lp）
GROUP = {"≤14kW 單體/分離": 0, ">14kW 單體/分離/箱型": 0, "冰水主機（壓縮式）": 0, "冰水主機（吸收式）": 0,
         "冷卻水塔": 1, "送風機": 2, "水泵": 3}
SYM = (("Hs", "Ls"), ("CT", "Lf"), ("F", "Lf"), ("P", "Lp"))
RENEW_ROW = (("太陽能熱水", "太陽能熱水"), ("太陽能光電", "太陽光電"), ("風力發電", "風力"), ("小水力發電", "小水力"),
             ("生質能利用", "生質能"), ("基地內造林", "造林"))


def n(x, d=2):
    return G.num(x, d)


def kind_of(name):
    """減碳量項目 → 類別。"""
    for k, key in (("ac", "空調系統改善"), ("light", "照明系統改善"), ("hw", "熱水系統改善")):
        if name.startswith(key):
            return k
    if name in RN.RENEW:
        return "renew"
    return "other"


class X(G.Ctx):
    def __init__(self, rep, info):
        self.d = rep.data["rn19"]
        super().__init__(info, None, new_build=False, energy=False)

    @property
    def part(self):
        return self.d["scope"].startswith("局部")

    def ck(self, k):
        return [(nm, c) for nm, c, _ in self.d["ck"] if kind_of(nm) == k]

    def renew(self, key):
        return sum(c for nm, c in self.ck("renew") if key in nm)

    @property
    def awards(self):
        return self.cat == "綠建築標章"


def grade_rows(t, r0, d, scope, c0, sym="ΔCRr"):
    """分級評估：r0 起 5 列（合格～鑽石），c0＝勾選欄；修正得分欄在 c0+3。d 要有 beta、scope、grade。"""
    b = d["beta"]
    th = TH[scope]
    on = d["scope"] == scope
    for k in range(5):
        cs = cells(rows(t)[r0 + k])
        tick_cell(cs[c0], on and d["grade"] == GL[k])
        lo = f"{th[k] * b:.2f}"
        val = f"{lo}%≦{sym}" + (f"<{th[k + 1] * b:.2f}%" if k < 4 else "")      # 不留空格，窄欄才不斷行
        put(cs[c0 + 3], val)


def _ab(tbl, x):
    """α2、α3、β 列。"""
    d = x.d
    tr = rows(tbl)[0]
    cs = cells(tr)
    for c, val in ((1, d["a2"]), (4, d["a3"]), (7, d["beta"])):
        put(cs[c], f"{val:.3f}")


# ------------------------------------------------------------------ 前段：E-1 評估申請表、F-1 減碳效益評估總表
def _content(f, x):
    t = f.tables[1]
    for tr in rows(t):
        ls = G._labels(tr)
        if "申請範圍" in ls:
            tick(tr, "局部空間改善案" if x.part else "全建築改善案")
        if "減碳項目" in ls or (ls[1:2] == [""] and any(s.startswith("□") for s in ls[2:]) and
                               any(k in "".join(ls) for k in ("照明系統改善", "太陽能熱水", "風力發電", "生質能",
                                                              "其他建築設施"))):
            for lab, ok in (("空調系統改善", x.ck("ac")), ("照明系統改善", x.ck("light")), ("熱水系統改善", x.ck("hw")),
                            ("再生能源設備：", x.ck("renew")), ("其他建築設施相關新型技術", x.ck("other"))):
                if ok:
                    tick(tr, lab)
            for lab, key in RENEW_ROW:
                if x.renew(key):
                    tick(tr, lab)
        if "綠建築等級" in ls and x.green:
            tick(tr, x.d["grade"])


def _e1(f, x):
    d = x.d
    t = f.table_with("申請案件是否有")
    replace(rows(t)[1], "○○○", "")
    G.after(rows(t)[1], "建物概要：", x.i("建築物概要"))
    tick_cell(cell(t, 2, 1), x.awards)
    tick_cell(cell(t, 2, 2), x.candidate)
    tick_cell(cell(t, 3, 1), not x.part)
    tick_cell(cell(t, 3, 2), x.part)
    for k in (5, 6, 7, 8):                               # 不接受申請的情況：照實由申請人勾
        tick_cell(cell(t, k, 1), False)
    put(cell(t, 10, 3), "-")
    put(cell(t, 11, 3), f"{d['dcrr']:.2f}")
    for k, key in ((12, "申請人"), (13, "聯絡人"), (14, "事務所電話"), (15, "地址")):
        put(cell(t, k, 2), x.i(key))
    tick_cell(cell(t, 18, 4))
    tick_cell(cell(t, 19, 4), False)
    for c in (2,):
        for k in (18, 19, 20, 21):
            tick_cell(cell(t, k, c), False)
    G.after(rows(t)[22], "申請單位：", x.i("申請人"))


def _f1(f, x):
    d = x.d
    t = f.table_with("改善完成基準月")
    replace(rows(t)[1], "○○○", "")
    G.after(rows(t)[1], "建物概要：", x.i("建築物概要"))
    box = next(nt for nt in t.iter(qn("w:tbl")) if nt is not t and "減碳項目" in text(rows(nt)[0]))
    vals = {1: x.ck("ac"), 2: x.ck("light"), 3: x.ck("hw")}
    for k, items in vals.items():
        cs = cells(rows(box)[k])
        tick_cell(cs[0], bool(items))
        put(cs[-1], n(sum(c for _, c in items)) if items else "-")
    tick_cell(cell(box, 4, 0), bool(x.ck("renew")))
    for k, (_, key) in enumerate(RENEW_ROW, 4):
        v = x.renew(key)
        put(cells(rows(box)[k])[-1], n(v) if v else "-")
    oth = x.ck("other")
    tick_cell(cell(box, 10, 0), bool(oth))
    put(cells(rows(box)[10])[-1], n(sum(c for _, c in oth)) if oth else "-")
    tick_cell(cell(box, 11, 0), False)
    put(cells(rows(box)[11])[-1], "-")
    for k, val in ((12, n(d["total"])), (13, n(d["denom"])), (14, f"{d['dcrr']:.2f}%")):
        put(cells(rows(box)[k])[-1], val)
    g = next(nt for nt in t.iter(qn("w:tbl")) if nt is not t and "α2=" in text(rows(nt)[0]))
    cs = cells(rows(g)[0])
    for c, val in ((1, d["a2"]), (4, d["a3"]), (7, d["beta"])):
        fill_place(cs[c], f"{val:.3f}")
    grade_rows(g, 3, x.d, "全建築改善案", 0)
    grade_rows(g, 3, x.d, "局部空間改善案", 4)


# ------------------------------------------------------------------ 減碳效益評估報告書
def _basic(f, x):
    d = x.d
    p = f.para("本案為□全建築更新改善")
    tick(p, "局部空間更新改善" if x.part else "全建築更新改善")
    ex = f.para("本棟為地下2層，地上10層建築物")              # 官方範例句
    ex.getparent().remove(ex)
    ft = f.table_with("本棟全棟室內樓地板面積")                # 樓層面積表：表頭不可單獨留在頁尾
    for q in rows(ft)[0].iter(qn("w:p")):
        Paragraph(q, None).paragraph_format.keep_with_next = True
    t = f.table_with("改善前後建築物申請範圍基本資料表")
    box = rows(t)[2]
    has_ac = bool(x.ck("ac"))
    tick(box, "是", has_ac)
    tick(box, "否", not has_ac)
    nt = next((e for e in box.iter(qn("w:tbl"))), None)
    if nt is None:
        return
    for tr in rows(nt):
        ls, cs = G._labels(tr), cells(tr)
        if not ls:
            continue
        lab = ls[0]
        if lab.startswith("基地面積"):
            for c in cs[1:]:
                put(c, x.i("基地面積"))
        elif lab.startswith("建築申請總樓地板面積"):
            for c in cs[1:]:
                put(c, x.i("總樓地板面積"))
        elif lab.startswith("建築申請室內總樓地板面積"):
            for c in cs[1:]:
                put(c, n(d["afi"]))


def _baseline(f, x):
    d = x.d
    t = next(t for t in f.tables if text(rows(t)[0]).startswith("i分區j空間名稱EUIaij"))
    data = ensure_rows(t, 1, 2, len(d["spaces"]))
    for tr, (code, a, ea, el, _) in zip(data, d["spaces"]):
        nm = RN.EUI[code][0]
        for c, val in zip(cells(tr), (code, nm, n(ea, 1), n(el, 1), n(ea + el, 1), n(a), n(a * (ea + el)))):
            put(c, val)
    k = 1 + len(data)
    put(cells(rows(t)[k])[1], n(d["s_afi"]))
    put(cells(rows(t)[k + 1])[-1], n(d["s_ae"]))
    put(cells(rows(t)[k + 2])[-1], n(d["gamma"], 3))
    put(cells(rows(t)[k + 3])[1], n(d["denom"]))


def _items(f, x):
    """減碳措施項目表（序號 1～7）＋減碳措施總表。"""
    d = x.d
    t = f.table_with("減碳措施及減碳量表")
    box = rows(t)[2]
    nt = next(e for e in box.iter(qn("w:tbl")))
    attr = {"ac": "空調技術", "light": "照明技術", "hw": "熱水技術", "renew": "再生能源", "other": "其他技術"}
    data = [tr for tr in rows(nt) if G._labels(tr)[:1] and G._labels(tr)[0].isdigit()]
    while len(data) < len(d["ck"]):
        nr = copy.deepcopy(data[-1])
        data[-1].addnext(nr)
        put(cells(nr)[0], str(len(data) + 1))
        data.append(nr)
    for tr, (nm, c, _) in zip(data, d["ck"]):
        cs = cells(tr)
        put(cs[1], manual("○年"))
        put(cs[2], nm)
        put(cs[3], attr[kind_of(nm)])
        put(cs[4], n(c))
    for tr in data[len(d["ck"]):]:
        for c in cells(tr)[1:]:
            put(c, "")
    tot = next(tr for tr in rows(nt) if G._labels(tr)[:1] == ["總計ΣCk"])
    put(cells(tot)[-1], n(d["total"]))
    _totals(box, x)


def _totals(scope, x):
    d = x.d
    fill_mark(scope, "k類節能減碳措施之減碳量ΣCk＝", n(d["total"]))
    fill_mark(scope, "γ×Σ[AFIij×(EUIaij+EUIlij)]＝", n(d["denom"]))
    fill_mark(scope, "ΔCRr =ΣCk/{r×Σ[AFIij×(EUIaij+EUIlij)]} ＝", f"{d['dcrr']:.2f}")


def _none(f, head, stop, tables=0):
    """沒有這項措施：說明改為「本案無此項。」，刪除後面的計算表與註。"""
    h = f.para(head)
    el = h.getnext()
    while el is not None and not text(el).strip().startswith(stop):
        nxt = el.getnext()
        s = text(el).strip()
        if el.tag == qn("w:tbl") or s.startswith(("註：", "Lpa", "改善前、後說明")):
            el.getparent().remove(el)
        elif s == "(自行敘述)":
            replace(el, "(自行敘述)", "本案無此項。")
        el = nxt


def _fit_after(t, tail):
    """改善後表：官方範本功率值欄只有 709 twips，三位數功率會斷行 → 由最後一欄撥 250 給它；
    Ra 說明欄照改善前表合併成上下一格。"""
    grid = list(t.iter(qn("w:gridCol")))
    dw = 250
    for k, d in ((4, dw), (len(grid) - 1, -dw)):
        grid[k].set(qn("w:w"), str(int(grid[k].get(qn("w:w"))) + d))
    for tr in rows(t):
        g = 0
        for c in cells(tr):
            pr = c.find(qn("w:tcPr"))
            span = pr.find(qn("w:gridSpan")) if pr is not None else None
            w = int(span.get(qn("w:val"))) if span is not None else 1
            tw = pr.find(qn("w:tcW")) if pr is not None else None
            for k, d in ((4, dw), (len(grid) - 1, -dw)):
                if tw is not None and g <= k < g + w:
                    tw.set(qn("w:w"), str(int(tw.get(qn("w:w"))) + d))
            g += w
    for tr, val in ((tail[0], "restart"), (tail[1], None)):
        pr = cells(tr)[0].find(qn("w:tcPr"))
        vm = pr.find(qn("w:vMerge"))
        if vm is None:
            vm = OxmlElement("w:vMerge")
            pr.find(qn("w:gridSpan")).addnext(vm)           # 結構順序：tcW、gridSpan、vMerge
        if val:
            vm.set(qn("w:val"), val)


def _ac_table(t, x, before):
    ac = x.d["ac"]
    zones = []
    for r in ac["rows"]:
        if r["zone"] not in zones:
            zones.append(r["zone"])
    trs = rows(t)
    blocks = [trs[2:10], trs[10:18]]
    while len(blocks) < len(zones):
        new = [copy.deepcopy(tr) for tr in blocks[-1]]
        anchor = blocks[-1][-1]
        for tr in new:
            anchor.addnext(tr)
            anchor = tr
        blocks.append(new)
    for b in blocks[len(zones):]:
        for tr in b:
            t.remove(tr)
    key, pk = ("b", "pb") if before else ("a", "pa")
    tot = 0.0
    for i, (z, b) in enumerate(zip(zones, blocks), 1):
        rs = [r for r in ac["rows"] if r["zone"] == z]
        tac = rs[0]["tac"]
        cs0 = cells(b[0])
        put(cs0[0], f"{z} {RN.EUI[z][0]}")
        put(cs0[1], f"Tac{i}={tac}")
        for gi, (ps, ls) in enumerate(SYM):
            grp = [r for r in rs if GROUP[r["equip"]] == gi]
            top, bot = cells(b[gi * 2]), cells(b[gi * 2 + 1])
            p = sum(r[pk] for r in grp)
            e = sum(r[key] for r in grp)
            rate = e / (p * tac) if p and tac else (grp[0]["rate"] if grp else 0.0)
            put(top[3], f"{ps}{'b' if before else 'a'}{i}=")
            put(top[5], f"{ls}{i}=")
            put(top[4], n(p) if grp else "-")
            put(top[6], n(rate) if grp else "-")
            put(bot[7], f"={n(e)}" if grp else "=-")
            tot += e
    r = ac["rb"] if before else ac["ra"]
    tail = rows(t)[-4:]
    if not before:
        _fit_after(t, tail)
    tick_cell(cells(tail[0])[1], r != 1.0)
    tick_cell(cells(tail[1])[1], r == 1.0)
    if r != 1.0:
        sym = f"R{'b' if before else 'a'}＝"
        replace(cells(tail[0])[1], sym, sym + n(r), 1)
    put(cells(tail[2])[1], f"{n(tot)} kWh/yr")
    put(cells(tail[3])[1], f"{n(tot * r)} kWh/yr")


def _measures(f, x):
    d = x.d
    _drop_from(f, f.para("方法2：能源成本評估法"), ("1.2照明系統改善",))
    if x.ck("ac"):
        _ac_table(f.table_with("改善前空調設備耗電量Eb計算"), x, True)
        _ac_table(f.table_with("改善後空調設備耗電量Ea計算"), x, False)
        ac = d["ac"]
        p = f.para("空調改善之減碳量Ck＝γ×(Eb－Ea)＝")
        eb, ea = ac["sb"] * ac["rb"], ac["sa"] * ac["ra"]
        G.after(p, "＝", f"{n(d['gamma'], 3)}×({n(eb)}－{n(ea)})＝{n(sum(c for _, c in x.ck('ac')))} kg-CO2/yr", 1)
    else:
        _none(f, "1.1空調系統改善", "1.2照明系統改善")
        for s in ("方法1：空調簡易評估法", "改善前空調設備耗電量計算表", "改善後空調設備耗電量計算表", "改善後說明及計算：",
                  "(改善後設備現況及計算說明，自行敘述)", "空調改善之減碳量Ck＝γ×(Eb－Ea)＝"):
            p = f.para(s)
            if p is not None:
                p.getparent().remove(p)
        p = f.para("(改善前設備現況及計算說明，自行敘述)")
        replace(p, text(p).strip(), "本案無此項。")
        p = f.para("改善前說明及計算：")
        p.getparent().remove(p)
    if d["light"]:
        t = f.table_with("照明設備規格及營運時間表")
        data = ensure_rows(t, 3, 5, len(d["light"]))
        for tr, r in zip(data, d["light"]):
            lb, _, la = (r["no"] or "").partition("→")          # 「T5 28W×3→LED 平板」拆成改善前／後燈具
            vals = (r["code"], lb.strip() or manual(), n(r["w_b"], 1), str(r["n_b"]), n(r["lb"], 3),
                    la.strip() or ("-" if not r["n_a"] else manual()),       # 改善後拆除：無燈具
                    n(r["w_a"], 1), str(r["n_a"]), n(r["la"], 3), str(r["tl"]), n(r["d"]))
            for c, val in zip(cells(tr), vals):
                put(c, val)
        tot = sum(r["d"] for r in d["light"])
        put(cells(rows(t)[-2])[1], n(tot))
        put(cells(rows(t)[-1])[1], n(d["gamma"] * tot))
    else:
        _none(f, "1.2照明系統改善", "1.3熱水系統改善")
    hw = d["hw"]
    if hw:
        t = f.table_with("改善前單位熱水量碳排標準Chb")
        data = ensure_rows(t, 1, 3, 1)
        for c, val in zip(cells(data[0]), (n(hw["chb"]), n(hw["irb"], 1), n(hw["chb"] * hw["irb"]), n(hw["cha"]),
                                           n(hw["ira"], 1), n(hw["cha"] * hw["ira"]))):
            put(c, val)
        q = (f"{hw['use']} {n(hw['n'], 1)}×{n(RN.QH[hw['use']], 3)}" if hw["use"] in RN.QH else "直接輸入")
        replace(rows(t)[-2], "(依各案選擇自行列式) =", f"{q} = {n(hw['qh'], 1)} m³/yr")
        put(cells(rows(t)[-1])[1], n(sum(c for _, c in x.ck("hw"))))
    else:
        _none(f, "1.3熱水系統改善", "1.4再生能源設備")
    for head, stop, items in (("1.4再生能源設備", "1.5其他建築設施相關減碳技術", x.ck("renew")),
                              ("1.5其他建築設施相關減碳技術", "1.6創新技術", x.ck("other")),
                              ("1.6創新技術", "1.7環境彌補措施", []),
                              ("1.7環境彌補措施", "本案各種節能減碳措施", [])):
        if not items:
            _none(f, head, stop)
            continue
        p = next(e for e in _walk(f.para(head), stop) if text(e).strip() == "(自行敘述)")
        lines = [f"{nm}：{fm}，Ck＝{n(c)} kg-CO2/yr" for nm, c, fm in d["ck"] if (nm, c) in items]
        put(p, lines[0])
        for s in reversed(lines[1:]):
            q = copy.deepcopy(p)
            put(q, s)
            p.addnext(q)


def _walk(start, stop):
    el = start.getnext()
    while el is not None and not text(el).strip().startswith(stop):
        yield el
        el = el.getnext()


def _summary_tables(f, x):
    d = x.d
    t = next(t for t in f.tables if text(rows(t)[0]).startswith("減碳技術編號"))
    data = ensure_rows(t, 1, 5, len(d["ck"]))
    for k, (tr, (nm, c, _)) in enumerate(zip(data, d["ck"]), 1):
        for cc, val in zip(cells(tr), (str(k), nm, n(c))):
            put(cc, val)
    _totals(t, x)
    t = next(t for t in f.tables if text(rows(t)[0]).startswith("i分區j空間名稱EUIijAFIij"))
    data = ensure_rows(t, 1, 5, len(d["spaces"]))
    for tr, (code, a, _, _, eut) in zip(data, d["spaces"]):
        nm = RN.EUI[code][0]
        for c, val in zip(cells(tr), (code, nm, n(eut, 1), n(a), n(a * eut))):
            put(c, val)
    k = 1 + len(data)
    put(cells(rows(t)[k])[1], n(d["s_afi"]))
    put(cells(rows(t)[k + 1])[-1], n(d["s_eui"]))
    put(cells(rows(t)[k + 2])[-1], n(d["eui"], 1))
    # 分級評估表：只留申請案件類型那一張
    keep, drop = ("(局部空間改善案)", "(全建築改善案)") if x.part else ("(全建築改善案)", "(局部空間改善案)")
    p = f.para(drop)
    t_drop = p.getnext()
    while t_drop.tag != qn("w:tbl"):
        t_drop = t_drop.getnext()
    t_drop.getparent().remove(t_drop)
    p.getparent().remove(p)
    p = f.para(keep)
    t = p.getnext()
    while t.tag != qn("w:tbl"):
        t = t.getnext()
    cs = cells(rows(t)[0])
    for c, val in ((1, d["a2"]), (4, d["a3"]), (7, d["beta"])):
        put(cs[c], f"{val:.3f}")
    for k in range(5):
        tick_cell(cells(rows(t)[3])[1 + k], d["grade"] == GL[k])


# ------------------------------------------------------------------ 主程式
def build(path, m, v, rep, info, key="RN2019減碳"):
    f = O.Form(key)
    x = X(rep, info)
    G.front(f, x, af=x.g("總樓地板面積") or None)
    _content(f, x)
    _e1(f, x)
    _f1(f, x)
    _basic(f, x)
    _baseline(f, x)
    _items(f, x)
    _measures(f, x)
    _summary_tables(f, x)
    if not x.case.startswith("新案"):
        G.change_head(f, x)
    G.optional(f, x)
    tidy_breaks(f)
    f.save(path)
    return key
