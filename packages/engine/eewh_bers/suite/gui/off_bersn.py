"""新建建築 BERSn（2024 建築能效評估手冊）評定書：填官方製作格式
13-12 綠建築標章評定申請書製作格式(2023年BC版修正函版)+(2024年BERSn版)，官方檔 BC2023+BERSn2024.docx。

本軟體只算日常節能（BERSn），其他八項指標的表格保留官方紅字，由使用者自行填寫（紅字＋黃色螢光）。
"""
from __future__ import annotations

import re

from docx.oxml.ns import qn

from eewh_bers.suite.engine import bers as B
from eewh_bers.suite.engine.ebrn import rs_from_score
from eewh_bers.suite.engine.itemized import gf_ren1_2026
from eewh_bers.suite.gui import off_green as G
from eewh_bers.suite.gui import official as O
from eewh_bers.suite.gui.off_berse import GRADES, _drop_from
from eewh_bers.suite.gui.off_eberse import tidy_breaks
from eewh_bers.suite.gui.official import cell, cells, ensure_rows, fill_place, manual, put, replace, rows, text, tick, tick_cell

PH = re.compile(r"[○_＿]+")


def n(x, d=2):
    return G.num(x, d)


def fill_mark(scope, marker, value, look=3):
    """含 marker 的段落：marker 後第一個佔位（○／_）換成 value；同段沒有佔位就找後面幾段純佔位的段落。"""
    ps = [scope] if scope.tag == qn("w:p") else list(scope.iter(qn("w:p")))
    for k, p in enumerate(ps):
        s = text(p)
        i = s.find(marker)
        if i < 0:
            continue
        m = PH.search(s, i + len(marker))
        if m:
            O._splice(p, m.start(), m.end(), value)
            return True
        for q in ps[k + 1:k + 1 + look]:
            if PH.fullmatch(text(q).strip() or "x"):
                m = PH.search(text(q))
                O._splice(q, m.start(), m.end(), value)
                return True
        return False
    return False


def _paras(scope, starts):
    return [p for p in scope.iter(qn("w:p")) if text(p).strip().startswith(starts)]


def rs4_2023bc(s):
    """2023 BC：RS4 = 32.0×(SCOREEE−50)/40，0～32。"""
    return min(32.0, max(0.0, 32.0 * (s - 50) / 40))


class X(G.Ctx):
    y26 = False                                          # 2026 EEWH 沿用本格式
    k26, central = "BC", True                            # 2026 類型（BC／RS 其他住宿類／GF）、GF 是否中央空調型

    def __init__(self, rep, info):
        d = rep.data["bersn"]
        self.v, self.r, self.final = d["v"], d["r"], d["score"]
        self.exempt = d.get("exempt") or []
        super().__init__(info, B.grade_of(self.final))
        s = self.r.scale
        d1, d2 = s.euig - s.euin, s.euimax - s.euig
        self.thr = [s.euin, s.euin + d1 / 4, s.euin + d1 / 2, s.euin + d1 * 3 / 4, s.euig,
                    s.euig + d2 / 5, s.euig + d2 * 3 / 5, s.euig + d2 * 3 / 5]

    @property
    def af(self):
        return self.g("總樓地板面積") or n(self.v["af"], 2)

    @property
    def hw(self):
        return bool(self.v.get("hpc"))

    @property
    def pv(self):
        p = self.v.get("pv") or "無"
        if p.startswith("A") and self.v.get("pv_rs"):
            return "A"
        if p.startswith("B") and self.v.get("pv_kw"):
            return "B"
        return ""

    @property
    def gamma(self):
        return 0.1 * self.v.get("pv_t", 1.0) * min(self.v.get("pv_rs") or 0, 1.0)

    @property
    def ge(self):
        v = self.v
        return B.pv_ge(v["pv_kw"], v["pv_yield"], v["pv_t"]) if self.pv == "B" else 0.0

    @property
    def eei_b(self):
        r = self.r
        return r.index * (r.eui_star * r.afe - self.ge) / (r.afe * r.eui_star)

    @property
    def cfn(self):
        return B.cf_value(int(self.v.get("floors_above") or 1))

    @property
    def rs4(self):
        if not self.y26:
            return rs4_2023bc(self.final)
        if self.k26 == "GF":
            return gf_ren1_2026(self.final, self.central)[1]
        return rs_from_score(self.final, self.k26)

    @property
    def rs_expr(self):
        """2026 換算式字樣：BC 0.68(S−50)≦34；RS 0.60(S−50)≦30；GF 配分×(S−50)/50（中央 35、非中央 30）。"""
        if self.k26 == "GF":
            w = 35 if self.central else 30
            return f"得分={w}×【(SCOREEE-50.00)/50.00】=", f"得分={w}×( SCOREEE-50.00)/50.00=", f"{w}.0"
        k, top = ("0.68", "34.0") if self.k26 == "BC" else ("0.60", "30.0")
        return f"RS4={k}×【SCOREEE-50.00】=", f"RS4={k}×( SCOREEE-50.00)=", top

    @property
    def elev(self):
        from eewh_bers.suite.methods.m_bers import _elevators
        rows_ = [r for r in self.v.get("elevators", []) if r.get("count")]
        return rows_, _elevators(self.v)


# ------------------------------------------------------------------ 基本資料表（評估資料總表、計算書共用版面）
def _basic(t, x, first_val=1):
    v, r = x.v, x.r
    b = r.base
    w = {1: x.name, 2: x.i("地址"), 3: x.i("建築物概要"), 4: x.af}
    for k, val in w.items():
        fill_place(cell(t, k, first_val), val)
    pairs = {5: (n(v["eev"]), n(b.aeui)), 6: (n(v["eac"]), n(b.leui)), 7: (n(v["el"]), n(r.eteui)),
             8: (n(b.ur), n(r.hpeui)), 9: (n(v["beta1"], 3), n(b.eeui)), 10: (n(r.et), n(r.es)),
             11: (n(x.cfn), n(x.gamma, 3) if x.pv == "A" else "-")}
    for k, (a, c) in pairs.items():
        fill_place(cell(t, k, 1), a)
        fill_place(cell(t, k, 3), c)


def _summary(f, x):
    """評估資料總表：綠建築評估結果（日常節能列）＋ BERSn 結果表＋等級表。"""
    v, r = x.v, x.r
    t = f.table_with("綠建築評估結果")
    G.after(rows(t)[0], "建築名稱：", x.name)
    replace(rows(t)[1], "_", "")
    G.after(rows(t)[1], "建物概要：", x.i("建築物概要"))
    box = cell(t, 2, 0)
    ps = list(box.iter(qn("w:p")))
    k = next(i for i, p in enumerate(ps) if text(p).strip() == "日常節能")
    tick(ps[k - 1], "")
    fill_mark(box, "EEV=", n(v["eev"]))
    fill_mark(box, "EAC=", n(v["eac"]))
    fill_mark(box, "EL=", n(v["el"]))
    fill_mark(box, "SCOREEE=", n(x.final, 2))
    fill_mark(box, "RS4=32.00×( SCOREEE-50.00)/40.00=", n(x.rs4))
    oks = [p for p in ps if "□合格" in text(p)][:3]
    for p, ok in zip(oks, (v["eev"] >= 0.2, v["eac"] <= 0.8, v["el"] <= 0.8)):
        tick(p, "合格" if ok else "不合格")

    t = f.table_with("建築能效評估BERSn結果")
    replace(rows(t)[0], "(無申請者免填)", "")
    _basic(t, x)
    fill_place(cell(t, 13, 2), n(v["exempt_areas"]))
    fill_place(cell(t, 14, 2), n(r.afe))
    tick(rows(t)[16], "", not x.hw)                   # 有中央熱水時建築分類（醫院、旅館…）人工勾選
    w = r.weights
    for k, key in ((19, "a"), (20, "b"), (21, "c"), (22, "d")):
        fill_place(cell(t, k, 2), n(w[key], 3))
    fill_place(cell(t, 23, 2), n(r.index, 3) if not x.hw else "-")
    if x.hw:
        put(cell(t, 24, 2), n(r.index, 3))
    sc = r.scale
    for k, val in ((26, sc.euin), (27, sc.euig), (28, sc.euim), (29, sc.euimax)):
        fill_place(cell(t, k, 2), n(val))
    put(cell(t, 31 if r.index <= 0.8 else 32, 2), n(r.score))
    if r.index > 0.8:
        fill_place(cell(t, 31, 2), "-")
    fill_place(cell(t, 34, 2), n(x.final) if x.pv == "A" else "-")
    fill_place(cell(t, 35, 2), n(x.eei_b, 3) if x.pv == "B" else "-")
    fill_place(cell(t, 36, 2), n(x.final) if x.pv == "B" else "-")
    put(cell(t, 38 if r.score > 50 else 39, 2), n(r.eui_star))
    if r.score <= 50:
        fill_place(cell(t, 38, 2), "-")
    fill_place(cell(t, 40, 2), n(r.cei_star))
    fill_place(cell(t, 41, 2), n(r.teui))
    fill_place(cell(t, 42, 2), n((r.esr or 0) * 100, 1))
    replace(cell(t, 42, 3), "_", "")
    nxt = t.getnext()
    while nxt.tag != qn("w:tbl"):
        nxt = nxt.getnext()
    G._grade_ticks(nxt, 0, x.grade)


def _d1(f, x):
    """表D-1：日常節能「建築能效」列。"""
    t = next(t for t in f.tables if G._labels(rows(t)[0])[:1] == ["九大指標"])
    tr = next(tr for tr in rows(t) if "建築能效" in G._labels(tr))
    cs = cells(tr)
    tick_cell(cs[2])
    put(cs[4], n(x.final))
    put(cs[5], "")
    put(cs[6], "")
    put(cs[7], f"{x.rs_expr[0]}{n(x.rs4)}" if x.y26 else
        f"RS4=32.00×【(SCOREEE-50.00)/40.0】={n(32 * (x.final - 50) / 40)}")
    put(cs[8], n(x.rs4))


def _thr(t, x):
    """能效等級 EUI 尺度表（前段 D-4、計算書）。"""
    for k in range(8):
        cs = cells(rows(t)[1 + k])
        if text(cs[0]).strip() == "□":
            tick_cell(cs[0], x.grade == GRADES[k])
        fill_place(cs[-1], f"{x.thr[k] + 1e-9:.2f}")


def _energy_sheet(f, x):
    """日常節能指標評估表（建築能效評估法：填二的 EEV／EAC／EL 結果、五、六、七）。"""
    v, r = x.v, x.r
    t = f.table_with("日常節能指標評估表")
    two = cell(t, 2, 0)
    fill_mark(two, "EEV=(EVc-EV)/(EVc-EVmin)=", n(v["eev"]))
    fill_mark(two, "EL=【Σ(nij×wij×β)/Σ(LPDi×Ai)】=", n(v["el"]))
    three, four = cell(t, 4, 0), cell(t, 5, 0)
    fill_mark(three, "RS43=", "-")
    fill_mark(three, "RS4= RS41+ RS42+RS43=", "-")
    fill_mark(four, "γ=0.1×T×Rs=", "-")
    fill_mark(four, "RS4*= RS4×(1.0+γ)=", "-")
    five = cell(t, 6, 0)
    sc = r.scale
    for mk, val in (("EUIn=", sc.euin), ("EUIg=", sc.euig), ("EUImax=", sc.euimax), ("EUI*=", r.eui_star)):
        fill_mark(five, mk, n(val))
    fill_mark(five, "50+40×(0.80–EEI) / 0.30", n(r.score))
    six = cell(t, 7, 0)
    fill_mark(six, "γ=0.1×T×Rs=", n(x.gamma, 3) if x.pv == "A" else "-")
    fill_mark(six, "修正後SCOREEE*= SCOREEE×(1.0+γ)=", n(x.final) if x.pv == "A" else "-")
    fill_mark(six, "綠電相當節電率GE=", n(x.ge, 0) if x.pv == "B" else "-")
    fill_mark(six, "修正EEI*=EEI×(EUI*×Afe-GE) /(AFe×EUI*)=", n(x.eei_b, 3) if x.pv == "B" else "-")
    fill_mark(six, "50+40×(0.80–EEI*) / 0.30", n(x.final) if x.pv == "B" else "-")
    if x.pv != "A":
        replace(six, "再生能源電力形式T=1", "再生能源電力形式T=-", 1)
        replace(six, "再生能源設置比例Rs =1", "再生能源設置比例Rs =-", 1)
    else:
        replace(six, "再生能源電力形式T=1", f"再生能源電力形式T={n(v['pv_t'], 1)}", 1)
        replace(six, "再生能源設置比例Rs =1", f"再生能源設置比例Rs ={n(min(v['pv_rs'], 1.0))}", 1)
    fill_mark(cell(t, 8, 0), "RS4=32.0×( SCOREEE-50.00)/40.00=", n(x.rs4))


def use_2026(f, x, kind):
    """2026 EEWH 沿用 2023 格式（官網尚無 2026 年格式）：日常節能得分改印 2026 手冊換算式。
    kind：BC（BC 0.68）、RS（R-BERSn 0.60）；BC 格式另用於 RS 其他住宿類（0.60）、GF（配分×(S−50)/50），依 x.k26。"""
    if kind == "RS":
        expr, top = "RS4=0.60×( SCOREEE-50.00)=", "30.0"
    else:
        _, expr, top = x.rs_expr
    for old in ("RS4=32.00×( SCOREEE-50.00)/40.00=", "RS4=32.0×( SCOREEE-50.00)/40.00=",
                "RS4=33.00×( SCOREEE-50.00)/40.00=", "RS4=33.0×( SCOREEE-50.00)/40.00="):
        replace(f.body, old, expr)
    for old in ("RS4≦32.0", "RS4≦32", "RS4≦33.0", "RS4≦33"):
        replace(f.body, old, ("得分≦" if kind != "RS" and x.k26 == "GF" else "RS4≦") + top)


# ------------------------------------------------------------------ 計算書
def _elev(t, x):
    """電梯資訊表：多組電梯以「、」並列。"""
    rs, es = x.elev
    if not es:
        for k, c in ((0, 1), (0, 3), (1, 3), (2, 3)):
            fill_place(cell(t, k, c), "-")
        return
    yoh = x.v.get("yoh") or B.yoh_value(x.v.get("es_group")) or 0
    fill_place(cell(t, 0, 1), "、".join(str(int(r.get("floors") or 0)) for r in rs))
    fill_place(cell(t, 0, 3), "、".join(str(e.count) for e in es))
    fill_place(cell(t, 1, 3), "、".join(n(e.eel) for e in es))
    fill_place(cell(t, 2, 3), n(yoh, 0))


def _calc(f, x):
    v, r = x.v, x.r
    p = f.para("其計算過程與送審資料")
    for val in (n(v["eev"]), n(v["eac"]), n(v["el"])):
        replace(p, "○", val, 1)
    _basic(f.table_with("建築能效基本資料"), x)
    t = f.table_with("評估總樓地板面積AFe")
    data = ensure_rows(t, 2, 5, len(x.exempt))
    if x.exempt:
        for tr, e in zip(data, x.exempt):
            put(cells(tr)[0], e.name)
            put(cells(tr)[1], n(e.area))
    else:
        put(cells(data[0])[0], "-" if not v["exempt_areas"] else "免評估分區")
        put(cells(data[0])[1], n(v["exempt_areas"]))
    k0 = 2 + len(data)
    fill_place(cell(t, k0, 1), n(v["exempt_areas"]))
    fill_place(cell(t, k0 + 1, 1), n(r.afe))
    t = f.table_with("免評估分區面積計算(分區欄位不足")
    tick_cell(cell(t, 1, 0), not x.hw)
    tick_cell(cell(t, 2, 0), x.hw)
    w = r.weights
    if x.hw:
        _drop_from(f, f.para("一般非中央熱水系統之非住宅類建築EEI計算"), ("內含中央熱水系統非住宅建築EEI計算",))
        replace(f.para("內含中央熱水系統非住宅建築EEI計算"), "(無符合者免填且刪除此項)", "")
        _elev(f.table_with("電梯服務樓層j", 0), x)
        t = f.table_with("電熱儲熱系統")
        ehw = v.get("ehw") or ""
        for tr in rows(t):
            tick_cell(cells(tr)[0], bool(ehw) and text(cells(tr)[1]).startswith(ehw))
        t = f.table_with("熱泵相當用電功率HPC=2.08")
        fill_place(cell(t, 3, 2), n(v["hpc"]))
        t = f.table_with("熱水HpEUI")
        for k, val in enumerate((n(r.hpeui), n(r.eteui), n(w["a"], 3), n(w["b"], 3), n(w["c"], 3), n(w["d"], 3),
                                 n(r.index, 3))):
            fill_place(cell(t, k, 2), val)
            replace(cell(t, k, 3), "_", "")
    else:
        _drop_from(f, f.para("內含中央熱水系統非住宅建築EEI計算"), ("建築能效得分計算",))
        replace(f.para("一般非中央熱水系統之非住宅類建築EEI計算"), "(無符合者免填且刪除此項)", "")
        _elev(f.table_with("電梯服務樓層j", 0), x)
        t = f.table_with("電梯EtEUI")
        for k, val in enumerate((n(r.eteui), n(w["a"], 3), n(w["b"], 3), n(w["c"], 3), n(r.index, 3))):
            fill_place(cell(t, k, 2), val)
    t = f.table_with("建築能效SCOREEE(自行判斷)")
    lo = r.index <= 0.8
    fill_place(cell(t, 1, 2), n(r.score) if lo else "-")
    fill_place(cell(t, 2, 2), "-" if lo else n(r.score))
    _pv(f, x)
    sc = r.scale
    t = f.table_after("建立評分尺度")
    for k, val in enumerate((sc.euin, sc.euig, sc.euim, sc.euimax), 1):
        fill_place(cell(t, k, 2), n(val))
    t = f.table_after("耗電密度指標EUI*、碳排密度指標CEI*")
    hi = r.score > 50
    fill_place(cell(t, 1, 2), n(r.eui_star) if hi else "-")
    fill_place(cell(t, 2, 2), "-" if hi else n(r.eui_star))
    fill_place(cell(t, 3, 2), n(r.cei_star))
    fill_place(cell(t, 4, 2), n(r.teui))
    fill_place(cell(t, 5, 2), n((r.esr or 0) * 100, 1) + "%")
    replace(cell(t, 5, 3), "_", "")
    _drop_from(f, f.para("淨零建築NZB評估計算"), ("建築能效等級判定",))
    t = next(t for t in f.tables if G._labels(rows(t)[0])[:1] == ["系統得分"])
    fill_place(cell(t, 0, 1), n(x.rs4))
    fill_place(cell(t, 1, 1), x.grade)


def _pv(f, x):
    v = x.v
    head = f.para("再生能源之建築能效SCOREEE*優惠計算")
    if not x.pv:
        _drop_from(f, head, ("建立評分尺度",))
        return
    replace(head, "(無符合者免填且刪除此項)", "")
    if x.pv == "A":
        _drop_from(f, f.para("發電量優惠計算法"), ("建立評分尺度",))
        t = f.table_with("PV設置面積=")
        fill_place(cell(t, 0, 1), "-")
        fill_place(cell(t, 1, 1), manual())
        fill_place(cell(t, 2, 1), manual())
        fill_place(cell(t, 3, 1), n(min(v["pv_rs"], 1.0)))
        fill_place(cell(t, 4, 1), n(v["pv_t"], 1))
        fill_place(cell(t, 5, 1), n(x.gamma, 3))
        fill_place(cell(t, 6, 1), n(x.final))
        for k in (4, 5, 6):
            replace(cell(t, k, 2), "_", "")
    else:
        _drop_from(f, f.para("PV面積優惠計算法"), ("發電量優惠計算法",))
        t = f.table_with("修正後能效指標EEI*")
        fill_place(cell(t, 0, 1), n(x.ge, 0))
        fill_place(cell(t, 1, 1), n(x.eei_b, 3))
        fill_place(cell(t, 2, 1), n(x.final))
        replace(cell(t, 2, 2), "_", "")


# ------------------------------------------------------------------ 主程式
def build(path, m, v, rep, info, key="BC2023+BERSn2024"):
    f = O.Form(key)
    x = X(rep, info)
    x.y26 = m.edition.startswith("2026")
    x.k26, x.central = m.btype[:2], bool(v.get("central", True))
    G.front(f, x, af=x.af, system="BERSn")
    _summary(f, x)
    _d1(f, x)
    for t in [t for t in f.tables if "等級標示" in text(rows(t)[0])]:
        _thr(t, x)
    _energy_sheet(f, x)
    _calc(f, x)
    if not x.case.startswith("新案"):
        G.change_head(f, x)
    G.optional(f, x)
    if x.y26:
        use_2026(f, x, "BC")
    G.energy_only(f)                                   # 評定書只留日常節能
    tidy_breaks(f)
    f.save(path)
    return key
