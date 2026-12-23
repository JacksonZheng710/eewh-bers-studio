"""E-BERSe 評定書：以台灣建築中心官方製作格式填值。

2024 年版：13-18 綠建築標章評定申請書製作格式(2024年E-BERSe版)，官方檔 E-BERSe2024.docx。
2022 年版：13-11 綠建築標章評定申請書製作格式(2022年E-BERSe版)，官方檔 E-BERSe2022.docx（多一張耗能分區表）。
表格列號以官方檔為準。
"""
from __future__ import annotations

import re

from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from eewh_bers.suite.gui import docs as DS
from eewh_bers.suite.gui import official as O
from eewh_bers.suite.gui.official import cell, cells, ensure_rows, fill_place, manual, put, replace, rows, text, tick, tick_cell

GRADES = ["1+", "1", "2", "3", "4", "5", "6", "7"]

# 兩個年份的列號（官方檔為準）
LAYOUT = {
    "E-BERSe2024": dict(manual="建築能效評估手冊", basic="2024",
                        report=dict(basic=5, si=20, grade=24, density=28, eui=34),
                        calc=dict(basic=(17, 6), group=(17, 5), si=18, grade=19, density=20, eui=21)),
    "E-BERSe2022": dict(manual="綠建築評估手冊", basic="2022",
                        report=dict(basic=5, si=17, grade=21, zone=25, scale=32, eui=36),
                        calc=dict(basic=(16, 5), group=None, si=17, grade=18, zones=19, scale=20, eui=21)),
}


def n(x, d=2):
    return DS.num(x, d)


def _g(info, k):
    return (info.get(k) or "").strip()


class V:
    """評定書要填的值（由引擎結果與專案資料整理）。"""

    def __init__(self, m, v, rep, info, key="E-BERSe2024"):
        self.key, self.L = key, LAYOUT[key]
        eb = DS.EB(m, v, rep, info)
        self.eb, self.info, self.rep, self.v = eb, info, rep, v
        self.r, self.inp = eb.r, eb.inp
        s = eb.r.scale
        d1, d2 = s.euig - s.euin, s.euimax - s.euig
        self.thr = [s.euin, s.euin + d1 / 4, s.euin + d1 / 2, s.euin + d1 * 3 / 4, s.euig,
                    s.euig + d2 / 5, s.euig + d2 * 3 / 5, s.euig + d2 * 3 / 5]
        kinds = []
        for b in rep.books or []:
            for p in b.get("parts") or []:
                if p[0] not in kinds:
                    kinds.append(p[0])
        self.ac_type = "＋".join(kinds) if kinds else "-"

    def i(self, k):
        return _g(self.info, k) or manual()

    @property
    def cat(self):
        return _g(self.info, "申請評定類別") or "候選建築能效證書"

    @property
    def label(self):
        return self.cat == "建築能效標示"

    @property
    def name(self):
        return self.i("案名")

    @property
    def entrust(self):
        return _g(self.info, "委任單位名稱")

    @property
    def case(self):
        return _g(self.info, "案件類別") or "新案"


def after(scope, marker, value, nth=0):
    """在 marker 文字後面接上 value（黑字）。"""
    paras = [scope] if scope.tag == qn("w:p") else list(scope.iter(qn("w:p")))
    k = 0
    for p in paras:
        s = text(p)
        i = s.find(marker)
        while i >= 0:
            if k == nth:
                j = i + len(marker)
                O._splice(p, j - 1, j, marker[-1] + value)
                return True
            k += 1
            i = s.find(marker, i + 1)
    return False


# ------------------------------------------------------------------ 前段表單
def _cover(f, x):
    replace(f.para("○○○既有建築"), "○○○既有建築", x.name, 1)
    t = f.tables[0]
    r0 = cells(rows(t)[0])
    tick_cell(r0[1], x.label)
    tick_cell(r0[3], not x.label)
    put(cell(t, 1, 1), x.i("申請人"))
    put(cell(t, 4, 1), "")                              # 評定書編號：評定單位提供
    put(cell(t, 5, 0), DS.roc_date(_g(x.info, "評定日期")))


def _content(f, x):
    t = f.tables[1]
    i, g = x.i, lambda k: _g(x.info, k)  # noqa: E731
    put(cell(t, 0, 2), i("申請人")); put(cell(t, 0, 4), i("統一編號"))
    put(cell(t, 1, 2), i("負責人")); put(cell(t, 1, 4), i("申請人電話"))
    put(cell(t, 2, 2), i("申請人住址")); put(cell(t, 3, 2), i("通訊處"))
    put(cell(t, 4, 2), i("建築師／技師")); put(cell(t, 4, 4), i("開業證書字號"))
    put(cell(t, 5, 2), i("事務所名稱")); put(cell(t, 5, 4), i("事務所電話"))
    put(cell(t, 6, 2), i("事務所住址"))
    if x.entrust:
        put(cell(t, 7, 2), i("委任技師")); put(cell(t, 7, 4), i("委任開業證書字號"))
        put(cell(t, 8, 2), x.entrust); put(cell(t, 8, 4), i("委任電話"))
        put(cell(t, 9, 2), i("委任住址"))
    put(cell(t, 10, 2), x.name)
    for r_, k in ((11, "所屬行政區"), (12, "地號"), (13, "地址"), (14, "地址"), (15, "建築物概要"), (16, "建築執照字號")):
        put(cell(t, r_, 2), i(k))
    put(cell(t, 17, 2), i("土地使用分區"))
    cls = g("建築物類別")
    tick(cell(t, 17, 4), "公有", "公有" in cls)
    tick(cell(t, 17, 5), "民間", "民間" in cls)
    replace(cell(t, 17, 4), "_", "")
    put(cell(t, 18, 2), i("基地面積"))
    tick(cell(t, 18, 5), "全區檢討")
    put(cell(t, 19, 2), "")
    put(cell(t, 22, 3), i("總樓地板面積"))
    part = "局部" in g("申請範圍")
    tick(cell(t, 25, 2), "全建築評估", not part)
    tick(cell(t, 25, 4), "局部空間評估", part)
    put(cell(t, 26, 2), g("受法規要求"))
    tick(cell(t, 27, 2), "建築能效標示", x.label)
    tick(cell(t, 27, 3), "候選建築能效證書", not x.label)
    tick(rows(t)[28], x.case[:2])
    replace(rows(t)[28], "_", "")
    tick(rows(t)[29], x.L["manual"])
    replace(rows(t)[27], "_", "")
    tick(rows(t)[30], "E-BERSe")
    _grade_ticks(t, 31, x.eb.grade)
    for r_ in (31, 32, 33):
        replace(rows(t)[r_], "_", "")


def _grade_ticks(t, r_from, g):
    if g == "1+":
        tick(rows(t)[r_from + 1], "第1+級")
    else:
        tick(rows(t)[r_from], f"第{g}級")


def _apply(f, x):
    t = f.table_after("申請評定類別")
    tick_cell(cell(t, 0, 1), x.label)
    tick_cell(cell(t, 1, 1), not x.label)
    t = f.table_with("案件編號")
    put(cell(t, 1, 1), x.name)
    put(cell(t, 2, 1), x.i("申請人"))
    put(cell(t, 3, 1), x.i("事務所名稱"))
    put(cell(t, 4, 1), x.i("聯絡人")); put(cell(t, 4, 3), x.i("事務所電話")); put(cell(t, 4, 5), x.i("傳真"))
    put(cell(t, 5, 1), x.i("事務所住址"))
    put(cell(t, 6, 1), x.i("E-mail"))
    after(f.para("申請人："), "申請人：", x.i("申請人"))


# ------------------------------------------------------------------ 評定報告總表／計算書
def _basic(t, x, first):
    """first＝「總樓地板面積」那一列；2024 版 14 列、2022 版 11 列兩欄數值（官方順序）。"""
    eb, r, inp = x.eb, x.r, x.inp
    hw = eb.hw
    hv = lambda val, d=2: n(val, d) if hw else "-"  # noqa: E731
    b = r.base
    af = _g(x.info, "總樓地板面積") or n(inp.afu, 2)
    head = [(af, n(b.ur, 2)), (n(inp.afu, 2), n(inp.beta1, 3))]
    if x.L["basic"] == "2024":
        head += [(x.ac_type, n(b.aeui, 2)), (n(b.leui, 2), n(b.eeui, 2)),
                 (n(r.hpeui, 2) if r.hpeui else "-", n(r.eteui, 2) if r.eteui else "-")]
    pairs = head + [
        (n(eb.acf, 2) if eb.acf else "-", n(eb.ef, 2) if eb.ef else "-"),
        (n(eb.usrt, 1) if eb.usrt else "-", n(eb.cfe, 2) if eb.cfe else "-"),
        (n(eb.eev, 2), n(r.es, 2)),
        (n(inp.eac, 3), n(eb.a, 2)),
        (n(inp.el, 3), n(eb.bw, 2)),
        (n(inp.ge, 2) if getattr(inp, "ge", 0) else "-", hv(eb.c)),
        (hv(inp.hpc, 1), n(eb.apc, 1) if eb.apc else "-"),
        (hv(inp.ehwe), "-"),
        ("-", "-"),
    ]
    for k, (a, b_) in enumerate(pairs):
        cs = cells(rows(t)[first + k])
        fill_place(cs[1], a)
        fill_place(cs[3], b_)
    tick(rows(t)[0], "一般非住宅建築", not hw)
    tick(rows(t)[0], "內含中央熱水系統非住宅建築", hw)
    for c in cells(rows(t)[1])[1:]:
        put(c, manual("（請貼建築外觀照片）"))
    for k, key in ((2, "案名"), (3, "地址"), (4, "建築物概要")):
        fill_place(cell(t, k, 1), x.i(key))


def _si(t, x, r_si, col=2):
    hw = x.eb.hw
    fill_place(cell(t, r_si, col), n(x.r.index, 2))
    tick(cell(t, r_si, 1), "一般非住宅建築", not hw)
    tick(cell(t, r_si + 1, 1), "內含中央熱水系統非住宅建築", hw)
    fill_place(cell(t, r_si + 2, col), n(x.r.score, 1))


def _scale(t, x, first):
    s = x.r.scale
    for k, val in enumerate((s.euin, s.euig, s.euimax)):
        fill_place(cell(t, first + k, 2), n(val, 2))


def _zone_sums(t, x, first):
    """2022：AFu、AEUI、LEUI、EEUI（面積加權）、HtEUI、HpEUI。"""
    r, b = x.r, x.r.base
    vals = [n(x.eb.afz or x.inp.afu, 2), n(b.aeui, 2), n(b.leui, 2), n(b.eeui, 2),
            n(r.eteui, 2) if r.eteui else "-", n(r.hpeui, 2) if r.hpeui else "-"]
    for k, val in enumerate(vals):
        fill_place(cell(t, first + k, 2), val)


def _zones(t, x):
    """2022 計算書耗能分區表：分區列由第 2 列起（官方 4 列，依分區數增減）。"""
    zs = x.eb.zones
    trs = ensure_rows(t, 2, 4, max(1, len(zs)))
    for tr, (code, a, ae, le, ee) in zip(trs, zs):
        cs = cells(tr)
        for c, val in zip(cs, (code or "-", n(a, 2), n(ae, 2), n(le, 2), n(ee, 2))):
            put(c, val)
    _zone_sums(t, x, 2 + len(trs))


def _density(t, x, first):
    r = x.r
    vals = [n(r.eteui, 2) if r.eteui else "-", n(r.hpeui, 2) if r.hpeui else "-",
            n(r.scale.euin, 2), n(r.scale.euig, 2), n(r.scale.euimax, 2)]
    for k, val in enumerate(vals):
        fill_place(cell(t, first + k, 2), val)


def _eui(t, x, r_eui):
    fill_place(cell(t, r_eui, 2), n(x.r.eui_star, 2))
    fill_place(cell(t, r_eui + 2, 2), n(x.r.cei_star, 2))
    fill_place(cell(t, r_eui + 3, 2), n(x.r.teui, 2))


def _report(f, x):
    t, L = f.tables[4], x.L["report"]
    _basic(t, x, L["basic"])
    _si(t, x, L["si"])
    _grade_ticks(t, L["grade"], x.eb.grade)
    if "zone" in L:
        _zone_sums(t, x, L["zone"])
        _scale(t, x, L["scale"])
    else:
        _density(t, x, L["density"])
    _eui(t, x, L["eui"])


def _d1(t, x):
    for k, g in enumerate(GRADES):
        cs = cells(rows(t)[1 + k])
        tick_cell(cs[0], x.eb.grade == g)
        val = f"{x.thr[k] + 1e-9:.1f}"
        if re.search(r"[○_＿]", text(cs[-1])):
            fill_place(cs[-1], val)
        else:                                            # 2022 版沒有佔位：接在「=」後面
            after(cs[-1], "=", val, text(cs[-1]).count("=") - 1)


def _contacts(f, x):
    t = f.table_with("E-mail信箱")
    put(cell(t, 0, 1), x.name)
    for r_, k in ((1, "申請人"), (2, "統一編號"), (3, "負責人"), (4, "承辦人"), (5, "申請人住址"), (6, "通訊處"),
                  (7, "申請人電話"), (8, "申請人傳真"), (9, "申請人E-mail"),
                  (10, "事務所名稱"), (11, "開業證書字號"), (12, "建築師／技師"), (13, "聯絡人"), (14, "事務所住址"),
                  (15, "事務所電話"), (16, "傳真"), (17, "E-mail")):
        put(cells(rows(t)[r_])[-1], x.i(k))


def _names(f, x):
    """切結書／授權書的《》佔位與勾選。"""
    body = f.body
    replace(body, "《申請單位名稱》", x.i("申請人"))
    replace(body, "《建築物名稱》", x.name)
    replace(body, "《設計單位名稱》", x.i("事務所名稱"))
    if x.entrust:
        replace(body, "《委任單位名稱》", x.entrust)
    law = _g(x.info, "受法規要求")
    for t in f.tables:
        for tr in rows(t):
            cs = cells(tr)
            labels = [text(c).strip() for c in cs]
            if "建照號碼" in labels and "使照號碼" in labels:
                put(cs[labels.index("建照號碼") + 1], x.i("建築執照字號"))
                put(cs[labels.index("使照號碼") + 1], x.i("使用執照字號"))
            elif labels and labels[0] == "能效類別":
                tick_cell(cs[1], x.label)
                tick_cell(cs[3], not x.label)
            elif labels and labels[0] == "受法規要求申請綠建築" and law:
                tick_cell(cs[1], law.startswith(("是", "有")))
                tick_cell(cs[3], law.startswith(("否", "無")))


def _reply(f, x):
    t = f.table_with("修正辦理情形")
    replace(rows(t)[0], "○○○既有建築", x.name)


def _change(f, x):
    """G-1 變更差異概要說明表：本次設計值由計算結果帶入，原設計值人工填寫。"""
    t = f.table_with("變更差異說明")
    replace(rows(t)[0], "○○○既有建築", x.name)
    replace(rows(t)[1], "_", "")
    after(rows(t)[1], "建物概要：", x.i("建築物概要"))
    tick_cell(cell(t, 4, 0))
    if x.key == "E-BERSe2022":                       # 2022 版只有一列（既有建築類）
        fill_place(cell(t, 4, 3), n(x.r.score, 1))
        return
    for r_, val in ((4, n(x.eb.eev, 2)), (6, n(x.inp.eac, 3)), (8, n(x.inp.el, 3)), (10, n(x.r.score, 1))):
        fill_place(cell(t, r_, 4), val)


def _calc(f, x):
    L, T = x.L["calc"], f.tables
    ti, first = L["basic"]
    _basic(T[ti], x, first)
    if L["group"]:
        fill_place(cell(T[L["group"][0]], L["group"][1], 1), x.inp.group or "-")
    _si(T[L["si"]], x, 1)
    fill_place(cell(T[L["grade"]], 0, 1), x.eb.grade)
    if "zones" in L:
        _zones(T[L["zones"]], x)
        _scale(T[L["scale"]], x, 1)
    else:
        _density(T[L["density"]], x, 1)
    _eui(T[L["eui"]], x, 1)


# ------------------------------------------------------------------ 附表（表2、表4、表6）
def _t2(t, c):
    """表2 現場查驗表：主機、水泵、冷卻水塔、送風、ACP（由下往上補列，列號才不會亂）。"""
    towers, pumps, units = c["towers"], c["pumps"], [u for u, _ in c["units"]]
    for tr, w in zip(ensure_rows(t, 16, 2, max(2, len(towers))), towers):
        cs = cells(tr)
        put(cs[2], f"{w.no} 冷卻水塔".strip()); put(cs[3], n(w.kw, 2)); put(cs[4], str(w.count))
        put(cs[5], n(w.kw * w.count, 2))
    for tr, p in zip(ensure_rows(t, 11, 4, max(4, len(pumps))), pumps):
        cs = cells(tr)
        put(cs[2], f"{p.no} {p.use}".strip()); put(cs[3], n(p.kw, 2)); put(cs[4], str(p.count))
        put(cs[5], n(p.kw * p.count, 2))
    for tr, u in zip(ensure_rows(t, 5, 4, max(4, len(units))), units):
        cs = cells(tr)
        put(cs[2], f"{u.no} {u.kind}".strip()); put(cs[3], n(u.rt, 1)); put(cs[4], n(u.kw, 2))
        put(cs[5], str(u.count)); put(cs[6], n(u.rt * u.count, 1)); put(cs[7], n(u.kw * u.count, 2))
    e1 = max(0, len(units) - 4)
    e2 = e1 + max(0, len(pumps) - 4)
    e3 = e2 + max(0, len(towers) - 2)
    fill_place(cell(t, 9 + e1, 3), n(c["ps"], 2))
    fill_place(cell(t, 15 + e2, 3), n(c["pp"], 2))
    fill_place(cell(t, 18 + e3, 3), n(c["pt"], 2))
    if c["fans"]:
        put(cell(t, 23 + e3, 2), "V")
        put(cell(t, 23 + e3, 4), "100")
    fill_place(cell(t, 25 + e3, 3), n(c["pf"], 2))
    fill_place(cell(t, 26 + e3, 2), n(c["acp"], 2))


def _t4(t, c, area):
    hsc = c.get("hsc")
    vals = [
        (1, "AFc1=", n(area, 2) if area else manual()),
        (2, "ΣHCi=", n(c["hc"], 1)),
        (3, "AFc1/ΣHCi=", n(area / c["hc"], 2) if area and c["hc"] else manual()),
        (4, "HSC=ACsc/Acs=", f"{hsc['hsc']:.3f}" if hsc else "-"),
        (5, "Σ(HCi×COPi×HTi)=", f"{c['rs']:.3f}"),
        (6, "Σ(PFci) *=", f"{c['rf']:.3f}"),
        (7, "Σ(PPci)=", f"{c['rp']:.3f}"),
        (8, "Ps=", n(c["ps"], 2)), (9, "Pf=", n(c["pf"], 2)), (10, "Pp=", n(c["pp"], 2)), (11, "Pt=", n(c["pt"], 2)),
        (12, "=", f"{c['prs']:.3f}"), (13, "=", f"{c['prf']:.3f}"), (14, "=", f"{c['prp']:.3f}"),
        (15, "=", f"{c['prt']:.3f}"),
        (16, "ri=", f"{c['r_sum']:.3f}"),
        (17, "R=", f"{c['r_sum']:.3f}；EAC1={c['eac']:.3f}"),
    ]
    for r_, mk, val in vals:
        tc = cell(t, r_, 1)
        if mk == "=":                                    # 設計功率比：接在最後一個「=」後（2022／2024 空白不同）
            after(tc, "=", val, text(tc).count("=") - 1)
        else:
            after(tc, mk, val)


def _t6(f, t, ind):
    replace(f.para("表6 個別空調設備"), "○○", n(ind["area"], 2) if ind.get("area") else manual("○○"), 1)
    units = ind["units"]
    trs = ensure_rows(t, 3, 5, max(5, len(units)))
    for k, (tr, (u, grade)) in enumerate(zip(trs, units)):
        cs = cells(tr)
        put(cs[0], str(k + 1))
        put(cs[1], u.name)
        put(cs[3], str(u.count))
        put(cs[5], str(u.year) if u.year else manual("○"))
        put(cs[6], u.grade_src)
        put(cs[7], "V" if getattr(u, "poor_rej", False) else "")      # 戶外機散熱不良
        put(cs[8], "")
        put(cs[9], f"{grade}級")
    for tr in trs[len(units):]:
        for c in cells(tr)[1:10]:
            put(c, "")
    ratios = ind["ratios"]
    for k, tr in enumerate(trs[:5]):
        cs = cells(tr)
        cnt = sum(u.count for u, gg in units if gg == k + 1)
        put(cs[11], str(cnt))
        put(cs[12], f"{ratios.get(k + 1, 0):.2f}")
    cs = cells(rows(t)[3 + len(trs)])
    put(cs[-2], str(sum(u.count for u, _ in units)))
    put(cs[-1], f"{sum(ratios.values()):.2f}")
    fill_place(cell(t, 4 + len(trs), 1), "1.2" if "INAC" in ind["formula"] else "1.0")
    fill_place(cell(t, 5 + len(trs), 0), f"EAC2={ind['formula']}={ind['eac']:.3f}")


def _attachments(f, x):
    books = x.rep.books or []
    central = [b for b in books if b.get("central")]
    indiv = [b for b in books if b.get("indiv")]
    small = [b for b in books if b.get("small")]
    keep = {"表1": False, "表2": bool(central), "表3": False, "表 4": bool(central), "表5": bool(small),
            "表6": bool(indiv), "表10": False}
    if central:
        _t2(f.table_after("表2建築平面圖"), central[0]["central"])
        _t4(f.table_after("EAC 計算評定表單"), central[0]["central"], central[0].get("c_area"))
    if indiv:
        _t6(f, f.table_after("表6 個別空調設備"), indiv[0]["indiv"])
    for k, on in keep.items():
        if not on:
            drop_block(f, next(p for p in f.body if p.tag == qn("w:p") and text(p).startswith(k)))
    tidy_breaks(f)


# ------------------------------------------------------------------ 刪除不需要的頁
def _is_sect(el):
    return el.tag == qn("w:p") and el.find(qn("w:pPr") + "/" + qn("w:sectPr")) is not None


def _is_pb(el):
    return (el.tag == qn("w:p") and not text(el).strip() and not _is_sect(el)
            and any(b.get(qn("w:type")) == "page" for b in el.iter(qn("w:br"))))


def _starts_page(el):
    """段落本身就從新頁開始（段前分頁，或文字前有分頁符號）。"""
    if el.tag != qn("w:p"):
        return False
    if el.find(qn("w:pPr") + "/" + qn("w:pageBreakBefore")) is not None:
        return True
    for x in el.iter(qn("w:br"), qn("w:t")):
        if x.tag == qn("w:t") and (x.text or "").strip():
            return False
        if x.tag == qn("w:br") and x.get(qn("w:type")) == "page":
            return True
    return False


def _is_blank(el):
    if el.tag in (qn("w:bookmarkEnd"), qn("w:bookmarkStart")):
        return True
    return (el.tag == qn("w:p") and not text(el).strip() and not _is_pb(el) and not _is_sect(el)
            and not list(el.iter(qn("w:drawing"))))


def drop_section(f, el):
    """刪除 el 所在的整個分節（含結尾分節段落；頁面設定屬於該節，一起刪掉不影響其他節）。"""
    els = list(f.body)
    i = els.index(el)
    s = i
    while s > 0 and not _is_sect(els[s - 1]):
        s -= 1
    e = i
    while e < len(els) - 1 and not _is_sect(els[e]):
        e += 1
    for y in els[s:e + 1]:
        f.body.remove(y)


def drop_block(f, title_el):
    """刪除標題段落 title_el 起、到下一個換頁／分節／標題之前的元素。"""
    els = list(f.body)
    i = els.index(title_el)
    j = i + 1
    while j < len(els):
        el = els[j]
        if _is_pb(el) or _is_sect(el) or el.tag == qn("w:sectPr"):
            break
        if el.tag == qn("w:p") and text(el).strip():
            break
        j += 1
    for y in els[i:j]:
        f.body.remove(y)


def tidy_breaks(f):
    """換頁段落後面沒有內容（緊接換頁、分節或文件結尾）就刪掉，避免空白頁。"""
    while True:
        els = list(f.body)
        hit = None
        for k, el in enumerate(els):
            if _is_pb(el):
                nxt = next((y for y in els[k + 1:] if not _is_blank(y)), None)
                if nxt is None or _is_pb(nxt) or _is_sect(nxt) or nxt.tag == qn("w:sectPr") or _starts_page(nxt):
                    hit = el
                    break
        if hit is None:
            break
        f.body.remove(hit)
    # 換頁前的空白段落：表格剛好排滿一頁時會被擠到下一頁，變成空白頁
    for el in [e for e in f.body if _is_pb(e)]:
        prev = el.getprevious()
        while prev is not None and prev.tag == qn("w:p") and _is_blank(prev):
            nxt = prev.getprevious()
            f.body.remove(prev)
            prev = nxt
    # 換頁段落／標題內的分頁符號改成標題「段前分頁」：前面的表格剛好排滿一頁時，Word 不會多出空白頁
    for el in [e for e in f.body if _is_pb(e)]:
        nxt = el.getnext()
        while nxt is not None and _is_blank(nxt) and nxt.tag == qn("w:p"):
            nxt = nxt.getnext()
        if nxt is not None and nxt.tag == qn("w:p") and not _is_sect(nxt) and text(nxt).strip():
            for y in list(_between(el, nxt)):
                f.body.remove(y)
            f.body.remove(el)
            _page_before(nxt)
    for el in [e for e in f.body if e.tag == qn("w:p") and text(e).strip() and _starts_page(e)]:
        _page_before(el)
    # 段前分頁的標題前面不留空白段落（否則空白段落被擠到新頁，標題再換一頁＝空白頁）
    for el in [e for e in f.body if e.tag == qn("w:p") and e.find(qn("w:pPr") + "/" + qn("w:pageBreakBefore")) is not None]:
        prev = el.getprevious()
        while prev is not None and prev.tag == qn("w:p") and _is_blank(prev) and not list(prev.iter(qn("w:bookmarkStart"))):
            nxt = prev.getprevious()
            f.body.remove(prev)
            prev = nxt


def _between(a, b):
    x = a.getnext()
    while x is not None and x is not b:
        yield x
        x = x.getnext()


def _page_before(p):
    """段落改為「段前分頁」，並移除文字前的分頁符號。"""
    for x in list(p.iter(qn("w:br"), qn("w:t"))):
        if x.tag == qn("w:t") and (x.text or "").strip():
            break
        if x.tag == qn("w:br") and x.get(qn("w:type")) == "page":
            x.getparent().remove(x)
    ppr = p.find(qn("w:pPr"))
    if ppr is None:
        ppr = OxmlElement("w:pPr")
        p.insert(0, ppr)
    if ppr.find(qn("w:pageBreakBefore")) is None:
        pb = OxmlElement("w:pageBreakBefore")
        # pPr 子元素順序：pStyle、keepNext、keepLines、pageBreakBefore…
        after_ = [c for c in ppr if c.tag in (qn("w:pStyle"), qn("w:keepNext"), qn("w:keepLines"))]
        (after_[-1].addnext(pb) if after_ else ppr.insert(0, pb))


def drop_toc_line(f, contains):
    for p in [p for p in f.body if p.tag == qn("w:p") and contains in text(p) and "…" in text(p)]:
        f.body.remove(p)


def _optional(f, x):
    """沒有委任人：刪申請人委任切結書、委任人切結書、委任人授權書；新案：刪變更差異表與原證書影本。"""
    if not x.entrust:
        drop_section(f, f.heading("申請人委任切結書"))
        title = f.heading("委任人切結書")
        els = list(f.body)
        i = els.index(title)
        drop = [els[i], els[i + 1]] + ([els[i - 1]] if _is_blank(els[i - 1]) else [])
        for y in drop:
            f.body.remove(y)
        drop_section(f, next(t for t in f.tables if "委任人" in text(t) and "受法規要求申請綠建築" in text(t)))
    if x.case.startswith("新案"):
        drop_section(f, f.heading("變更差異概要說明表"))
        old = f.heading("原候選建築能效證書影本")
        drop_section(f, old if old is not None else f.heading("原證書影本"))
        drop_toc_line(f, "變更差異概要說明表")
        drop_toc_line(f, "原候選")


# ------------------------------------------------------------------ 主程式
def build(path, m, v, rep, info, key="E-BERSe2024"):
    f = O.Form(key)
    x = V(m, v, rep, info, key)
    _cover(f, x)
    _content(f, x)
    _apply(f, x)
    _report(f, x)
    for t in [t for t in f.tables if "等級標示" in text(rows(t)[0])]:      # D-1（前段＋計算書）
        _d1(t, x)
    _contacts(f, x)
    _names(f, x)
    _reply(f, x)
    if not x.case.startswith("新案"):
        _change(f, x)
    _calc(f, x)
    _attachments(f, x)
    _optional(f, x)
    f.save(path)
    return key
