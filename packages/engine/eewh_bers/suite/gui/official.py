"""官方製作格式填值（v3.0）。

以台灣建築中心官網下載的「評定申請書製作格式」.docx 為底稿，直接填入數值，
字級、框線、列高、頁碼完全沿用官方格式。官方檔案放在 eewh/templates/official/（發行版在 exe 旁的「範本」資料夾），
來源網址見 FORMATS（軟體「評定書格式來源」可查）。

填寫規則
- 官方紅字佔位（○、_、《申請單位名稱》…）填入數值後改黑字；
- 勾選：□ → ■；
- 沒有資料可填的佔位：保留紅字並加黃色螢光（人工填寫）；
- 依個案不需要的表單（官方註明「無相關表單請勿檢附」）刪除。
"""
from __future__ import annotations

import copy
import re
import sys
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

DOWNLOAD_PAGE = "https://gb.tabc.org.tw/modules/pages/download"
_U = "https://gb.tabc.org.tw/uploads/filelist/1000/2/"

# 代碼：(官方檔名, 下載網址)
FORMATS = {
    "E-BERSe2024": ("13-18綠建築標章評定申請書製作格式(2024年E-BERSe版)", _U + "1768528238_3ddc8e51996e67db.doc"),
    "E-BERSe2022": ("13-11綠建築標章評定申請書製作格式(2022年E-BERSe版)", _U + "1771919266_3ddc8e5157a27602.doc"),
    "BERSe2024": ("13-17綠建築標章評定申請書製作格式(2024年BERSe版)", _U + "1787300515_3ddc8e510aa3e7ce.doc"),
    "BERSe2022": ("13-10綠建築標章評定申請書製作格式(2022年BERSe版)", _U + "1771919208_3ddc8e5157684029.doc"),
    "BC2023+BERSn2024": ("13-12綠建築標章評定申請書製作格式(2023年BC版修正函版)+(2024年BERSn版)",
                         _U + "1768528007_3ddc8e5198876949.doc"),
    "BC2023+BERSn2022": ("13-8綠建築標章評定申請書製作格式(2023年BC版)+(2022年BERSn版)", _U + "1768527858_3ddc8e5197f2dfff.doc"),
    "BC2019+BERSn2022": ("13-7綠建築標章評定申請書製作格式(2019年BC版)+(2022年BERSn版)", _U + "1717385464_3b7d885638f8f8c8.doc"),
    "RS2023+R-BERSn2024": ("13-13綠建築標章評定申請書製作格式(2023年RS版修正函版)+(2024年R-BERSn版)",
                           _U + "1768528037_3ddc8e5198a5276f.doc"),
    "RS2023+R-BERS2022": ("13-9綠建築標章評定申請書製作格式(2023年RS版)+(R-BERS版)", _U + "1768527893_3ddc8e519815f98a.doc"),
    "RP-BERSn2024": ("13-14綠建築標章評定申請書製作格式(2024年RP-BERSn)", _U + "1768528106_3ddc8e5198eac41c.doc"),
    "GF2025+BERSn2024": ("13-15綠建築標章評定申請書製作格式(2025年GF版)+(2024年BERSn版)", _U + "1768528142_3ddc8e51990ef0f8.doc"),
    "GF2025": ("13-16綠建築標章評定申請書製作格式(2025年GF版)", _U + "1768528189_3ddc8e51993d2c7a.doc"),
    "BC2019": ("13-1綠建築標章評定申請書製作格式(2019年BC版)", _U + "1717385368_3b7d88563898806b.doc"),
    "BC2019更新": ("13-1綠建築標章評定申請書製作格式(2019年BC更新版)", _U + "1717385401_3b7d885638b91708.doc"),
    "RS2019": ("13-2綠建築標章評定申請書製作格式(2019年RS版)", _U + "1717385384_3b7d885638a801cb.doc"),
    "RS2019更新": ("13-2綠建築標章評定申請書製作格式(2019年RS更新版)", _U + "1717385426_3b7d885638d269e4.doc"),
    "GF2019": ("13-3綠建築標章評定申請書製作格式(2019年GF版)", _U + "1717385351_3b7d88563887769c.doc"),
    "GF2019更新": ("13-3綠建築標章評定申請書製作格式(2019年GF更新版)", _U + "1717385443_3b7d885638e3c431.doc"),
    "RN2019減碳": ("2019版-舊建築改善類(EEWH-RN)-減碳效益評估", _U + "1706059375_3ddc8e51666f6255.doc"),
    "RN2019性能BC": ("2019版-舊建築改善類(EEWH-RN)-(2019基本型)-性能效益評估", _U + "1706059465_3ddc8e5166c9a408.doc"),
    "RN2019性能RS": ("2019版-舊建築改善類(EEWH-RN)-(2019住宿類)-性能效益評估", _U + "1706059437_3ddc8e5166ad5d29.doc"),
    "BC2015": ("05-6綠建築標章評定申請書製作格式(2015年BC版)", _U + "1705999156_3ddc8e517b34bd7e.doc"),
    "RS2015": ("05-7綠建築標章評定申請書製作格式(2015年RS版)", _U + "1705999176_3ddc8e517b48926f.doc"),
    "GF2015": ("05-8綠建築標章評定申請書製作格式(2015年GF版)", _U + "1705999202_3ddc8e517b620c57.doc"),
    "RN2015減碳": ("2015版-舊建築改善類(EEWH-RN)-減碳效益評估", _U + "1706060699_3ddc8e516b9bfe73.doc"),
    "RN2015性能2015BC": ("2015版-舊建築改善類(EEWH-RN)-(2015BC)-性能效益評估", _U + "1706060773_3ddc8e516be50a99.doc"),
    "BC2012": ("05-1綠建築標章評定申請書製作格式(2012年BC版)", _U + "1705998988_3ddc8e517a8c1087.doc"),
    "空調2019更新": ("中央空調系統節能計畫書製作格式 2019版(更新版)", _U + "1647230283_3b7d8856bd4bc7e8.doc"),
    "空調2019": ("中央空調系統節能計畫書製作格式 2019版", _U + "1599793957_3ddc8e51eb25ce34.doc"),
}

RED = "FF0000"
PLACE = re.compile(r"^[\s○_＿]*$")          # 純佔位字
MANUAL = re.compile(r"⟦(.*?)⟧", re.S)      # 人工填寫標記（與 calcbook.manual 相同）


def template_dir() -> Path:
    from eewh_bers.suite.paths import template_dir as _t
    return _t()


def source_of(key: str) -> tuple[str, str]:
    return FORMATS[key]


# ------------------------------------------------------------------ XML 小工具
def text(el) -> str:
    return "".join(t.text or "" for t in el.iter(qn("w:t")))


def _rpr_color(r):
    c = r.find(qn("w:rPr") + "/" + qn("w:color"))
    return (c.get(qn("w:val")) or "").upper() if c is not None else ""


def _is_red(r):
    return _rpr_color(r) in ("FF0000", "C00000", "E36C0A") or _rpr_color(r).startswith("FF0")


def _set_color(r, manual=False):
    """填好的值：黑字無螢光；人工填寫：紅字＋黃色螢光。"""
    rpr = r.find(qn("w:rPr"))
    if rpr is None:
        rpr = OxmlElement("w:rPr")
        r.insert(0, rpr)
    for tag in ("w:color", "w:highlight"):
        for x in rpr.findall(qn(tag)):
            rpr.remove(x)
    if manual:
        c = OxmlElement("w:color")
        c.set(qn("w:val"), RED)
        h = OxmlElement("w:highlight")
        h.set(qn("w:val"), "yellow")
        # rPr 子元素順序：color 在 sz 之前、highlight 在 u 之前；Word 對順序寬鬆，放在 vertAlign 前即可
        rpr.append(c)
        rpr.append(h)


def _new_run(rpr_src, s, manual=False):
    r = OxmlElement("w:r")
    if rpr_src is not None:
        r.append(copy.deepcopy(rpr_src))
    t = OxmlElement("w:t")
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t.text = s
    r.append(t)
    _set_color(r, manual)
    return r


def _segments(value):
    """'a⟦b⟧c' → [(a,False),(b,True),(c,False)]"""
    out, pos = [], 0
    for m in MANUAL.finditer(value):
        if m.start() > pos:
            out.append((value[pos:m.start()], False))
        out.append((m.group(1), True))
        pos = m.end()
    if pos < len(value):
        out.append((value[pos:], False))
    return out


def manual(s="（待填）"):
    return f"⟦{s}⟧"


# ------------------------------------------------------------------ 文字取代
def _tmap(p):
    """段落內 w:t 與字元位置對照：[(t, run, start, end)]"""
    out, pos = [], 0
    for r in p.iter(qn("w:r")):
        for t in r.findall(qn("w:t")):
            s = t.text or ""
            out.append((t, r, pos, pos + len(s)))
            pos += len(s)
    return out


def _splice(p, start, end, value):
    """把段落第 start～end 個字換成 value（沿用第一個字所在 run 的格式）。"""
    tm = _tmap(p)
    first = next((x for x in tm if x[2] <= start < x[3] or (x[2] == start == x[3] == end)), None)
    if first is None and tm and start == end == tm[-1][3]:      # 插在段落最後面
        first = tm[-1]
    if first is None:
        return False
    t0, r0, s0, e0 = first
    before = (t0.text or "")[: start - s0]
    after_first = (t0.text or "")[min(end, e0) - s0:] if end <= e0 else ""
    # 其他被涵蓋的 t 刪掉對應字元
    for t, r, s, e in tm:
        if t is t0 or e <= start or s >= end:
            continue
        keep_head = (t.text or "")[: max(0, start - s)]
        keep_tail = (t.text or "")[max(0, end - s):]
        t.text = keep_head + keep_tail
    rpr = _with_size(r0)
    parent = r0.getparent()
    idx = list(parent).index(r0)
    new_runs = []
    if before:
        new_runs.append(_new_run(rpr, before))
        # 原本的字維持原色
        _restore_color(new_runs[-1], r0)
    for seg, man in _segments(value) or [("", False)]:
        new_runs.append(_new_run(rpr, seg, man))
    if after_first:
        new_runs.append(_new_run(rpr, after_first))
        _restore_color(new_runs[-1], r0)
    # r0 若還有其他 t（少見）保留在最後
    others = [t for t in r0.findall(qn("w:t")) if t is not t0]
    parent.remove(r0)
    for k, nr in enumerate(new_runs):
        parent.insert(idx + k, nr)
    if others:
        tail = _new_run(rpr, "".join(t.text or "" for t in others))
        _restore_color(tail, r0)
        parent.insert(idx + len(new_runs), tail)
    return True


def _with_size(r0):
    """佔位 run 沒設字級（範本漏設，會變 10pt）時，沿用旁邊的字級：前一個 run → 後一個 run → 段落標記 → 下一段。"""
    rpr = r0.find(qn("w:rPr"))
    if rpr is not None and rpr.find(qn("w:sz")) is not None:
        return rpr
    SZ = qn("w:rPr") + "/" + qn("w:sz")
    p = r0.getparent()
    runs = [r for r in p.iter(qn("w:r")) if r is not r0]
    i = list(p.iter(qn("w:r"))).index(r0)
    nxt = p.getnext()
    cands = runs[:i][::-1] + runs[i:] + [p.find(qn("w:pPr"))]
    if nxt is not None and nxt.tag == qn("w:p"):
        cands += list(nxt.iter(qn("w:r")))
    prev = next((c for c in cands if c is not None and c.find(SZ) is not None), None)
    if prev is None:
        return rpr
    rpr = copy.deepcopy(rpr) if rpr is not None else OxmlElement("w:rPr")
    later = {qn("w:" + t) for t in ("highlight", "u", "effect", "bdr", "shd", "fitText", "vertAlign", "rtl", "cs",
                                    "em", "lang", "eastAsianLayout", "specVanish", "oMath")}
    for tag in ("w:szCs", "w:sz"):                        # 依 schema 順序插在 highlight／u… 之前
        e = prev.find(qn("w:rPr") + "/" + qn(tag))
        if e is None:
            continue
        at = next((c for c in rpr if c.tag in later or c.tag == qn("w:szCs")), None)
        if at is None:
            rpr.append(copy.deepcopy(e))
        else:
            at.addprevious(copy.deepcopy(e))
    return rpr


def _restore_color(new, old):
    rpr_old = old.find(qn("w:rPr"))
    rpr_new = new.find(qn("w:rPr"))
    if rpr_old is None or rpr_new is None:
        return
    for tag in ("w:color", "w:highlight"):
        for x in rpr_old.findall(qn(tag)):
            rpr_new.append(copy.deepcopy(x))


def replace(scope, old, value, count=0):
    """在 scope（文件 body、表格、列、儲存格或段落）內把 old 換成 value。回傳取代次數。"""
    n = 0
    paras = [scope] if scope.tag == qn("w:p") else list(scope.iter(qn("w:p")))
    for p in paras:
        while True:
            s = text(p)
            i = s.find(old)
            if i < 0:
                break
            _splice(p, i, i + len(old), value)
            n += 1
            if count and n >= count:
                return n
    return n


def replace_re(scope, pattern, value, count=0):
    n = 0
    rx = re.compile(pattern)
    paras = [scope] if scope.tag == qn("w:p") else list(scope.iter(qn("w:p")))
    for p in paras:
        pos = 0
        while True:
            m = rx.search(text(p), pos)
            if not m:
                break
            v = value(m) if callable(value) else value
            _splice(p, m.start(), m.end(), v)
            pos = m.start() + len(v.replace("⟦", "").replace("⟧", ""))
            n += 1
            if count and n >= count:
                return n
    return n


# ------------------------------------------------------------------ 勾選
def tick(scope, label, on=True):
    """把「□label」（中間可有空白）的 □ 換成 ■。label 為空字串時勾 scope 內第一個 □。"""
    if not on:
        return 0
    rx = re.compile("□" + r"[\s　]*" + re.escape(label)) if label else re.compile("□")
    paras = [scope] if scope.tag == qn("w:p") else list(scope.iter(qn("w:p")))
    for p in paras:
        m = rx.search(text(p))
        if m:
            _splice_keep(p, m.start(), "■")
            return 1
    return 0


def _splice_keep(p, i, ch):
    """只換一個字，不改顏色以外的格式；勾選符號一律黑色。"""
    for t, r, s, e in _tmap(p):
        if s <= i < e:
            txt = t.text
            t.text = txt[: i - s] + ch + txt[i - s + 1:]
            if txt.strip() == "□":
                _set_color(r)
            return


def tick_cell(tc, on=True):
    """整格只有 □ 的儲存格。"""
    if on:
        tick(tc, "")


# ------------------------------------------------------------------ 官方格式誤植（依手冊改正，存檔前套用）
# (格式代碼, 官方原文, 改正後, 依據)；其他需要定位的誤植在各 off_*.py 內處理，清單見 sources.TYPO_NOTES
TYPOS = [
    ("GF2015", "AWSG/ AWSG≦0.80", "AWSG/AWSGc≦0.80", "2015 GF 手冊 p26：AWSG/AWSGc≦0.8"),
    ("BC2023+BERSn2022", "令EAC”==0.80", "令EAC”=0.80", "2023 BC 手冊 2-4.2 個別空調：EAC”=0.80（多一個「=」）"),
    ("BC2023+BERSn2024", "污水垃圾改善指標評估表–基本型（2019年版）", "污水垃圾改善指標評估表–基本型（2023年版）",
     "2023 年版格式，其他評估表皆為 2023 年版"),
    ("RS2023+R-BERS2022", "RS4*= RS4×(1.0+γ)=，0.0≦RS4≦32.0)", "RS4*= RS4×(1.0+γ)=，0.0≦RS4≦33.0)",
     "2023 RS 手冊式 2-4.13：0.0≦RS4*≦33（格式誤植為 32）"),
    ("RS2023+R-BERSn2024", "RS4*= RS4×(1.0+γ)=_，0.0≦RS4≦32.0)", "RS4*= RS4×(1.0+γ)=_，0.0≦RS4≦33.0)",
     "2023 RS 手冊式 2-4.13：0.0≦RS4*≦33（格式誤植為 32）"),
]


# (格式代碼, 該節標題, 官方頁尾, 改正後, 依據)
FOOTER_TYPOS = [
    ("E-BERSe2024", "用水用電度數查詢授權書", "L-1", "L-2", "與前一份「評定報告授權書」L-1 重複；BC 格式此頁為 L-2"),
]


def fix_typos(body, key, doc=None):
    for k, old, new, _ in TYPOS:
        if k == key:
            replace(body, old, new)
    for k, title, old, new, _ in FOOTER_TYPOS:
        if k != key or doc is None:
            continue
        i, n = 0, None                                   # 找出標題所在的節（以段落的 sectPr 分節）
        for p in body.iter(qn("w:p")):
            if n is None and title in text(p):
                n = i
            if p.find(qn("w:pPr")) is not None and p.find(qn("w:pPr")).find(qn("w:sectPr")) is not None:
                i += 1
        if n is None:
            continue
        ft = doc.sections[min(n, len(doc.sections) - 1)].footer._element
        if "".join(t.text or "" for t in ft.iter(qn("w:t"))).strip() == old:
            replace(ft, old, new)


# ------------------------------------------------------------------ 表格
class Form:
    def __init__(self, key):
        self.key = key
        f = template_dir() / f"{key}.docx"
        if not f.exists():
            raise FileNotFoundError(f"找不到官方範本：{f}\n請確認程式旁的「範本」資料夾完整。")
        self.doc = Document(str(f))
        self.body = self.doc.element.body
        unfield(self.body)
        fix_typos(self.body, key, self.doc)              # 先改正官方誤植，再填值

    # 頂層表格（依出現順序）
    @property
    def tables(self):
        return [el for el in self.body if el.tag == qn("w:tbl")]

    def table_after(self, title_contains, nth=0):
        """標題段落後第一個表格。"""
        els = list(self.body)
        hits = [i for i, el in enumerate(els) if el.tag == qn("w:p") and title_contains in text(el)]
        i = hits[nth]
        for el in els[i + 1:]:
            if el.tag == qn("w:tbl"):
                return el
        raise KeyError(title_contains)

    def table_with(self, contains, nth=0):
        hits = [t for t in self.tables if contains in text(t)]
        return hits[nth]

    def para(self, contains, nth=0):
        hits = [p for p in self.body if p.tag == qn("w:p") and contains in text(p)]
        return hits[nth]

    def heading(self, title):
        """文字（去空白後）完全等於 title 的段落；目錄行不會誤中。"""
        key = re.sub(r"\s", "", title)
        return next((p for p in self.body if p.tag == qn("w:p") and re.sub(r"\s", "", text(p)) == key), None)

    def save(self, path):
        try:
            _NUMBERING[id(self.body.getroottree().getroot())] = self.doc.part.numbering_part.element
        except (KeyError, NotImplementedError):
            pass
        fix_toc(self.body, self.doc)
        mark_unfilled(self.body)
        self.doc.save(path)

    # 依內容刪除：從含 start 文字的元素到 end（不含）
    def drop(self, start_el, end_el=None, keep_sect=True):
        """刪除 body 中 start_el 起到 end_el（不含）之間的元素。
        keep_sect：被刪範圍最後一個分節段落的 sectPr 併到前一段，維持後面分節的頁面設定。"""
        els = list(self.body)
        i = els.index(start_el)
        j = els.index(end_el) if end_el is not None else len(els) - 1
        for el in els[i:j]:
            self.body.remove(el)


def drop_formulas(el):
    """刪除 el 內的公式功能變數（{ = … }）連同其顯示結果。
    官方範本的算例欄（如「RS42=53.30×【0.80-EAC】= { =(53.5*(G6-E6)) }」）留有範本算例的舊結果，
    Word 不一定會重算，留著會看到 42.80、-40.00 這類錯誤數字；計算值另填在右邊得分欄。"""
    runs, depth, cur, instr = list(el.iter(qn("w:r"))), 0, [], ""
    for r in runs:
        fc = r.find(qn("w:fldChar"))
        kind = fc.get(qn("w:fldCharType")) if fc is not None else None
        if kind == "begin":
            depth += 1
            if depth == 1:
                cur, instr = [], ""
        if depth:
            cur.append(r)
            it = r.find(qn("w:instrText"))
            if it is not None:
                instr += it.text or ""
        if kind == "end" and depth:
            depth -= 1
            if depth == 0 and instr.strip().startswith("="):
                for x in cur:
                    if x.getparent() is not None:
                        x.getparent().remove(x)


def _blank_errors(body) -> bool:
    """公式功能變數的舊結果若是 Word 錯誤訊息（!除數不可為零 等，範本空白格算出來的），清成空白；開檔更新或 F9 會重算。"""
    hit, depth, state, res = False, 0, None, []
    for r in body.iter(qn("w:r")):
        fc = r.find(qn("w:fldChar"))
        kind = fc.get(qn("w:fldCharType")) if fc is not None else None
        if kind == "begin":
            depth += 1
            if depth == 1:
                state, res = "instr", []
            continue
        if kind == "separate" and depth == 1:
            state = "result"
            continue
        if kind == "end" and depth:
            depth -= 1
            if depth == 0:
                ts = [t for x in res for t in x.iter(qn("w:t"))]
                if "".join(t.text or "" for t in ts).strip().startswith("!"):
                    for t in ts:
                        t.text = ""
                    hit = True
                state = None
            continue
        if depth == 1 and state == "result":
            res.append(r)
    return hit


def clean_examples(path) -> None:
    """評定書「九大指標」總表各「RSi=…=」算例格：刪掉範本公式功能變數。
    範本存的是算例的舊結果（42.80、!除數不可為零…），開檔更新也會用範本的係數或空白格重算；
    軟體算出的得分另填在右邊得分欄。path 可為檔名或 BytesIO。"""
    import io
    import docx
    src = io.BytesIO(path.getvalue()) if hasattr(path, "write") else path
    doc = docx.Document(src)
    hit = _blank_errors(doc.element.body)
    for t in doc.element.body.iter(qn("w:tbl")):
        trs = rows(t)
        if not trs or not re.sub(r"\s", "", text(trs[0])).startswith("九大指標"):
            continue
        for tr in trs:
            for c in cells(tr):
                if re.match(r"RS\d+=", re.sub(r"\s", "", text(c))) and c.find(".//" + qn("w:instrText")) is not None:
                    drop_formulas(c)
                    hit = True
    if not hit:
        return
    if hasattr(path, "write"):
        path.seek(0)
        path.truncate()
    doc.save(path)


def unfield(body, kinds=("IF", "MERGEFIELD")):
    """把合併列印用的功能變數（IF、MERGEFIELD）換成目前顯示的文字。
    部分官方檔的勾選框是 { IF 評定類別 = … "■" "□" }，Word 輸出時會重算成 □，填好的勾選就不見了。
    公式（=）、頁碼、目錄等功能變數保留。"""
    stack, done = [], []
    for r in list(body.iter(qn("w:r"))):
        fc = r.find(qn("w:fldChar"))
        kind = fc.get(qn("w:fldCharType")) if fc is not None else None
        for f in stack:
            if f["state"] == "instr":
                f["instr_runs"].append(r)
        if kind == "begin":
            stack.append(dict(begin=r, state="instr", instr_runs=[], instr="", sep=None))
        elif kind == "separate" and stack:
            stack[-1]["state"] = "result"
            stack[-1]["sep"] = r
        elif kind == "end" and stack:
            f = stack.pop()
            f["end"] = r
            done.append(f)
        it = r.find(qn("w:instrText"))
        if it is not None and stack:
            stack[-1]["instr"] += it.text or ""
    for f in done:
        word = (f["instr"].split() or [""])[0].upper()
        if word not in kinds:
            continue
        for r in [f["begin"], f["sep"], f["end"]] + f["instr_runs"]:
            if r is not None and r.getparent() is not None:
                r.getparent().remove(r)
    for fs in list(body.iter(qn("w:fldSimple"))):
        word = ((fs.get(qn("w:instr")) or "").split() or [""])[0].upper()
        if word in kinds:
            parent = fs.getparent()
            i = parent.index(fs)
            for ch in list(fs):
                parent.insert(i, ch)
                i += 1
            parent.remove(fs)


def rows(tbl):
    return tbl.findall(qn("w:tr"))


def cells(tr):
    return tr.findall(qn("w:tc"))


def cell(tbl, r, c):
    return cells(rows(tbl)[r])[c]


def put(tc, value, keep_unit=False):
    """儲存格內容換成 value（沿用第一個字的格式）；value 可含 ⟦⟧ 與換行。"""
    if value is None:
        return
    value = str(value)
    ps = tc.findall(qn("w:p"))
    p0 = ps[0]
    src = next((r for p in ps for r in p.iter(qn("w:r")) if (text(r) or "").strip()), None)
    if src is None:
        src = next(iter(p0.iter(qn("w:r"))), None)
    rpr = copy.deepcopy(src.find(qn("w:rPr"))) if src is not None and src.find(qn("w:rPr")) is not None else None
    for p in ps[1:]:
        tc.remove(p)
    for ch in list(p0):
        if ch.tag != qn("w:pPr"):
            p0.remove(ch)
    lines = value.split("\n")
    # 跨行的人工標記拆開
    fixed, open_ = [], False
    for ln in lines:
        s = ("⟦" if open_ else "") + ln
        open_ = s.count("⟦") > s.count("⟧")
        fixed.append(s + ("⟧" if open_ else ""))
    for k, ln in enumerate(fixed):
        p = p0 if k == 0 else copy.deepcopy(p0)
        if k:
            for ch in list(p):
                if ch.tag != qn("w:pPr"):
                    p.remove(ch)
            tc.append(p)
        for seg, man in _segments(ln):
            p.append(_new_run(rpr, seg, man))


def fill_place(tc, value):
    """儲存格內的紅色佔位（○／_）換成 value；沒有佔位時整格換掉。"""
    if value is None:
        return
    for p in tc.iter(qn("w:p")):
        s = text(p)
        m = re.search(r"[○_＿]+", s)
        if m:
            _splice(p, m.start(), m.end(), str(value))
            return
    put(tc, value)


def clone_row(tbl, r, n):
    """把第 r 列複製到總共 n 列（n 小於現有時刪除多的）。回傳這些列。"""
    trs = rows(tbl)
    base = trs[r]
    return base


def ensure_rows(tbl, first, count, want):
    """first 起共 count 列為資料列；調整成 want 列（至少 1 列）。回傳資料列。"""
    trs = rows(tbl)
    data = trs[first:first + count]
    want = max(1, want)
    if want > count:
        last = data[-1]
        for _ in range(want - count):
            nr = copy.deepcopy(last)
            last.addnext(nr)
            last = nr
    elif want < count:
        for tr in data[want:]:
            tbl.remove(tr)
    return rows(tbl)[first:first + want]


# ------------------------------------------------------------------ 收尾：未填佔位標成人工填寫
def mark_unfilled(body):
    """剩下的紅色佔位字（○、_、《…》）加黃色螢光，表示要人工填寫。"""
    for r in body.iter(qn("w:r")):
        s = text(r)
        if not s.strip():
            continue
        if _is_red(r) and (PLACE.match(s) or re.fullmatch(r"[\s]*《[^》]*》[\s]*", s)):
            _set_color(r, manual=True)


TOC_RE = re.compile(r"^(.*?)\s*[…\.．·]{2,}[\s…\.．·]*([A-Za-z]-\d+|\d+)\s*$")


def _text_width(p):
    """段落所在分節的版心寬度（twip），扣掉段落縮排。"""
    el = p
    while el is not None:
        sp = el.find(qn("w:pPr") + "/" + qn("w:sectPr")) if el.tag == qn("w:p") else (el if el.tag == qn("w:sectPr") else None)
        if sp is not None:
            break
        el = el.getnext()
    if el is None:
        return 9638
    sz, mar = sp.find(qn("w:pgSz")), sp.find(qn("w:pgMar"))
    w = int(sz.get(qn("w:w"))) - int(mar.get(qn("w:left"))) - int(mar.get(qn("w:right")))
    ind = p.find(qn("w:pPr") + "/" + qn("w:ind"))
    if ind is not None:
        for k in ("w:right", "w:end"):
            if ind.get(qn(k)):
                w -= int(ind.get(qn(k)))
    return w


def _num_tabs(p, ppr):
    """段落編號（numPr）定義中的定位點位置。"""
    try:
        num_id = ppr.find(qn("w:numPr") + "/" + qn("w:numId")).get(qn("w:val"))
        ilvl = ppr.find(qn("w:numPr") + "/" + qn("w:ilvl")).get(qn("w:val"))
        numbering = p.getroottree().getroot()  # document 根
        part = _NUMBERING.get(id(numbering))
        if part is None:
            return []
        num = next(x for x in part.findall(qn("w:num")) if x.get(qn("w:numId")) == num_id)
        aid = num.find(qn("w:abstractNumId")).get(qn("w:val"))
        an = next(x for x in part.findall(qn("w:abstractNum")) if x.get(qn("w:abstractNumId")) == aid)
        lvl = next(x for x in an.findall(qn("w:lvl")) if x.get(qn("w:ilvl")) == ilvl)
        return [t.get(qn("w:pos")) for t in lvl.iter(qn("w:tab"))]
    except (StopIteration, AttributeError):
        return []


_NUMBERING = {}


def _tabs_of(ppr):
    tabs = ppr.find(qn("w:tabs"))
    if tabs is None:
        tabs = OxmlElement("w:tabs")
        # pPr 子元素順序：…numPr…tabs 在 spacing／ind／jc 之前
        anchor = next((c for c in ppr if c.tag in (qn("w:spacing"), qn("w:ind"), qn("w:jc"), qn("w:rPr"))), None)
        if anchor is not None:
            anchor.addprevious(tabs)
        else:
            ppr.append(tabs)
    return tabs


def _numbered(ppr):
    """段落有數字編號（項目符號 ➢ 不算）。"""
    npr = ppr.find(qn("w:numPr")) if ppr is not None else None
    nid = npr.find(qn("w:numId")) if npr is not None else None
    if nid is None or nid.get(qn("w:val")) == "0":
        return False
    return _num_fmt(ppr, nid.get(qn("w:val")), npr) != "bullet"


def _num_fmt(ppr, nid, npr):
    num = _NUMBERING.get(id(ppr.getroottree().getroot()))
    if num is None:
        return None
    il = npr.find(qn("w:ilvl"))
    il = il.get(qn("w:val")) if il is not None else "0"
    n = next((x for x in num.findall(qn("w:num")) if x.get(qn("w:numId")) == nid), None)
    if n is None:
        return None
    a = n.find(qn("w:abstractNumId")).get(qn("w:val"))
    ab = next((x for x in num.findall(qn("w:abstractNum")) if x.get(qn("w:abstractNumId")) == a), None)
    lv = next((x for x in ab.findall(qn("w:lvl")) if x.get(qn("w:ilvl")) == il), None) if ab is not None else None
    f = lv.find(qn("w:numFmt")) if lv is not None else None
    return f.get(qn("w:val")) if f is not None else None


def _literal_num(p, ppr):
    """自動編號改成文字「N.」＋定位：Excel 匯出看得到編號，兩位數編號也對齊（凸排 800 twip）。"""
    tabs = _tabs_of(ppr)
    for t in list(tabs):
        tabs.remove(t)
    for pos in _num_tabs(p, ppr):
        clr = OxmlElement("w:tab")
        clr.set(qn("w:val"), "clear")
        clr.set(qn("w:pos"), pos)
        tabs.append(clr)
    npr = ppr.find(qn("w:numPr"))
    for c in list(npr):
        npr.remove(c)
    z = OxmlElement("w:numId")
    z.set(qn("w:val"), "0")                   # 0＝不編號（樣式 toc 3 本身帶項目符號，要明確關掉）
    npr.append(z)
    stop = OxmlElement("w:tab")
    stop.set(qn("w:val"), "left")
    stop.set(qn("w:pos"), "800")
    tabs.append(stop)
    ind = ppr.find(qn("w:ind"))
    if ind is None:
        ind = OxmlElement("w:ind")
        jc0 = ppr.find(qn("w:jc"))
        (jc0.addprevious(ind) if jc0 is not None else ppr.append(ind))
    for k in list(ind.attrib):
        del ind.attrib[k]
    ind.set(qn("w:left"), "800")
    ind.set(qn("w:hanging"), "800")


def _tight(ppr):
    """1.5 倍行高改 1.25 倍：整份目錄排在同一頁。"""
    sp = ppr.find(qn("w:spacing"))
    if sp is None:
        sp = OxmlElement("w:spacing")
        _tabs_of(ppr).addnext(sp)
    sp.set(qn("w:line"), "300")
    sp.set(qn("w:lineRule"), "auto")
    for k in ("w:before", "w:after", "w:beforeLines", "w:afterLines"):
        if sp.get(qn(k)) not in (None, "0"):
            sp.set(qn(k), "0")


def _num_run(rpr, prefix):
    r0 = OxmlElement("w:r")
    if rpr is not None:
        r0.append(copy.deepcopy(rpr))
    r0.append(OxmlElement("w:tab"))
    return [_new_run(rpr, prefix), r0]


def fix_toc(body, doc=None):
    """目錄行「名稱……頁碼」改成：名稱＋點線定位點＋靠右頁碼（官方原檔用手打點線，頁碼對不齊）。
    編號在整份目錄連續（官方 2022 版最後兩行是另一組編號，Word 會從 1 重編）。
    doc 有給時，「X-1」頁碼的數字改成 PAGEREF 功能變數（連到該節第一段），Word 按 F9 會重算。"""
    count = 0
    paras = [p for p in body if p.tag == qn("w:p")]
    ends = []
    pages = []
    blocks, cur = [], []                       # 各段目錄的行（含 _toc_tail 接續行）
    for p in paras:
        m = TOC_RE.match(text(p))
        if not m:
            continue
        cur.append(p)
        nxt = p.getnext()
        while nxt is not None and nxt.tag == qn("w:p") and not text(nxt).strip() and not list(nxt.iter(qn("w:br"))):
            nxt = nxt.getnext()
        if nxt is None or nxt.tag != qn("w:p") or not TOC_RE.match(text(nxt)):
            ends.append(p)
            blocks.append(cur)
            cur = []
        name, page = m.group(1).strip(), m.group(2)
        src = next((r for r in p.iter(qn("w:r")) if (text(r) or "").strip()), None)
        rpr = src.find(qn("w:rPr")) if src is not None else None
        rpr = copy.deepcopy(rpr) if rpr is not None else None
        for r in list(p.findall(qn("w:r"))):
            p.remove(r)
        ppr = p.find(qn("w:pPr"))
        if ppr is None:
            ppr = OxmlElement("w:pPr")
            p.insert(0, ppr)
        tabs = _tabs_of(ppr)
        prefix = ""
        if _numbered(ppr):
            count += 1
            prefix = f"{count}."
            _literal_num(p, ppr)
        tab = OxmlElement("w:tab")
        tab.set(qn("w:val"), "right")
        tab.set(qn("w:leader"), "dot")
        tab.set(qn("w:pos"), str(_text_width(p)))
        tabs.append(tab)
        _tight(ppr)
        jc = ppr.find(qn("w:jc"))
        if jc is not None and jc.get(qn("w:val")) in ("distribute", "both"):
            jc.set(qn("w:val"), "left")
        for r in _num_run(rpr, prefix) if prefix else []:
            p.append(r)
        p.append(_new_run(rpr, name))
        r = OxmlElement("w:r")
        if rpr is not None:
            r.append(copy.deepcopy(rpr))
        r.append(OxmlElement("w:tab"))
        p.append(r)
        pr = _new_run(rpr, page)
        p.append(pr)
        pages.append((p, pr, page))
    # 目錄最後一行之後、換頁之前的段落（例：2022 版「附錄-評定書光碟」、BC 版「附錄一～三」）：編號接續、行高一致
    for last, blk in zip(ends, blocks):
        count = _toc_tail(last, count, blk)
    for blk in blocks:                         # 1.25 倍行高剛好多 1～2 行（只留日常節能後的目錄）：改 1.125 倍排在同一頁
        if 20 <= len(blk) <= 21:
            for p in blk:
                sp = p.find(qn("w:pPr") + "/" + qn("w:spacing"))
                if sp is not None and sp.get(qn("w:line")) == "300":
                    sp.set(qn("w:line"), "270")
    if doc is not None and pages:
        link_toc_pages(doc, body, pages)


# ------------------------------------------------------------------ 目錄頁碼功能變數（F9 更新）
def _next_bookmark_id(body):
    ids = [int(b.get(qn("w:id"))) for b in body.iter(qn("w:bookmarkStart")) if (b.get(qn("w:id")) or "").isdigit()]
    return max(ids, default=0) + 1


def add_bookmark(p, name, bid):
    """在段落最前面放書籤（PAGEREF 的目標）。"""
    s = OxmlElement("w:bookmarkStart")
    s.set(qn("w:id"), str(bid))
    s.set(qn("w:name"), name)
    e = OxmlElement("w:bookmarkEnd")
    e.set(qn("w:id"), str(bid))
    i = 1 if p.find(qn("w:pPr")) is not None else 0
    p.insert(i, s)
    p.insert(i + 1, e)


def field_runs(rpr, instr, result):
    """功能變數的 run 序列：begin、指令、separate、目前結果、end（結果先放好，不按 F9 也看得到）。"""
    def run(child):
        r = OxmlElement("w:r")
        if rpr is not None:
            r.append(copy.deepcopy(rpr))
        r.append(child)
        return r

    def fc(kind):
        e = OxmlElement("w:fldChar")
        e.set(qn("w:fldCharType"), kind)
        return e

    it = OxmlElement("w:instrText")
    it.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    it.text = f" {instr} "
    t = OxmlElement("w:t")
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t.text = result
    return [run(fc("begin")), run(it), run(fc("separate")), run(t), run(fc("end"))]


def pageref(p, run, bm, prefix, result):
    """把段落中的頁碼 run 換成：前綴文字（例「A-」）＋ PAGEREF 書籤。"""
    rpr = run.find(qn("w:rPr"))
    rpr = copy.deepcopy(rpr) if rpr is not None else None
    i = list(p).index(run)
    p.remove(run)
    new = ([_new_run(rpr, prefix)] if prefix else []) + field_runs(rpr, f"PAGEREF {bm} \\h", result)
    for k, r in enumerate(new):
        p.insert(i + k, r)


def update_fields_on_open(doc):
    """Word 開檔時詢問是否更新功能變數（頁碼要排版後才知道的目錄用）。"""
    st = doc.settings.element
    if st.find(qn("w:updateFields")) is None:
        e = OxmlElement("w:updateFields")
        e.set(qn("w:val"), "true")
        st.append(e)


def _sections(body):
    """[(該節的頂層元素, sectPr)]，依文件順序。"""
    out, cur = [], []
    for el in body:
        if el.tag == qn("w:sectPr"):
            out.append((cur, el))
            cur = []
            continue
        cur.append(el)
        sp = el.find(qn("w:pPr") + "/" + qn("w:sectPr")) if el.tag == qn("w:p") else None
        if sp is not None:
            out.append((cur, sp))
            cur = []
    return out


def _footer_text(doc, sp):
    for ref in sp.findall(qn("w:footerReference")):
        if ref.get(qn("w:type")) in ("default", None):
            try:
                part = doc.part.related_parts[ref.get(qn("r:id"))]
            except KeyError:
                return None
            return "".join((t.text or "") for t in part.element.iter(qn("w:t")))
    return None                                 # 沒有自己的頁尾：沿用上一節


def link_toc_pages(doc, body, pages):
    """目錄頁碼「X-1」→「X-」＋PAGEREF（目標＝頁尾字母為 X 的第一節的第一段）。
    只連「該節頁碼從 1 起算、且是第 1 頁」的項目：產生時結果就是 1，和官方目錄一致；
    之後在該節前面增刪內容，按 F9 會更新。找不到對應分節（官方頁尾字母不一致、附件由申請人另附）就維持原文字。"""
    tops = list(body)                           # 保留參考：lxml 元素物件沒被引用就會回收，id() 可能被別的元素重用
    top = {id(el): k for k, el in enumerate(tops)}

    def top_index(el):
        while el is not None and id(el) not in top:
            el = el.getparent()
        return top.get(id(el), -1) if el is not None else -1

    first_of = {}                               # 字母 → (起始頂層位置, 第一段, 是否從 1 起算)
    letter = None
    for els, sp in _sections(body):
        txt = _footer_text(doc, sp)
        if txt is not None:
            m = re.match(r"\s*([A-Z])\s*[-－]", txt)
            new = m.group(1) if m else None
        else:
            new = letter
        if new and new != letter and new not in first_of and els:
            p0 = next((p for el in els for p in ([el] if el.tag == qn("w:p") else el.iter(qn("w:p")))), None)
            pg = sp.find(qn("w:pgNumType"))
            first_of[new] = (top_index(els[0]), p0, pg is not None and pg.get(qn("w:start")) == "1")
        letter = new
    bid = _next_bookmark_id(body)
    for p, run, page in pages:
        m = re.fullmatch(r"([A-Z])-1", page.strip())
        if not m or m.group(1) not in first_of:
            continue
        start, p0, restart = first_of[m.group(1)]
        if p0 is None or not restart or start <= top_index(p) or p0 is p:
            continue
        name = next((b.get(qn("w:name")) for b in p0.findall(qn("w:bookmarkStart"))
                     if (b.get(qn("w:name")) or "").startswith("_TocEEWH")), None)
        if name is None:
            name = f"_TocEEWH{bid:03d}"
            add_bookmark(p0, name, bid)
            bid += 1
        pageref(p, run, name, f"{m.group(1)}-", "1")


def _toc_tail(last, count, blk=None):
    el = last.getnext()
    while el is not None and el.tag != qn("w:tbl") and not any(
            b.get(qn("w:type")) == "page" for b in el.iter(qn("w:br"))) and el.find(qn("w:pPr") + "/" + qn("w:sectPr")) is None:
        if el.tag != qn("w:p"):                # 書籤等非段落元素略過
            el = el.getnext()
            continue
        ppr = el.find(qn("w:pPr"))
        if ppr is not None:
            if _numbered(ppr) and text(el).strip():
                count += 1
                src = next((r for r in el.iter(qn("w:r")) if (text(r) or "").strip()), None)
                rpr = copy.deepcopy(src.find(qn("w:rPr"))) if src is not None and src.find(qn("w:rPr")) is not None else None
                _literal_num(el, ppr)
                first = next((c for c in el if c.tag == qn("w:r")), None)
                for r in reversed(_num_run(rpr, f"{count}.")):
                    (first.addprevious(r) if first is not None else el.append(r))
                    first = r
            _tight(ppr)
            if blk is not None and text(el).strip():
                blk.append(el)
        el = el.getnext()
    return count
