"""新建住宅 R-BERSn（2024 建築能效評估手冊第 5 章）評定書：填官方製作格式
綠建築標章評定申請書製作格式(2023年RS版修正函版)+(2024年R-BERSn版)，官方檔 RS2023+R-BERSn2024.docx。

本軟體只算日常節能（R-BERSn），其他八項指標的表格保留官方紅字，由使用者自行填寫（紅字＋黃色螢光）。
再生能源只有 B 法（GE），A 法列一律填「-」。
"""
from __future__ import annotations

from eewh_bers.suite.engine import rbers as RB
from eewh_bers.suite.engine.ebrn import rs_from_score
from eewh_bers.suite.gui import off_green as G
from eewh_bers.suite.gui import official as O
from eewh_bers.suite.gui.off_berse import GRADES, _drop_from
from eewh_bers.suite.gui.off_bersn import fill_mark, use_2026
from eewh_bers.suite.gui.off_eberse import tidy_breaks
from eewh_bers.suite.gui.official import cell, cells, fill_place, manual, put, replace, rows, text, tick, tick_cell

KEY = "RS2023+R-BERSn2024"


def n(x, d=2):
    return G.num(x, d)


def rs4_2023rs(s):
    """2023 RS：RS4 = 33.0×(SCOREEE−50)/40，0～33。"""
    return min(33.0, max(0.0, 33.0 * (s - 50) / 40))


class X(G.Ctx):
    y26 = False                                          # 2026 EEWH 沿用本格式

    def __init__(self, rep, info):
        d = rep.data["rbersn"]
        self.v, self.inp, self.r = d["v"], d["inp"], d["r"]
        super().__init__(info, self.r.grade)
        i, p = self.inp, self.r.parts
        self.house = i.house
        self.s0, self.cei0, self.crr0 = p["S0"], p["CEI0"], p["CRR0"]
        self.final = self.r.score
        self.etc = p["ETC"]
        # 各分區 EUI 基準（表5.2）：(名稱, 面積, AEUImax, AEUIm, LEUImax, LEUIm)
        def z(name, area):
            le, ae = RB.ZONES[name]
            a = ae[i.region]
            return name, area, a[2], a[1], le[2], le[1]
        self.units = [z(i.unit_zone, i.taf1)]
        self.commons = [z(k, a) for k, a in i.common.items()]
        self.taf1 = i.taf1
        self.taf2 = sum(i.common.values())
        r = self.r
        d1, d2 = r.ceig - r.cein, r.ceimax - r.ceig
        self.thr = [r.cein, r.cein + d1 / 4, r.cein + d1 / 2, r.cein + d1 * 3 / 4, r.ceig,
                    r.ceig + d2 / 5, r.ceig + d2 * 3 / 5, r.ceig + d2 * 3 / 5]

    @property
    def pv(self):
        return bool(self.inp.ge)

    @property
    def rs4(self):
        return rs_from_score(self.final, "RS") if self.y26 else rs4_2023rs(self.final)

    @property
    def taf(self):
        return self.r.parts["TAF"]

    def sums(self, zs):
        """Σ(AEUImax×A)、Σ(LEUImax×A)、Σ(AEUIm×A)、Σ(LEUIm×A)"""
        return [sum(zz[k] * zz[1] for zz in zs) for k in (2, 4, 3, 5)]

    def weighted(self, a, b):
        """住宅、共用空間依面積加權（全案 EAC、EL）。"""
        return (a * self.taf1 + b * self.taf2) / self.taf if self.taf else a


def _kind(scope, house):
    tick(scope, "透天住宅", house)
    tick(scope, "集合住宅", not house)


def _set_kind(p, house):
    """官方範本預設勾「■集合住宅」：依本案改勾。"""
    replace(p, "■集合住宅", "□集合住宅")
    replace(p, "■透天住宅", "□透天住宅")
    _kind(p, house)


# ------------------------------------------------------------------ 評估資料總表
def _summary(f, x):
    i, r, p = x.inp, x.r, x.r.parts
    t = f.table_with("綠建築評估結果")
    put(cell(t, 0, 0), f"建築名稱：{x.name}")
    put(cell(t, 1, 0), f"建物概要：{x.i('建築物概要') or manual()}")
    box = cell(t, 2, 0)
    ps = list(box.iter(O.qn("w:p")))
    k = next(j for j, q in enumerate(ps) if text(q).strip() == "日常節能")
    tick(ps[k - 1], "")
    eac, el = x.weighted(i.eac1, i.eac2), x.weighted(i.el1, i.el2)
    fill_mark(box, "EEV=", n(i.eev))
    fill_mark(box, "EAC=", n(eac))
    fill_mark(box, "EL=", n(el))
    fill_mark(box, "SCOREEE=", n(x.final))
    fill_mark(box, "RS4=33.00×( SCOREEE-50.00)/40.00=", n(x.rs4))
    oks = [q for q in ps if "□合格" in text(q)][:3]
    for q, ok in zip(oks, (i.eev >= 0.2, eac <= 0.9, el <= 0.9)):
        tick(q, "合格" if ok else "不合格")
    t = next(t for t in f.tables if "建築能效評估結果" in text(rows(t)[0]) and len(rows(t)) > 40)
    _set_kind(rows(t)[0], x.house)
    replace(rows(t)[0], "(無申請者免填)", "")
    for k, val in ((1, x.name), (2, x.i("地址")), (3, x.i("建築物概要")), (4, x.g("總樓地板面積") or manual())):
        put(cell(t, k, 1), val)
    for k, a, b in ((4, None, i.eac1), (5, i.eev, i.eac2), (6, i.beta1, i.el1), (7, "-", i.el2)):
        if a is not None:
            fill_place(cell(t, k, 1), a if isinstance(a, str) else n(a, 3 if k == 6 else 2))
        fill_place(cell(t, k, 3), n(b))
    fill_place(cell(t, 9, 2), manual())
    for k, val in zip((11, 12, 13, 14), x.sums(x.units)):
        fill_place(cell(t, k, 2), n(val))
    fill_place(cell(t, 15, 2), n(x.taf1))
    for k, val in zip((17, 18, 19, 20), x.sums(x.commons)):
        fill_place(cell(t, k, 2), n(val) if x.commons else "-")
    fill_place(cell(t, 21, 2), n(x.taf2) if x.commons else "-")
    fill_place(cell(t, 22, 2), n(x.taf))
    fill_place(cell(t, 24, 2), n(p["ACE"]))
    fill_place(cell(t, 25, 2), n(p["LCE"]))
    fill_place(cell(t, 27, 2), n(p["FCE"]))
    fill_place(cell(t, 28, 2), n(p["FCE_s"]))
    fill_place(cell(t, 30, 2), "-" if x.house else n(p["MCE"]))
    fill_place(cell(t, 31, 2), "-" if x.house else n(p["MCE_s"]))
    for k, val in ((33, x.cei0), (36, r.cein), (38, r.ceig), (40, r.ceim), (42, r.ceimax), (44, x.cei0)):
        tick(cell(t, k, 1), "透天住宅", x.house)
        tick(cell(t, k + 1, 1), "集合住宅", not x.house)
        fill_place(cell(t, k, 2), n(val))
    fill_place(cell(t, 46, 2), n(x.s0))
    fill_place(cell(t, 49, 2), "-")
    fill_place(cell(t, 50, 2), n(r.cei_star) if x.pv else "-")
    fill_place(cell(t, 51, 2), n(r.crr * 100) if x.pv else "-")
    fill_place(cell(t, 52, 2), n(x.final) if x.pv else "-")
    fill_place(cell(t, 53, 2), n(x.crr0 * 100))
    nxt = t.getnext()
    while nxt.tag != O.qn("w:tbl"):
        nxt = nxt.getnext()
    G._grade_ticks(nxt, 0, x.grade)


def _d1(f, x):
    """表D-1：標題的透天／集合住宅、日常節能「建築能效」列。"""
    _kind(f.para("表D-1 分級評估計分表"), x.house)
    t = next(t for t in f.tables if G._labels(rows(t)[0])[:1] == ["九大指標"])
    tr = next(tr for tr in rows(t) if "建築能效" in G._labels(tr))
    cs = cells(tr)
    tick_cell(cs[2])
    put(cs[4], n(x.final))
    put(cs[7], f"RS4=0.60×【SCOREEE-50.00】={n(0.6 * (x.final - 50))}" if x.y26 else
        f"RS4=33.00×【(SCOREEE-50.00)/40.0】={n(33 * (x.final - 50) / 40)}")
    put(cs[8], n(x.rs4))


def _d3(f, x):
    """表D-3：全案 EAC、EL 依住宅／共用空間面積加權；中央／個別空調拆分由使用者填。"""
    i = x.inp
    for head, a, b in (("空調節能EAC", i.eac1, i.eac2), ("照明節能EL", i.el1, i.el2)):
        t = next(t for t in f.tables if G._labels(rows(t)[0])[:1] == [head])
        tot = 0.0
        for k, area, val in ((1, x.taf1, a), (2, x.taf2, b)):
            if k == 2 and not x.commons:
                for c in cells(rows(t)[k])[1:5]:
                    put(c, "-")
                continue
            share = area / x.taf if x.taf else 0
            tot += share * val
            put(cell(t, k, 1), n(area))
            put(cell(t, k, 2), f"{n(share * 100, 1)}%")
            put(cell(t, k, 3), n(val))
            put(cell(t, k, 4), n(share * val, 3))
        put(cell(t, 1, 5), n(tot))
        put(cell(t, 3, 1), n(x.taf))
        put(cell(t, 3, 2), "100.0%")
        put(cell(t, 3, 4), n(tot, 3))


def _thr(t, x):
    """能效等級 CEI 尺度表（前段 D-4、計算書）。"""
    for k in range(8):
        cs = cells(rows(t)[1 + k])
        if text(cs[0]).strip() == "□":
            tick_cell(cs[0], x.grade == GRADES[k])
        fill_place(cs[-1], f"{x.thr[k] + 1e-9:.2f}")


def _energy_sheet(f, x):
    """日常節能指標評估表：二填 EEV／EAC／EL，三、四填「-」，五～七填 R-BERSn 結果。"""
    i, r = x.inp, x.r
    t = f.table_with("日常節能指標評估表")
    put(cell(t, 1, 0), f"一、建築名稱：{x.name}")           # 官方範本留有範例案名
    two = cell(t, 2, 0)
    for p in two.iter(O.qn("w:p")):
        s = text(p)
        if s.startswith("=○≧EEVc"):
            replace(p, "○", n(i.eev), 1)
        elif s.startswith("EAC1=("):
            replace(p, "○", n(i.eac1), 1)
        elif s.startswith("EAC2=("):
            replace(p, "○", n(i.eac2), 1)
        elif s.startswith("EAC=(EAC1"):
            replace(p, "○", n(x.weighted(i.eac1, i.eac2)), 1)
        elif s.startswith("EL1=【"):
            replace(p, "○", n(i.el1), 1)
        elif s.startswith("EL2=【"):
            replace(p, "○", n(i.el2), 1)
        elif s.startswith("EL=( EL1"):
            replace(p, "○", n(x.weighted(i.el1, i.el2)), 1)
        elif s.startswith(("住宅空間空調系統節能EAC1(", "C1住宅空間照明系統EL1(")):
            replace(p, "○", n(x.taf1), 1)
        elif s.startswith(("共用空間空調系統節能EAC2(", "C2共用空間照明系統EL2(")):
            replace(p, "○", n(x.taf2) if x.commons else "-", 1)
        elif s.startswith(("B-3住宅及共用空間", "C3住宅及共用空間")):
            replace(p, "○", n(x.taf), 1)
    for mk in ("RS41=20.00×【EEV】(0.0≦RS41≦10.0)", "RS42=17.20×【0.90-EAC】(0.0≦RS42≦5.0)",
               "RS43=12.00×【0.90-EL】(0.0≦RS43≦6.0)", "RS44=", "RS45=", "RS46=", "RS47=",
               "RS4= RS41+ RS42+RS43+RS44+RS45"):
        fill_mark(two, mk, "-")                        # 分項評估法得分：建築能效評估法不適用
    for mk in ("再生能源電力形式T=", "再生能源設置比例Rs =", "再生能源PV優惠係數γ=0.1×T×Rs=", "RS4*= RS4×(1.0+γ)="):
        fill_mark(two, mk, "-")
    for p in two.iter(O.qn("w:p")):
        if text(p).strip().startswith(("□透天住宅", "□集合住宅")) and "RS4" in text(p):
            _kind(p, x.house)
    five = cell(t, 3, 0)
    for mk, val in (("CEIn=", r.cein), ("CEIg=", r.ceig), ("CEIm=", r.ceim), ("CEImax=", r.ceimax),
                    ("CEI*=", x.cei0)):
        fill_mark(five, mk, n(val))
    lo = x.cei0 <= r.ceig
    fill_mark(five, "50+40×(CEIg–CEI*) / (CEIg–CEIn )=", n(x.s0) if lo else "-")
    if not lo:
        ps = list(five.iter(O.qn("w:p")))
        last = next(p for p in ps if text(p).startswith("50×(CEImax–CEI*)"))
        replace(last, "=", f"={n(x.s0)}", 1)
    six = cell(t, 4, 0)
    for mk in ("再生能源電力形式T=", "再生能源設置比例Rs =", "再生能源PV優惠係數γ=0.1×T×Rs=",
               "SCOREEE*= SCOREEE×(1.0+γ)="):
        fill_mark(six, mk, "-")
    fill_mark(six, "綠電相當節能率GE=", n(i.ge, 0) if x.pv else "-")
    for p in six.iter(O.qn("w:p")):
        s = text(p)
        if s.startswith("評估總碳排量ETC"):
            O._splice(p, s.index("=", s.index("MCE*")) + 1, len(s), n(x.etc) if x.pv else "-")
        elif s.startswith("修正減碳率CRR"):
            O._splice(p, s.rindex("=") + 1, len(s), n(r.crr * 100) if x.pv else "-")
    fill_mark(six, "修正CEI*=(ETC-GE×β1) / TAF =", n(r.cei_star) if x.pv else "-")
    fill_mark(six, "(修正後SCOREEE*不得大於 1.1×SCOREEE)", n(x.final) if x.pv else "-")
    fill_mark(cell(t, 5, 0), "RS4=33.0×( SCOREEE-50.00)/40.00=", n(x.rs4))


# ------------------------------------------------------------------ 計算書
def _calc_basic(f, x):
    i, p = x.inp, x.r.parts
    para = f.para("其計算過程與送審資料")
    for val in (i.eev, i.eac1, i.eac2, i.el1, i.el2):
        replace(para, "○", n(val), 1)
    t = f.table_with("R-BERSn(非透天集合住宅專用)評估總表")
    _set_kind(rows(t)[1], x.house)
    replace(rows(t)[1], "(無申請者免填)", "")
    fill_place(cell(t, 2, 1), x.name)
    fill_place(cell(t, 3, 1), x.i("地址") or manual())
    fill_place(cell(t, 4, 1), x.g("總樓地板面積") or manual())
    fill_place(cell(t, 4, 3), n(x.taf))
    fill_place(cell(t, 5, 1), str(i.nfs))
    fill_place(cell(t, 5, 3), str(i.nfm))
    fill_place(cell(t, 6, 1), str(i.nfs + i.nfm))
    fill_place(cell(t, 6, 3), str(i.ne))
    fill_place(cell(t, 7, 1), manual())
    fill_place(cell(t, 7, 3), manual())
    fill_place(cell(t, 8, 2), n(p["MP"]))
    fill_place(cell(t, 9, 2), n(i.qn))
    fill_place(cell(t, 10, 2), n(p["Q"]) if not x.house else "-")


def _put_plain(tc, value):
    """填值並拿掉官方用來標示「待填」的 ○ 項目符號（段落編號）。"""
    for p in tc.iter(O.qn("w:p")):
        ppr = p.find(O.qn("w:pPr"))
        npr = ppr.find(O.qn("w:numPr")) if ppr is not None else None
        if npr is not None:
            ppr.remove(npr)
    put(tc, value)


def _zone_row(tr, zz):
    cs = cells(tr)
    for c, val in zip(cs[1:6], zz[2:] + (zz[1],)):
        fill_place(c, n(val))


def _calc_zones(f, x):
    i, r, p = x.inp, x.r, x.r.parts
    t = f.table_with("評估分區資料(分區欄位不足時請自行增列)")
    trs = rows(t)
    common = {k[:2]: zz for k, zz in ((zz[0], zz) for zz in x.commons)}
    # 一、分區名稱／樓層／面積
    u = x.units[0]
    if not u[0].startswith("R3"):
        put(cells(trs[2])[0], u[0])
        put(cells(trs[9])[0], u[0])
    fill_place(cells(trs[2])[1], manual())
    fill_place(cells(trs[2])[2], n(u[1]))
    for k, code in ((3, "P1"), (4, "P2"), (5, "P3")):
        zz = common.get(code)
        fill_place(cells(trs[k])[1], manual() if zz else "-")
        fill_place(cells(trs[k])[2], n(zz[1]) if zz else "-")
    _zone_row(trs[9], u)
    fill_place(cells(trs[10])[1], n(x.taf1))
    for k, val in zip((11, 12, 13, 14), x.sums(x.units)):
        fill_place(cells(trs[k])[2], n(val))
    for k, code in ((18, "P1"), (19, "P2"), (20, "P3")):
        zz = common.get(code)
        if zz:
            _zone_row(trs[k], zz)
        else:
            for c in cells(trs[k])[1:6]:
                fill_place(c, "-")
    fill_place(cells(trs[21])[1], n(x.taf2) if x.commons else "-")
    for k, val in zip((22, 23, 24, 25), x.sums(x.commons)):
        fill_place(cells(trs[k])[2], n(val) if x.commons else "-")
    fill_place(cells(trs[26])[2], n(x.taf))
    for k, val in zip(range(28, 33), (i.eev, i.eac1, i.eac2, i.el1, i.el2)):
        fill_place(cells(trs[k])[1], n(val))
    fill_place(cells(trs[33])[2], n(p["ACE"]))
    fill_place(cells(trs[34])[2], n(p["LCE"]))
    fill_place(cells(trs[35])[2], n(i.if_))
    for k, (nf, e) in zip(range(36, 40), ((i.nf1, i.e1n), (i.nf2, i.e2n), (i.nf3, i.e3n), (i.nf4, i.e4n))):
        fill_place(cells(trs[k])[1], str(nf))
        fill_place(cells(trs[k])[3], n(e))
    # 共用機械（透天住宅免填）
    h = x.house
    v1, v2 = RB.VEC["地下一樓以上"], RB.VEC["地下二樓以下"]
    fill_place(cells(trs[40])[1], "-" if h else n(i.ev))
    vals = {(41, 1): f"{n(i.parking_b1)} (㎡)", (41, 3): f"{n(i.parking_b2)} (㎡)",
            (42, 1): f"{n(v1, 1)} (kWh/yr)", (42, 3): f"{n(v2, 1)} (kWh/yr)",
            (43, 1): n(i.ev), (43, 3): n(i.ev),
            (44, 1): n(i.parking_b1 * v1 * i.ev), (44, 3): n(i.parking_b2 * v2 * i.ev),
            (46, 1): f"{n(i.phc)} m"}
    for (k, c), val in vals.items():
        _put_plain(cells(trs[k])[c], "-" if h else val)
    fill_place(cells(trs[45])[1], "-" if h else n(i.ee))
    _put_plain(cells(trs[45])[3], "-" if h else f"{i.ne} 台")
    fill_place(cells(trs[47])[1], "-" if h else n(i.peb))
    fill_place(cells(trs[48])[2], n(p["FCE_s"]))
    fill_place(cells(trs[49])[2], "-" if h else n(p["MCE_s"]))
    fill_place(cells(trs[50])[2], n(x.cei0))
    fill_place(cells(trs[52])[2], n(p["FCE"]))
    fill_place(cells(trs[53])[2], "-" if h else n(p["MCE"]))
    for k, val in ((54, r.ceim), (55, r.ceig), (56, r.cein), (57, r.ceimax)):
        fill_place(cells(trs[k])[2], n(val))
    fill_place(cells(trs[58])[2], n(x.crr0 * 100))
    fill_place(cells(trs[59])[2], n(x.s0))
    replace(trs[61], "(無申請者免填)", "")
    fill_place(cells(trs[62])[2], "-")
    for k, val in ((63, r.cei_star), (64, r.crr * 100), (65, x.final)):
        fill_place(cells(trs[k])[2], n(val) if x.pv else "-")


def _calc_pv(f, x):
    i, r = x.inp, x.r
    head = f.para("再生能源之建築能效SCOREEE*優惠計算(無申請者免填且刪除此計算項目)")
    if not x.pv:
        _drop_from(f, head, ("能效等級CEI基準值計算與分級標示",))
        return
    replace(head, "(無申請者免填且刪除此計算項目)", "")
    _drop_from(f, f.para("PV面積優惠計算法"), ("修正碳排密度指標CEI*計算法",))
    t = f.table_with("綠電相當節能量GE=")
    for k, val in enumerate((n(i.ge, 0), n(x.etc), n(r.cei_star), n(r.crr * 100), n(x.final))):
        fill_place(cell(t, k, 1), val)
    replace(cell(t, 4, 2), "_", "")


def _calc(f, x):
    _calc_basic(f, x)
    _calc_zones(f, x)
    _calc_pv(f, x)
    _drop_from(f, f.para("R-BERSn淨零建築NZB評估計算"), ("建築能效等級判定",))
    t = next(t for t in f.tables if G._labels(rows(t)[0])[:1] == ["系統得分"])
    fill_place(cell(t, 0, 1), n(x.rs4))
    fill_place(cell(t, 1, 1), x.grade)


# ------------------------------------------------------------------ 主程式
def build(path, m, v, rep, info, key=KEY):
    f = O.Form(key)
    x = X(rep, info)
    x.y26 = m.edition.startswith("2026")
    G.front(f, x, af=x.g("總樓地板面積") or None, system="R-BERSn")
    _summary(f, x)
    _d1(f, x)
    _d3(f, x)
    for t in [t for t in f.tables if "等級標示" in text(rows(t)[0])]:
        _thr(t, x)
    _energy_sheet(f, x)
    _calc(f, x)
    if not x.case.startswith("新案"):
        G.change_head(f, x)
    G.optional(f, x)
    if x.y26:
        use_2026(f, x, "RS")
    G.energy_only(f)                                   # 評定書只留日常節能
    tidy_breaks(f)
    f.save(path)
    return key
