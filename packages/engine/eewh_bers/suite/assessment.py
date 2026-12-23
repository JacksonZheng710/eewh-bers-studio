"""讀取申請者的評定書／計算書（電子檔 PDF、Word），給審查模式填入：
判斷評估方法、取出專案資料、申請書上的結果數值（得分、等級、EEV、EAC、EL…）、幾個主要輸入欄位與設備表。
每一項都記下頁次與原文，讓審查者對照確認。掃描的 PDF 沒有文字，不在這裡處理。"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from eewh_bers.suite import drawing as D
from eewh_bers.suite.methods.core import REGISTRY

NUM = r"(?<![\d,.])(?:-?[1-9]\d{0,2}(?:,\d{3})+(?!\d|,\d)(?:\.\d+)?|-?\d+(?:\.\d+)?(?!\.?\d|,\d)|-?\.\d+)"
CHECK = "[■█☑]"                                         # 勾選記號（各家用的字不同）
EQUIP_WORDS = ("設備編號", "設備型號", "台數", "耗電", "冷凍能力", "製冷容量", "製冷能力", "COP", "CSPF", "燈具", "瓦數")


@dataclass
class Item:
    kind: str            # project 專案資料／field 輸入欄位／declared 申請書數值
    key: str             # 專案資料欄名、欄位 key，或比對項目代號（score、grade、EEV…）
    label: str
    value: str
    page: int            # 第幾頁（Word 為 0）
    context: str         # 原文片段
    src: str = ""        # 檔名（一次讀多個檔時才填）


@dataclass
class Doc:
    path: str
    pages: list[str]
    mid: str | None = None
    method_why: str = ""
    items: list[Item] = field(default_factory=list)
    tables: list = field(default_factory=list)      # drawing.Found
    files: list = field(default_factory=list)       # 合併多個檔時的各檔路徑

    @property
    def has_text(self) -> bool:
        return sum(len(p.strip()) for p in self.pages) > 50


# ------------------------------------------------------------------ 讀檔
def _to_view(page, k: float, turn: int = 0):
    """頁面座標 → 顯示方向（再多轉 turn×90 度）、放大 k 倍的影像座標。"""
    import ctypes
    import pypdfium2.raw as R
    w, h = round(page.get_width() * k), round(page.get_height() * k)
    if turn % 2:
        w, h = h, w

    def at(x, y):
        dx, dy = ctypes.c_int(), ctypes.c_int()
        R.FPDF_PageToDevice(page.raw, 0, 0, w, h, turn, ctypes.c_double(x), ctypes.c_double(y), dx, dy)
        return dx.value, dy.value
    o, ex, ey = at(0, 0), at(1000, 0), at(0, 1000)
    a, b, c, d = (ex[0] - o[0]) / 1000, (ey[0] - o[0]) / 1000, (ex[1] - o[1]) / 1000, (ey[1] - o[1]) / 1000
    return lambda x, y: (o[0] + a * x + b * y, o[1] + c * x + d * y)


def _chars(page, k: float = 1.0, turn: int = 0) -> list[tuple[str, float, float, float, float]]:
    """每個字與它在轉正後頁面上的框（x0, y0, x1, y1，y 向下）。空白、換行的框為 0；PDFium 自己補的空白記成 ""。"""
    import pypdfium2.raw as R
    tp = page.get_textpage()
    f, out = _to_view(page, k, turn), []
    n = tp.count_chars()
    for c in range(n):
        u = R.FPDFText_GetUnicode(tp.raw, c)
        if 0xD800 <= u < 0xDC00 and c + 1 < n:              # 罕用字（擴充 B 區）是兩個碼元，合成一個字放在前一個位置
            lo = R.FPDFText_GetUnicode(tp.raw, c + 1)
            u = 0x10000 + ((u - 0xD800) << 10) + (lo - 0xDC00) if 0xDC00 <= lo < 0xE000 else 0
        if u in (0, 0xD, 0xFFFE, 0xFFFF) or 0xD800 <= u < 0xE000:
            continue
        ch = chr(u)
        if ch == "\n" or ch.isspace():
            out.append(("" if R.FPDFText_IsGenerated(tp.raw, c) == 1 and ch != "\n" else ch, 0, 0, 0, 0))
            continue
        l, b, r, t = tp.get_charbox(c)
        (x0, y0), (x1, y1) = f(l, b), f(r, t)
        out.append((ch, min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)))
    return out


def _turn(page, chars) -> int:
    """顯示時字是側躺的頁面（內容橫排、頁面卻設了旋轉）：回傳要再轉幾個 90 度字才是由左到右。"""
    def score(chars):
        good = total = 0
        for a, b in zip(chars, chars[1:]):
            if a[3] > a[1] and b[3] > b[1]:
                dx, dy = b[1] - a[1], b[2] - a[2]
                total += 1
                good += dx > 2 * abs(dy)
        return good / total if total >= 8 else 1.0             # 只有頁碼幾個字的頁不判斷
    best = (score(chars), 0)
    if best[0] < 0.5:
        best = max(best, *((score(_chars(page, turn=t)), t) for t in (1, 3)))
    return best[1]


def _notes(page) -> str:
    """圖面上用註解（文字方塊）加上去的字，不在頁面文字裡。"""
    import ctypes
    import pypdfium2.raw as R
    out = []
    for i in range(R.FPDFPage_GetAnnotCount(page.raw)):
        a = R.FPDFPage_GetAnnot(page.raw, i)
        try:
            if R.FPDFAnnot_GetSubtype(a) != R.FPDF_ANNOT_FREETEXT:
                continue
            n = R.FPDFAnnot_GetStringValue(a, b"Contents", None, 0)
            buf = ctypes.create_string_buffer(n)
            R.FPDFAnnot_GetStringValue(a, b"Contents", ctypes.cast(buf, ctypes.POINTER(R.FPDF_WCHAR)), n)
            out.append(buf.raw[:max(n - 2, 0)].decode("utf-16-le", "ignore").replace("\r", "\n"))
        finally:
            R.FPDFPage_CloseAnnot(a)
    return "\n".join(x for x in out if x.strip())


def _page_text(chars) -> str:
    """一行裡距離很遠的字（表格的不同格）拆成不同行，規則才找得到「標籤下一行是數值」。"""
    lines, cur, prev, br = [], "", None, False
    for ch, x0, y0, x1, y1 in chars:
        if ch == "\n":
            br = True
            continue
        if x1 == x0:
            cur += ch
            continue
        near = prev and 0 <= x0 - prev[1] <= 1.5 * max(y1 - y0, prev[2], 1)
        if br and not (near and y0 < prev[4] and y1 > prev[3]):      # 上標（m2）後面 PDFium 會斷行，接在同一行的不算
            lines.append(cur)
            cur = ""
        elif not br and prev and cur.strip() and not near and not (x0 >= prev[0] - 1 and x0 - prev[1] <= 0):
            lines.append(cur)
            cur = ""
        br = False
        cur += ch
        prev = (x0, x1, y1 - y0, y0, y1)
    lines.append(cur)
    return "\n".join(x.strip() for x in lines if x.strip())


def _lines_at(mask, axis: int) -> list[int]:
    """遮罩裡有線的位置（相鄰幾點算同一條線，取中間）。"""
    import numpy as np
    idx = np.flatnonzero(mask.any(axis=axis))
    out, run = [], []
    for x in idx:
        if run and x - run[-1] > 4:
            out.append(run[len(run) // 2])
            run = []
        run.append(int(x))
    if run:
        out.append(run[len(run) // 2])
    return out


def _cells(h, v, t, chars) -> list[list[str]]:
    """表格線切出儲存格，字依位置放進格子；沒有分隔線的相鄰格子是合併格，同一格的文字都放在左上那格。"""
    pad = 3
    hs, vs = h[t.y0 - pad:t.y1 + pad, t.x0 - pad:t.x1 + pad], v[t.y0 - pad:t.y1 + pad, t.x0 - pad:t.x1 + pad]
    ys, xs = _lines_at(hs, 1), _lines_at(vs, 0)
    if len(ys) < 2 or len(xs) < 2:
        return []

    def has(mask, pos, a, b, vertical):
        a, b = a + 2, b - 2
        if b <= a:
            return True
        seg = mask[a:b, max(pos - 2, 0):pos + 3] if vertical else mask[max(pos - 2, 0):pos + 3, a:b]
        return seg.any(axis=1 if vertical else 0).mean() > 0.6

    # 哪一格都不是邊界的線（只是一小段，或是字的筆畫）不算
    xs = [x for j, x in enumerate(xs) if j in (0, len(xs) - 1) or any(has(vs, x, ys[r], ys[r + 1], True) for r in range(len(ys) - 1))]
    ys = [y for j, y in enumerate(ys) if j in (0, len(ys) - 1) or any(has(hs, y, xs[c], xs[c + 1], False) for c in range(len(xs) - 1))]
    nr, nc = len(ys) - 1, len(xs) - 1

    root = {}
    for r in range(nr):
        for c in range(nc):
            if c and not has(vs, xs[c], ys[r], ys[r + 1], True):
                root[r, c] = root[r, c - 1]
            elif r and not has(hs, ys[r], xs[c], xs[c + 1], False):
                root[r, c] = root[r - 1, c]
            else:
                root[r, c] = (r, c)
    import bisect
    text, last, key = {}, {}, None
    for ch, x0, y0, x1, y1 in chars:
        if x1 == x0:
            if key and ch == " " and not text.get(key, "").endswith(" "):
                text[key] = text.get(key, "") + " "
            continue
        cx, cy = (x0 + x1) / 2 - t.x0 + pad, (y0 + y1) / 2 - t.y0 + pad
        r, c = bisect.bisect(ys, cy) - 1, bisect.bisect(xs, cx) - 1
        if not (0 <= r < nr and 0 <= c < nc):
            key = None
            continue
        key = root[r, c]
        s = text.get(key, "")
        if key in last and (y0 > last[key][1] or y1 < last[key][0]) and not s.endswith(" "):
            s += " "                                       # 上下沒有重疊：格子裡換行
        text[key] = s + ch
        last[key] = (y0, y1)
    return [[text.get((r, c), "").strip() if root[r, c] == (r, c) else None for c in range(nc)] for r in range(nr)]


def _grid(rows) -> list[list[str]]:
    """PDF 表格的儲存格（合併的格子是 None）→ 每格都有值的文字格子。"""
    g = [[(c or "").replace("\n", " ").strip() for c in r] for r in rows]
    for i, r in enumerate(rows):
        for j, c in enumerate(r):
            if c is None:
                g[i][j] = g[i][j - 1] if j and r[j - 1] is not None else (g[i - 1][j] if i and j < len(g[i - 1]) else "")
    return g


def _read_pdf(path, progress=None) -> tuple[list[str], list]:
    import pypdfium2
    try:
        pdf = pypdfium2.PdfDocument(str(path))
    except pypdfium2.PdfiumError as e:
        if getattr(e, "err_code", None) == 4:
            raise RuntimeError("這個 PDF 有密碼保護，請先解除密碼再讀取。")
        raise
    pages, found, n, dpi = [], [], len(pdf), 150
    k = dpi / 72
    for i in range(n):
        if progress:
            progress(i, n, f"讀取第 {i + 1}／{n} 頁")
        page = pdf[i]
        chars = _chars(page)
        turn = _turn(page, chars)
        if turn:
            chars = _chars(page, turn=turn)
        text = "\n".join(x for x in (_page_text(chars), _notes(page)) if x)
        pages.append(text)
        if not any(w in text for w in EQUIP_WORDS):         # 沒有設備表用語的頁不找表格（數百頁的計算書才不會太慢）
            continue
        img = page.render(scale=k, rotation=turn * 90, grayscale=True).to_numpy()
        img = img[:, :, 0] if img.ndim == 3 else img
        chars = [(c, x0 * k, y0 * k, x1 * k, y1 * k) for c, x0, y0, x1, y1 in chars]
        for obj in list(page.get_objects(filter=[pypdfium2.raw.FPDF_PAGEOBJ_TEXT])):
            page.remove_obj(obj)                             # 拿掉文字只留線條來找格線（字的筆畫不會被當成線）
        clean = page.render(scale=k, rotation=turn * 90, grayscale=True).to_numpy()
        clean = clean[:, :, 0] if clean.ndim == 3 else clean
        h, v = D.line_masks(clean)
        for box in D.find_tables(h, v, 150, 60):
            for t in D._xl_tables(_grid(_cells(h, v, box, chars))):
                t.x0, t.y0, t.x1, t.y1 = box.x0, box.y0, box.x1, box.y1      # 讀取視窗的原圖：整張表格
                found += D._found(f"{Path(path).name}（第 {i + 1} 頁）", [t], img)
    return pages, found


def _read_docx(path) -> tuple[list[str], list]:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    d = Document(str(path))
    lines, found = [], []
    for el in d.element.body.iterchildren():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "p":
            lines.append(Paragraph(el, d).text)
        elif tag == "tbl":
            t = Table(el, d)
            g = [[c.text.replace("\n", " ").strip() for c in r.cells] for r in t.rows]
            for r in g:
                lines += list(dict.fromkeys(x for x in r if x))      # 合併格重複的文字只留一次
            found += D._found(Path(path).name, D._xl_tables(g))
    return ["\n".join(lines)], found


# ------------------------------------------------------------------ 找值
def _lines(text: str) -> list[str]:
    return [x.strip() for x in text.splitlines() if x.strip()]


def _num(s: str) -> str | None:
    m = re.search(NUM, s)
    return m.group().replace(",", "") if m else None


def _pure_num(s: str) -> str | None:
    """整行只有數字（可帶單位）才算，標籤行不算。"""
    t = re.sub(r"(m2|m²|㎡|kW|kw|USRT|RT|%|分|kg-CO2/yr|kWh/m2\.yr|\(.*?\)|（.*?）)", "", s.replace(" ", ""), flags=re.I)
    return _num(t) if re.fullmatch(rf"(?:{NUM})m?", t) else None


def _after_label(pages, label: str, inline=True, window=2, skip=None) -> tuple[str, int, str] | None:
    """標籤後面的數值：同一行「標籤 為／=／： 數值」，或標籤那行之後幾行內整行是數值（skip 的行是勾選、公式，跳過）。
    取第一個找到的。只寫某一層（1F）的面積不算。"""
    rx = re.compile(label)
    for p, text in enumerate(pages):
        ls = _lines(text)
        for i, x in enumerate(ls):
            m = rx.search(x)
            if not m or re.search(r"[(（]\s*B?\d+F\s*[)）]", x):
                continue
            if inline:
                rest = x[m.end():]
                # 標籤和數值之間只容許符號（AFu、β1）、單位括號、「為／=／：」
                n = re.match(rf"\s*(?:[A-Za-zβΔ][A-Za-z0-9*]{{0,6}}(?![A-Za-z0-9*])\s*)?(?:\(.*?\)|（.*?）)?\s*(?:為|=|＝|:|：)?\s*({NUM})", rest)
                if n:
                    return n.group(1).replace(",", ""), p, x
            for y in ls[i + 1:i + 1 + window]:
                if re.match(r"B?\d+F\b|小計|合計|總計", y):      # 表頭下一行是樓層或小計：這是逐層表，不是單一數值
                    break
                v = _pure_num(y)
                if v is not None:
                    return v, p, f"{x}　{y}"
                if skip and re.search(skip, y):
                    continue
                if re.search(r"[\u4e00-\u9fff]{2}", y):     # 下一行又是標籤：這個標籤沒有填值
                    break
    return None


def _last_equation(pages, sym: str) -> tuple[str, int, str] | None:
    """「EAC = …… = 0.62」這類算式：取文件中最後一個以該符號開頭的算式結果（通常是加權後的總結果）。"""
    rx = re.compile(rf"^{sym}\s*[=＝](?:.*[=＝])?\s*({NUM})\s*(%?)\s*(?:[≦≤<].*)?[。，,]?$")
    hit = None
    for p, text in enumerate(pages):
        for x in _lines(text):
            m = rx.match(x)
            if m:
                hit = (m.group(1), p, x)
    return hit


def _checked(pages, rx: str) -> tuple[str, int, str] | None:
    """勾選（■）的選項。"""
    for p, text in enumerate(pages):
        flat = re.sub(r"\s+", "", text)
        m = re.search(CHECK + rx, flat)
        if m:
            return m.group(1), p, flat[max(m.start() - 15, 0):m.end() + 5]
    return None


def _text_after(pages, label: str, stop: str, n: int = 80) -> tuple[str, int, str] | None:
    """文字欄位（案名、地址…）：標籤後到下一個標籤之前的文字（標籤和值可能拆成好幾行；直式標籤一字一行時整頁接起來找）。
    目錄（切結書……H-1）、範本留白（○○、«欄位»、《欄位》）不算。"""
    for flatten in (False, True):
        for p, text in enumerate(pages):
            flat = re.sub(r"\s+" if flatten else r"[ \t\u3000]+", "", text)
            for m in re.finditer(label + r"[:：]?\n?(?=((?:[^\n]+\n?){1,3}))", flat):     # 前瞻：目錄行吃掉的下一個標籤還找得到
                v = re.split(stop, m.group(1).replace("\n", ""))[0].strip(" ：:")
                if 2 <= len(v) <= n and not re.search(r"…|\.\.|切結書|授權書|○|[、，]$", v) \
                        and not re.fullmatch(r"[□■\-－—]*", v) and not re.fullmatch(NUM, v):
                    return v, p, flat[m.start():m.end() + len(m.group(1))].replace("\n", " ")
    return None


# ------------------------------------------------------------------ 評估方法
def _find(edition: str, name: str, btype: str = "") -> str | None:
    return next((m.mid for m in REGISTRY if m.edition.startswith(edition) and name in m.name and btype in m.btype), None)


def detect(pages) -> tuple[str | None, str]:
    head = re.sub(r"\s+", "", "".join(pages[:12]))
    years = re.findall(r"■[^□■]{0,40}?(20\d\d)年版", head) or re.findall(r"(20\d\d)年版", head)
    year = years[0] if years else ""
    if "E-BERSe" in head or "既有建築能效專家評估" in head:
        mid = _find("2022", "E-BERSe") if year == "2022" else _find("2024", "E-BERSe")
        return mid, f"評定書是 E-BERSe（{year or '2024'} 年版）"
    if "R-BERSn" in head:
        return _find("2024", "R-BERSn"), "評定書是 R-BERSn"
    if "BERSn" in head:
        return _find("2024", "BERSn", "新建建築"), "評定書是 BERSn"
    if "減碳效益" in head or "ΔCRr" in head:
        return _find("2019", "減碳效益"), f"評定書是舊建築改善類減碳效益評估（{year or '2019'} 年版）"
    if re.search("空調系統節能|空調計畫書|日常節能|EAC", head):
        bt = "RS" if re.search(r"(建物類型|建築類型|類別)[:：]?■?住宿[類型]|■住宿類", head) else "BC"
        if year in ("2012", "2015"):
            return _find(year, "日常節能指標", bt) or _find(year, "日常節能指標"), f"計算書是 {year} 年版日常節能指標"
        if year == "2019":
            return _find("2019", "修正規定", bt) or _find("2019", "分項", bt), f"計算書是 {year} 年版 {bt}"
        if year in ("2023", ""):
            return _find("2023", "分項評估法", bt), f"計算書是 {bt} 分項評估法（2023 年版）"
        return None, ""
    return None, ""


# ------------------------------------------------------------------ 取值
PROJECT = (("案名", r"(?:建築物名稱|建物名稱|案件名稱|工程名稱)"), ("地址", r"(?:建築物地址|建物地址|基地地址|建築地點|基地位置)"),
           ("起造人", r"(?:起造人|申請人)"), ("設計／申請單位", r"(?:設計人(?!員)|設計單位|規劃設計單位)"))
STOP = r"建築物|建物|地址|起造人|申請人|連絡|設計人|設計單位|案件|建築概要|建築物概要|總樓地板|總空調面積|地上|地下|所屬行政區|申請類別|申請評定|館長|所長|局長|校長|鄉長|鎮長|市長|縣長|董事長|代表人|負責人|開業證書|事務所名稱|事務所電話|聯絡人|電話|樓層|基地|評定|文件|«|《|□|■|█"

FIELDS = (                                             # (欄位 key, 標籤規則, 顯示名稱)
    ("afu", r"地上總樓地板面積", "地上總樓地板面積 AFu"),
    ("af", r"^總樓地板面積", "總樓地板面積 AF"),
    # 只認總面積或行首的標籤：「公設區域中央空調面積 258」這類分區面積不算
    ("c_area", r"總中央空調(?:服務)?面積|(?<![區域])中央空調總面積|^中央空調(?:服務)?面積", "中央空調服務面積"),
    ("i_area", r"總個別空調(?:服務)?面積|本案個別空調面積|^個別空調(?:服務)?面積", "個別空調服務面積"),
    ("beta1", r"電力排碳係數", "電力排碳係數 β1"),
    ("eev", r"外殼節能效率|EEV\s*\(資料不足", "外殼 EEV"),
)
GRADE_WORDS = "鑽石|黃金|銀|銅|合格"


def _declared(pages) -> list[Item]:
    out = []

    def add(key, label, hit):
        if hit:
            out.append(Item("declared", key, label, hit[0], hit[1] + 1, hit[2]))

    eq = re.compile(rf"SCORE\s*EE\s*[=＝]\s*({NUM})")
    hit = next(((m.group(1), p, m.group()) for p, t in enumerate(pages) for m in [eq.search(re.sub(r"\s+", "", t))] if m), None)
    add("score", "得分", _after_label(pages, r"建築能效\s*SCORE|能效得分|日常節能得分", window=6, skip=r"^[■□█]|當|×|/|^=") or hit)
    g = _checked(pages, r"第(\d\+?)級")
    if g:
        add("grade", "等級", (f"第{g[0]}級",) + g[1:])
    else:
        g = _checked(pages, rf"({GRADE_WORDS})級")
        add("grade", "等級", (f"{g[0]}級",) + g[1:] if g else None)
    for sym in ("EEV", "EAC", "EL"):
        # 總表：「專家診斷空調節能效率」「EAC」「0.48」；計算書：「加權計算後EAC＝0.69」，沒有就取最後一個「EAC=…=0.62」
        hit = _after_label(pages, rf"^[\u4e00-\u9fff]{{0,12}}\s*{sym}$", inline=False) or _after_label(pages, rf"加權\S{{0,4}}{sym}")
        eq = _last_equation(pages, sym)
        if hit and eq and float(hit[0]) != float(eq[0]):         # 文件前後不一：兩個都讓審查者看到
            hit = hit[:2] + (f"{hit[2]}（同份文件另有 {eq[2]}）",)
        add(sym, sym, hit or eq)
    d = _after_label(pages, r"ΔCRr\s*[=＝]") or _last_equation(pages, "減碳百分比ΔCRr")
    if d:
        add("ΔCRr", "ΔCRr", (d[0] + " %",) + d[1:])
    add("β", "β", _after_label(pages, r"分級修正係數β") or _last_equation(pages, "β"))
    return out


def _fields(pages) -> list[Item]:
    out = []
    for key, rx, label in FIELDS:
        hit = _after_label(pages, rx)
        if hit:
            out.append(Item("field", key, label, hit[0], hit[1] + 1, hit[2]))
    for p, text in enumerate(pages[:12]):
        m = re.search(r"地上\s*([1-9]\d?)\s*層", text)
        if m:
            out.append(Item("field", "floors_above", "地上樓層數", m.group(1), p + 1, m.group(0)))
            break
    return out


def _org(text: str) -> str | None:
    """「設計人姓名王某事務所王某建築師事務所陳某」→ 王某建築師事務所：切成以事務所／公司結尾的片段，去掉前面的標籤，取有行業別的。"""
    for x in re.findall(r"(?:[^事公]|事(?!務所)|公(?!司))+?(?:事務所|公司)", text):
        x = re.sub(r"^.*(?:名稱|姓名|設計人)[:：]?", "", x)
        if re.search("(?:建築師|技師)事務所$|(?:顧問|工程|設計).*公司$", x) and 4 <= len(x) <= 30:
            return x
    return None


def _project(pages) -> list[Item]:
    out = []
    for key, rx in PROJECT:
        hit = _text_after(pages[:30], rx, STOP)
        if hit and re.search(r"[，。；,;]", hit[0]):            # 敘述句，不是名稱
            hit = None
        if hit and key == "設計／申請單位":                   # 只要單位名稱（人名、表格標籤不要），沒有就改找事務所
            name = _org(hit[0])
            hit = (name,) + hit[1:] if name else None
        if hit:
            out.append(Item("project", key, key, hit[0], hit[1] + 1, hit[2]))
    if not any(x.key == "設計／申請單位" for x in out):
        for p, text in enumerate(pages[:6]):
            flat = re.sub(r"\s+", "", text)
            name = _org(flat)
            if name:
                i = flat.find(name)
                out.append(Item("project", "設計／申請單位", "設計／申請單位", name, p + 1, flat[max(i - 10, 0):i + len(name)]))
                break
    return out


def _recat(f) -> str | None:
    """計算書裡和設備表長得像的表：管損表、型錄規格表不匯入；室內機表不是主機；個別空調主機歸個別空調。"""
    title, head = f.table.title or "", " ".join(f.table.header)
    if "管損" in title or re.search(r"實際\s*[内內]\s*機|乾球|個別空調設備|現況\s*判斷", head):
        return None
    if f.cat == "c_units":
        if "個別空調" in title:
            return "i_units"
        if re.search("室內機|吊隱|壁掛|落地", title) or re.search("風量", head):
            return None
    if f.cat == "c_pumps" and not re.search("泵|送水|[Pp]ump|PUMP|揚程", title + head):
        return None
    return f.cat


def read(path, progress=None) -> Doc:
    ext = Path(path).suffix.lower()
    if ext == ".pdf":
        pages, tables = _read_pdf(path, progress)
    elif ext == ".docx":
        pages, tables = _read_docx(path)
    else:
        raise RuntimeError(f"不支援的檔案類型：{ext}（可用 PDF 電子檔、Word .docx）")
    for f in tables:
        cat = _recat(f)
        if cat != f.cat:
            f.cat = cat
            f.cols = D.auto_cols(f.table, cat) if cat else {}
            f.rows = D.table_rows(f.table, cat, f.cols) if cat else []
    for f in tables:                                    # 合併儲存格的小計、說明列（「總冷氣能力：442 kW」）不是設備
        f.rows = [r for r in f.rows if not re.search(r"[:：=＝]|合計|小計|總(?:計|用電|耗電|取樣|冷氣|冷凍|能力|功率|面積)", str(r.get("no") or r.get("room") or ""))]
    doc = Doc(str(path), pages, tables=[f for f in tables if f.cat])
    if not doc.has_text:
        return doc
    doc.mid, doc.method_why = detect(pages)
    doc.items = _project(pages) + _fields(pages) + _declared(pages)
    if ext == ".docx":                                  # Word 沒有頁次
        for it in doc.items:
            it.page = 0
    return doc


def merge(docs: list[Doc]) -> Doc:
    """評定書和計算書分開的案子：多個檔合成一份。同一項目各檔讀到相同的值只留一筆，不同的值都留著給審查者選。"""
    if len(docs) == 1:
        return docs[0]
    items, seen = [], set()
    for d in docs:
        for it in d.items:
            if (it.kind, it.key, it.value) in seen:
                continue
            seen.add((it.kind, it.key, it.value))
            it.src = Path(d.path).name
            items.append(it)
    pages = [p for d in docs for p in d.pages]
    tables = []
    for d in docs:
        pool = list(tables)                     # 只跟前面的檔比：同一檔內相同的表（例：標準層）都要留
        for f in d.tables:
            i = next((i for i, g in enumerate(pool) if g.cat == f.cat and g.rows == f.rows), None)
            if i is None:
                tables.append(f)
            else:
                del pool[i]
    out = Doc(docs[0].path, pages, items=items, tables=tables, files=[d.path for d in docs])
    if out.has_text:
        out.mid, out.method_why = next(((d.mid, d.method_why) for d in docs if d.mid), detect(pages))
    return out
