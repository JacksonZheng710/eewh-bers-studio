"""中央空調系統節能計算書：填官方製作格式
  中央空調系統節能計畫書製作格式 2019版          → 空調2019.docx     （2019 BC 原規定、OS 分項：RS42＝36(0.9−EAC)/0.9）
  中央空調系統節能計畫書製作格式 2019版(更新版)  → 空調2019更新.docx （2019 BC 修正規定：RS42＝53.3(0.8−EAC)(1+0.1TRs)）

填：1.設計說明、2.設備規格表（主機、熱源、送風、送水、冷卻水塔）、3.節能計算表（中央、個別、合計）、
4.節能技術簡易評估表的採用率、5.優惠計算申請表只留有申請的技術。
ENVLOAD 分區面積累算（AFmp、AFmi、AFmo…）、圖說頁碼、6.圖說、7.負荷計算書由申請人填寫／檢附。
負壓風扇系統軟體未計算，整節刪除。
"""
from __future__ import annotations

import copy
import re

from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from eewh_bers.suite.engine import equipment as Q
from eewh_bers.suite.engine.efficiency import Technique, alpha_of
from eewh_bers.suite.gui import official as O
from eewh_bers.suite.gui.official import cells, ensure_rows, manual, put, rows, text


def n(x, d=2):
    return "-" if x is None else f"{x:,.{d}f}"


def _last(tc):
    return [p for p in tc.iter(qn("w:p")) if text(p).strip()][-1]


def val(tc, value, value2=None):
    """儲存格最後一段「X=」接上值；「X=   ≦…」填在空白處（value2 接在段尾）。"""
    p = _last(tc)
    s = text(p)
    m = re.search(r"= {2,}", s)
    if m:
        O._splice(p, m.start() + 1, m.end(), value)
        s = text(p)
    else:
        O._splice(p, len(s) - 1, len(s), s[-1] + ("" if s.endswith("=") else "=") + value)
        return
    if value2 is not None:
        O._splice(p, len(s) - 1, len(s), s[-1] + value2)


def _rows_by_label(t):
    """計算表第 1 欄（中間欄）最後一段的開頭符號 → 儲存格，例：'AFc1'、'PRs'、'EAC1'。"""
    out = {}
    for tr in rows(t)[1:]:
        cs = cells(tr)
        if len(cs) < 2:
            continue
        key = text(_last(cs[1])).split("=")[0].strip()
        out.setdefault(key, cs[1])
    return out


# ------------------------------------------------------------------ 1.設計說明
def _design(f, book, info):
    c, ind = book.get("central"), book.get("indiv")
    parts = []
    if c:
        us = "、".join(f"{u.kind} {u.rt:,.1f} USRT×{u.count}台" + (f"（含備用{u.backup}台）" if u.backup else "")
                      for u, _ in c["units"])
        parts.append(f"中央空調主機：{us}，合計 {c['hc']:,.1f} USRT")
    for s, _ in book.get("small") or []:
        parts.append(f"≦50USRT 中央空調 {s.name}（{s.area:,.1f} m2）")
    if ind:
        parts.append(f"個別空調 {sum(u.count for u, _ in ind['units'])} 台")
    acf = sum(a for _, _, a in book.get("parts") or [])
    name = info.get("案名") or ""
    s = (f"本案「{name}」" if name else "本案") + f"{info.get('建築物概要') or ''}採用" + "；".join(parts) + "。"
    if acf:
        s += f"總空調面積 {acf:,.2f} m2。"
    techs = (c or {}).get("techs") or []
    if techs:
        s += "採用空調節能技術：" + "、".join(_tech_name(t) for t in techs) + "。"
    p = f.para("(填寫空調系統設計概要")
    O._splice(p, 0, len(text(p)), info.get("設計概說") or s)
    for b in p.iter(qn("w:b"), qn("w:bCs")):            # 官方說明文字是粗體紅字，填寫內容用一般字
        b.getparent().remove(b)


def _tech_name(t):
    if isinstance(t, Technique):
        from eewh_bers.suite.data import bers2024_app2 as A
        return A.ALPHA.get(t.key, (t.key,))[0]
    return re.sub(r"（.*?）", "", t.key)


# ------------------------------------------------------------------ 2.設備規格表
def _fill_rows(t, data, total, tail=None):
    """表 t：第 2 列起為資料列（官方 2～3 列），最後一列為合計「…=」。"""
    trs = rows(t)
    k = len(trs) - 3                                     # 標題、欄名、合計之外的資料列數
    data = data or [["-"] * len(cells(trs[2]))]
    for tr, vals in zip(ensure_rows(t, 2, k, len(data)), data):
        for tc, x in zip(cells(tr), vals):
            put(tc, x)
    val(cells(rows(t)[-1])[0], total if tail is None else tail)
    _keep(t)


EQUIP = ("中央空調主機性能係數COP", "：Ps=", "：Pf=", "：Pp=", "：Pt=")   # 各規格表獨有文字（目錄、計算表也有系統名稱）


def _keep(t):
    """小表格不跨頁：除最後一列外每段都「與下段同頁」。"""
    for tr in rows(t)[:-1]:
        for p in tr.iter(qn("w:p")):
            ppr = p.find(qn("w:pPr"))
            if ppr is None:
                ppr = OxmlElement("w:pPr")
                p.insert(0, ppr)
            if ppr.find(qn("w:keepNext")) is None:
                ppr.insert(0, OxmlElement("w:keepNext"))


def _equipment(f, c):
    """c 為 None（只有個別空調）時各表填「-」。"""
    def nm(o, i, pre):
        return getattr(o, "model", "") or o.no or f"{pre}-{i + 1:02d}"
    if c is None:
        for k in EQUIP:
            _fill_rows(f.table_with(k), [], "-")
        return
    t = f.table_with("中央空調主機性能係數COP")
    _fill_rows(t, [[nm(u, i, "CH"), str(u.count), f"{u.rt:,.1f}({u.rt * Q.RT_KW:,.1f})",
                    n(e["ps"] / max(u.count - u.backup, 1) if e["ps"] else None), n(e["cop"]), n(e["copc"])]
                   for i, (u, e) in enumerate(c["units"])], n(c["rs"], 3))
    t = f.table_with(EQUIP[1])
    _fill_rows(t, [[nm(u, i, "CH"), str(u.count - u.backup), n(e["ps"] / max(u.count - u.backup, 1)), n(e["ps"])]
                   for i, (u, e) in enumerate(c["units"]) if e["ps"]], n(c["ps"]))
    t = f.table_with(EQUIP[2])
    _fill_rows(t, [[nm(x, i, "AH" if x.kind.startswith(("AHU", "MAU", "全熱")) else "FC"), str(x.count), n(x.kw, 3),
                    n(x.kw * x.count, 3)] for i, x in enumerate(c["fans"])], n(c["pf"]))
    t = f.table_with(EQUIP[3])
    _fill_rows(t, [[nm(x, i, "P"), str(x.count), n(x.kw), n(x.kw * x.count)] for i, x in enumerate(c["pumps"])],
               n(c["pp"]))
    t = f.table_with(EQUIP[4])
    _fill_rows(t, [[nm(x, i, "CT"), str(x.count), n(x.kw), n(x.kw * x.count)] for i, x in enumerate(c["towers"])],
               n(c["pt"]))


# ------------------------------------------------------------------ 3.節能計算表
def _groups19(c):
    g = {"Rs": 0.0, "Rf": 0.0, "Rp": 0.0, "Rt": 0.0, "Rm": 0.0}
    for row in c.get("tech_tab") or []:
        g[row[3] if row[3] in g else "Rm"] += float(row[4])
    return g


def _central(f, x, book, rs42):
    c = book["central"]
    t = f.table_with("中央空調系統節能計算式")
    r = _rows_by_label(t)
    area = book.get("c_area") or (c["hsc"] or {}).get("afc")
    val(r["AFc1"], n(area) if area else manual())
    val(r["ΣHCi"], n(c["hc"], 1))
    val(r["Acs"], n(area / c["hc"]) if area else manual())
    h = c.get("hsc")
    if h:
        val(r["ACsc"], n(h["acsc"]))
        val(r["HSC"], n(h["hsc"], 3))
        for tr in rows(t):
            cs = cells(tr)
            if len(cs) > 1 and text(_last(cs[1])).replace(" ", "").startswith("HSC=≦HSCc="):
                val(cs[1], n(h["hsc"], 3), n(h["hscc"], 2))
    eff = next(k for k in r if k.startswith("Σ(HCi×COPci)"))
    val(r[eff], n(c["rs"], 3))
    val(r["Σ(PFi)/Σ(PFci)"], n(c["rf"], 3))
    val(r["Σ(PPi)/Σ(PPci)"], n(c["rp"], 3))
    for k in ("Ps", "Pf", "Pp", "Pt"):
        val(r[k], n(c[k.lower()]))
    for k in ("PRs", "PRf", "PRp", "PRt"):
        val(r[k], n(c[k.lower()], 3))
    if x.rev:
        val(r["R"], n(c["r_sum"], 3))
        val(r["T"], n(x.t, 1))
        val(r["Rs"], n(x.rs, 3))
    else:
        g = _groups19(c)
        for k in ("Rs", "Rf", "Rp", "Rt", "Rm"):
            val(r[k], n(g[k], 3))
        val(r["R"], n(1 - c["r_sum"], 3))                # 「R=1－(Rs＋…)」接「=值」
    val(r["EAC1"], n(c["eac"], 3))
    val(r["RS421"], n(rs42(c["eac"])))


def _indiv(f, x, book, rs42):
    t = f.table_with("個別空調系統節能計算式")
    ind = book.get("indiv")
    r = _rows_by_label(t)
    val(r["AFc2"], n(ind["area"]) if ind["area"] else manual())
    for g in (1, 2, 3, 4):
        val(r[f"Ar{g}"], n(ind["ratios"].get(g, 0.0), 3))
    val(r["EAC2"], n(ind["eac"], 3))
    val(r["RS422"], n(rs42(ind["eac"])))


def _drop_section(f, title, table_text):
    p = f.para(title)
    t = f.table_with(table_text)
    f.body.remove(t)
    f.body.remove(p)


def _total(f, book, rs42):
    t = f.table_with("EAC=Σ(EACi×AFci)÷ΣAFci")
    parts = book.get("parts") or []
    e = book["eac"]
    if len(parts) > 1:
        a = sum(p[2] for p in parts)
        s = "(" + "＋".join(f"{x:.3f}×{ar:,.2f}" for _, x, ar in parts) + f")÷{a:,.2f}={e:.3f}"
    else:
        s = n(e, 3)
    val(cells(rows(t)[0])[1], s)
    val(cells(rows(t)[1])[1], n(rs42(e)))


# ------------------------------------------------------------------ 4.節能技術簡易評估表、5.優惠計算申請表
def _techs(x, c):
    """[(符號 'α1'/'β3', 採用率 r, 效率 α, 節能效率 α×r)]，不適用本系統者略過。"""
    out = []
    for t in (c or {}).get("techs") or []:
        if x.rev:
            a = alpha_of(t, old=True)
            if a is None:
                continue
            out.append(("α" + re.match(r"a(\d+)", t.key).group(1), t.r, a, a * t.r))
        else:
            m = re.match(r"([αβ]\d)", t.key)
            _, contrib = Q.tech19_value(t.key, t.system, t.r, getattr(t, "alpha", 0.0))
            if not m or contrib is None:
                continue
            cs = Q.TECH19[t.key][1][Q.TECH19_SYS.index(t.system) if t.system in Q.TECH19_SYS else 0]
            a = getattr(t, "alpha", 0.0) if cs == "自填" else (cs[0] or cs[1])
            out.append((m.group(1), t.r, a, contrib))
    return out


def _tech_table(f, x, techs):
    t = f.table_with("要求條件及送審設計圖說")
    done = set()
    for sym, r, _, _ in techs:
        k = sym[1:]
        if sym[0] != "α" or k in done:
            continue
        pat = re.compile(rf"(?<![\d])r{k}(\*\d)?=$")
        for p in t.iter(qn("w:p")):
            s = text(p).strip()
            if pat.search(s):
                O._splice(p, len(text(p)) - 1, len(text(p)), "=" + f"{r:g}")
                done.add(k)
                break
    if not x.rev and x.c:                                # 小計列 Rs、Rf、Rp、Rt、Rm
        g = _groups19(x.c)
        for p in t.iter(qn("w:p")):
            s = text(p).rstrip()
            for k, lab in (("Rs", "Rs=Σ(αjxrj"), ("Rf", "Rf=Σ(α7xr7"), ("Rp", "Rp=Σ(α8xr8"),
                           ("Rt", "Rt=Σ(α10x"), ("Rm", "Rm=Σβk=")):
                if lab in s.replace(" ", "") and s.endswith("="):
                    O._splice(p, len(text(p)) - 1, len(text(p)), "=" + n(g[k], 3))


def _apply_table(f, techs):
    t = f.table_with("效率值")
    keep = {sym for sym, _, _, v in techs if v > 0}         # 只留申請優惠（節能效率為正）的技術
    vals = {sym: a for sym, _, a, _ in techs}
    for tr in rows(t)[1:]:
        m = re.search(r"([αβ]\d+)＝", text(tr))
        if not m or m.group(1) not in keep:
            t.remove(tr)
            continue
        p = next(p for p in tr.iter(qn("w:p")) if f"{m.group(1)}＝" in text(p))
        s = text(p)
        i = s.index(f"{m.group(1)}＝") + len(m.group(1)) + 1
        O._splice(p, i - 1, i, "＝" + n(vals[m.group(1)], 3))
    if len(rows(t)) == 1:                                # 沒有申請節能技術優惠：整節改一句說明
        p = f.para("5.中央空調節能技術優惠計算申請表")
        f.body.remove(t)
        p.addnext(_note(p, "本案未申請空調節能技術優惠。"))


def _note(like, s):
    p = copy.deepcopy(like)
    for r in list(p.iter(qn("w:r")))[1:]:
        r.getparent().remove(r)
    O._splice(p, 0, len(text(p)), s)
    return p


# ------------------------------------------------------------------ 目錄頁碼（F9 更新）
TOC_SUB = {"熱源系統": EQUIP[0], "送風系統": EQUIP[2], "送水系統": EQUIP[3], "冷卻水塔系統": EQUIP[4]}


def _style(p):
    st = p.find(qn("w:pPr") + "/" + qn("w:pStyle"))
    return st.get(qn("w:val")) if st is not None else None


def _plain(rpr):
    """去掉紅字、螢光：頁碼由 Word 自動算，不是人工填寫處。"""
    rpr = copy.deepcopy(rpr) if rpr is not None else OxmlElement("w:rPr")
    for k in ("w:color", "w:highlight"):
        for e in rpr.findall(qn(k)):
            rpr.remove(e)
    return rpr


def _toc_pages(f):
    """目錄「P.○」→「P.」＋PAGEREF：連到各章標題（1.～7.）、2. 的各設備規格表、6. 的圖說小標。
    頁碼要 Word 排版後才知道，存檔設定為開檔時更新功能變數（之後也可按 F9）。找不到對應內容的列維持紅字 ○。"""
    toc = next((t for t in f.tables if "P.○" in text(t) and "設計說明" in text(t)), None)
    if toc is None:
        return False
    heads = [p for p in f.body if p.tag == qn("w:p") and _style(p) in ("1", "2") and text(p).strip()]
    key = lambda s: re.sub(r"\s", "", s)  # noqa: E731
    bid = O._next_bookmark_id(f.body)
    done = False
    for tr in rows(toc):
        cs = cells(tr)
        name = next((text(c).strip() for c in cs if text(c).strip()), "")
        m = re.match(r"^(\d+)、", name)
        target = None
        if m:
            target = next((p for p in heads if _style(p) == "1" and key(text(p)).startswith(m.group(1) + ".")), None)
        elif name in TOC_SUB:
            hits = [t for t in f.tables if TOC_SUB[name] in text(t)]
            target = next(hits[0].iter(qn("w:p")), None) if hits else None
        else:
            target = next((p for p in heads if _style(p) == "2" and key(text(p)) == key(name)), None)
        run = next((r for r in cs[-1].iter(qn("w:r")) if "○" in text(r)), None)
        if target is None or run is None:
            continue
        bm = next((b.get(qn("w:name")) for b in target.findall(qn("w:bookmarkStart"))
                   if (b.get(qn("w:name")) or "").startswith("_TocEEWH")), None)
        if bm is None:
            bm = f"_TocEEWH{bid:03d}"
            O.add_bookmark(target, bm, bid)
            bid += 1
        p = run.getparent()
        rpr = _plain(run.find(qn("w:rPr")))
        before = text(run).split("○")[0]
        i = list(p).index(run)
        p.remove(run)
        new = ([O._new_run(rpr, before)] if before else []) + O.field_runs(rpr, f"PAGEREF {bm} \\h", "○")
        for k, r in enumerate(new):
            p.insert(i + k, r)
        done = True
    if done:
        O.update_fields_on_open(f.doc)
    return done


# ------------------------------------------------------------------ 主程式
class X:
    def __init__(self, key, v, book):
        self.rev = key == "空調2019更新"
        self.t, self.rs = float(v.get("t") or 0), float(v.get("rs") or 0)
        self.c = book.get("central")


def book_of(rep):
    return next(b for b in rep.books or [] if b.get("central") or b.get("indiv") or b.get("small"))


def build(path, m, v, rep, info, key):
    f = O.Form(key)
    book = book_of(rep)
    x = X(key, v, book)
    if x.rev:
        b = 1 + 0.1 * x.t * min(x.rs, 1.0)
        def rs42(e):
            return max(0.0, min(16.0, 53.3 * (0.8 - e) * b))
    else:
        def rs42(e):
            return max(0.0, min(16.0, 36.0 * (0.9 - e) / 0.9))
    _design(f, book, info)
    c = book.get("central")
    if c:
        _equipment(f, c)
        _central(f, x, book, rs42)
    else:
        _equipment(f, None)
        _drop_section(f, "中央空調系統部分節能評估法", "中央空調系統節能計算式")
    if book.get("indiv"):
        _indiv(f, x, book, rs42)
    else:
        _drop_section(f, "個別空調系統部分節能評估法", "個別空調系統節能計算式")
    _drop_section(f, "負壓風扇系統部分節能評估法", "負壓風扇系統節能計算式")
    _total(f, book, rs42)
    techs = _techs(x, c)
    _tech_table(f, x, techs)
    _apply_table(f, techs)
    _toc_pages(f)
    f.save(path)
    return key
