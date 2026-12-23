"""2022 BERSn（分區制）評定書：填官方製作格式
  13-8 綠建築標章評定申請書製作格式(2023年BC版)+(2022年BERSn版)  → BC2023+BERSn2022.docx（2023 BC 建築能效評估法）
  13-7 綠建築標章評定申請書製作格式(2019年BC版)+(2022年BERSn版)  → BC2019+BERSn2022.docx（2022 BERSn 新建建築）
兩份的 BERSn 表格相同；2023 版另有 RS4＝32(SCOREEE−50)/40 換算，2019 版只判定能效等級。
軟體 2022 BERSn 無再生能源優惠輸入：再生能源一節刪除（官方註明無申請者免填）。
"""
from __future__ import annotations

from docx.oxml.ns import qn

from eewh_bers.suite.gui import off_green as G
from eewh_bers.suite.gui import official as O
from eewh_bers.suite.gui.off_berse import GRADES, _drop_from
from eewh_bers.suite.gui.off_bersn import fill_mark, rs4_2023bc
from eewh_bers.suite.gui.off_eberse import tidy_breaks
from eewh_bers.suite.gui.official import cell, cells, ensure_rows, fill_place, put, replace, rows, text, tick, tick_cell


def n(x, d=2):
    return G.num(x, d)


class X(G.Ctx):
    def __init__(self, rep, info, bc23):
        d = rep.data["bersn22"]
        self.v, self.r, self.zones, self.ur = d["v"], d["r"], d["zones"], d["ur"]
        self.bc23 = bc23
        self.gamma, self.final = d.get("gamma", 0.0), d.get("final", self.r.score)   # 2023 式2-4.26 再生能源優惠
        super().__init__(info, self.r.grade)
        s = self.r.scale
        e0, eg, emax = s["EUIn"], s["EUIg"], s["EUImax"]
        d1, d2 = eg - e0, emax - eg
        self.thr = [e0, e0 + d1 / 4, e0 + d1 / 2, e0 + d1 * 3 / 4, eg, eg + d2 / 5, eg + d2 * 3 / 5, eg + d2 * 3 / 5]

    @property
    def af(self):
        return self.g("總樓地板面積") or n(self.r.afe + (self.v.get("exempt_area") or 0))

    @property
    def ep(self):
        return 0.9 if self.v["ep"].startswith("有") else 1.0

    @property
    def ace(self):
        return self.v["eac"] - self.v["eev"] * self.v["es"]

    @property
    def en(self):
        return (self.v.get("exempt_energy") or 0) * self.ur

    @property
    def te(self):
        r = self.r
        return (r.eui_star * r.afe + self.en) / self.v["cf"]

    @property
    def rs4(self):
        return rs4_2023bc(self.final)


def _basic(t, x, r0):
    """建築能效基本資料：r0＝「總樓地板面積」那一列。"""
    v = x.v
    for k, val in ((1, x.name), (2, x.i("地址")), (3, x.i("建築物概要"))):
        tc = cell(t, r0 - 4 + k, 1)
        put(tc, val) if "○○○" in text(tc) else fill_place(tc, val)
    pairs = ((x.af, n(x.ur)), (n(v["eev"]), n(x.ep, 1)), (n(v["eac"]), n(v["es"])), (n(v["el"]), n(v["cf"])),
             (n(v["beta1"], 3), n(x.ace, 3)))
    for k, (a, c) in enumerate(pairs):
        fill_place(cell(t, r0 + k, 1), a)
        fill_place(cell(t, r0 + k, 3), c)


def _scale_vals(x):
    r, s = x.r, x.r.scale
    return (s["EUIn"], s["EUIg"], s["EUImax"], r.eui_star)


# ------------------------------------------------------------------ 前段
def _summary(f, x):
    v, r = x.v, x.r
    t = f.table_with("綠建築評估結果")
    replace(rows(t)[0], "○○○新建工程", x.name, 1)
    replace(rows(t)[1], "_", "")
    G.after(rows(t)[1], "建物概要：", x.i("建築物概要"))
    box = cell(t, 2, 0)
    ps = list(box.iter(qn("w:p")))
    k = next(i for i, p in enumerate(ps) if text(p).strip() == "日常節能")
    tick(ps[k - 1], "")
    fill_mark(box, "EEV=", n(v["eev"]))
    fill_mark(box, "EAC=", n(v["eac"]))
    fill_mark(box, "EL=", n(v["el"]))
    if x.bc23:
        fill_mark(box, "SCOREEE=", n(r.score))
        fill_mark(box, "RS4=32.00×( SCOREEE-50.00)/40.00=", n(x.rs4))
    oks = [p for p in ps if "□合格" in text(p)][:3]
    for p, ok in zip(oks, (v["eev"] >= 0.2, v["eac"] <= 0.8, v["el"] <= 0.8)):
        tick(p, "合格" if ok else "不合格")

    t = f.table_with("建築能效評估結果")
    replace(rows(t)[0], "(無申請者免填)", "")
    _basic(t, x, 4)
    fill_place(cell(t, 9, 3), "-")
    vals = {11: v.get("exempt_area") or 0, 12: x.en, 14: r.afe, 15: r.aeuim * r.afe, 16: r.leuim * r.afe,
            17: r.eeui * r.afe, 18: r.aeuim, 19: r.leuim, 20: r.eeui, 22: r.eui_star, 23: r.esr * 100, 24: x.te,
            26: r.teui, 27: r.cei_star, 29: r.scale["EUIn"], 30: r.scale["EUIg"], 31: r.scale["EUImax"],
            32: r.eui_star, 33: r.score}
    for k, val in vals.items():
        fill_place(cell(t, k, 2), n(val, 1 if k == 23 else 2))
    fill_place(cell(t, 25, 2), "-")
    fill_place(cell(t, 35, 2), "-")
    G._grade_ticks(t, 36, x.grade)


def _d1(f, x):
    """表D-1：日常節能「建築能效」列（2023 版才有）。"""
    t = next(t for t in f.tables if G._labels(rows(t)[0])[:1] == ["九大指標"])
    tr = next((tr for tr in rows(t) if "建築能效" in G._labels(tr)), None)
    if tr is None:
        return
    cs = cells(tr)
    tick_cell(cs[2])
    put(cs[4], n(x.r.score))
    put(cs[5], "")
    put(cs[6], "")
    put(cs[7], f"RS4=32.00×【( SCOREEE-50.00)/40.0】={n(32 * (x.r.score - 50) / 40)}")
    put(cs[8], n(x.rs4))


def _thr(t, x):
    for k in range(8):
        cs = cells(rows(t)[1 + k])
        if text(cs[0]).strip() == "□":
            tick_cell(cs[0], x.grade == GRADES[k])
        tc = cs[-1]
        s = text(tc)
        val = f"{x.thr[k] + 1e-9:.2f}"
        if s.rstrip().endswith(("_", "○")):
            fill_place(tc, val)
        else:                                       # 官方範本殘留公式結果 0.00
            replace(tc, s[s.rindex("=") + 1:].strip(), val, 1)


def _energy_sheet(f, x):
    """日常節能指標評估表（2023 版）：建築能效評估法填二的 EEV／EL、五、七，三、四、六填「-」。"""
    v, r = x.v, x.r
    t = f.table_with("日常節能指標評估表")
    two = cell(t, 2, 0)
    fill_mark(two, "EEV=(EVc-EV)/(EVc-EVmin)=", n(v["eev"]))
    fill_mark(two, "EL=【Σ(nij×wij×β)/Σ(LPDi×Ai)】=", n(v["el"]))
    three, four = cell(t, 4, 0), cell(t, 5, 0)
    fill_mark(three, "RS4= RS41+ RS42+RS43=", "-")
    for mk in ("電力形式T=", "設置比例Rs =", "γ=0.1×T×Rs=", "RS4*= RS4×(1.0+γ)="):
        fill_mark(four, mk, "-")
    five = cell(t, 6, 0)
    for mk, val in zip(("EUIn=", "EUIg=", "EUImax=", "EUI*="), _scale_vals(x)):
        fill_mark(five, mk, n(val))
    fill_mark(five, "50+40×(EUIg–EUI*) / (EUIg–EUIn )=" if r.eui_star <= r.scale["EUIg"]
              else "50×(EUImax–EUI*) / (EUImax–EUIg )=", n(r.score))
    six = cell(t, 7, 0)
    g = x.gamma
    for mk, val in (("電力形式T=", n(v.get("t"), 1)), ("設置比例Rs =", n(min(v.get("rs") or 0, 1.0))),
                    ("γ=0.1×T×Rs=", n(g, 3)), ("SCOREEE*= SCOREEE×(1.0+γ)=", n(x.final))):
        fill_mark(six, mk, val if g else "-")
    fill_mark(cell(t, 8, 0), "RS4=32.0×( SCOREEE-50.00)/40.00=", n(x.rs4))


# ------------------------------------------------------------------ 計算書
def _calc(f, x):
    v, r = x.v, x.r
    p = f.para("其計算過程與送審資料")
    for val in (n(v["eev"]), n(v["eac"]), n(v["el"])):
        replace(p, "○", val, 1)
    _basic(f.table_with("建築能效基本資料"), x, 4)

    t = f.table_with("免評估分區面積與年耗電量計算(分區")
    data = ensure_rows(t, 2, 5, 1)
    afn, enk = v.get("exempt_area") or 0, v.get("exempt_energy") or 0
    cs = cells(data[0])
    for c, val in zip(cs, ("免評估分區" if afn else "-", n(afn), n(enk), n(x.en)) if afn or enk else ("-",) * 4):
        put(c, val)
    k0 = 2 + len(data)
    fill_place(cell(t, k0, 2), n(afn))
    fill_place(cell(t, k0 + 1, 2), n(x.en))

    t = f.table_with("評估分區面積與中位值年耗電量計算(分區")
    data = ensure_rows(t, 2, 5, len(x.zones))
    for tr, z in zip(data, x.zones):
        for c, val in zip(cells(tr), (z.name, n(z.area), n(z.aeui_m), n(z.leui_m), n(z.eeui))):
            put(c, val)
    k0 = 2 + len(data)
    for k, val in enumerate((r.afe, r.aeuim * r.afe, r.leuim * r.afe, r.eeui * r.afe, r.aeuim, r.leuim, r.eeui)):
        fill_place(cell(t, k0 + k, 2), n(val))

    t = f.table_with("耗電密度指標EUI*與年總耗電量TE")
    for k, val in ((1, n(r.eui_star)), (2, n(r.esr * 100, 1)), (3, n(x.te)), (4, "-"), (5, n(r.teui)),
                   (6, n(r.cei_star))):
        fill_place(cell(t, k, 2), val)
    t = f.table_after("建立評分尺度")
    for k, val in enumerate(_scale_vals(x), 1):
        fill_place(cell(t, k, 2), n(val))
    t = next(t for t in f.tables if text(rows(t)[0]).startswith("近零碳基準EUIn=○"))
    for mk, val in zip(("EUIn=", "EUIg=", "EUImax=", "EUI*="), _scale_vals(x)):
        fill_mark(t, mk, n(val))
    put(cell(t, 4, 2), n(r.score))
    head = f.para("再生能源之建築能效SCOREEE*優惠計算")
    _drop_from(f, head, ("建築能效等級判定",))
    t = next(t for t in f.tables if G._labels(rows(t)[-1])[:1] == ["建築能效"])
    if x.bc23:
        fill_place(cell(t, 0, 1), n(x.rs4))
    fill_place(cell(t, len(rows(t)) - 1, 1), x.grade)


# ------------------------------------------------------------------ 主程式
def build(path, m, v, rep, info, key):
    f = O.Form(key)
    x = X(rep, info, bc23=key.startswith("BC2023"))
    G.front(f, x, af=x.af, system="BERSn")
    _summary(f, x)
    _d1(f, x)
    for t in [t for t in f.tables if "等級標示" in text(rows(t)[0])]:
        _thr(t, x)
    if x.bc23:
        _energy_sheet(f, x)
    _calc(f, x)
    if not x.case.startswith("新案"):
        G.change_head(f, x)
    G.optional(f, x)
    G.energy_only(f)                                   # 評定書只留日常節能
    tidy_breaks(f)
    f.save(path)
    return key
