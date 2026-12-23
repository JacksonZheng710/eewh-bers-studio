"""從空調圖說讀設備表（主機、空調箱、送風機、水泵、冷卻水塔、個別空調、燈具），整理成設備資料欄位。

圖說來源：
- PDF：CAD 輸出的圖面多半沒有文字層（字是線條），一律轉成圖片後用 RapidOCR 在本機辨識。
- DXF：直接讀 TEXT／MTEXT。
- DWG：先用 LibreDWG 的 dwg2dxf 轉成 DXF（放在程式旁的 dwg2dxf 資料夾）。

讀到的每一列都留出處（檔名、頁次、座標），由使用者在匯入視窗確認後才寫入。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from eewh_bers.suite.paths import app_dir


@dataclass
class Box:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    conf: float = 1.0

    @property
    def cx(self):
        return (self.x0 + self.x1) / 2

    @property
    def cy(self):
        return (self.y0 + self.y1) / 2

    @property
    def h(self):
        return self.y1 - self.y0


# ================================================================== PDF → 圖片 → 文字
def pdf_page_count(path) -> int:
    try:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(path))
        try:
            return len(doc)
        finally:
            doc.close()
    except ImportError:
        from pypdf import PdfReader
        return len(PdfReader(str(path)).pages)


def render_pdf(path, page: int, dpi: int = 300):
    """回傳灰階 numpy 陣列（跨平台 pypdfium2 / PyMuPDF，無須 PySide6）。"""
    import numpy as np
    try:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(path))
        try:
            pg = doc[page]
            pil_img = pg.render(scale=dpi / 72.0).to_pil().convert("L")
            return np.array(pil_img, dtype=np.uint8)
        finally:
            doc.close()
    except ImportError:
        import fitz  # PyMuPDF fallback
        doc = fitz.open(str(path))
        try:
            pix = doc[page].get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
            return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width).copy()
        finally:
            doc.close()


_ocr = None


def _engine():
    global _ocr
    if _ocr is None:
        import logging
        from rapidocr_onnxruntime import RapidOCR
        # 預設用全部核心反而慢（小張量分給太多執行緒）：一般電腦取一半核心、最多 8 個，一頁約快一倍
        _ocr = RapidOCR(intra_op_num_threads=min(8, max(2, (os.cpu_count() or 4) // 2)))
        logging.getLogger("RapidOCR").setLevel(logging.ERROR)
    return _ocr


def ocr_image(img, tile: int = 1600, overlap: int = 200, progress=None, templ: dict | None = None) -> list[Box]:
    """大圖分塊辨識（整張丟進去會被縮小，小字讀不到），重疊處去重。
    templ：同一份圖說共用的「≥」「≤」「2」字形樣本（前面頁面讀到的也能用）。"""
    eng = _engine()
    H, W = img.shape[:2]
    step = tile - overlap
    spots = [(x, y) for y in range(0, max(H - overlap, 1), step) for x in range(0, max(W - overlap, 1), step)]
    out: list[Box] = []
    for i, (x, y) in enumerate(spots):
        res, _ = eng(img[y:y + tile, x:x + tile], use_cls=False)      # 圖已轉正；開方向判斷反而會把小字倒過來讀
        for pts, s, c in res or []:
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            out.append(Box(s.strip(), min(xs) + x, min(ys) + y, max(xs) + x, max(ys) + y, float(c)))
        if progress:
            progress(i + 1, len(spots))
    out = _dedupe(out)
    _fix_ge_glyphs(img, out, templ if templ is not None else {})
    return out


def _dedupe(boxes: list[Box]) -> list[Box]:
    """分塊重疊處同一段字會讀到兩次：重疊六成以上的留較長、較有把握的一框。"""
    boxes = sorted(boxes, key=lambda b: (-len(b.text), -b.conf))
    keep: list[Box] = []
    for b in boxes:
        if not b.text:
            continue
        dup = False
        for k in keep:
            ix = min(b.x1, k.x1) - max(b.x0, k.x0)
            iy = min(b.y1, k.y1) - max(b.y0, k.y0)
            if ix > 0 and iy > 0 and ix * iy > 0.6 * (b.x1 - b.x0) * (b.y1 - b.y0):
                dup = True
                break
        if not dup:
            keep.append(b)
    return keep


def _glyphs(img, b: Box):
    """把數字框切成一個個字（去掉經過的表格線），回傳每個字的標準化小圖。"""
    import cv2
    import numpy as np
    crop = img[max(int(b.y0) - 1, 0):int(b.y1) + 2, max(int(b.x0) - 1, 0):int(b.x1) + 2] < 160
    if crop.size == 0:
        return []
    crop = crop.copy()
    crop[crop.mean(axis=1) > 0.7, :] = False          # 橫過的格線、底線
    crop[:, crop.mean(axis=0) > 0.85] = False         # 直的格線
    cols = crop.any(axis=0)
    runs, start = [], None
    for x, on in enumerate(list(cols) + [False]):
        if on and start is None:
            start = x
        elif not on and start is not None:
            runs.append((start, x))
            start = None
    out = []
    for x0, x1 in runs:
        g = crop[:, x0:x1]
        rows = np.nonzero(g.any(axis=1))[0]
        g = g[rows[0]:rows[-1] + 1].astype(np.float32)       # 上下裁到字的範圍，粗細、位置不同也能比
        g = cv2.resize(g, (20, 24), interpolation=cv2.INTER_AREA)
        out.append(cv2.GaussianBlur(g, (5, 5), 1.2))
    return out


def _fix_ge_glyphs(img, boxes: list[Box], templ: dict):
    """「≥」「≤」常被讀成 2：讀對的「≥」「≤」與數字中間的「2」當樣本，以 2 開頭的數字看第一個字最像哪個。"""
    import numpy as np
    for b in boxes:
        t = b.text.replace(" ", "")
        if not re.match(r"^[≥≤]?[\d.,%~/]+$", t):
            continue
        gs = _glyphs(img, b)
        if len(gs) != len(t):
            continue
        if t[0] in "≥≤":
            templ.setdefault(t[0], []).append(gs[0])
        templ.setdefault("2", []).extend(g for ch, g in zip(t[1:], gs[1:]) if ch == "2")
    if not templ.get("2") or not (templ.get("≥") or templ.get("≤")):
        return
    means = {k: np.mean(v[-40:], axis=0) for k, v in templ.items() if v}

    def corr(a, c):
        a, c = a - a.mean(), c - c.mean()
        d = np.sqrt((a * a).sum() * (c * c).sum())
        return float((a * c).sum() / d) if d else 0.0
    for b in boxes:
        if re.match(r"^2[\d.]", b.text.replace(" ", "")):
            gs = _glyphs(img, b)
            if not gs:
                continue
            sc = {k: corr(gs[0], m) for k, m in means.items()}
            best = max(sc, key=sc.get)
            if best != "2" and sc[best] > sc["2"] + 0.05:
                b.text = best + b.text.lstrip()[1:]


# ================================================================== DXF／DWG
def dwg2dxf_exe() -> Path | None:
    for p in (app_dir() / "dwg2dxf" / "dwg2dxf.exe", Path(getattr(sys, "_MEIPASS", app_dir())) / "dwg2dxf" / "dwg2dxf.exe"):
        if p.is_file():
            return p
    return None


def dwg_to_dxf(path) -> Path:
    exe = dwg2dxf_exe()
    if not exe:
        raise RuntimeError("找不到 DWG 轉檔程式（dwg2dxf）。請在 CAD 另存成 DXF 後再匯入。")
    out = Path(tempfile.mkdtemp(prefix="eewh_dwg_")) / "drawing.dxf"
    try:
        r = subprocess.run([str(exe), "-y", "-o", str(out), str(path)], capture_output=True, timeout=600,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise RuntimeError("DWG 轉檔超過 10 分鐘沒有完成。請在 CAD 另存成 DXF 後再匯入。") from None
    if not out.is_file() or out.stat().st_size == 0:
        msg = (r.stderr or b"").decode("utf-8", "replace").strip().splitlines()[-1:] or [""]
        raise RuntimeError(f"DWG 轉檔失敗：{msg[0]}\n請在 CAD 另存成 DXF 後再匯入。")
    return out


def _mtext_plain(e) -> str:
    try:
        return e.plain_text()
    except Exception:
        return re.sub(r"\\[A-Za-z][^;]*;|[{}]", "", e.dxf.text)


def _spaces(doc):
    return [("模型空間", doc.modelspace())] + [(l.name, l) for l in doc.layouts if l.name != "Model"]


def dxf_sheets(doc) -> list[tuple[str, list[Box], float]]:
    """每個版面（模型空間＋各配置）一組文字框與最上緣 y；座標換成 y 向下，與圖片一致。圖塊內的文字展開到插入位置。"""
    sheets = []
    for name, space in _spaces(doc):
        boxes = list(_texts(space))
        if boxes:
            top = max(b.y1 for b in boxes) + 1
            for b in boxes:
                b.y0, b.y1 = top - b.y1, top - b.y0
            sheets.append((name, boxes, top))
    return sheets


def _texts(space, depth=0):
    from ezdxf.math import Vec3
    for e in space:
        t = e.dxftype()
        if t in ("TEXT", "ATTRIB", "MTEXT"):
            s = (_mtext_plain(e) if t == "MTEXT" else e.dxf.text).strip()
            s = re.sub(r"\\U\+([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), s)   # 表格物件內的 \U+6A19
            if not s:
                continue
            h = float(e.dxf.get("char_height" if t == "MTEXT" else "height", 1.0) or 1.0)
            p = Vec3(e.dxf.insert)
            ha = va = 0
            if t != "MTEXT":
                ha, va = e.dxf.get("halign", 0), e.dxf.get("valign", 0)
                if (ha or va) and e.dxf.hasattr("align_point"):
                    p = Vec3(e.dxf.align_point)
            else:
                ap = e.dxf.get("attachment_point", 1)          # 1 左上 2 中上 3 右上 4 左中 5 正中 …
                ha, va = (ap - 1) % 3, 3 - (ap - 1) // 3
            lines = [x.strip() for x in s.splitlines() if x.strip()] or [s]
            for k, line in enumerate(lines):
                w = h * sum(1.0 if ord(c) > 0x2E7F else 0.7 for c in line) * (float(e.dxf.get("width", 1.0) or 1.0) if t != "MTEXT" else 1.0)   # MTEXT 的 width 是欄寬
                x0 = p.x - (w / 2 if ha in (1, 4) else w if ha == 2 else 0)
                yb = p.y - k * h * 1.6                          # 基線
                if va == 2:
                    yb -= h / 2
                elif va == 3:
                    yb -= h
                yield Box(line, x0, yb, x0 + w, yb + h, 1.0)
        elif t in ("INSERT", "ACAD_TABLE") and depth < 4:          # 表格物件展開後也是文字＋線
            try:
                for v in e.virtual_entities():
                    if v.dxftype() in ("TEXT", "MTEXT", "INSERT"):
                        yield from _texts([v], depth + 1)
                for a in getattr(e, "attribs", []):
                    yield from _texts([a], depth + 1)
            except Exception:
                continue


# ================================================================== 表格框線
def line_masks(img):
    """由圖片找水平、垂直表格線。淺灰色的細線也算，但淺灰色塊（網底）不算。"""
    import cv2
    k = max(25, img.shape[1] // 120)
    t = max(5, img.shape[1] // 1000)                       # 比這粗的淺色帶是網底不是線
    hk, vk = cv2.getStructuringElement(cv2.MORPH_RECT, (k, 1)), cv2.getStructuringElement(cv2.MORPH_RECT, (1, k))
    dark = (img < 160).astype("uint8") * 255
    light = (img < 232).astype("uint8") * 255
    h = cv2.morphologyEx(dark, cv2.MORPH_OPEN, hk)
    v = cv2.morphologyEx(dark, cv2.MORPH_OPEN, vk)
    hl = cv2.morphologyEx(light, cv2.MORPH_OPEN, hk)
    vl = cv2.morphologyEx(light, cv2.MORPH_OPEN, vk)
    hl &= ~cv2.morphologyEx(hl, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, t)))
    vl &= ~cv2.morphologyEx(vl, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (t, 1)))
    return h | hl, v | vl


def dxf_segments(doc, sheet: str) -> list[tuple[float, float, float, float]]:
    """DXF 的直線、聚合線（含圖塊與表格物件內）拆成線段，世界座標。"""
    space = dict(_spaces(doc))[sheet]
    out = []

    def walk(ents, depth=0):
        for e in ents:
            t = e.dxftype()
            if t == "LINE":
                a, b = e.dxf.start, e.dxf.end
                out.append((a[0], a[1], b[0], b[1]))
            elif t in ("LWPOLYLINE", "POLYLINE"):
                pts = [(p[0], p[1]) for p in (e.get_points("xy") if t == "LWPOLYLINE" else [v.dxf.location for v in e.vertices])]
                if e.is_closed and pts:
                    pts.append(pts[0])
                out.extend((a[0], a[1], b[0], b[1]) for a, b in zip(pts, pts[1:]))
            elif t in ("INSERT", "ACAD_TABLE") and depth < 4:
                try:
                    walk(e.virtual_entities(), depth + 1)
                except Exception:
                    pass
    walk(space)
    return out


def dxf_masks(segs, scale: float, top: float, shape, x_off: float = 0.0):
    """把線段畫成與文字框同座標的水平、垂直線條圖。"""
    import cv2
    import numpy as np
    h = np.zeros(shape, np.uint8)
    v = np.zeros(shape, np.uint8)
    for ax, ay, bx, by in segs:
        x0, y0 = (ax - x_off) * scale, (top - ay) * scale
        x1, y1 = (bx - x_off) * scale, (top - by) * scale
        if abs(y1 - y0) < 1.5 and abs(x1 - x0) > 3:
            cv2.line(h, (int(x0), int(y0)), (int(x1), int(y1)), 255, 2)
        elif abs(x1 - x0) < 1.5 and abs(y1 - y0) > 3:
            cv2.line(v, (int(x0), int(y0)), (int(x1), int(y1)), 255, 2)
    return h, v


@dataclass
class Table:
    x0: int
    y0: int
    x1: int
    y1: int
    cols: list = field(default_factory=list)        # 欄界線 x
    title: str = ""
    header: list = field(default_factory=list)      # 每欄表頭文字
    rows: list = field(default_factory=list)        # [(tag, [cell...], (y0, y1))]


def find_tables(hmask, vmask, min_w=300, min_h=120) -> list[Table]:
    import cv2
    grid = cv2.dilate(hmask | vmask, cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)))
    n, _, stats, _ = cv2.connectedComponentsWithStats(grid)
    out = []
    for i in range(1, n):
        x, y, w, h, _ = stats[i]
        if w >= min_w and h >= min_h and hmask[y:y + h, x:x + w].any() and vmask[y:y + h, x:x + w].any():
            out.append(Table(int(x), int(y), int(x + w), int(y + h)))
    H, W = hmask.shape
    area = lambda t: (t.x1 - t.x0) * (t.y1 - t.y0)
    tol = max(W, H) // 200                                         # 掃描歪斜，內外框會錯開幾點
    inside = lambda u, t: u is not t and u.x0 >= t.x0 - tol and u.y0 >= t.y0 - tol and u.x1 <= t.x1 + tol and u.y1 <= t.y1 + tol
    # 圖框（很大、裡面還有別的表）和雙線外框的外圈（裡面幾乎同樣大的表才是真的格線）不算
    drop = [t for t in out if any(inside(u, t) and area(u) < area(t) and (area(u) > 0.85 * area(t) or area(t) > 0.4 * H * W)
                                  for u in out) or sum(inside(u, t) for u in out) >= 2]
    return [t for t in out if t not in drop]


def _col_lines(vmask, t: Table, y0: int, y1: int) -> list[int]:
    """資料列範圍內貫穿的垂直線位置。"""
    import cv2
    import numpy as np
    sub = vmask[y0:y1, t.x0:t.x1 + 1]
    if sub.shape[0] == 0:
        return [t.x0, t.x1]
    d = max(3, vmask.shape[1] // 450)                  # 掃描檔的直線微微傾斜：左右加粗再量
    sub = cv2.dilate(sub, np.ones((1, d), np.uint8)) > 0
    cover = sub.mean(axis=0)
    xs = [i + t.x0 for i in np.nonzero(cover > 0.6)[0]]
    cols = []
    for x in xs:
        if cols and x - cols[-1][-1] <= 3:
            cols[-1].append(x)
        else:
            cols.append([x])
    lines = [round(sum(c) / len(c)) for c in cols]
    if not lines or lines[0] - t.x0 > 8:
        lines.insert(0, t.x0)
    if t.x1 - lines[-1] > 8:
        lines.append(t.x1)
    return lines


# ================================================================== 設備編號
TAG_RE = re.compile(r"^([A-Z]{1,5})\s*[-－—_]\s*((?:B|OA|[A-Z](?=[0-9]{2}))?[0-9]{1,4}[A-Z]?(?:\s*[-~～,，]\s*[0-9A-Z]{1,4})*|\?)")
_NOT_TAG = {"R", "CNS", "IEC", "UL", "IP", "EN", "ISO", "VP", "MPT", "DN", "NTS", "AC", "CDB", "CWB", "DB", "WB", "IE", "ASTM", "SCH", "SUS", "SPEC", "NO"}


def tag_of(text: str) -> str | None:
    s = text.strip().upper().replace("—", "-").replace("－", "-").replace("、", ",")
    s = re.sub(r"^([A-Z]{1,5}\s*-\s*(?:B|(?=O\d)))O", r"\g<1>0", s)   # AH-BOA、PAH-O1：數字 0 讀成英文 O（AHU-OA1 不動）
    s = re.sub(r"^(CW|CH)F(?=\s*-)", r"\1P", s)                     # CWF、CHF：P 讀成 F
    m = TAG_RE.match(s)
    if not m or m.group(1) in _NOT_TAG:
        return None
    if re.match(r"[A-Z](?<!B)", m.group(2)) and not m.group(2).startswith("OA") and len(m.group(1)) < 2:
        return None                                  # 單字母代號接字母（格線 X-A1）不是設備編號
    num = re.sub(r"\s+", "", m.group(2)).replace("，", ",").replace("～", "~")
    return f"{m.group(1)}-{num}"


_SYM_L = re.compile(r"^[A-Z]{2,4}$")
_SYM_N = re.compile(r"^-?B?[0-9]{1,3}F?(?:\s*[-~～]\s*B?[0-9]{1,3}F?)*$")
_UNIT_WORDS = {"KW", "HP", "LPM", "GPM", "CMH", "CMM", "CFM", "PA", "RT", "USRT", "COP", "MAX", "MIN", "BTU", "MM", "KG"}


def _is_symbol_letters(b: Box) -> bool:
    t = b.text.strip().upper()
    return bool(_SYM_L.match(t)) and t not in _NOT_TAG and t not in _UNIT_WORDS


def _near_number(L: Box, boxes: list[Box]) -> list[Box]:
    return [N for N in boxes if N is not L and _SYM_N.match(N.text.strip().upper())
            and abs(N.cx - L.cx) < max(L.x1 - L.x0, N.x1 - N.x0) and abs(N.cy - L.cy) < 1.8 * max(L.h, N.h)]


def symbol_numbers(img, boxes: list[Box]) -> list[Box]:
    """符號裡的編號沒讀到（框線干擾）時，把代號上方放大兩倍再辨識一次。"""
    import cv2
    out = []
    for L in boxes:
        if not _is_symbol_letters(L) or _near_number(L, boxes + out):
            continue
        w, h = L.x1 - L.x0, L.h
        for y0, y1 in ((L.y0 - 1.6 * h, L.y0 + 0.1 * h),):            # 編號在代號上方（往下會抓到下一列）
            x0, y0 = max(int(L.x0 - 0.5 * w), 0), max(int(y0), 0)
            crop = img[y0:int(y1), x0:int(L.x1 + 0.5 * w)]
            if crop.size == 0:
                continue
            got = [b for b in ocr_image(cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC))
                   if _SYM_N.match(b.text.strip().upper())]
            if got:
                b = got[0]
                out.append(Box(b.text, x0 + b.x0 / 2, y0 + b.y0 / 2, x0 + b.x1 / 2, y0 + b.y1 / 2, b.conf))
                break
    return out


def join_symbol_tags(boxes: list[Box]) -> list[Box]:
    """六角形設備符號：編號與代號上下分開（「1-1」在上、「CH」在下），合成 CH-1-1。"""
    used, out = set(), []
    for L in boxes:
        if not _is_symbol_letters(L):
            continue
        t = L.text.strip().upper()
        near = [N for N in _near_number(L, boxes) if id(N) not in used]
        if not near:
            continue
        N = min(near, key=lambda N: abs(N.cy - L.cy))
        used |= {id(L), id(N)}
        num = re.sub(r"\s+", "", N.text.strip().upper()).lstrip("-")
        out.append(Box(f"{t}-{num}", min(L.x0, N.x0), min(L.y0, N.y0), max(L.x1, N.x1), max(L.y1, N.y1), min(L.conf, N.conf)))
    # 同一欄其他符號都有編號、這個讀不到：編號標「?」讓使用者補，不要整列漏掉
    done = {b.text.split("-")[0] for b in out}
    for L in boxes:
        if id(L) not in used and _is_symbol_letters(L) and L.text.strip().upper() in done \
                and any(abs(o.cx - L.cx) < L.x1 - L.x0 for o in out):
            used.add(id(L))
            out.append(Box(f"{L.text.strip().upper()}-?", L.x0, L.y0 - L.h, L.x1, L.y1, L.conf))
    return [b for b in boxes if id(b) not in used] + out


def _split_box(b: Box, vmask) -> list[Box]:
    """OCR 把相鄰兩格的字連成一框時，在框內真的有格線經過處，按字寬比例切開（中文算 2、其他算 1）。
    合併儲存格的表頭沒有格線，不會被切。"""
    y0, y1 = int(max(b.y0, 0)), int(b.y1)
    inner = []
    if y1 > y0:
        import numpy as np
        cover = (vmask[y0:y1, int(b.x0) + 4:max(int(b.x1) - 4, int(b.x0) + 5)] > 0).mean(axis=0)
        for i in np.nonzero(cover > 0.7)[0]:
            x = int(b.x0) + 4 + int(i)
            if not inner or x - inner[-1] > 3:
                inner.append(x)
    if not inner or len(b.text) < 2:
        return [b]
    wts = [2 if ord(c) > 0x2E7F else 1 for c in b.text]
    tot = sum(wts)
    cum, acc = [], 0
    for w in wts:
        acc += w
        cum.append(acc / tot)
    parts, start, x_prev = [], 0, b.x0
    for x in inner + [b.x1]:
        frac = (x - b.x0) / (b.x1 - b.x0)
        end = next((i + 1 for i, c in enumerate(cum) if c >= frac - 1e-6), len(b.text)) if x != b.x1 else len(b.text)
        if abs(cum[end - 1] - frac) > abs((cum[end - 2] if end >= 2 else 0) - frac) and x != b.x1:
            end -= 1
        txt = b.text[start:end].strip()
        if txt:
            parts.append(Box(txt, x_prev, b.y0, x, b.y1, b.conf))
        start, x_prev = end, x
    return parts or [b]


def _cell_span(vmask, b: Box, t: Table) -> tuple[int, int]:
    y = int(b.cy)
    row = (vmask[max(y - 2, 0):y + 3, t.x0:t.x1 + 1] > 0).any(axis=0)
    left = [i + t.x0 for i in range(0, max(int(b.x0) + 3 - t.x0, 0)) if row[i]]
    right = [i + t.x0 for i in range(max(int(b.x1) - 3 - t.x0, 0), len(row)) if row[i]]
    return (left[-1] if left else t.x0), (right[0] if right else t.x1)


def read_tables(boxes: list[Box], hmask, vmask) -> list[Table]:
    tables = find_tables(hmask, vmask)
    for t in tables:
        inside = join_symbol_tags([b for b in boxes if t.x0 - 2 <= b.cx <= t.x1 + 2 and t.y0 - 2 <= b.cy <= t.y1 + 2])
        tags = sorted([b for b in inside if tag_of(b.text)], key=lambda b: b.y0)
        if not tags:
            continue
        x_first = min(b.x0 for b in tags)
        tags = [b for b in tags if b.x0 - x_first < 3 * max(b.h, 10)]    # 只取第一欄的編號
        rank = lambda b: (b.text.endswith("?"), b.x0)                     # 同一列並排兩個符號（CH 1-1、1-2）算一列，
        tags = [b for k, b in enumerate(tags)                             # 優先留有編號、靠左的
                if not any(abs(o.cy - b.cy) < 0.5 * b.h and rank(o) < rank(b) for o in tags[:k] + tags[k + 1:])]
        rh = sorted(b.h for b in tags)[len(tags) // 2]
        t.cols = _col_lines(vmask, t, int(tags[0].y0), int(tags[-1].y1))
        cells = [p for b in inside for p in _split_box(b, vmask)]
        ncol = len(t.cols) - 1
        hdr_bottom = tags[0].y0 - rh * 0.3
        heads = [[] for _ in range(ncol)]
        for b in cells:
            if b.y1 > hdr_bottom + rh * 0.3:
                continue
            a, z = _cell_span(vmask, b, t)          # 表頭所在格子的左右框線（合併格會跨好幾欄）
            for c in range(ncol):
                if a - 3 <= (t.cols[c] + t.cols[c + 1]) / 2 <= z + 3:
                    heads[c].append(b)
        t.header = [" ".join(b.text for b in sorted(hs, key=lambda b: (b.y0, b.x0))) for hs in heads]
        for k, tb in enumerate(tags):
            top = (tags[k - 1].cy + tb.cy) / 2 if k else tb.cy - rh
            bot = (tags[k + 1].cy + tb.cy) / 2 if k + 1 < len(tags) else tb.cy + (tb.cy - top)
            band = [b for b in cells if b is not tb and top <= b.cy < bot]
            row = []
            for c in range(ncol):
                a, z = t.cols[c], t.cols[c + 1]
                row.append(" ".join(b.text for b in sorted(band, key=lambda b: b.x0) if a <= b.cx < z))
            t.rows.append((tag_of(tb.text), tb.text, row, (tb.y0, tb.y1)))
        _fix_ge(t)
        above = [b for b in boxes if b.y1 <= t.y0 + 2 and t.y0 - b.y1 < rh * 4 and b.x1 > t.x0 and b.x0 < t.x1
                 and not any(u is not t and u.x0 <= b.cx <= u.x1 and u.y0 <= b.cy <= u.y1 for u in tables)]   # 不是上一張表的內容
        if above:
            big = max(b.h for b in above)
            t.title = " ".join(b.text for b in sorted(above, key=lambda b: b.x0) if b.h >= big * 0.7)
    return [t for t in tables if t.rows]


_GE_LOOK = re.compile(r"^[MZ≧](?=\d)")


def _fix_ge(t: Table):
    """「≥」也常被讀成 M 或 Z（數字不會以字母開頭），一律當 ≥。讀成 2 的在 ocr_image 看筆畫判斷。"""
    for r in t.rows:
        r[2][:] = [_GE_LOOK.sub("≥", x) for x in r[2]]


# ================================================================== 表頭 → 欄位
# OCR 常把繁體字讀成簡體，比對前先換回
_T2 = str.maketrans("冻数风电马达机热却泵塔调输额压门气厢变频组级侧带过滤层寸观温湿颗统内补备选样转网显潜荷径胀规号编装卧静换盘楼设种类", "凍數風電馬達機熱卻泵塔調輸額壓門氣廂變頻組級側帶過濾層寸觀溫濕顆統內補備選樣轉網顯潛荷徑脹規號編裝臥靜換盤樓設種類")


def norm(s: str) -> str:
    return re.sub(r"\s+", "", s.translate(_T2)).upper().replace("Ｗ", "W")


_NUM = re.compile(r"\d+(?:\.\d+)?")


def number(s: str) -> float | None:
    """儲存格取數值：去掉 ≥≤ 等符號，取第一個數；「0.18*4」「0.04×2」相乘。"""
    s = re.sub(r"(\d)\.\s+(\d)", r"\1.\2", s or "")                 # 「18. 1」
    s = re.sub(r"(\d),(\d{3})(?![\d.])", r"\1\2", s)                  # 千分位「1,055 kW」「≧1,055」
    s = s.replace("，", ".").replace(",", "").replace("O", "0") if re.fullmatch(r"[≥≧≦≤<>＞＜~\s\dO.,，*×xX()（）/\-]+", s or "") else (s or "")
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:K?W|HP)?\s*[*×xX]\s*(\d+(?:\.\d+)?)(?!\s*[*×xX])", s, re.I)
    if m:
        return float(m.group(1)) * float(m.group(2))
    m = _NUM.search(s)
    return float(m.group()) if m else None


def _unit_factor(h: str, kind: str) -> float | None:
    """表頭單位換算到 kW（能力、耗電）或 L/s（風量）。None＝看不出單位。"""
    if kind == "kw":
        if "KCAL" in h:
            return 0.001163
        if "BTU" in h:
            return 0.000293
        if "USRT" in h or "RT" in h or "冷凍噸" in h:
            return 3.517
        if "HP" in h:
            return 0.746
        if "KW" in h:
            return 1.0
        if re.search(r"(^|[^K])W", h):
            return 0.001
        return None
    if "CFM" in h:
        return 0.4719
    if "CMM" in h or "M3/MIN" in h or "M³/MIN" in h or "/MIN" in h:
        return 1000 / 60
    if "CMH" in h or "M3/H" in h or "M³/H" in h or "/H" in h:
        return 1000 / 3600
    if "L/S" in h or "LPS" in h:
        return 1.0
    return None


# 每種欄位：表頭要有的字（依優先順序）、不能有的字、單位類型
_COLS = {
    "count": (["數量", "台數", "數", "Q'TY", "QTY", "QUANTITY"], ["風車", "馬達", "風扇", "噪", "級數", "壓縮", "因數", "係數"], None),
    "cap": (["冷房能力", "冷凍能力", "冷氣能力", "製冷能力", "冷卻能力", "能力", "能量", "CAPACITY", "外機容量", "容量"], ["暖", "加熱", "電熱", "散熱", "熱回收", "暖氣"], "kw"),
    "power": (["消耗電功率", "消耗功率", "耗電", "輸入功率", "輸入電力", "電功率", "POWERINPUT", "INPUTPOWER"], ["暖", "電熱", "加熱", "風車", "風扇", "馬達", "送風"], "kw"),
    "fan_kw": (["消耗電功率", "耗電", "輸入功率", "馬達出力", "出力", "馬達", "動力", "馬力", "功率", "MOTOR", "POWERINPUT", "INPUTPOWER"], ["電熱", "加熱", "暖", "數量", "電源"], "kw"),
    "motor": (["馬達", "風扇", "風車", "動力", "耗電", "出力", "馬力", "MOTOR", "HP"], ["數量", "電源", "效率", "極數"], "kw"),
    "sa": (["送風量", "總風量", "風量", "AIRFLOW", "AIRVOLUME"], ["外氣", "排風", "回風"], "sa"),
    "cspf": (["CSPF"], [], None),
    "cop": (["COP"], ["IPLV", "暖", "加熱"], None),
    "grade": (["能源效率等級", "效率等級", "能效等級", "等級"], [], None),
    "watt": (["功率", "瓦數", "耗電"], ["因數", "因子"], "kw"),
}


def pick(header: list[str], key: str, start: int = 1) -> tuple[int, float | None] | None:
    """依表頭找欄位，回傳（欄號, 單位換算係數）。"""
    want, bad, kind = _COLS[key]
    hs = [norm(h) for h in header]
    unknown = []
    for w in want:
        hits = []
        for i in range(start, len(hs)):
            h = hs[i]
            hb = re.sub(r"冷氣?\s*[/／]\s*暖氣?", "", h)          # 「耗電輸入 冷氣/暖氣 kW」取冷氣值
            hit = [x for x in bad if x in hb]
            if hit == ["電源"] and kind == "kw" and _unit_factor(h, kind) and any(x in h for x in ("耗電", "消耗")):
                hit = []                           # 「電源」是上層合併表頭（電源→耗電輸入 W、Φ/V/Hz）
            if w in h and not hit:
                f = _unit_factor(h, kind) if kind else 1.0
                if kind and f is None and key == "watt":
                    f = 0.001                      # 燈具「功率」「瓦數」沒寫單位：就是 W
                if kind and f is None:
                    if kind == "kw" and key in ("fan_kw", "motor", "power") and any(x in h for x in ("耗電", "馬達", "消耗")) \
                            and not any(x in h for x in ("電源", "Φ", "V/HZ", "V.HZ", "/V/")):
                        unknown.append(i)
                    continue
                hits.append((i, f))
        if hits:                                   # 同一組表頭下並排 RT、kW、kcal/h 子欄：優先取緊鄰的 kW 欄
            return next((x for x in hits if x[1] == 1.0 and x[0] - hits[0][0] <= 3), hits[0])
    if unknown:                           # 耗電欄沒讀到單位：設備表慣例是 kW
        return unknown[0], 1.0
    if key == "sa":                       # 只有外氣量欄（外氣空調箱）時才用它
        for i in range(start, len(hs)):
            if "風量" in hs[i]:
                f = _unit_factor(hs[i], "sa")
                if f:
                    return i, f
    return None


# 各類別要讀的欄位
FIELDS = {"c_units": ["count", "cap", "power", "cspf"], "c_ahu": ["count", "cap", "fan_kw", "sa"],
          "c_fcu": ["count", "cap", "fan_kw", "sa"], "c_pumps": ["count", "motor"], "c_towers": ["count", "motor"],
          "i_units": ["count", "cap", "cspf", "grade"], "el_rooms": ["count", "watt"]}
FIELD_NAMES = {"count": "台數／數量", "cap": "冷氣能力", "power": "耗電", "fan_kw": "風機耗電", "motor": "馬達耗電",
               "sa": "送風量", "cspf": "CSPF（主機可用 COP）", "grade": "能效等級", "watt": "每盞功率"}
UNITS = {"kw": [("kW", 1.0), ("W", 0.001), ("HP", 0.746), ("kcal/h", 0.001163), ("RT", 3.517), ("Btu/h", 0.000293)],
         "sa": [("L/s", 1.0), ("CMH", 1000 / 3600), ("CMM", 1000 / 60), ("CFM", 0.4719)]}


def unit_kind(key: str) -> str | None:
    return _COLS[key][2]


def learn_dir() -> Path:
    d = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "EEWH"
    d.mkdir(parents=True, exist_ok=True)
    return d


BUILTIN_LEARNED = Path(__file__).parent / "data" / "drawing_columns.json"


def load_learned() -> dict:
    """表頭對應：{"類別|表頭": [欄位或 "", 換算係數]}。軟體內建（整理使用者回報而來）＋這台電腦使用者指定過的，後者優先。"""
    out = {}
    for p in (BUILTIN_LEARNED, learn_dir() / "drawing_columns.json"):
        try:
            out.update(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    return out


def auto_cols(t: Table, cat: str, learned: dict | None = None) -> dict:
    """{欄位: (欄號, 換算係數)}：先依表頭規則判斷，再套用使用者記住的對應。"""
    h = t.header
    cols = {k: c for k in FIELDS.get(cat, []) if (c := pick(h, k))}
    if cat == "c_units" and "cspf" not in cols and (c := pick(h, "cop")):   # 冰水主機多半只寫 COP，沒有 CSPF 就用 COP
        cols["cspf"] = c
    learned = load_learned() if learned is None else learned
    for i in range(1, len(h)):
        hit = learned.get(f"{cat}|{norm(h[i])}") if norm(h[i]) else None
        if hit is None:
            continue
        cols = {k: c for k, c in cols.items() if c[0] != i}
        if hit[0] in FIELDS.get(cat, []):
            cols[hit[0]] = (i, hit[1])
    return cols


def remember(t: Table, cat: str, auto: dict, cols: dict, auto_cat: str = "") -> None:
    """記住使用者改過的表頭對應，並把這次修正另存一筆（留作以後訓練用，只存在本機）。"""
    changed = {}
    for i in range(1, len(t.header)):
        a = next((k for k, c in auto.items() if c[0] == i), "")
        u = next((k for k, c in cols.items() if c[0] == i), "")
        if (u, u and cols[u][1]) != (a, a and auto[a][1]) and norm(t.header[i]):
            changed[i] = [u, cols[u][1] if u else 1.0]
    if not changed and cat == auto_cat:
        return
    try:
        learned = json.loads((learn_dir() / "drawing_columns.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        learned = {}
    for i, v in changed.items():
        learned[f"{cat}|{norm(t.header[i])}"] = v
    d = learn_dir()
    (d / "drawing_columns.json").write_text(json.dumps(learned, ensure_ascii=False, indent=1), encoding="utf-8")
    rec = {"date": f"{datetime.now():%Y-%m-%d %H:%M}", "title": t.title, "header": t.header,
           "sample": t.rows[0][2] if t.rows else [], "auto_cat": auto_cat, "cat": cat,
           "auto": {k: list(c) for k, c in auto.items()}, "cols": {k: list(c) for k, c in cols.items()}}
    with open(d / "drawing_corrections.jsonl", "a", encoding="utf-8") as fp:
        fp.write(json.dumps(rec, ensure_ascii=False) + "\n")


# ================================================================== 表格 → 設備資料
CATS = {"c_units": "中央空調主機", "c_ahu": "空調箱／全熱交換器", "c_fcu": "送風機／VRF 室內機", "c_pumps": "水泵",
        "c_towers": "冷卻水塔", "i_units": "個別空調", "el_rooms": "照明燈具", "": "不匯入"}


def guess_cat(t: Table) -> str:
    """依編號字首與表名判斷類別；表名寫在表格框內（讀成表頭）時改看表頭。"""
    pre = (t.rows[0][0] or "").split("-")[0]
    return _guess(pre, norm(t.title)) or _guess(pre, norm(" ".join(t.header)))


def _guess(pre: str, title: str) -> str:
    title = title.replace("1對1", "一對一")
    if "燈" in title or "照明" in title or pre in ("L", "LED", "LT"):
        return "el_rooms"
    if pre in ("CT",) or "冷卻水塔" in title or "冷卻塔" in title:
        return "c_towers"
    if "泵" in title or pre in ("CHP", "CWP", "HWP", "PCHP", "SCHP", "P", "PU", "ZP"):
        return "c_pumps"
    if "水箱" in title or "膨脹" in title:
        return ""
    if "箱型" in title or pre in ("PK", "WPK"):
        return "i_units"
    if "一對一" in title or "分離機" in title or ("分離式" in title and not any(k in title for k in ("可變冷媒", "VRF", "多聯", "室內機"))) \
            or pre in ("OUS", "OUA", "IUS", "IUA") and "一對一" in title:
        return "i_units"
    if pre in ("CH", "ACH", "WCH", "RCH", "HP", "OU", "CU", "ODU", "VRF") or "主機" in title or "室外機" in title:
        return "c_units"
    if pre in ("PAH", "AHU", "AH", "OAH", "MAU", "VAM", "HRV", "ERV", "HEX", "HRC", "TEU") or "空調箱" in title or "全熱" in title:
        return "c_ahu"
    if pre.startswith(("FC", "IU", "IDU")) or "送風機" in title or "室內機" in title:
        return "c_fcu"
    return ""


def _count(s: str, tag: str) -> int:
    n = number(s)
    if n and n == int(n) and 0 < n < 1000:
        return int(n)
    m = re.search(r"-(\d+)\s*~\s*(\d+)", tag or "")       # PAH-1~5 → 5 台
    return int(m.group(2)) - int(m.group(1)) + 1 if m else 1


def _val(row, col, top=None):
    """top：合理上限；超過且以 2 開頭時視為「≥」被讀成 2（例：≥6.09 讀成 26.09）。"""
    if not col:
        return None
    i, f = col
    x = number(row[i]) if i < len(row) else None
    if x is not None and top and x > top:
        y = number(re.sub(r"^\D*2", "", row[i]))
        x = y if y is not None and y <= top else None
    return round(x * f, 4) if x is not None and f else x


def _kw(row, col):
    """耗電欄：表頭寫 W 但數值明顯是 kW（風機 0.94 W 不合理）時照 kW 算。"""
    x = _val(row, col)
    return round(x * 1000, 4) if x is not None and col and col[1] == 0.001 and x < 0.02 else x


def table_rows(t: Table, cat: str, cols: dict | None = None) -> list[dict]:
    """依類別把表格列轉成設備資料欄位（與 calc_fields 的表格欄位同名）。cols：手動指定的欄位對應。"""
    if cols is None:
        cols = auto_cols(t, cat)
    title = norm(t.title)
    out = []
    c_cnt = cols.get("count")
    for tag, raw, row, _ in t.rows:
        r = {"no": tag or raw}
        txt = title + norm(" ".join(row))
        cnt = _count(row[c_cnt[0]], tag) if c_cnt else _count("", tag)
        if not c_cnt:                              # 沒有數量欄：同一格並排幾個設備符號就是幾台（PKG 6-1、6-2、6-3）
            n_raw = sum(1 for x in re.split(r"[、,，\s]+", raw or "") if tag_of(x))
            m = re.search(r"[×xX*]\s*(\d{1,3})\s*$", raw or "")       # FC-08×3
            cnt = max(cnt, max(1, n_raw) + sum(1 for x in " ".join(row[:2]).split() if tag_of(x)), int(m.group(1)) if m else 0)
        if cat == "c_units":
            vrf = (tag or "").startswith(("OU", "CU", "ODU", "VRF")) or "VRF" in title or "可變冷媒" in title or "多聯" in title
            kind = ("VRF 氣冷分離式" if vrf else "水冷離心式" if "離心" in txt else "氣冷式" if "氣冷" in txt
                    else "吸收式單效" if "吸收" in txt else "水冷容積式")
            r.update(model="", kind=kind, count=cnt, backup=0, cap=_val(row, cols.get("cap")),
                     power=_kw(row, cols.get("power")), cspf=_val(row, cols.get("cspf"), 10))
        elif cat in ("c_ahu", "c_fcu"):
            if cat == "c_ahu":
                kind = "全熱交換器風機" if (tag or "").startswith(("VAM", "HRV", "ERV", "HEX")) or "全熱" in title else \
                    "MAU 外氣空調箱" if (tag or "").startswith(("MAU", "OAH")) or "外氣" in title else "AHU 空調箱"
            else:
                ind = (tag or "").startswith(("IU", "IDU")) or "室內機" in title or "分離式" in title
                exposed = any(k in title for k in ("壁", "露明", "落地", "吊頂", "崁頂", "嵌頂"))
                kind = ("露明式分離式室內機" if exposed else "隱藏式分離式室內機") if ind else ("露明式FCU" if exposed else "隱藏式FCU")
            r.update(model="", kind=kind, count=cnt, cap=_val(row, cols.get("cap")), kw=_kw(row, cols.get("fan_kw")),
                     sa=_val(row, cols.get("sa")))
        elif cat == "c_pumps":
            p = (tag or "").split("-")[0]
            use = "冷卻水泵" if p in ("CWP",) or "冷卻水" in title else "熱水泵" if p in ("HWP",) or "熱水" in title else "冰水泵"
            qty = row[c_cnt[0]] if c_cnt and c_cnt[0] < len(row) else ""
            if cnt > 1 and (re.search(r"\d\s*備", qty)          # 數量「2(1用1備)」含備用
                            or re.search(r"(^|[^A-Z])SP\d?($|[^A-Z])", " ".join([raw or ""] + row[:2]).upper())
                            and cnt != _count("", tag)):   # 含 1 台備用（SP），台數不含備用；CHP-1~3、SP 數量 3 表示 SP 另計
                cnt -= 1
            r.update(model="", use=use, count=cnt, kw=_kw(row, cols.get("motor")))
        elif cat == "c_towers":
            r.update(model="", count=cnt, kw=_kw(row, cols.get("motor")))
        elif cat == "i_units":
            c = cols.get("cspf")                   # 「1對1 5.92」：取合理範圍內的數字
            cs = next((float(x) * c[1] for x in re.findall(r"\d+\.\d+|\d+", re.sub(r"(\d)\.\s+(\d)", r"\1.\2", row[c[0]])) if 2 <= float(x) <= 10), None) \
                if c and c[0] < len(row) else None
            g = _val(row, cols.get("grade"))
            r = {"no": tag or raw, "name": "", "kind": "水冷式" if "水冷" in title else "氣冷單體式" if "窗型" in title or "單體" in title else "氣冷分離式",
                 "kw": _val(row, cols.get("cap")), "count": cnt if not c_cnt or number(row[c_cnt[0]]) is not None else None,
                 "area": None,
                 "grade_src": f"{int(g)} 級" if g and 1 <= g <= 4 and not cs else "依 CSPF 判定", "cspf": cs}
        elif cat == "el_rooms":
            w = _val(row, cols.get("watt"))
            r = {"room": tag or raw, "n": cnt, "w": round(w * 1000, 2) if w is not None else None, "area": None}
        same = out and tag and tag != out[-1].get("no") and \
            (tag or "").split("-", 1)[-1] == out[-1].get("no", "").split("／")[0].split("-", 1)[-1]   # SAC-A-110／DX-A-110
        pair = out and None in (r.get("kw"), out[-1].get("kw")) or out and r.get("kw") == out[-1].get("kw")   # 一對一：能力相同或其中一列沒寫
        if cat == "i_units" and out and pair and "／" not in out[-1]["no"] and (
                (tag or "").startswith(("IU", "ID")) and not out[-1]["no"].startswith(("IU", "ID")) or same):
            last = out[-1]                         # 一對一分離式：室內機列併入上一列室外機
            for k, x in r.items():
                if last.get(k) in (None, "") and x not in (None, ""):
                    last[k] = x
            if r.get("grade_src") != "依 CSPF 判定" and not last.get("cspf"):
                last["grade_src"] = r["grade_src"]
            last["no"] += "／" + r["no"]
            continue
        out.append(r)
    for r in out:
        if r.get("count", 1) is None:              # 分離式兩行合併後仍沒有數量欄的值
            r["count"] = _count("", r["no"])
    # 只有編號、沒有任何數值的列（配管圖上的設備標示）不算
    return [r for r in out if any(isinstance(x, (int, float)) and not isinstance(x, bool) and x
                                  for k, x in r.items() if k not in ("count", "n", "backup"))]


# ================================================================== 整合
@dataclass
class Found:
    source: str            # 檔名＋頁次／版面
    table: Table
    cat: str
    rows: list
    image: object = None   # 表格圖片（灰階 numpy，供匯入視窗對照）
    cols: dict = field(default_factory=dict)       # 目前的欄位對應 {欄位: (欄號, 換算係數)}
    auto_cat: str = ""                             # 自動判斷的類別（記錄修正用）
    ai: dict = field(default_factory=dict)         # AI 讀出的格子 {(列, 欄位): None＝原表找得到；原值＝找不到、沒採用}


def _crop(img, t: Table, pad: int = 20):
    if img is None:
        return None
    y0 = max(t.y0 - pad * 4, 0)
    return img[y0:t.y1 + pad, max(t.x0 - pad, 0):t.x1 + pad].copy()


def _found(src, tables, img=None) -> list[Found]:
    out = []
    for t in tables:
        cat = guess_cat(t)
        cols = auto_cols(t, cat) if cat else {}
        out.append(Found(src, t, cat, table_rows(t, cat, cols) if cat else [], _crop(img, t), cols, cat))
    return out


def _is_schedule(h, v, t: Table, nh: int = 3, nv: int = 6, vlen: float = 0.3) -> bool:
    """設備表：有幾條橫跨整個表寬的水平線，且有多條夠長的直線。平面圖的牆線不會這樣排。
    找頁時用嚴格門檻；讀頁時放寬（只有一列資料、下方備註很長的表也要算）。"""
    import numpy as np
    import cv2
    W, H = t.x1 - t.x0, t.y1 - t.y0
    d = max(5, h.shape[1] // 450)                  # 掃描檔的線會微微歪斜：先上下（左右）加粗再量長度
    hs = (cv2.dilate(h[t.y0:t.y1 + 1, t.x0:t.x1 + 1], np.ones((d, 1), np.uint8)) > 0).mean(axis=1)
    vs = (cv2.dilate(v[t.y0:t.y1 + 1, t.x0:t.x1 + 1], np.ones((1, d), np.uint8)) > 0).mean(axis=0)
    def runs(a, lim):
        idx = np.nonzero(a > lim)[0]
        return 0 if not len(idx) else 1 + int((np.diff(idx) > 2).sum())
    return W > 0 and H > 0 and runs(hs, 0.9) >= nh and runs(vs, vlen) >= nv


def schedule_pages(path, progress=None) -> list[int]:
    """低解析度找有設備表格式的頁面（圖例、圖目錄也可能被選到，讀不到設備編號就不影響）。"""
    n = pdf_page_count(path)
    hits = []
    import numpy as np
    for i in range(n):
        img = render_pdf(path, i, 100)
        for im in (img, np.ascontiguousarray(np.rot90(img))):      # 也找轉 90 度擺放的表
            h, v = line_masks(im)
            if any(_is_schedule(h, v, t) for t in find_tables(h, v, 100, 40)):
                hits.append(i)
                break
        if progress:
            progress(i + 1, n)
    return hits


def _ocr_region(img, x0, y0, x1, y1, templ=None) -> list[Box]:
    x0, y0 = max(int(x0), 0), max(int(y0), 0)
    boxes = ocr_image(img[y0:int(y1), x0:int(x1)], templ=templ)
    for b in boxes:
        b.x0 += x0
        b.x1 += x0
        b.y0 += y0
        b.y1 += y0
    return boxes


def page_boxes(img, h, v, templ: dict | None = None) -> list[Box]:
    """只辨識設備表範圍：先讀表格第一欄，有設備編號才辨識整張表（含上方標題）。"""
    boxes = []
    for t in find_tables(h, v):
        if not _is_schedule(h, v, t, 2, 4, 0.1):
            continue
        first = _ocr_region(img, t.x0, t.y0, t.x0 + min(450, (t.x1 - t.x0) // 4), t.y1, templ)
        first += symbol_numbers(img, first)
        if any(tag_of(b.text) for b in join_symbol_tags(first)):
            # 第一欄單獨辨識的結果一併保留：整張表一起辨識時，符號框裡的小字偶爾會漏掉
            boxes += _dedupe(_ocr_region(img, t.x0 - 10, t.y0 - 160, t.x1 + 10, t.y1 + 10, templ) + first)
    return boxes


def read_pdf(path, pages, dpi: int = 300, progress=None) -> list[Found]:
    import numpy as np
    out = []
    name = Path(path).name
    templ: dict = {}
    for k, i in enumerate(pages):
        page = render_pdf(path, i, dpi)
        best = None
        for rot in (0, 3, 1):                      # 讀不出資料就試著轉 90 度（整張圖橫放的設備表）
            img = np.ascontiguousarray(np.rot90(page, rot)) if rot else page
            h, v = line_masks(img)
            boxes = page_boxes(img, h, v, templ)
            if not boxes:
                continue
            found = _found(f"{name} 第 {i + 1} 頁", read_tables(boxes, h, v), img)
            n = sum(len(f.rows) for f in found)
            if best is None or n > best[0]:
                best = (n, found)
            if n:
                break
        if best:
            out += best[1]
        if progress:
            progress(k + 1, len(pages))
    return out


def read_dxf(path, label: str | None = None) -> list[Found]:
    import ezdxf
    from dataclasses import replace
    from ezdxf import recover
    try:
        doc = ezdxf.readfile(str(path))
    except Exception:
        doc, _ = recover.readfile(str(path))
    out = []
    for sheet, boxes, top_world in dxf_sheets(doc):
        hs = sorted(b.h for b in boxes if b.h > 0)
        if not hs:
            continue
        segs = dxf_segments(doc, sheet)
        full = 35 / hs[len(hs) // 2]                      # 字高約 35 像素，與 PDF 300 dpi 相近
        x0, x1 = min(b.x0 for b in boxes), max(b.x1 for b in boxes)
        y0, y1 = min(b.y0 for b in boxes), max(b.y1 for b in boxes)
        areas = [(x0, y0, x1, y1)]
        if max(x1 - x0, y1 - y0) * full > 12000:          # 整個模型空間放好幾張圖：先縮小找出有設備編號的表格區，再逐區放大
            sc = 12000 / max(x1 - x0, y1 - y0)
            h, v = dxf_masks(segs, sc, top_world - y0, (int((y1 - y0) * sc) + 40, int((x1 - x0) * sc) + 40), x0)
            import cv2
            _, _, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(h | v, cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))))
            tags = [b for b in boxes if tag_of(b.text)]
            areas = [a for a in ((x0 + x / sc, y0 + y / sc, x0 + (x + w) / sc, y0 + (y + hh) / sc) for x, y, w, hh, _ in st[1:] if w >= 8 and hh >= 4)
                     if any(a[0] <= b.cx <= a[2] and a[1] <= b.cy <= a[3] for b in tags)]
            areas = [a for a in areas if not any(o is not a and a[0] <= o[0] and a[1] <= o[1] and o[2] <= a[2] and o[3] <= a[3]
                                                 for o in areas)]       # 圖框裡面有別的表格區，只讀裡面的
        for ax0, ay0, ax1, ay1 in areas:
            pad = 40 / full
            ax0, ay0, ax1, ay1 = ax0 - pad, ay0 - 8 * 35 / full, ax1 + pad, ay1 + pad   # 上方多留約 8 個字高，表名才讀得到
            scale = min(full, 16000 / max(ax1 - ax0, ay1 - ay0))
            bs = [replace(b, x0=(b.x0 - ax0) * scale, x1=(b.x1 - ax0) * scale, y0=(b.y0 - ay0) * scale, y1=(b.y1 - ay0) * scale)
                  for b in boxes if ax0 <= b.cx <= ax1 and ay0 <= b.cy <= ay1]
            h, v = dxf_masks(segs, scale, top_world - ay0, (int((ay1 - ay0) * scale) + 1, int((ax1 - ax0) * scale) + 1), ax0)
            out += _found(f"{label or Path(path).name}（{sheet}）", read_tables(bs, h, v))
    return out


# ================================================================== Excel
_HEAD = {w for want, _, _ in _COLS.values() for w in want if len(w) >= 2} | {"編號", "代號", "名稱", "型式", "燈具", "位置", "空間",
                                                                             "EQUIP", "SYMBOL", "UNITNO"}


def _xl_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else f"{v:.6g}"
    return str(v).strip()


def _xl_numeric(x: str) -> bool:
    return bool(x) and number(x) is not None and bool(re.fullmatch(r"[≥≧≦≤<>~～\s\d.,，*×xX()（）/\-%]+", x))


def _xl_tables(g: list[list[str]]) -> list[Table]:
    """工作表的儲存格文字 → 表格。表頭列：兩格以上有欄位關鍵字；下面接著的單位列也算表頭；之後到空白列或下一個表頭為止是資料。
    合併儲存格每格都填了同樣的值，判斷表頭、表名時只算不重複的值。"""
    uniq = lambda r: list(dict.fromkeys(x for x in r if x))

    def head(r):
        u = uniq(r)
        return sum(any(w in norm(x) for w in _HEAD) for x in u if not _xl_numeric(x)) >= 2 \
            and sum(map(_xl_numeric, u)) < 2 and not any(tag_of(x) for x in u)

    def data_like(r):
        return any(tag_of(x) for x in r) or sum(_xl_numeric(x) for x in r) >= 2

    tables, r, n = [], 0, len(g)
    while r < n:
        if not head(g[r]):
            r += 1
            continue
        h0 = r
        while r + 1 < n and any(g[r + 1]) and not data_like(g[r + 1]):
            r += 1
        hdr = g[h0:r + 1]
        r += 1
        data = []
        while r < n and not head(g[r]):
            if not any(g[r]):                      # 空白列：後面緊接設備編號列就跳過，否則表格結束
                if r + 1 < n and any(tag_of(x) for x in g[r + 1]):
                    r += 1
                    continue
                break
            data.append(g[r])
            r += 1
        if not data:
            continue
        width = max(len(x) for x in hdr + data)
        cell = lambda x, c: x[c] if c < len(x) else ""
        empty = [c for c in range(width) if not any(cell(x, c) for x in hdr + data)]
        segs, c0 = [], 0                           # 左右並排的表：中間整欄空白就切開
        for c in empty + [width]:
            if c > c0:
                segs.append((c0, c))
            c0 = c + 1
        for c0, c1 in segs:
            t = _xl_table([x[c0:c1] for x in hdr], [x[c0:c1] for x in data], g, h0, r, c0, c1)
            if t:
                tables.append(t)
    return tables


def _xl_table(hdr, data, g, h0, r, c0, c1) -> Table | None:
    uniq = lambda x: list(dict.fromkeys(y for y in x if y))
    width = max(len(x) for x in hdr + data)
    cell = lambda x, c: x[c] if c < len(x) else ""
    header = [" ".join(dict.fromkeys(cell(x, c) for x in hdr if cell(x, c))) for c in range(width)]
    if not any(w in norm(h) for h in header for w in _HEAD):
        return None                                # 切開後沒有欄位名稱的那一段不是表
    has = lambda c, test: any(test(cell(x, c)) for x in data)
    text = lambda x: bool(x) and not _xl_numeric(x)
    key = next((c for c in range(width) if has(c, tag_of)), None)
    tagged = key is not None
    if key is None:                                # 沒有設備編號（燈具統計等）：名稱欄，找不到就第一個文字欄
        key = next((c for c in range(width) if any(w in norm(header[c]) for w in ("空間", "名稱", "室名", "區域"))
                    and has(c, text)), None)
    if key is None:
        key = next((c for c in range(width) if has(c, text)), 0)
    order = [key] + [c for c in range(width) if c != key]          # 編號欄放第一欄，其他欄（含編號左邊的數量）照原順序
    rows = []
    for k, x in enumerate(data):
        raw = cell(x, key)
        if not raw or re.search("合計|小計|總計", raw.replace(" ", "")) or tagged and not tag_of(raw):   # 有編號的表：註記列不算
            continue
        rows.append((tag_of(raw), raw, [""] + [cell(x, c) for c in order[1:]], (h0 + k, h0 + k + 1)))
    above = [uniq(x[c0:c1]) or uniq(x) for x in g[max(h0 - 2, 0):h0]]
    above = [x for x in above if 0 < len(x) <= 2]
    if not rows:
        return None
    return Table(0, h0, width, r, title=" ".join(above[-1]) if above else "", header=[header[c] for c in order], rows=rows)


def read_xlsx(path, label: str | None = None) -> list[Found]:
    import zipfile
    import openpyxl
    try:
        wb = openpyxl.load_workbook(str(path), data_only=True)
    except (zipfile.BadZipFile, KeyError, ValueError, OSError) as e:
        raise RuntimeError(f"無法開啟這個 Excel 檔（{type(e).__name__}），請確認檔案沒有損壞，或在 Excel 重新另存一次。") from None
    out = []
    for ws in wb.worksheets:
        if ws.sheet_state != "visible":
            continue
        # 只取有值的格子：格式拉到第 104 萬列的檔用 iter_rows 會很慢又吃記憶體
        vals = {k: v for k, c in ws._cells.items() if (v := _xl_text(c.value))}
        if not vals:
            continue
        nr, nc = max(k[0] for k in vals), max(k[1] for k in vals)
        g = [[""] * nc for _ in range(nr)]
        for (r, c), v in vals.items():
            g[r - 1][c - 1] = v
        for m in ws.merged_cells.ranges:           # 合併儲存格：每一格都填左上角的值
            if m.min_row > nr or m.min_col > nc:
                continue
            v = g[m.min_row - 1][m.min_col - 1]
            for r in range(m.min_row - 1, min(m.max_row, nr)):
                for c in range(m.min_col - 1, min(m.max_col, nc)):
                    g[r][c] = v
        for r, d in ws.row_dimensions.items():     # 隱藏列不讀
            if d.hidden and r <= nr:
                g[r - 1] = [""] * nc
        out += _found(f"{label or Path(path).name}（{ws.title}）", _xl_tables(g))
    return out


def read_file(path, pages=None, progress=None) -> list[Found]:
    ext = Path(path).suffix.lower()
    if ext == ".pdf":
        if pages is None:
            pages = schedule_pages(path)
        return read_pdf(path, pages, progress=progress)
    if ext == ".dxf":
        return read_dxf(path)
    if ext == ".dwg":
        dxf = dwg_to_dxf(path)
        try:
            return read_dxf(dxf, Path(path).name)
        finally:
            import shutil
            shutil.rmtree(dxf.parent, ignore_errors=True)
    if ext in (".xlsx", ".xlsm"):
        return read_xlsx(path)
    if ext == ".xls":
        raise RuntimeError("舊版 Excel（.xls）請先在 Excel 另存成 .xlsx 再讀取。")
    raise RuntimeError(f"不支援的檔案類型：{ext}（可用 PDF、DWG、DXF、Excel）")
