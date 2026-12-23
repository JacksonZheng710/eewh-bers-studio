"""EEWH-RN 性能效益評估法評定書（日常節能依基本型 BC）：填官方製作格式
  2019版-舊建築改善類(EEWH-RN)-(2019基本型)-性能效益評估  → RN2019性能BC.docx
  2015版-舊建築改善類(EEWH-RN)-(2015基本型)-性能效益評估  → RN2015性能2015BC.docx

軟體只計算日常節能（EEV、EAC、EL → RS41～RS43），其他指標得分以合計輸入：
表B 只填日常節能列、ΣRS、ΔRSr 與分級；其他指標評估表由申請人另填。
2019 住宿類官方格式（RN2019性能RS）的日常節能是 RS41～RS46 住宿類公式，與軟體 BC 算法不同，不套用。
"""
from __future__ import annotations

from docx.oxml.ns import qn

from eewh_bers.suite.gui import off_green as G
from eewh_bers.suite.gui import official as O
from eewh_bers.suite.gui.off_bersn import PH
from eewh_bers.suite.gui.off_eberse import tidy_breaks
from eewh_bers.suite.gui.off_rn19 import GL, TH, grade_rows
from eewh_bers.suite.gui.official import cell, cells, fill_place, manual, put, replace, rows, text, tick, tick_cell


def n(x, d=2):
    return G.num(x, d)


class X(G.Ctx):
    def __init__(self, rep, info, ed):
        self.d = rep.data["rn_perf"]
        self.ed = ed                                     # "2019"／"2015"
        super().__init__(info, None, new_build=False, energy=True)

    @property
    def part(self):
        return self.d["scope"].startswith("局部")

    def rs(self, side, k):
        """k：1～3 → RS41～RS43。"""
        return self.d[side]["rs"][k - 1]


# ------------------------------------------------------------------ 前段
def _content(f, x):
    for tr in rows(f.tables[1]):
        ls = G._labels(tr)
        if "申請範圍" in ls:
            tick(tr, "局部室內空間" if x.part else "全棟申請")
        if "綠建築等級" in ls and x.green:
            tick(tr, x.d["grade"])


def _e1(f, x):
    """評估申請表。2019：第 2 列申請項目、第 3 列案件類型；2015：第 0 列申請項目，只受理全建築改善。"""
    t = f.table_with("申請案件是否有")
    r = {"2019": dict(name=0, bad=(5, 6, 7, 8), rs=(10, 3), cr=(11, 3), who=12, docs=18, sign=22),
         "2015": dict(name=1, bad=(4, 5, 6), rs=(8, 4), cr=(9, 4), who=10, docs=16, sign=20)}[x.ed]
    k0 = r["name"]
    replace(rows(t)[k0 + 1], "○○○", "")
    G.after(rows(t)[k0 + 1], "建物概要：", x.i("建築物概要"))
    if x.ed == "2019":
        tick_cell(cell(t, 2, 1), x.cat == "綠建築標章")
        tick_cell(cell(t, 2, 2), x.candidate)
        tick_cell(cell(t, 3, 1), not x.part)
        tick_cell(cell(t, 3, 2), x.part)
    else:
        tick(cell(t, 0, 1), "", x.cat == "綠建築標章")
        tick(cell(t, 0, 2), "", x.candidate)
        tick_cell(cell(t, 8, 1))
        tick_cell(cell(t, 9, 1), False)
    for k in r["bad"]:                                   # 不接受申請的情況：照實由申請人勾
        tick_cell(cell(t, k, 1), False)
    put(cell(t, *r["rs"]), f"{x.d['d'] * 100:.2f}")
    put(cell(t, *r["cr"]), "-")
    for k, key in enumerate(("申請人", "聯絡人", "事務所電話", "地址"), r["who"]):
        put(cell(t, k, 2), x.i(key))
    k = r["docs"]
    tick_cell(cell(t, k, 2))                             # 表B 由軟體產生；其他文件由申請人確認
    for j in (k + 1, k + 2, k + 3):
        tick_cell(cell(t, j, 2), False)
    for j in (k, k + 1):
        tick_cell(cell(t, j, 4), False)
    replace(rows(t)[r["sign"]], "○", "")                 # 申請單位、簽章後的佔位
    G.after(rows(t)[r["sign"]], "申請單位：", x.i("申請人"))


def _table_b(f, x):
    """表B EEWH 性能效益評估總表＋分級修正係數計算表。"""
    d = x.d
    t = f.table_with("改善前設計值與得分")
    replace(rows(t)[1], "○", "")
    G.after(rows(t)[1], "建物概要：", x.i("建築物概要"))
    s = next(nt for nt in t.iter(qn("w:tbl")) if nt is not t and text(rows(nt)[0]).startswith("大指標"))
    for r, (key, k) in ((7, ("eev", 1)), (9, ("eac", 2)), (11, ("el", 3))):
        for c, side in ((4, "b"), (6, "a")):
            val = d[side][key]
            fill_place(cell(s, r, c), n(val, 3) if val is not None else "-")
            fill_place(cell(s, r + 1, c), n(x.rs(side, k)))
    fill_place(cell(s, 23, 2), n(d["rsb"]))
    fill_place(cell(s, 23, 4), n(d["rsa"]))
    rsc, drs = d["mx"] - d["rsb"], d["rsa"] - d["rsb"]
    for r, vals in ((25, (None, n(70 - d["mx"]), n(d["mx"]))), (26, (n(d["mx"]), n(d["rsb"]), n(rsc))),
                    (27, (n(d["rsa"]), n(d["rsb"]), n(drs))), (28, (n(drs), n(rsc), f"{d['d'] * 100:.2f}"))):
        for c, val in zip((1, 3, 5), vals):
            if val is not None:
                fill_place(cell(s, r, c), val)
    g = next(nt for nt in t.iter(qn("w:tbl")) if nt is not t and text(rows(nt)[0]).startswith("α1="))
    cs = cells(rows(g)[0])
    for c, val in ((1, d["a1"]), (4, d["a2"]), (7, d["beta"])):
        fill_place(cs[c], f"{val:.3f}")
    if x.ed == "2019":
        grade_rows(g, 3, d, "全建築改善案", 0, "ΔRSr")
        grade_rows(g, 3, d, "局部空間改善案", 4, "ΔRSr")
        for k in range(5):                               # 官方格式局部欄誤植全建築門檻；依手冊表2.8、表B-1 改為 18～55β%
            tc = cell(g, 3 + k, 6)
            for a, b in zip(TH["全建築改善案"][::-1], TH["局部空間改善案"][::-1]):
                replace(tc, f"{a}β%", f"{b}β%")
    else:                                                # 2015：橫式一列，只有全建築改善門檻
        th, b = TH["全建築改善案"], d["beta"]
        for k in range(5):
            val = f"{th[k] * b:.2f}%≦ΔRSr" + (f"<{th[k + 1] * b:.2f}%" if k < 4 else "")
            put(cell(g, 3, k + 1), val)
            tick_cell(cell(g, 4, k + 1), d["grade"] == GL[k])

    t = f.table_with("α1=1-0.02×（RSb-10.00）")
    for k, val in enumerate((n(d["rsb"]), n(d["afi"]), f"{d['a1']:.3f}", f"{d['a2']:.3f}")):
        fill_place(cell(t, k, 2), val)


# ------------------------------------------------------------------ 日常節能指標評估表（改善前／後）
def _fill_all(t, marker, value):
    """每個含 marker 的段落都填（官方表在「二、評估項目」與「三、得分率」重複同一式）。"""
    for p in [p for p in t.iter(qn("w:p")) if marker in text(p)]:
        s = text(p)
        i = s.index(marker) + len(marker)
        m = PH.match(s, i) or PH.match(s, i + 1)          # 「= _」：佔位前可能有一個空格
        if m:
            O._splice(p, m.start(), m.end(), value)
        else:                                            # 「=，(0.0≦…」：沒有佔位，直接接在等號後
            O._splice(p, i, i, value)
        jc = p.find(qn("w:pPr") + "/" + qn("w:jc"))
        if jc is not None and jc.get(qn("w:val")) == "both":   # 填值後換行，左右對齊會把「改 善 前」拉開
            jc.set(qn("w:val"), "left")


def _ok(t, marker, ok):
    """marker 段落之後的「□合格」「□不合格」兩段擇一勾選。"""
    ps = list(t.iter(qn("w:p")))
    k = next(i for i, p in enumerate(ps) if marker in text(p))
    pair = [p for p in ps[k + 1:k + 4] if text(p).strip() in ("□合格", "□不合格")][:2]
    if len(pair) == 2:
        tick(pair[0 if ok else 1], "")


def _energy19(t, x, side):
    d = x.d[side]
    pre, s = ("改善前", "b") if side == "b" else ("改善後", "a")
    rs = [n(x.rs(side, k)) for k in (1, 2, 3)]
    for mk, val in (("EEV＝(EVc-EV)/(EVc-EVmin)=", n(d["eev"], 3)), ("EL=IER×IDR×(1.0-β2-δ1-δ2)=", n(d["el"], 3)),
                    (f"{pre}RS41{s} =11.3×EEV =", rs[0]), (f"{pre}RS41{s}=11.3×EEV =", rs[0]),
                    ("(ΣRS42i×Afci)÷(ΣAfci)=", rs[1]), ("14.0×(1.0-EL)=", rs[2])):
        _fill_all(t, mk, val)
    for q in t.iter(qn("w:p")):                          # 官方範本殘留的範例值，不是本案計算結果
        if f"RS42{s}”=36.0" in text(q):
            replace(q, "】=1.50", "】=" + manual(), 1)
    _ok(t, "EEV＝(EVc-EV)/(EVc-EVmin)=", d["eev"] >= 0.2)
    _ok(t, "EL=IER×IDR×(1.0-β2-δ1-δ2)=", d["el"] <= 1.0)


def _energy15(t, x, side):
    d = x.d[side]
    rs = [n(x.rs(side, k)) for k in (1, 2, 3)]
    for q in t.iter(qn("w:p")):
        if side == "a" and "改善前RS4" in text(q):       # 官方格式改善後表誤植「改善前」
            replace(q, "改善前", "改善後", 1)
        if "外殼節能效率EEV=EV/EVc=" in text(q):
            replace(q, "=_≦EEVc", f"={n(d['eev'], 3)}≦EEVc", 1)
    for mk, val in (("EL=IER×IDR×(1.0-β1-β2-β4)=", n(d["el"], 3)), ("a×【(0.80-EEV)/0.80】+2.0=", rs[0]),
                    ("÷(Afc’+Afc”)=", rs[1]), ("9.00×【(0.80-EL)/0.80】+1.5=", rs[2])):
        _fill_all(t, mk, val)
    _ok(t, "外殼節能效率EEV=EV/EVc=", d["eev"] <= 0.8)
    _ok(t, "EL=IER×IDR×(1.0-β1-β2-β4)=", d["el"] <= 0.8)


# ------------------------------------------------------------------ 主程式
def build(path, m, v, rep, info, key):
    f = O.Form(key)
    x = X(rep, info, key[2:6])
    G.front(f, x, af=x.g("總樓地板面積") or None)
    _content(f, x)
    _e1(f, x)
    _table_b(f, x)
    for side, pre in (("b", "改善前"), ("a", "改善後")):
        t = f.table_with(f"日常節能指標評估表–基本型（{x.ed}年版）{pre}")
        (_energy19 if x.ed == "2019" else _energy15)(t, x, side)
    if not x.case.startswith("新案"):
        G.change_head(f, x)
    G.optional(f, x)
    G.energy_only(f)                                   # 評定書只留日常節能
    tidy_breaks(f)
    f.save(path)
    return key
