"""綠建築標章評定書（BC／RS／GF＋BERSn 等）官方製作格式的共用前段表單。

各年版官方檔的前段（封面、評定書內容、評定申請書、聯絡人資料表、切結書、授權書、變更差異表）
欄位名稱相同、列數不同，所以這裡一律「依欄位名稱」找儲存格填值，不依列號。
"""
from __future__ import annotations

import re

from docx.oxml.ns import qn

from eewh_bers.suite.gui import docs as DS
from eewh_bers.suite.gui.off_eberse import _grade_ticks, after, drop_section, drop_toc_line
from eewh_bers.suite.gui import official as O
from eewh_bers.suite.gui.official import cell, cells, manual, put, replace, rows, text, tick, tick_cell

GREEN = ("綠建築標章", "候選綠建築證書")
PLACE_ONLY = re.compile(r"[\s○_＿]*")
LABEL = ("建築能效標示", "候選建築能效證書")


def _g(info, k):
    return (info.get(k) or "").strip()


def num(x, d=2):
    return DS.num(x, d)


class Ctx:
    """專案資料（評定書欄位）與評定結果的共用部分。

    grade：建築能效等級（"1+"、"1"…；沒有能效評估就 None）
    item：指標項目要勾的名稱（預設「日常節能」）
    """

    def __init__(self, info, grade=None, new_build=True, energy=True):
        if grade is None:            # 沒有能效評估（例：分項評估法）→ 採專案資料「能效等級」
            m = re.search(r"1\+|[1-7]", _g(info, "能效等級") or "")
            grade = m.group(0) if m else None
        self.info, self.grade, self.new_build, self.energy = info, grade, new_build, energy

    def i(self, k):
        return _g(self.info, k) or manual()

    def g(self, k):
        return _g(self.info, k)

    @property
    def cat(self):
        return self.g("申請評定類別") or "綠建築標章"

    @property
    def green(self):
        return self.cat in GREEN

    @property
    def candidate(self):
        return self.cat.startswith("候選")

    @property
    def name(self):
        return self.i("案名")

    @property
    def case(self):
        return self.g("案件類別") or "新案"


# ------------------------------------------------------------------ 小工具
def _labels(tr):
    return [re.sub(r"\s", "", text(c)) for c in cells(tr)]


def _put_next(tr, label, value, nth=0, skip=()):
    """列內「label」儲存格的下一格（跳過 skip 內的文字，如「累計」）填 value。"""
    cs, ls = cells(tr), _labels(tr)
    hits = [k for k, s in enumerate(ls) if s == label]
    if len(hits) <= nth:
        return False
    k = hits[nth] + 1
    while k < len(cs) and ls[k] in skip:
        k += 1
    if k < len(cs):
        put(cs[k], value)
        return True
    return False


def _tick_pair(tc_on, tc_off, on):
    tick_cell(tc_on, on)
    tick_cell(tc_off, not on)


# ------------------------------------------------------------------ 封面
def cover(f, x, title_marks=("○○○新建工程", "○○○既有建築", "○○○建築物", "○○○")):
    p = next((p for p in f.body if p.tag == qn("w:p") and any(m in text(p) for m in title_marks)), None)
    if p is not None:
        m = next(m for m in title_marks if m in text(p))
        replace(p, m, x.name, 1)
    t = f.tables[0]
    for tr in rows(t):
        ls, cs = _labels(tr), cells(tr)
        head = ls[0] if ls else ""
        if head.startswith("評定項目") and len(cs) >= 5:
            if x.green:
                _tick_pair(cs[1], cs[3], x.cat == "綠建築標章")
        elif head.startswith("能效項目") and len(cs) >= 5 and x.grade is not None:
            _tick_pair(cs[1], cs[3], not x.candidate)
        elif head.startswith("申請人") and len(cs) >= 2:
            put(cs[1], x.i("申請人"))
        elif head.replace("　", "").startswith("評定書編號") and len(cs) >= 2:
            put(cs[1], "")                                  # 評定單位提供
        elif head.startswith("中華民國"):
            put(cs[0], DS.roc_date(x.g("評定日期")))


# ------------------------------------------------------------------ 評定書內容
_CONTENT = {
    "單位名稱": ["申請人"], "單位人": ["申請人"], "統一編號": ["統一編號"], "負責人": ["負責人"],
    "電話": ["申請人電話", "事務所電話"], "住址": ["申請人住址"], "通訊處": ["通訊處"],
    "建築師": ["建築師／技師"], "開業證書字號": ["開業證書字號"], "事務所名稱": ["事務所名稱"], "事務所住址": ["事務所住址"],
    "所屬行政區": ["所屬行政區"], "地號": ["地號"], "地址": ["地址"], "建築物門牌": ["建築物門牌", "地址"],
    "建築物概要": ["建築物概要"], "建築執照字號": ["建築執照字號"], "土地使用分區或編定用地": ["土地使用分區"],
    "全區基地面積": ["基地面積"], "執照基地面積": ["基地面積"],
}


def content(f, x, af=None, system=None):
    """評定書內容表。af：總樓地板面積（字串）；system：建築能效評估版本（BERSn、R-BERSn…）。"""
    t = f.tables[1]
    seen = {}
    section = ""
    for tr in rows(t):
        ls, cs = _labels(tr), cells(tr)
        if ls and ls[0]:
            section = ls[0]
        for k, s in enumerate(ls[1:], 1):
            if s == "建築物名稱" and k + 1 < len(cs):
                put(cs[k + 1], x.name)
            elif s in _CONTENT and k + 1 < len(cs) and not ls[k + 1].startswith("□"):
                keys = _CONTENT[s]
                n = seen.get(s, 0)
                seen[s] = n + 1
                put(cs[k + 1], x.i(keys[min(n, len(keys) - 1)]))
            elif s in ("總樓地板面積", "申請總樓地板面積") and af is not None:
                _put_next(tr, s, af, skip=("累計",))
        row = "".join(ls)
        if "建築物類別" in ls:
            cls = x.g("建築物類別")
            for c in cs:
                tick(c, "公有", "公有" in cls)
                tick(c, "民間", "民間" in cls)
                if "公有" in text(c):
                    replace(c, "_", "")
        if "基地劃分範圍" in ls:
            tick(tr, "全區檢討")
        if "工程類別" in ls and x.new_build:
            tick(tr, "新建")
        if ls and ls[1:2] == ["受法規要求案"]:
            put(cs[2], x.g("受法規要求") or manual())
        if section.startswith("綠建築評估") or section.startswith("綠建築"):
            if "評定類別" in ls or "申請評定類別" in ls:
                if x.green:
                    tick(tr, "綠建築標章", x.cat == "綠建築標章")
                    tick(tr, "候選綠建築證書", x.cat == "候選綠建築證書")
                replace(tr, "_", "")
            if re.search(r"□新案", row):
                tick(tr, x.case[:2])
                replace(tr, "_", "")
            if ("評估手冊版本" in ls or "評定基準版本" in ls) and x.green:
                tick(tr, "")
            if "指標項目" in ls and x.energy:
                tick(tr, "日常節能")
        if section.startswith("建築能效") and x.grade is not None:
            if "評估手冊版本" in ls:
                tick(tr, "")
            if ("評估版本" in ls or "評定類別" in ls) and system:
                tick(tr, system)
            if any(s.startswith("能效等級") for s in ls):
                _grade_ticks(t, rows(t).index(tr), x.grade)
            if any("第1+級" in s or "淨零建築" in s or s.startswith("能效等級") for s in ls):
                replace(tr, "_", "")


# ------------------------------------------------------------------ 評定申請書
def apply(f, x):
    t = f.table_after("申請評定類別")
    for tr in rows(t):
        ls, cs = _labels(tr), cells(tr)
        if len(cs) < 2:
            continue
        lab = ls[0]
        on = (lab == x.cat) or (x.grade is not None and x.green and lab == ("候選建築能效證書" if x.candidate
                                                                             else "建築能效標示"))
        tick_cell(cs[1], on)
    t = f.table_with("案件編號")
    for tr in rows(t):
        for lab, key in (("案件名稱", None), ("申請人", "申請人"), ("設計人", "事務所名稱"), ("聯絡人", "聯絡人"),
                         ("通訊地址", "事務所住址"), ("E-Mail", "E-mail")):
            _put_next(tr, lab, x.name if key is None else x.i(key))
        if "聯絡人" in _labels(tr):
            _put_next(tr, "電話", x.i("事務所電話"))
            _put_next(tr, "傳真", x.i("傳真"))
    p = next((p for p in f.body if p.tag == qn("w:p") and text(p).strip() == "申請人："), None)
    if p is not None:
        after(p, "申請人：", x.i("申請人"))


# ------------------------------------------------------------------ 聯絡人資料表
_CONTACT = {
    "applicant": {"單位名稱": "申請人", "統一編號": "統一編號", "負責人": "負責人", "承辦人": "承辦人", "住址": "申請人住址",
                  "通訊處": "通訊處", "電話": "申請人電話", "傳真": "申請人傳真", "E-mail信箱": "申請人E-mail"},
    "designer": {"單位名稱": "事務所名稱", "開業證書字號": "開業證書字號", "建築師": "建築師／技師", "聯絡人": "聯絡人",
                 "住址": "事務所住址", "電話": "事務所電話", "傳真": "傳真", "E-mail信箱": "E-mail"},
}


def contacts(f, x):
    t = f.table_with("E-mail信箱")
    who = "applicant"
    for tr in rows(t):
        ls, cs = _labels(tr), cells(tr)
        if ls and ls[0].startswith("建物名稱"):
            put(cs[1], x.name)
            continue
        if ls and ls[0].startswith("設計人"):
            who = "designer"
        key = _CONTACT[who].get(ls[-2] if len(ls) >= 2 else "")
        if key:
            put(cs[-1], x.i(key))


# ------------------------------------------------------------------ 切結書、授權書、回覆表
def forms(f, x):
    replace(f.body, "《申請單位名稱》", x.i("申請人"))
    replace(f.body, "《設計單位名稱》", x.i("事務所名稱"))
    replace(f.body, "《建築物名稱》", x.name)
    law = x.g("受法規要求")
    for t in f.tables[2:]:
        for tr in rows(t):
            cs, ls = cells(tr), _labels(tr)
            if ls and ls[0] == "案件名稱" and len(cs) == 2:
                put(cs[1], x.name)
            elif "建照號碼" in ls and "使照號碼" in ls:
                put(cs[ls.index("建照號碼") + 1], x.i("建築執照字號"))
                put(cs[ls.index("使照號碼") + 1], x.g("使用執照字號") or ("" if x.new_build else manual()))
            elif ls and ls[0] == "評定類別" and len(cs) >= 5 and x.green:
                _tick_pair(cs[1], cs[3], x.cat == "綠建築標章")
            elif ls and ls[0] == "能效類別" and len(cs) >= 5 and x.grade is not None:
                _tick_pair(cs[1], cs[3], not x.candidate)
            elif ls and ls[0] == "受法規要求申請綠建築" and len(cs) >= 4:
                yes = law.startswith(("是", "有"))
                tick_cell(cs[1], yes)
                tick_cell(cs[3], law.startswith(("否", "無")))
                replace(cs[2], "_", manual("法規名稱") if yes or not law else "")
    # 設計人切結：新建案（候選證書）勾第二項「與建造執照圖說相符」，標章勾第一項「與使用執照竣工圖說相符」
    t = next((t for t in f.tables if "本人切結本申請" in text(t) and "設計人" in text(t)), None)
    if t is not None:
        ps = [p for tr in rows(t) for p in tr.iter(qn("w:p")) if text(p).lstrip().startswith("□")
              and "本人切結" in text(p)]
        if ps:
            tick(ps[1] if x.candidate and len(ps) > 1 else ps[0], "")
    # 評定意見回覆表、各指標評估表的「一、建築名稱：」
    for t in f.tables:
        tr = next((tr for tr in rows(t)[:2] if re.match(r"\s*(一、+)?建築(物)?名稱：", text(tr))), None)
        if tr is None:                                   # 2023 評估資料總表「一、」是自動編號，文字只有「建築名稱：」
            continue
        for m in ("○○○新建工程", "○○○既有建築"):
            replace(tr, m, "")
        mk = re.search(r"(一、+)?建築(物)?名稱：", text(tr)).group(0)
        p = next(p for p in tr.iter(qn("w:p")) if mk in text(p))
        rest = text(p)[text(p).index(mk) + len(mk):]
        if rest.strip() and not PLACE_ONLY.fullmatch(rest) and x.name not in rest:   # 範本殘留的範例案名（2023 RS 評估表）
            O._splice(p, text(p).index(mk) + len(mk), len(text(p)), "")
        if text(tr).strip().endswith("：") or PLACE_ONLY.fullmatch(text(tr).split("：", 1)[1]):
            for ch in ("_", "○"):                        # 整列只有佔位：清掉再填案名
                replace(p, ch, "")
            after(tr, mk, x.name)


# ------------------------------------------------------------------ 選用頁
def optional(f, x):
    """新案：刪變更差異概要說明表與原證書影本（含目錄行）；變更／延續：目錄這兩行取消官方的刪除線。"""
    change = f.heading("變更差異概要說明表")
    old = next((p for p in f.body if p.tag == qn("w:p") and re.fullmatch(r"原.*證書影本", re.sub(r"\s", "", text(p)))), None)
    if x.case.startswith("新案"):
        for el in (change, old):
            if el is not None:
                drop_section(f, el)
        drop_toc_line(f, "變更差異概要說明表")
        for p in [p for p in f.body if p.tag == qn("w:p") and "…" in text(p) and re.match(r"\s*原.*證書影本", text(p))]:
            f.body.remove(p)
        return
    for p in [p for p in f.body if p.tag == qn("w:p") and "…" in text(p)
              and ("變更差異概要說明表" in text(p) or "證書影本" in text(p))]:
        for e in list(p.iter(qn("w:strike"), qn("w:dstrike"))):
            e.getparent().remove(e)


def change_head(f, x):
    """變更差異概要說明表表頭：建築名稱、建物概要。回傳表格。"""
    t = f.table_with("變更差異")
    tr = rows(t)[1]
    replace(tr, "_", "")
    after(tr, "建物概要：", x.i("建築物概要"))
    return t


# ------------------------------------------------------------------ 只保留日常節能
NON_ENERGY = ("生物多樣性", "綠化量", "基地保水", "二氧化碳減量", "廢棄物減量", "室內環境", "水資源", "污水垃圾",
              "建築二氧化碳減量", "營建廢棄物減量", "生活污水")     # 後三個：GF 廠房類的指標名稱
GF_OTHER = ("綠色交通", "再生能源", "室內空氣品質", "音環境", "光環境", "通風換氣", "室內建材", "創新設計", "創新技術",
            "高階主管", "員工休閒", "環境彌補")  # GF 廠房類其他配分項目
_ORDINAL = re.compile(r"^\s*(?:[一二三四五六七八九十]+\s*[、．.﹒]|\d+\s*[、．.﹒])?\s*")   # 「五﹒」「13.」序號（不吃「二氧化碳」的二）


def _plain(el):
    return re.sub(r"\s", "", text(el))


def _sections(body):
    """[(元素清單)]：依分節符號切開文件本文（最後一節含文件結尾 sectPr）。"""
    out, cur = [], []
    for el in body:
        cur.append(el)
        if el.tag == qn("w:sectPr") or (el.tag == qn("w:p") and el.find(qn("w:pPr") + "/" + qn("w:sectPr")) is not None):
            out.append(cur)
            cur = []
    if cur:
        out[-1:] = [(out[-1] if out else []) + cur]
    return out


def _empty(sec):
    return not any(text(e).strip() for e in sec) and not any(True for e in sec for _ in e.iter(qn("w:drawing"), qn("w:tbl")))


def energy_only(f):
    """評定書只保留日常節能：刪除其他八項指標的評估表（分節）與目錄行，以及地質鑽探報告書（基地保水用）。
    評定書內容、評估資料總表、分級評估計分表（含其他指標列、等級表）依使用者 12/8 指示保留原樣。"""
    body = f.body
    names = NON_ENERGY + (GF_OTHER if str(getattr(f, "key", "")).startswith("GF") else ())
    # 1. 指標評估表：整個分節刪除（分節內若同時有日常節能評估表，只刪該表）
    secs = _sections(body)
    drop = set()
    for k, sec in enumerate(secs):
        tbls = [e for e in sec if e.tag == qn("w:tbl")]
        heads = [_plain(rows(t)[0]) if rows(t) else "" for t in tbls]
        hit = [t for t, h in zip(tbls, heads) if h.startswith(names) and "評估表" in h[:20]]
        if not hit:
            continue
        if any(h.startswith("日常節能") for h in heads) or any(e.tag == qn("w:p") and _plain(e).startswith("日常節能")
                                                             for e in sec):
            for t in hit:
                body.remove(t)
        else:
            drop.add(k)
    for k in range(1, len(secs)):                         # 夾在被刪分節之間的空白分節（橫式頁面切換用）
        if k not in drop and k - 1 in drop and _empty(secs[k]) and (k + 1 in drop or k + 1 == len(secs)):
            drop.add(k)
    if drop:
        last = len(secs) - 1
        final = body.find(qn("w:sectPr"))
        if last in drop and final is not None:            # 最後一節被刪：前一個保留節的版面設定移到文件結尾
            keep = max(k for k in range(len(secs)) if k not in drop)
            sp = secs[keep][-1].find(qn("w:pPr") + "/" + qn("w:sectPr"))
            if sp is not None:
                sp.getparent().remove(sp)
                body.replace(final, sp)
        for k in sorted(drop):
            for el in secs[k]:
                if el.tag != qn("w:sectPr") and el.getparent() is body:
                    body.remove(el)
    # 2. 目錄、申請指標評估表清單中其他指標的行
    rx = re.compile("^(" + "|".join(names) + ")")
    for p in [p for p in body if p.tag == qn("w:p")]:
        s = _ORDINAL.sub("", _plain(p).lstrip("➢>•"))
        flds = [c.get(qn("w:fldCharType")) for c in p.iter(qn("w:fldChar"))]
        if rx.match(s) and "指標" in s[:12] and ("評估表" not in s or re.search(r"指標評估表[.…．・·]*\d*$", s)) and len(s) < 40                 and flds.count("begin") == flds.count("end"):     # 跨段落的功能變數（目錄 TOC）不能拆
            body.remove(p)
    # 3. 地質鑽探報告書（基地保水用）：目錄行刪除，後續附錄編號遞補
    for p in [p for p in body if p.tag == qn("w:p") and "地質鑽探報告書" in text(p)]:
        m = re.match(r"\s*(\d+)[.．、]", text(p))
        nxt = p.getnext()
        body.remove(p)
        if not m:
            continue
        n = int(m.group(1))
        while nxt is not None and nxt.tag == qn("w:p"):
            m2 = re.match(r"\s*(\d+)[.．、]", text(nxt))
            if m2 and "附錄" in text(nxt):
                replace(nxt, m2.group(1) + text(nxt)[m2.end(1)], f"{n}{text(nxt)[m2.end(1)]}", 1)
                n += 1
            nxt = nxt.getnext()
    for p in [p for p in body if p.tag == qn("w:p") and "鑽孔位置圖" in text(p)]:    # 附錄一的說明文字（可能分兩段）
        nxt = p.getnext()
        body.remove(p)
        if nxt is not None and nxt.tag == qn("w:p") and "技師簽證" in text(nxt) and len(_plain(nxt)) < 20:
            body.remove(nxt)


def front(f, x, af=None, system=None):
    cover(f, x)
    content(f, x, af, system)
    apply(f, x)
    contacts(f, x)
    forms(f, x)


__all__ = ["Ctx", "energy_only", "front", "cover", "content", "apply", "contacts", "forms", "optional", "change_head", "num", "cell",
           "cells", "rows", "text"]
