"""舊版 EEWH 日常節能（分項評估法）評定書：填官方製作格式
  BC2019（13-1 2019 BC 版）、BC2019更新（13-1 2019 BC 更新版）、RS2019（13-2）、GF2019（13-3）、
  BC2015、RS2015、GF2015、BC2012；
  2023 分項評估法：BC2023+BERSn2022（13-8，原規定）、BC2023+BERSn2024（13-12，2025 修正）、
  RS2023+R-BERS2022（13-9）、RS2023+R-BERSn2024（13-13）——官方註明「以分項評估法者，請填三、四」，
  建築能效（BERSn）結果表、D-4 與附錄三計算書不適用而刪除。

各年版前段表單相同（off_green.front）；日常節能部分有四處：評估資料總表、表D-1 各指標計分法、
表D-3 加權計算表、日常節能指標評估表。四處都依「標記文字 → 後面第一個佔位」依序填寫（Seq），
各年版只差標記清單。本軟體只算日常節能，其他八項指標保留官方紅字由申請人填寫。
"""
from __future__ import annotations

import re

from docx.oxml.ns import qn

from eewh_bers.suite.gui import off_green as G
from eewh_bers.suite.gui import official as O
from eewh_bers.suite.gui.off_eberse import tidy_breaks
from eewh_bers.suite.gui.official import cells, manual, put, replace, rows, text, tick

PH = re.compile(r"[ 　]*([○_＿□]+|-?\d+\.\d+(?![\d×*/(（]))")


def n(x, d=2):
    return None if x is None else x if isinstance(x, str) else G.num(x, d)


def clip(x, lo, hi):
    return max(lo, min(hi, x))


# ------------------------------------------------------------------ 依序填寫
class Seq:
    """在一段範圍內依文件順序找標記、填標記後的佔位（○、_、□ 或範本殘留的數字）。"""

    def __init__(self, scope):
        self.ps = [p for p in scope.iter(qn("w:p"))]
        self.k, self.pos = 0, 0
        self.missing = []

    def _find(self, marker):
        for k in range(self.k, len(self.ps)):
            s = text(self.ps[k])
            i = s.find(marker, self.pos if k == self.k else 0)
            if i >= 0:
                return k, i + len(marker)
        return None

    def put(self, marker, value):
        hit = self._find(marker)
        if hit is None:
            self.missing.append(marker)
            return False
        k, j = hit
        self.k, self.pos = k, j
        if value is None:
            return True
        p = self.ps[k]
        m = PH.match(text(p), j)
        if m and not text(p)[m.end(1):m.end(1) + 2].startswith(("合格", "不合")):
            O._splice(p, m.start(1), m.end(1), str(value))
            self.pos = m.start(1) + len(str(value))
            return True
        for q in range(k + 1, min(k + 3, len(self.ps))):      # 佔位在下一段（評估資料總表）
            s = text(self.ps[q])
            mm = re.search(r"[○_＿]+", s)
            if mm and re.fullmatch(r"[\s○_＿]+", s):
                O._splice(self.ps[q], mm.start(), mm.end(), str(value))
                self.k, self.pos = q, mm.start() + len(str(value))
                return True
        s = text(p)
        m = re.match(r"[ 　]*(?=，|$)", s[j:])
        if m and O._splice(p, j, j, str(value)):          # 範本漏印佔位（標記後直接換行或接「，」）→ 補在標記後
            self.pos = j + len(str(value))
            return True
        self.missing.append(marker)
        return False

    def ok(self, flag):
        """下一組「□合格／□不合格」依 flag 勾選；flag None 不勾（但仍跳過這一組）。"""
        for k in range(self.k, len(self.ps)):
            s = text(self.ps[k])
            if "合格" not in s or "□" not in s and "■" not in s and "█" not in s:
                continue
            if k == self.k and s.find("合格", self.pos) < 0:
                continue
            # 範本預先塗黑的「█合格」先還原成 □
            replace(self.ps[k], "█", "□")
            if "不合格" in s:                                 # 同段
                if flag is not None:
                    tick(self.ps[k], "合格" if flag else "不合格")
                self.k, self.pos = k, len(s)
                return
            nxt = k + 1
            while nxt < len(self.ps) and "不合格" not in text(self.ps[nxt]):
                nxt += 1
            if nxt < len(self.ps):
                replace(self.ps[nxt], "█", "□")
            if flag is not None:
                tick(self.ps[k] if flag else self.ps[nxt], "合格" if flag else "不合格")
            self.k, self.pos = min(nxt, len(self.ps) - 1), 10 ** 6
            return

    def run(self, items):
        for mk, val in items:
            if mk is OK:
                self.ok(val)
            else:
                self.put(mk, val)
        return self


OK = object()


# ------------------------------------------------------------------ 計算值
class X(G.Ctx):
    """日常節能各項數值（字串，None＝無資料留待人工，'-'＝不適用）。"""

    def __init__(self, key, m, v, rep, info):
        super().__init__(info)
        self.key, self.m, self.v, self.rep = key, m, v, rep
        d = rep.data
        out = rep.outputs
        self.eev, self.eac, self.el = out.get("eev", v.get("eev")), out.get("eac", v.get("eac")), out.get("el", v.get("el"))
        it = d.get("itemized")
        if it is not None:
            self.score = {i.key: i.score for i in it.items}
            self.total = it.total if it.base is None else it.base     # 2023：RS4（優惠前）；it.total 為 RS4*
            self.final, self.gamma = it.total, it.gamma
        else:
            self.score = {k.split()[0]: s for k, s, _, _ in d.get("items") or []}
            self.total = sum(self.score.values())
        self.year = key[2:6] if key[:2] in ("BC", "RS", "GF") else ""
        self.ed = m.edition[:4]
        self.rev = key == "BC2019更新"
        self.y23 = key in B23
        self.r24 = self.y23 and rep.data.get("rule23") == "2024"     # 2025-07-01 修正規定（BW、INAC、R≦0.4）
        self.house = v.get("house") == "透天住宅"
        self._eev()
        self._eac()
        self._el()
        if self.eac is None and self.parts:
            a = sum(p[1] or 0 for p in self.parts)
            self.eac = (sum((p[1] or 0) * p[2] for p in self.parts) / a) if a else self.parts[0][2]

    # ---- 外殼
    def _eev(self):
        d = self.rep.data
        self.ev = self.evc = self.evmin = None
        r = d.get("eev_calc")
        if r is not None:
            nums = [float(str(x[1]).replace(",", "")) for x in r.rows[:3]]
            self.ev, self.evc, self.evmin = nums
        e15 = d.get("eev15")
        if e15:
            self.ev, self.evc = e15["ev"], e15["evc"]

    # ---- 空調
    def _eac(self):
        v, d = self.v, self.rep.data
        self.cA = self.rt = self.vac = self.hsc = self.hscc = None
        self.ab = {}
        self.ace = self.bw = None
        self.sum_missing = []
        self.eac_c = self.eac_s = self.eac_i = None
        self.iA = None
        self.ar = {}
        self.parts = []                                  # [(名稱, 面積, EAC)]
        e15 = d.get("eac15")
        if e15:
            self.vac = e15["vac"]
            for name, area, e in e15.get("parts") or []:
                self.parts.append((name, area, e))
                if name == "中央空調":
                    self.cA, self.eac_c = area, e
                else:
                    self.iA, self.eac_i = area, e
            c = e15.get("central") or {}
            if c.get("small"):
                self.eac_s, self.eac_c = self.eac_c, None
            else:
                self.ab = {k: c[k] for k in ("a1", "a2", "a3", "a4", "b1", "b2", "b3", "c1", "c2", "c3", "c4", "c5")
                           if k in c}
                self.hsc, self.hscc = c.get("hsc"), c.get("hscc")
            self.rt = e15.get("rt")
            if e15.get("indiv"):
                self.ar = {1: e15["indiv"]["ar"], 2: e15["indiv"]["ar2"]}
            return
        b = next((b for b in self.rep.books or [] if b.get("central") or b.get("indiv") or b.get("small")), None)
        if b is None:
            return
        self.vac = float(v.get("c_vac") or v.get("vac") or 1.0)
        c = b.get("central")
        areas_c, eacs_c = [], []
        if c:
            self.cA, self.eac_c = b.get("c_area"), c["eac"]
            self.rt = c["hc"]
            if c.get("hsc"):
                self.hsc, self.hscc = c["hsc"]["hsc"], c["hsc"]["hscc"]
            ab = dict(a1=c["prs"], a2=c["prf"], a3=c["prp"], a4=c["prt"], b1=c["rs"], b2=c["rf"], b3=c["rp"])
            self.ace, self.bw = c.get("ace"), c.get("bw")
            if self.rev or self.ed == "2023":
                ab["R"] = c["r_sum"]
            else:
                from eewh_bers.suite.gui.off_ac19 import _groups19
                g = _groups19(c)
                ab.update(c1=g["Rs"], c2=g["Rf"], c3=g["Rp"], c4=g["Rt"], c5=g["Rm"])
            self.ab = ab
            areas_c.append(self.cA or 0)
            eacs_c.append(self.eac_c)
        for s, e in b.get("small") or []:
            areas_c.append(s.area)
            eacs_c.append(e)
        if b.get("small") and not c:
            a = sum(areas_c)
            self.cA = a
            self.eac_s = sum(x * y for x, y in zip(areas_c, eacs_c)) / a if a else eacs_c[0]
            self.rt = None
        if c or b.get("small"):
            a = sum(areas_c)
            self.parts.append(("中央空調", a, sum(x * y for x, y in zip(areas_c, eacs_c)) / a if a else eacs_c[0]))
        i = b.get("indiv")
        if i:
            self.iA, self.eac_i = i["area"], i["eac"]
            self.ar = {g: i["ratios"].get(g, 0.0) for g in (1, 2, 3, 4)}
            self.parts.append(("個別空調", self.iA, self.eac_i))

    # ---- 照明
    def _el(self):
        d = self.rep.data
        self.ier = self.idr = None
        self.betas = (None, None, None)
        self.nw = self.lpda = self.beta = self.nwb = None
        e = d.get("el15")
        if e:
            self.ier, self.idr, self.betas = e["ier"], e["idr"], e["b"]
        r = d.get("el_rev")
        if r is not None:
            tab = r.tables[0][2]
            self.nw = sum(float(x[3].replace(",", "")) for x in tab)
            num = float(r.rows[0][1].replace(",", ""))
            self.lpda = float(r.rows[1][1].replace(",", ""))
            self.beta = num / self.nw if self.nw else None
            self.nwb = num

    # ---- 共用
    def s(self, k, d=2):
        return n(self.score.get(k), d)

    def ok_eev(self):
        if self.eev is None:
            return None
        if self.ed in ("2012", "2015"):
            return self.eev <= 0.8 + 1e-9
        return self.eev >= 0.2 - 1e-9 and (not self.r24 or self.eev <= 1.0 + 1e-9)

    @property
    def eacc(self):
        if self.y23:
            return 0.9 if self.key.startswith("RS") else 0.8
        return 0.8 if self.ed in ("2012", "2015") or self.rev else 0.9

    @property
    def elc(self):
        if self.y23:
            return 0.9 if self.key.startswith("RS") else 0.8
        return {"2012": 0.7, "2015": 0.8}.get(self.ed, 0.8 if self.rev else 1.0)


def _le(a, b):
    return None if a is None else a <= b + 1e-9


# ------------------------------------------------------------------ 評估資料總表
def _summary(f, x):
    t = next(t for t in f.tables if len(rows(t)) >= 3 and "評估結果" in text(rows(t)[2])
             and "日常" in re.sub(r"\s", "", text(rows(t)[2])))
    if "建物概要：" in text(rows(t)[1]):
        replace(rows(t)[1], "_", "")
        G.after(rows(t)[1], "建物概要：", x.i("建築物概要"))
    box = rows(t)[2]
    ps = list(box.iter(qn("w:p")))
    k = next(i for i, p in enumerate(ps) if re.sub(r"\s", "", text(p)).startswith("日常節能"))
    j = k - 1
    while j >= 0 and "□" not in text(ps[j]):
        j -= 1
    tick(ps[j], "")
    if x.key.startswith("GF"):
        return _summary_gf(t, x)
    sq = Seq(box)
    sq.k = k
    x.sum_missing = sq.missing
    if x.y23:
        eq = [p for p in sq.ps[k:] if re.match(r"(熱水|爐台|排風|電梯)\s*設備=", text(p).strip())]
        for p in eq:                                     # 2022 版「熱水設備=」等後面沒印佔位 → 補「_」；「電梯 設備」多一空格
            replace(p, "電梯 設備=", "電梯設備=")
            if text(p).rstrip().endswith("設備="):
                O._splice(p, len(text(p)), len(text(p)), "_")
        sq.run(_summary23(x))
        for p in eq:                                     # 設計值欄只容約 3 字：較長的設備名改 8pt，避免換行把總表擠成兩頁
            val = text(p).split("=", 1)[1].strip()
            if sum(0.5 if c.isascii() else 1 for c in val) > 2.5:
                _shrink_after(p, text(p).index("=") + 1, "16")
        return
    sym = {"RS": [("EEV=", n(x.eev)), ("RS41=", x.s("RS41")), ("Uaw=", n(x.v.get("Uaw") or x.v.get("uaw"))),
                  ("RS42=", x.s("RS42")), ("Uawc=", n(x.uawc)), ("Uaf=", n(x.v.get("Uaf") or x.v.get("uaf"))),
                  ("RS43=", x.s("RS43")), ("Uafc=", n(x.uafc)), (OK, x.ok_eev()),
                  ("EAC=", n(x.eac)), ("RS44=", x.s("RS44")), (OK, _le(x.eac, x.eacc)),
                  ("EL=", n(x.el)), ("RS45=", x.s("RS45")), (OK, _le(x.el, x.elc)),
                  ("Σ(Eqi×Ui)=", x.s("RS46")), ("RS46=Σ(Eqi×Ui)=", x.s("RS46"))],
           "BC": [("EEV=", n(x.eev)), ("RS41=", x.s("RS41")), (OK, x.ok_eev()),
                  ("EAC=", n(x.eac)), ("RS42=", x.s("RS42")), (OK, _le(x.eac, x.eacc)),
                  ("EL=", n(x.el)), ("RS43=", x.s("RS43")), (OK, _le(x.el, x.elc))]}[x.key[:2]]
    sq.run(sym)


def _shrink_after(p, i, sz):
    """段落第 i 字之後的 run 改字級（half-point）。"""
    for t, r, s0, e0 in O._tmap(p):
        if e0 <= i:
            continue
        rpr = r.find(qn("w:rPr"))
        if rpr is None:
            rpr = r.makeelement(qn("w:rPr"), {})
            r.insert(0, rpr)
        for tag in ("w:sz", "w:szCs"):
            e = rpr.find(qn(tag))
            if e is None:
                e = rpr.makeelement(qn(tag), {})
                at = next((c for c in rpr if c.tag in (qn("w:szCs"), qn("w:highlight"), qn("w:u"), qn("w:vertAlign"),
                                                     qn("w:lang"))), None)
                at.addprevious(e) if at is not None else rpr.append(e)
            e.set(qn("w:val"), sz)


def _ok23(e, c):
    """2023：設計值 ≦ 基準且 ≧ 0.40。"""
    return None if e is None else e <= c + 1e-9 and e >= 0.4 - 1e-9


def _summary23(x):
    if x.key.startswith("BC"):
        f = ("RS41=11.30×【EEV-0.20】=", "RS42=53.30×【0.80-EAC】=", "RS43=23.30×【0.80-EL】=")
    else:
        f = ("RS41=10.00×【EEV】=", "RS42=13.80×【0.90-EAC】=", "RS43=8.00×【0.90-EL】=")
    out = [("EEV=", n(x.eev)), (f[0], x.s("RS41")), (OK, x.ok_eev()),
           ("EAC=", n(x.eac)), (f[1], x.s("RS42")), (OK, _ok23(x.eac, x.eacc)),
           ("EL=", n(x.el)), (f[2], x.s("RS43")), (OK, _ok23(x.el, x.elc))]
    if x.key.startswith("RS"):
        d = _rs_equip(x)
        out += [("熱水設備=", d[0]), ("RS44=【能源效率分級標示】", x.s("RS44")),
                ("爐台設備=", d[1]), ("RS45=【能源效率分級標示】", x.s("RS45")),
                ("排風設備=", d[2]), ("RS46= 【節能排風系統】", x.s("RS46") or "-"),
                ("設備=", d[3]), ("RS47= 【節能電梯系統】", x.s("RS47") or "-")]
    return out + [("SCOREEE=", "-"), ("( SCOREEE-50.00)/40.00=", "-")]


SHORT23 = {"熱泵熱水器（有節能標章）": "熱泵", "熱泵熱水器（無節能標章）": "熱泵", "電熱瞬熱型熱水器": "瞬熱",
           "IH 電磁爐": "IH", "鹵素爐／電陶爐": "鹵素爐",
           "CO 偵測變頻控制（4）": "變頻", "節能標章風機（3）": "標章", "一般（0）": "一般", "無地下停車場（0）": "無",
           "VVVF 永磁同步+電力回生（4）": "永磁回生", "VVVF 永磁同步（3）": "永磁", "VVVF 螺旋齒輪+電力回生（3）": "螺旋回生",
           "VVVF 螺旋齒輪（2）": "螺旋", "ACVV（0）": "ACVV"}


def _rs_equip(x):
    """2023 RS 熱水、爐台、排風、電梯的設計值（短寫：能效等級或設備種類，總表與表D-1 欄寬都只容幾個字；透天無排風、電梯）。"""
    v = x.v

    def units(key):
        out = []
        for r in v.get(key) or []:
            if int(r.get("count") or 0) > 0:
                s = SHORT23.get(r["kind"]) or r.get("grade") or "一級"
                if s not in out:
                    out.append(s)
        return "、".join(out) or None

    def multi(key, single, wkey):                      # RS46／RS47：有填多系統表格時列出各種類
        ks = []
        for r in v.get(key) or []:
            if float(r.get(wkey) or 0) > 0 and SHORT23.get(r.get("kind")) and SHORT23[r["kind"]] not in ks:
                ks.append(SHORT23[r["kind"]])
        return "、".join(ks) or SHORT23.get(v.get(single))

    return (units("hw_units"), units("stove_units"),
            "-" if x.house else multi("park_units", "RS46", "area"), "-" if x.house else multi("elev_units", "RS47", "count"))


def _summary_gf(t, x):
    sq = Seq(rows(t)[2])
    c = x.cost is not None
    d = (lambda val: "-") if c else (lambda val: val)
    w = x.gf_w if x.ed == "2019" else (None, None, None)
    if x.ed == "2019":
        env = [("EEV =", d(n(x.eev)))], [("EEV c=", d("0.20")), (OK, None if c else x.ok_eev())]
    else:
        aw, awc = x.v.get("awsg"), x.v.get("awsgc")
        env = [("AWSG=", d(n(aw)))], [("AWSGc=", d(n(awc))), (OK, None if c or not aw or not awc else _le(aw / awc, 0.8))]
    sq.run(env[0] + [("Ren1=", x.r(1))])
    _gf_w_ts(sq, w[0], x.ts(1))
    sq.run(env[1] + [("EAC=", d(n(x.eac))), ("Ren2=", x.r(2))])
    _gf_w_ts(sq, w[1], x.ts(2))
    sq.run([("EACc=", d(n(x.eacc))), (OK, None if c else _le(x.eac, x.eacc)), ("EL=", d(n(x.el))), ("Ren3=", x.r(3))])
    _gf_w_ts(sq, None, x.ts(3))
    sq.run([("ELc=", d(n(x.elc))), (OK, None if c else _le(x.el, x.elc))])
    if x.ed == "2015":                                   # 2015 能源成本列無「DEC=」字樣：第一個 _ 補標記
        k = next(i for i in range(sq.k, len(sq.ps)) if "能源成本評估法" in text(sq.ps[i]))
        replace(sq.ps[k + 1], "_", "DEC=", 1)
    sq.run([("DEC=", n(x.cost[1], 0) if c else "-"), ("Ren4=", x.r(4))])
    _gf_w_ts(sq, None, x.ts(4))


def _gf_w_ts(sq, w, ts):
    """GF 總表：配分「18 / 9」改成本案配分，下一個「_」或 0.00 填得分。"""
    if w is not None:
        for q in sq.ps[sq.k:sq.k + 4]:
            if re.fullmatch(r"\s*\d+ / \d+\s*", text(q)):
                replace(q, text(q).strip(), w, 1)
                sq.k = sq.ps.index(q)
                break
    for q in range(sq.k + 1, min(sq.k + 4, len(sq.ps))):
        s = text(sq.ps[q]).strip()
        if re.fullmatch(r"[_＿○]+|0\.00", s):
            replace(sq.ps[q], s, ts or "0.00", 1)
            sq.k, sq.pos = q, 10 ** 6
            return


# ------------------------------------------------------------------ 表D-1
def _d1(f, x):
    if x.key.startswith("GF"):
        return _d1_gf(f, x)
    if x.y23:
        return _d1_23(f, x)
    t = next(t for t in f.tables if re.sub(r"\s", "", text(rows(t)[0])).startswith("九大指標"))
    vals = {"EEV": n(x.eev), "EAC": n(x.eac), "EL": n(x.el), "Uaw": n(x.v.get("Uaw") or x.v.get("uaw")),
            "Uaf": n(x.v.get("Uaf") or x.v.get("uaf"))}
    base = {"Uawc": n(getattr(x, "uawc", None)), "Uafc": n(getattr(x, "uafc", None))}
    bclass = x.v.get("bclass") or ""
    for tr in rows(t):
        cs = cells(tr)
        ls = [re.sub(r"\s", "", text(c)) for c in cs]
        sym = next((k for k, s in enumerate(ls) if re.fullmatch(r"(EEV|EAC|EL|Uaw|Uaf)=", s)), None)
        rs = next((k for k, s in enumerate(ls) if re.match(r"RS4\d", s)), None)
        if rs is None or not any("節能" in s or "設備" in s or s in ("辦公類", "百貨類", "醫院類", "旅館餐飲類", "學校類",
                                                                   "大型空間類", "其他類") for s in ls):
            continue
        key = ls[rs][:4]
        cls = next((s for s in ls if s.endswith("類") and s != "住宿類"), None)
        if cls and x.ed in ("2012", "2015") and not bclass.startswith(cls[:2]):
            for c in cs[sym + 1:sym + 2] + cs[rs + 1:rs + 2]:
                replace(c, "_", "")
            continue
        box = next((k for k, s in enumerate(ls) if s == "□"), None)
        if box is not None:
            G.tick_cell(cs[box])
        if sym is not None:
            O.fill_place(cs[sym + 1], vals[ls[sym][:-1]])
            if "_" in text(cs[sym + 3]):
                O.fill_place(cs[sym + 3], base.get(ls[sym + 2][:-1]))
        elif key == "RS46":
            for c in cs[box + 1:rs]:
                replace(c, "_", "")
            put(cs[box + 1], "Σ(Eqi×Ui)")
            put(cs[box + 2], x.s("RS46"))
        s = text(cs[rs])
        mm = re.search(r"=\s*[\d.]+\s*\(\s*取上限[\d.]+\s*\)\s*$|=\s*\(\s*取上限[\d.]+\s*\)\s*$|=\s*\d+\.\d+\s*$", s)
        if mm and "連棟" not in s:                       # 範本殘留算例（RS2019更新）→ 清掉
            replace(cs[rs], s[mm.start():], "=", 1)
        O.fill_place(cs[rs + 1], x.s(key))
    tot = next((tr for tr in rows(t) if "合計總分" in text(tr)), None)
    _ = tot


def _d1_23(f, x):
    t = next(t for t in f.tables if re.sub(r"\s", "", text(rows(t)[0])).startswith("九大指標"))
    vals = {"EEV": n(x.eev), "EAC": n(x.eac), "EL": n(x.el)}
    eq = dict(zip(("RS44", "RS45", "RS46", "RS47"), _rs_equip(x))) if x.key.startswith("RS") else {}
    for tr in rows(t):
        cs = cells(tr)
        ls = [re.sub(r"\s", "", text(c)) for c in cs]
        rs = next((k for k, s in enumerate(ls) if re.match(r"RS4\d?=", s)), None)
        box = next((k for k, s in enumerate(ls) if s == "□"), None)
        if rs is None or box is None:
            continue
        s = text(cs[rs])
        mm = re.search(r"=\s*-?[\d.]+\s*\(\s*取上限[\d.]+\s*\)\s*$", s)
        if mm:                                           # 範本殘留算例 → 清掉
            replace(cs[rs], s[mm.start():], "=", 1)
        key = ls[rs][:4]
        if key == "RS4=":                               # 建築能效列：分項評估法不適用
            for c in cs[box + 1:]:
                replace(c, "_", "-")
            continue
        sc = x.s(key)
        G.tick_cell(cs[box], sc is not None)
        sym = next((k for k, s in enumerate(ls) if re.fullmatch(r"(EEV|EAC|EL)=", s)), None)
        if sym is not None:
            O.fill_place(cs[sym + 1], vals[ls[sym][:-1]])
        else:                                            # 熱水、爐台、排風、電梯：設計值寫設備
            for c in cs[box + 1:rs]:
                replace(c, "_", "")
            put(cs[box + 1], eq.get(key) or "-")
        O.fill_place(cs[rs + 1], sc if sc is not None else "-")


def _d1_gf(f, x):
    t = next(t for t in f.tables if text(rows(t)[0]).startswith("申請項目") and "配分" in text(rows(t)[0]))
    trs = rows(t)
    head = next(tr for tr in trs if "日" in text(cells(tr)[1]) and "節" in text(cells(tr)[1]))
    G.tick_cell(cells(head)[0])
    for tr in trs:
        cs = cells(tr)
        ls = [re.sub(r"\s", "", text(c)) for c in cs]
        for i in (1, 2, 3, 4):
            k = next((j for j, s in enumerate(ls) if s.startswith(f"Ren{i}=")), None)
            if k is None:
                continue
            O.fill_place(cs[k + 1], x.r(i))
            w = x.gf_w[i - 1] if i < 4 and x.ed == "2019" else None
            if w and re.fullmatch(r"\d+/\d+", ls[k + 2]):
                replace(cs[k + 2], text(cs[k + 2]).strip(), w, 1)
            put(cs[-1], x.ts(i))


# ------------------------------------------------------------------ 表D-3
def _d3(f, x):
    t = next((t for t in f.tables if text(rows(t)[0]).startswith("空調節能EAC")), None)
    if t is None:
        return
    parts = x.parts
    tot = sum(a or 0 for _, a, _ in parts)
    fan = x.fan
    if fan:
        tot += fan[0]
    trs = rows(t)

    def fill(tr, area, e):
        cs = cells(tr)
        ratio = (area or 0) / tot if tot else (1.0 if e is not None else 0)
        put(cs[1], n(area) if area else "-")
        put(cs[2], f"{ratio * 100:.2f} %" if e is not None else "-")
        put(cs[3], n(e, 3) if e is not None else "-")
        put(cs[4], n(ratio * e, 3) if e is not None else "-")
        return ratio * e if e is not None else 0.0

    s = 0.0
    for tr in trs[1:]:
        lab = text(cells(tr)[0])
        if "中央" in lab:
            p = next((q for q in parts if q[0] == "中央空調"), None)
            s += fill(tr, p[1] if p else None, p[2] if p else None)
        elif "個別" in lab:
            p = next((q for q in parts if q[0] == "個別空調"), None)
            s += fill(tr, p[1] if p else None, p[2] if p else None)
        elif "負壓" in lab:
            s += fill(tr, fan[0] if fan else None, fan[1] if fan else None)
        elif "小計" in lab:
            cs = cells(tr)
            put(cs[1], n(tot) if tot else "-")
            put(cs[2], "100.00 %")
            put(cs[3], "")
            put(cs[4], n(s, 3))
    put(cells(trs[1])[5], n(x.eac))
    if not parts and x.eac is not None:                 # 直接輸入 EAC：只填加權結果
        for tr in trs[1:]:
            for c in cells(tr)[1:5]:
                replace(c, "_", "")
    tl = next((t for t in f.tables if text(rows(t)[0]).startswith("照明節能EL")), None)
    if tl is not None:
        _d3_el(tl, x)


def _d3_el(t, x):
    v = x.v
    a1, a2 = (float(v.get("unit_area") or 0), float(v.get("pub_area") or 0)) if v.get("unit_none") else (0.0, 0.0)
    trs = rows(t)
    if not (a1 or a2):                                   # 住宿單元有照明資料：全部以 EL 計
        for cs, vals in ((cells(trs[1]), ("-", "-", "-", "-")), (cells(trs[2]), ("-", "100.00 %", n(x.el, 3), n(x.el, 3))),
                         (cells(trs[3]), ("-", "100.00 %", "", n(x.el, 3)))):
            for c, val in zip(cs[1:5], vals):
                put(c, val)
        put(cells(trs[1])[5], n(x.el))
        return
    tot = a1 + a2
    e1 = 1.0 if x.ed == "2019" else 0.8
    for tr, a, e in ((trs[1], a1, e1), (trs[2], a2, x.el)):
        cs = cells(tr)
        put(cs[1], n(a))
        put(cs[2], f"{a / tot * 100:.2f} %")
        put(cs[3], n(e, 3))
        put(cs[4], n(a / tot * e, 3))
    cs = cells(trs[3])
    put(cs[1], n(tot))
    put(cs[2], "100.00 %")
    put(cs[3], "")
    put(cs[4], n((a1 * e1 + a2 * x.el) / tot, 3))
    put(cells(trs[1])[5], n((a1 * e1 + a2 * x.el) / tot))


# ------------------------------------------------------------------ 日常節能指標評估表
def _sheet(f, x):
    t = next(t for t in f.tables if "日常節能指標評估表" in text(rows(t)[0]))
    sq = Seq(t)
    sq.run(SHEETS[x.key](x))
    if x.key.startswith("GF"):
        _gf_tick(t, x)
    if x.y23:
        if x.gamma:
            _pv23(t, x)
            _dash_after(t, "五、")
        else:
            _dash_after(t, "四、再生能源之日常節能")
        if x.key.startswith("RS"):
            _house_ticks(t, x.house)
    if x.key == "GF2015":                                # 官方誤植：換算係數 a 的 Af1 係數，手冊式(2-3.8b)為 0.4
        replace(t, "0.90×Af1", "0.40×Af1")
    return sq


def _central_items(x, rs42c, small_mk, big_mk, labels):
    """B 中央空調：面積、容量、≦50RT、HSC、a/b/c、EAC'、子系統得分。"""
    has = x.eac_c is not None or x.eac_s is not None
    dash = "-" if (x.parts or x.eac is not None) and not has else None
    ab = x.ab
    out = [("Afc’ =", n(x.cA) if has else dash), ("主機總容量=", n(x.rt, 1) if x.rt else dash),
           ("Vac=", n(x.vac) if has and x.vac is not None else dash)]
    big = x.eac_c is not None
    out += [(small_mk, n(x.eac_s, 3) if x.eac_s is not None else "-" if has or dash else None),
            (OK, _le(x.eac_s, x.eacc) if x.eac_s is not None else None),
            ("HSC =ACsc/ACs=", n(x.hsc, 3) if x.hsc is not None else "-" if not big and (has or dash) else None),
            ("HSCc=", n(x.hscc) if x.hscc is not None else "-" if not big and (has or dash) else None),
            (OK, _le(x.hsc, x.hscc) if x.hsc is not None and x.hscc is not None else None)]
    for mk, k in labels:
        out.append((mk, n(ab.get(k), 3) if k in ab else "-" if not big and (has or dash) else None))
    out += [(big_mk, n(x.eac_c, 3) if big else "-" if has or dash else None),
            (OK, _le(x.eac_c, x.eacc) if big else None),
            (rs42c[0], n(rs42c[1](x.eac_c if big else x.eac_s)) if has else dash)]
    return out


def _el19(x):
    b = x.betas
    return [("IER=", n(x.ier)), ("IDR=", n(x.idr)), ("β2=", n(b[0])), ("δ1=", n(b[1])), ("δ2=", n(b[2]))]


def _el15(x):
    b = x.betas
    return [("IER=", n(x.ier)), ("IDR=", n(x.idr)), ("β1=", n(b[0])), ("β2=", n(b[1])), ("β4=", n(b[2]))]


def _sheet_bc19(x):
    rev = x.rev
    f42 = (lambda e: clip(53.3 * (0.8 - e) * x.bonus, 0, 16)) if rev else (lambda e: clip(36 * (0.9 - e) / 0.9, 0, 16))
    out = [("EVc=", n(x.evc)), ("EVmin=", n(x.evmin)), ("EV=", n(x.ev)),
           ("(EVc-EV)/(EVc-EVmin)=", n(x.eev)), (OK, x.ok_eev()), ("RS41=11.3×EEV =", x.s("RS41"))]
    if rev:
        lab = [("a1=PRs=", "a1"), ("COPi×HTi)=", "b1"), ("R=Σα×ri=", "R"), ("a2=PRf=", "a2"), ("Σ(PFci)=", "b2"),
               ("a3=PRp=", "a3"), ("Σ(PPci)=", "b3")]
        out += _central_items(x, ("RS42’=53.3×【(0.80-EAC’)×(1.0+0.1×T×Rs】=", f42), "EAC’=(1.0-EE)=",
                              "a4xb4]-R=", lab + [("T=", "T"), ("a4=PRt=", "a4"), ("Rs=", "Rs")])
    else:
        lab = [("a1=PRs=", "a1"), ("COPi)=", "b1"), ("Rm=", "c5"), ("c1=Rs=", "c1"), ("a2=PRf=", "a2"),
               ("Σ(PFci)=", "b2"), ("c2=Rf=", "c2"), ("a3=PRp=", "a3"), ("Σ(PPci)=", "b3"), ("c3=Rp=", "c3"),
               ("a4=PRt=", "a4"), ("c4=Rt=", "c4")]
        out += _central_items(x, ("RS42’=36.0×【(0.90-EAC)/0.90】=", f42), "×Vac=", "c5)]=", lab)
    out += _indiv19(x, f42, "0.12×Ar4)】=" if rev else "×(2.0-Vac)=",
                    "RS42”=53.3×【(0.80-EAC”)×(1.0+0.1×T×Rs】=" if rev else "RS42”=36.0×【(0.90-EAC)/0.90】=")
    tot42 = ("RS42=53.3×【(0.80-EAC)×(1.0+0.1×T×Rs)】=" if rev else "RS42=(ΣRS42i×Afci)÷(ΣAfci)=")
    out += _fan(x, "RS42”’=53.3×【(0.80-EAC”’)×(1.0+0.1×T×Rs】=" if rev else "RS42”’=36.0×【(0.90-EAC)/0.90】=", f42)
    out += [(tot42, x.s("RS42"))]
    if rev:
        out += [("Σ(nij×wij)=", n(x.nw, 0)), ("Σ(LPDi×Ai)=", n(x.lpda, 0)), ("β=", n(x.beta, 3)),
                ("×β=", n(x.el)), (OK, _le(x.el, x.elc)),
                ("RS43=23.3×【(0.8-EL)×(1.0+0.1×T×Rs)】=", x.s("RS43")),
                ("RS41=11.3×EEV =", x.s("RS41")), ("RS41=11.3×EEV =", x.s("RS41")),
                ("RS42=53.3×【(0.80-EAC)×(1.0+0.1×T×Rs)】=", x.s("RS42")),
                ("RS42=(ΣRS42i×Afci)÷(ΣAfci)=", x.s("RS42")),
                ("RS43=23.3×【(0.8-EL)×(1.0+0.1×T×Rs)】=", x.s("RS43")), ("RS43=14.0×(1.0-EL)=", x.s("RS43"))]
    else:
        out += _el19(x) + [("δ2)=", n(x.el)), (OK, _le(x.el, x.elc)), ("RS43=14.0×(1.0-EL)=", x.s("RS43")),
                           ("RS41=11.3×EEV =", x.s("RS41")), ("RS42=(ΣRS42i×Afci)÷(ΣAfci)=", x.s("RS42")),
                           ("RS43=14.0×(1.0-EL)=", x.s("RS43"))]
    return out


def _indiv19(x, f42, eac_mk, rs_mk):
    has = x.eac_i is not None
    dash = "-" if (x.parts or x.eac is not None) and not has else None
    ar = x.ar
    out = [("Afc”=", n(x.iA) if has else dash), ("Vac=", n(x.vac) if has and x.vac is not None else dash)]
    out += [(f"Ar{g}=", n(ar.get(g), 3) if has else dash) for g in (1, 2, 3, 4)]
    out += [(eac_mk, n(x.eac_i, 3) if has else dash), (OK, _le(x.eac_i, x.eacc) if has else None),
            (OK, None), (rs_mk, n(f42(x.eac_i)) if has else dash)]
    return out


def _sheet_rs19(x):
    f44 = lambda e: clip(10.8 * (0.9 - e) / 0.9, 0, 6)       # noqa: E731
    lab = [("a1=PRs=", "a1"), ("COPi)=", "b1"), ("Rm=", "c5"), ("c1=Rs=", "c1"), ("a2=PRf=", "a2"),
           ("Σ(PFci)=", "b2"), ("c2=Rf=", "c2"), ("a3=PRp=", "a3"), ("Σ(PPci)=", "b3"), ("c3=Rp=", "c3"),
           ("a4=PRt=", "a4"), ("c4=Rt=", "c4")]
    v = x.v
    out = [("(SFc-SFmin)=", n(x.eev)), (OK, x.ok_eev()),
           ("Uaw=", n(v.get("Uaw"))), ("Uawc=", n(x.uawc)), ("Uaf=", n(v.get("Uaf"))), ("Uafc=", n(x.uafc)),
           ("RS41=8.00×EEV=", x.s("RS41")), ("Uawmin)=", x.s("RS42")), ("Uafmin)=", x.s("RS43"))]
    out += _central_items(x, ("RS42’=10.80×【(0.90-EAC)/0.90】=", f44), "×Vac=", "c5)]=", lab)
    out += _indiv19(x, f44, "×(2.0-Vac)=", "RS42”=10.80×【(0.90-EAC)/0.90】=")
    a1, a2 = (float(v.get("unit_area") or 0), float(v.get("pub_area") or 0)) if v.get("unit_none") else (None, None)
    out += [("Afi’=", n(a1) if a1 is not None else "-"), ("Afi”=", n(a2) if a2 is not None else "-")]
    out += _el19(x) + [("δ2)=", n(x.el)), (OK, _le(x.el, x.elc)),
                       ("RS45”=12.50×(1.0-EL) =", n(clip(12.5 * (1 - x.el), 0, 5)) if x.el is not None else None),
                       ("÷(Afi’+Afi”)=", x.s("RS45"))]
    out += _eq(x) + _totals_rs(x, ("×EEV=", "Uawmin)=", "Uafmin)="))
    return out


def _totals_rs(x, rs123):
    """RS 評估表 D 節 RS46 與「三、總系統得分」RS41～46。"""
    return [("RS46=Σ(Eqi×Ui)=", x.s("RS46"))] + [(mk, x.s(f"RS4{i}")) for i, mk in enumerate(
        rs123 + ("÷(Afc’+Afc”)=", "÷(Afi’+Afi”)=", "RS46=Σ(Eqi×Ui)="), 1)]


def _eq(x):
    """固定耗能設備 Eq1～Eq5：逐項選填時填得分，否則留人工。"""
    from eewh_bers.suite.methods.m_1215 import EQ
    yr = "2015" if x.ed == "2015" else "2019"
    got = {}
    for r in x.v.get("eq_rows") or []:
        if r.get("item") in EQ[yr]:
            k = r["item"].split()[0]
            got[k] = got.get(k, 0.0) + EQ[yr][r["item"]] * float(r.get("u") if r.get("u") not in (None, "") else 1.0)
    if not got:
        return []
    return [(f"{k}=", n(got.get(k, 0.0))) for k in ("Eq1", "Eq2", "Eq3", "Eq4", "Eq5")]


def _sheet_bc15(x):
    f42 = lambda e: clip(18.6 * (0.8 - e) / 0.8 + 1.5, 1.5, 12)  # noqa: E731
    v12 = x.ed == "2012"
    ev = [("EVc=", None)] if False else []
    out = ev + [("EEV=EV/EVc=", n(x.ev)), ("/", n(x.evc)), ("=", n(x.eev)), (OK, x.ok_eev()),
                ("+2.0=", x.s("RS41"))]
    if v12:
        lab = [("a1=PRs=", "a1"), ("COPi)=", "b1"), ("c5=Rm=", "c5"), ("c1=Rs=", "c1"), ("a2=PRf=", "a2"),
               ("c2=Rf=", "c2"), ("a3=PRp=", "a3"), ("c3=Rp=", "c3"), ("a4=PRt=", "a4"), ("c4=Rt=", "c4")]
        out += _central_items(x, ("RS42’=18.6×【(0.80-EAC)/0.80】+1.5=", f42), "COPc)=", "×c5=", lab)
    else:
        lab = [("a1=PRs=", "a1"), ("COPi)=", "b1"), ("Rm=", "c5"), ("c1=Rs=", "c1"), ("a2=PRf=", "a2"),
               ("Σ(PFci)=", "b2"), ("c2=Rf=", "c2"), ("a3=PRp=", "a3"), ("Σ(PPci)=", "b3"), ("c3=Rp=", "c3"),
               ("a4=PRt=", "a4"), ("c4=Rt=", "c4")]
        out += _central_items(x, ("RS42’=18.6×【(0.80-EAC)/0.80】+1.5=", f42), "×Vac=", "×Rm×Vac=", lab)
    out += _indiv15(x, f42, "RS42”=18.6×【(0.80-EAC)/0.80】+1.5=")
    out += [("÷(Afc’+Afc”)=", x.s("RS42"))]
    out += _el15(x) + [("β4)=", n(x.el)), (OK, _le(x.el, x.elc)),
                       ("+1.5=", x.s("RS43")), ("+2.0=", x.s("RS41")), ("÷(Afc’+Afc”)=", x.s("RS42")),
                       ("+1.5=", x.s("RS43"))]
    return out


def _indiv15(x, f, rs_mk, first="Afc”=", none_mk=None):
    eac_mk = "0.2×Ar”)=" if x.ed == "2012" else "×Vac ="
    none_mk = none_mk or ("EAC”=" if x.ed == "2012" else "EAC”=0.80×Vac =")
    has = x.eac_i is not None
    dash = "-" if (x.parts or x.eac is not None) and not has else None
    proof = has and bool(x.ar)
    out = [(first, n(x.iA) if has else dash)]
    if x.ed == "2015":
        out += [("Vac=", n(x.vac) if has else dash)]
    out += [("Ar’=", n(x.ar.get(1), 3) if proof else "-" if has or dash else None),
            ("Ar”=", n(x.ar.get(2), 3) if proof else "-" if has or dash else None),
            (eac_mk, n(x.eac_i, 3) if proof else "-" if has or dash else None),
            (OK, _le(x.eac_i, x.eacc) if proof else None),
            (none_mk, n(x.eac_i, 3) if has and not proof else "-" if has or dash else None),
            (OK, _le(x.eac_i, x.eacc) if has and not proof else None),
            (rs_mk, n(f(x.eac_i)) if has else dash)]
    return out


def _sheet_rs15(x):
    f44 = lambda e: clip(10.0 * (0.8 - e) / 0.8 + 1.5, 0, 6)   # noqa: E731
    v = x.v
    out = [("EEV=EV/EVc=", n(x.ev)), ("/", n(x.evc)), ("=", n(x.eev)), ("EEVc=", "0.80"), (OK, x.ok_eev()),
           ("Uaw=", n(v.get("uaw"))), ("Uaf=", n(v.get("uaf"))),
           ("+2.0=", x.s("RS41")), ("(3.00-Uaw)=", x.s("RS42")), ("(5.50-Uaf)=", x.s("RS43"))]
    out += _indiv15(x, f44, "RS44’=10.00×【(0.80-EAC)/0.80】＋1.5=", first="Afc’=", none_mk="EAC’ =0.80×Vac =")
    lab = [("a1=PRs=", "a1"), ("COPi)=", "b1"), ("Rm=", "c5"), ("c1=Rs=", "c1"), ("a2=PRf=", "a2"),
           ("Σ(PFci)=", "b2"), ("c2=Rf=", "c2"), ("a3=PRp=", "a3"), ("Σ(PPci)=", "b3"), ("c3=Rp=", "c3"),
           ("a4=PRt=", "a4"), ("c4=Rt=", "c4")]
    c = _central_items(x, ("RS44’’=10.00×【(0.80-EAC)/0.80】+1.5=", f44), "\x00", "×Rm×Vac=", lab)
    c[0] = ("Afc” =", c[0][1])
    out += [it for it in c if it[0] not in ("\x00", "HSC =ACsc/ACs=", "HSCc=")
            and not (it[0] is OK and c[c.index(it) - 1][0] in ("\x00", "HSCc="))]
    a1, a2 = (float(v.get("unit_area") or 0), float(v.get("pub_area") or 0)) if v.get("unit_none") else (None, None)
    out += [("÷(Afc’+Afc”)=", x.s("RS44")), ("Afi’=", n(a1) if a1 is not None else "-"),
            ("Afi”=", n(a2) if a2 is not None else "-")]
    out += _el15(x) + [("β4)=", n(x.el)), (OK, _le(x.el, x.elc)),
                       ("RS45”=9.00×【(0.80-EL)/0.80】+1.5=",
                        n(clip(9 * (0.8 - x.el) / 0.8 + 1.5, 0, 5)) if x.el is not None else None),
                       ("÷(Afi’+Afi”)=", x.s("RS45"))]
    out += _eq(x) + _totals_rs(x, ("+2.0=", "(3.0-Uaw)=", "(5.5-Uaf)="))
    return out


def _fan(x, rs_mk, f):
    """B3 負壓風扇系統。BC2019 原規定版面順序 Va、Vp*、Vp，其他 Afc”’、Va、Vp、Vp*。"""
    fan, v = x.fan, x.v
    dash = "-" if x.parts or x.eac is not None else None
    if fan:
        vals = dict(a=n(fan[0]), va=n((v.get("fan_vt") or 0) / (v.get("fan_ar") or 1)), vp=n(v.get("fan_vp")),
                    vps=n(v.get("fan_vps")), e=n(fan[1], 3), rs=n(f(fan[1])))
    else:
        vals = dict.fromkeys(("a", "va", "vp", "vps", "e", "rs"), dash)
    order = (("Va=Vt/Ar=", "va"), ("Vp*=", "vps"), ("Vp=", "vp")) if x.key == "BC2019" else \
        (("Afc”’=", "a"), ("Va=Vt/Ar=", "va"), ("Vp=", "vp"), ("Vp*=", "vps"))
    return [(mk, vals[k]) for mk, k in order] + [("Vp)=", vals["e"]), (rs_mk, vals["rs"])]


def _gf_opts(x, opt1, opt2, tot):
    """GF 選項1（逐項）／選項2（能源成本）：未採用的一側填「-」。"""
    c = x.cost is not None
    dash = lambda its: [(mk, None if mk is OK else "-") for mk, _ in its]   # noqa: E731
    return (dash(opt1) if c else opt1) + (opt2 if c else dash(opt2)) + tot


def _sheet_gf(x):
    f2 = lambda e: n(clip(1.67 - 1.67 * e, 0, 1), 3)              # noqa: E731
    c = x.cost
    opt2 = [("SEC=", n(c[0], 0) if c else None), ("DEC=", n(c[1], 0) if c else None),
            ("Ren4=3.0×(SEC-DEC)/SEC=", x.r(4))]
    lab = [("a1=PRs=", "a1"), ("COPi)=", "b1"), ("Rm=", "c5"), ("c1=Rs=", "c1"), ("a2=PRf=", "a2"),
           ("Σ(PFci)=", "b2"), ("c2=Rf=", "c2"), ("a3=PRp=", "a3"), ("Σ(PPci)=", "b3"), ("c3=Rp=", "c3"),
           ("a4=PRt=", "a4"), ("c4=Rt=", "c4")]
    if x.ed == "2019":
        opt1 = [("Rvi=", None), ("Uar=", None), ("EVc=", n(x.evc)), ("EVmin=", n(x.evmin)), ("EV=", n(x.ev)), ("(EVc-EV)/(EVc-EVmin)=", n(x.eev)),
                (OK, x.ok_eev()), ("Ren1=EEV=", x.r(1))]
        opt1 += _central_items(x, ("Ren2’=1.67-1.67×EAC’=", f2), "×Vac=", "c5)]=", lab)
        opt1 += _indiv19(x, f2, "×(2.0-Vac)=", "Ren2”=1.67-1.67×EAC’’=")
        opt1 += _fan(x, "Ren2’”=1.67-1.67×EAC’’’=", f2)
        opt1 += [("Ren2= (ΣRS42i×Afci)÷(ΣAfci)=", x.r(2))]
        opt1 += _el19(x) + [("δ2)=", n(x.el)), (OK, _le(x.el, x.elc)), ("Ren3=2.0×(1.0-EL)=", x.r(3))]
        tot = [("Ren1=EEV=", x.r(1)), ("Ren2=1.67-1.67×EAC=", x.r(2)), ("Ren3=2.0×(1.0-EL)=", x.r(3))]
    else:
        v = x.v
        aw, awc = v.get("awsg"), v.get("awsgc")
        af = [float(v.get(k) or 0) for k in ("af1", "af2", "af3")]
        a = (0.4 * af[0] + 2.0 * af[1] + 2.0 * af[2]) / sum(af) if sum(af) else None
        opt1 = [("HWs=", None), ("HWsc=", None), ("Gri=", None), ("Ur=", None), ("AWSG/AWSGc=", n(aw)), ("/", n(awc)), ("=", n(aw / awc, 3) if aw and awc else None), ("＜", "0.80"),
                (OK, _le(aw / awc, 0.8) if aw and awc else None),
                ("Af1=", n(af[0])), ("Af2=", n(af[1])), ("Af3=", n(af[2])), ("Af3)=", n(a, 3)),
                ("Ren1=a×(AWSGc-AWSG)/AWSGc=", x.r(1))]
        opt1 += _central_items(x, ("Ren2’=1.67-1.67×EAC=", f2), "COPc)=", "×Rm×Vac=", lab)
        opt1 += _indiv15(x, f2, "Ren2”=1.67-1.67×EAC=", none_mk="EAC” =0.80×Vac =")
        opt1 += [("÷(Afc’+Afc”)=", x.r(2))]
        opt1 += _el15(x) + [("β4)=", n(x.el)), ("ELc=", n(x.elc)), (OK, _le(x.el, x.elc)),
                            ("Ren3=2.5×(0.8-EL)=", x.r(3))]
        tot = [("Ren1=a×(AWSGs-AWSG)/AWSGs=", x.r(1)), ("Ren2=1.67-1.67×EAC=", x.r(2)),
               ("Ren3=2.5×(0.8-EL)=", x.r(3))]
    return _gf_opts(x, opt1, opt2, tot + [("Ren4=3.0×(SEC-DEC)/SEC=", x.r(4))])


def _gf_tick(t, x):
    """評估表「□選項1／□選項2」與三、得分率前的 □ 依評估方法勾選。"""
    want = "選項2" if x.cost else "選項1"
    ps = list(t.iter(qn("w:p")))
    for i, p in enumerate(ps):
        s = re.sub(r"\s", "", text(p))
        nxt = re.sub(r"\s", "", text(ps[i + 1])) if i + 1 < len(ps) else ""
        if s.startswith("□" + want) or s == "□" and nxt.startswith(want):
            tick(p, "")


def _sheet_bc23(x):
    r24 = x.r24
    big = x.eac_c is not None
    has = big or x.eac_s is not None
    dash = "-" if (x.parts or x.eac is not None) and not has else None
    no = "-" if has or dash else None                    # 中央空調另一種算法（≦50RT／＞50RT）不適用
    cv = lambda k: n(x.ab.get(k), 3) if big and k in x.ab else no   # noqa: E731
    out = [("Rvi=", None), ("Uar=", None), ("EV=", n(x.ev)), ("EVc=", n(x.evc)), ("EVmin=", n(x.evmin)),
           ("(EVc-EV)/(EVc-EVmin)=", n(x.eev)), (OK, x.ok_eev())]
    if r24:
        out += [("BW=", n(x.bw) if x.bw else None), (OK, True if x.bw else None)]
    out += [("RS41=11.30×【EEV-0.20】=", x.s("RS41")),
            ("Afc’ =", n(x.cA) if has else dash), ("主機總容量=", n(x.rt, 1) if x.rt else dash),
            ("INAC))=" if r24 else "(1.0-EE)=", n(x.eac_s, 3) if x.eac_s is not None else no),
            (OK, _ok23(x.eac_s, 0.8)),
            ("HSC =ACsc/ACs=", n(x.hsc, 3) if x.hsc is not None else None if big else no),
            ("HSCc=", n(x.hscc) if x.hscc is not None else None if big else no),
            (OK, _le(x.hsc, x.hscc) if x.hsc is not None and x.hscc is not None else None),
            ("a1=PRs=", cv("a1")), ("COPi×HTi)=", cv("b1")), ("R=Σαi×ri=", cv("R")), ("a2=PRf=", cv("a2")),
            ("Σ(PFci)=", cv("b2")), ("a3=PRp=", cv("a3")), ("Σ(PPci)=", cv("b3")), ("a4=PRt=", cv("a4"))]
    if r24:
        out += [("+PRt=", n(x.ace, 3) if big and x.ace is not None else no), (OK, _ok23(x.eac_c, 0.8)),
                ("EAC’=ACE – R =", n(x.eac_c, 3) if big else no)]      # 合格框印在 EAC’ 式之前
    else:
        out += [("]-R=", n(x.eac_c, 3) if big else no), (OK, _ok23(x.eac_c, 0.8))]
    hi = x.eac_i is not None
    idash = "-" if (x.parts or x.eac is not None) and not hi else None
    proof = hi and any(x.ar.values())
    out += [("Afc”=", n(x.iA) if hi else idash)]
    out += [(f"Ar{g}=", n(x.ar.get(g, 0.0)) if proof else "-" if hi or idash else None) for g in (1, 2, 3, 4)]
    out += [("× INAC=" if r24 else "0.12×Ar4)】=", n(x.eac_i, 3) if proof else "-" if hi or idash else None),
            (OK, _ok23(x.eac_i, 0.8) if proof else None), (OK, True if hi and not proof else None)]
    if not r24:
        out += _fan(x, "\x00", lambda e: e)[:-1]
    out += [("RS42=53.30×【0.80-Σ1~i(EAC)】=", x.s("RS42")),
            ("Σ(nij×wij×β)=", n(x.nwb, 0)), ("Σ(LPDi×Ai)=", n(x.lpda, 0)), ("Σ(LPDi×Ai)】=", n(x.el)),
            (OK, _ok23(x.el, 0.8)), ("RS43=23.30×【0.80-EL】=", x.s("RS43")),
            ("RS4= RS41+ RS42+RS43=", n(x.total))]
    return out


def _sheet_rs23(x):
    a = sum(p[1] or 0 for p in x.parts)
    out = [("Rvi=", None), ("Uar=", None), ("(SFc-SF)/(SFc-SFmin)", None), ("=", n(x.eev)), (OK, x.ok_eev())]
    if x.r24:
        out += [("BW=", n(x.bw) if x.bw else None), (OK, True if x.bw else None)]
    out += [("透天住宅RS41=20.00×【EEV】(0.0≦RS41≦10.0)", x.s("RS41")),
            ("ΣAfc=(ΣAfc1+ΣAfc2)=", n(a) if a else None), ("÷(ΣAfc1+ΣAfc2)=", n(x.eac)),
            ("透天住宅RS42=17.20×【0.90-EAC】(0.0≦RS42≦5.0)", x.s("RS42")),
            ("÷(ΣAfi1+ΣAfi2)=", n(x.el)), ("透天住宅RS43=12.00×【0.90-EL】(0.0≦RS43≦6.0)", x.s("RS43")),
            ("RS44=", x.s("RS44")), ("RS45=", x.s("RS45")), ("RS46=", x.s("RS46") or "-"),
            ("RS47=", x.s("RS47") or "-"), ("透天住宅RS4= RS41+ RS42+RS43+RS44+RS45", n(x.total))]
    return out


def _dash_after(t, head):
    """分項評估法：「四、再生能源優惠」起（無申請）及五～七（建築能效法）全部填「-」。"""
    ps = list(t.iter(qn("w:p")))
    k = next(i for i, p in enumerate(ps) if text(p).strip().startswith(head))
    for p in ps[k:]:
        s = text(p)
        for m in reversed(list(re.finditer(r"[○_＿]+|(?<==)\s*\d[\d.,]*\s*$|(?<==)(?=，)", s))):
            O._splice(p, m.start(), m.end(), "-")


def _pv23(t, x):
    """2023 分項評估法「四、再生能源之日常節能指標總得分RS4*優惠計算」：T、Rs、γ、RS4*。"""
    ps = list(t.iter(qn("w:p")))
    k = next(i for i, p in enumerate(ps) if text(p).strip().startswith("四、再生能源之日常節能"))
    v = x.v
    vals = [("再生能源電力形式T=", n(v.get("t"), 1)), ("再生能源設置比例Rs =", n(min(v.get("rs") or 0, 1.0))),
            ("再生能源PV優惠係數γ=0.1×T×Rs=", n(x.gamma, 3)), ("RS4*= RS4×(1.0+γ)=", n(x.final))]
    for p in ps[k:]:
        s = text(p)
        mk = next((m for m, _ in vals if s.strip().startswith(m)), None)
        if mk is None:
            continue
        j = s.index(mk) + len(mk)
        mm = re.match(r"[ 　]*[_＿○]*", s[j:])
        O._splice(p, j, j + mm.end(), dict(vals)[mk])
        vals = [q for q in vals if q[0] != mk]
        if not vals:
            break


def _house_ticks(scope, house):
    want = "透天住宅" if house else "集合住宅"
    for p in scope.iter(qn("w:p")):
        if want in text(p):
            tick(p, want)


SHEETS = {"BC2019": _sheet_bc19, "BC2019更新": _sheet_bc19, "RS2019": _sheet_rs19, "BC2015": _sheet_bc15,
          "BC2012": _sheet_bc15, "RS2015": _sheet_rs15, "GF2019": _sheet_gf, "GF2015": _sheet_gf,
          "BC2023+BERSn2024": _sheet_bc23, "BC2023+BERSn2022": _sheet_bc23,
          "RS2023+R-BERSn2024": _sheet_rs23, "RS2023+R-BERS2022": _sheet_rs23}
B23 = ("BC2023+BERSn2024", "BC2023+BERSn2022", "RS2023+R-BERSn2024", "RS2023+R-BERS2022")


# ------------------------------------------------------------------ 年版特有值
def _extend(x):
    v = x.v
    x.bonus = 1 + 0.1 * float(v.get("t") or 0) * min(float(v.get("rs") or 0), 1.0)
    x.ab.setdefault("T", float(v.get("t") or 0)) if x.rev else None
    x.ab.setdefault("Rs", min(float(v.get("rs") or 0), 1.0)) if x.rev else None
    x.uawc = x.uafc = None
    if x.key.startswith("RS"):
        if x.ed == "2019":
            from eewh_bers.suite.methods.m_old import u_base19
            x.uawc, _, x.uafc, _ = u_base19(v)
        else:
            x.uawc, x.uafc = 3.0, 5.5
    x.fan = None
    if v.get("fan") and v.get("fan_area"):
        va = (v.get("fan_vt") or 0) / (v.get("fan_ar") or 1)
        ef = clip(1.0 - ((v.get("fan_vps") or 0) - (v.get("fan_vp") or 0)), 0, 1) if 0.5 <= va <= 2.5 else 0.9
        x.fan = (v["fan_area"], ef)
    x.cost = None
    if x.key.startswith("GF"):
        if "sec" in v and "能源成本" in x.m.name:
            from eewh_bers.suite.engine.itemized import energy_cost_ren
            x.cost = (v["sec"], v["dec"], energy_cost_ren(v["sec"], v["dec"]))
        central = bool(v.get("central", True))
        x.gf_w = ((("9", "18") if central else ("18", "9")) if x.ed == "2019" else
                  (("11", "17") if central else ("17", "11"))) + (("8",) if x.ed == "2019" else ("7",))
        keys = {"En1": 1, "En2": 2, "En3": 3, "Ren1": 1, "Ren2": 2, "Ren3": 3}
        x.gkeys = {keys[k]: k for k in x.score if k in keys}
        x.gk = lambda i: x.gkeys.get(i, "")
        w = [float(s) for s in x.gf_w]
        x.ren = lambda i: (x.score.get(x.gk(i), 0.0) / w[i - 1]) if x.cost is None and x.gk(i) else None
        # 得分率／得分字串：未採用的評估法填「-」
        x.r = lambda i: (n(x.cost[2], 3) if x.cost else "-") if i == 4 else "-" if x.cost else n(x.ren(i), 3)
        x.ts = lambda i: (n(x.cost[2] * 35) if x.cost else "-") if i == 4 else "-" if x.cost else x.s(x.gk(i))


# ------------------------------------------------------------------ 2023 分項：刪建築能效部分
def _drop_bersn(f, x):
    body = f.body
    sect = lambda e: e.tag == qn("w:p") and e.find(qn("w:pPr") + "/" + qn("w:sectPr")) is not None   # noqa: E731
    t = next((t for t in f.tables if "建築能效評估" in text(rows(t)[0]) and "結果" in text(rows(t)[0])), None)
    if t is not None:                                    # 評估資料總表的建築能效結果表、等級表與其間的分頁（到分節符號）
        e = t.getprevious()
        if e is not None and e.tag == qn("w:p") and not text(e).strip() and not sect(e):
            body.remove(e)
        e = t
        while e is not None and not sect(e) and e.tag != qn("w:sectPr"):
            nxt = e.getnext()
            body.remove(e)
            e = nxt
    d4 = next((p for p in body if p.tag == qn("w:p") and text(p).strip().startswith("表D-4")), None)
    if d4 is not None:                                   # 表D-4 能效等級評分尺度
        nxt = d4.getnext()
        body.remove(d4)
        if nxt is not None and nxt.tag == qn("w:tbl"):
            body.remove(nxt)
    els = list(body)
    k = next((i for i, e in enumerate(els) if e.tag == qn("w:p") and text(e).strip() == "建築能效評估系統計算書"), None)
    if k is not None:                                    # 附錄三 建築能效評估系統計算書（到文件結尾）
        for e in els[k:]:
            if e.tag != qn("w:sectPr"):
                body.remove(e)
        prev = next((e for e in reversed(els[:k]) if sect(e)), None)
        if prev is not None:                             # 前一節（污水垃圾）的版面設定移到文件結尾，避免多一頁空白附錄頁
            sp = prev.find(qn("w:pPr") + "/" + qn("w:sectPr"))
            prev.find(qn("w:pPr")).remove(sp)
            body.replace(body.find(qn("w:sectPr")), sp)
    for p in [p for p in body if p.tag == qn("w:p") and re.sub(r"\s", "", text(p)) == "附錄三建築能效評估系統計算書"]:
        body.remove(p)
    if x.key.startswith("RS"):
        p = next((p for p in body if p.tag == qn("w:p") and text(p).strip().startswith("表D-1")), None)
        if p is not None:
            _house_ticks(p, x.house)
            replace(p, "_", "")
            replace(p, "集合住宅估", "集合住宅")          # 2022 版官方誤植
        if x.house:                                      # 範本只印集合住宅公式；透天改係數與上限
            for a, b in (("RS41=10.00×【EEV】", "RS41=20.00×【EEV】"), ("RS42=13.80×【0.90-EAC】", "RS42=17.20×【0.90-EAC】"),
                         ("RS43=8.00×【0.90-EL】", "RS43=12.00×【0.90-EL】"), ("RS41≦5.00", "RS41≦10.00"),
                         ("RS42≦4.00", "RS42≦5.00"), ("RS43≦4.00", "RS43≦6.00")):
                for t in f.tables:
                    if "評估結果" in text(t) or re.sub(r"\s", "", text(rows(t)[0])).startswith("九大指標"):
                        replace(t, a, b)


# ------------------------------------------------------------------ 主程式
def build(path, m, v, rep, info, key):
    f = O.Form(key)
    x = X(key, m, v, rep, info)
    _extend(x)
    G.front(f, x)
    _summary(f, x)
    _d1(f, x)
    _d3(f, x)
    sq = _sheet(f, x)
    if key == "RS2015":                                  # 官方誤植：總系統得分 RS42、RS43 係數 0.00（評估表上方為 4.0、2.0）
        t = next(t for t in f.tables if "日常節能指標評估表" in text(rows(t)[0]))
        replace(t, "RS42=0.00×(3.0-Uaw)", "RS42=4.0×(3.0-Uaw)")
        replace(t, "RS43=0.00×(5.5-Uaf)", "RS43=2.0×(5.5-Uaf)")
    x.missing = x.sum_missing + sq.missing
    if x.y23:
        _drop_bersn(f, x)
    if not x.case.startswith("新案"):
        G.change_head(f, x)
    G.optional(f, x)
    G.energy_only(f)
    tidy_breaks(f)
    f.save(path)
    return key


__all__ = ["build", "Seq", "X"]
_ = manual
