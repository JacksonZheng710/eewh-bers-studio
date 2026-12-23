"""規則讀不到或讀錯的設備表，交給 AI 伺服器（OpenAI 相容 /v1/chat/completions）補讀。
只送一張表的圖片與辨識出的文字；回傳的設備編號、數值、單位都要在原表文字裡找得到才採用。"""
from __future__ import annotations

import base64
import http.client
import io
import json
import os
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse
import unicodedata
import urllib.request
from dataclasses import dataclass, field

from eewh_bers.suite import drawing as D
from eewh_bers.suite.version import AI_URL

MARK = "（AI 讀取）"                # 清單與回報上標示 AI 讀出的表
MAX_SIDE = 2048                    # 圖片長邊上限（像素）
MAX_PNG = 6 * 1024 * 1024
MAX_REPLY = 4 * 1024 * 1024
KW_UNITS = [u for u, _ in D.UNITS["kw"]]
SA_UNITS = [u for u, _ in D.UNITS["sa"]]
KEYS = ["count", "cap", "power", "fan_kw", "motor", "sa", "cspf", "grade", "watt"]
# 送出的欄位 → table_rows 產生的設備列欄位
OUT_KEY = {"c_units": {"count": "count", "cap": "cap", "power": "power", "cspf": "cspf"},
           "c_ahu": {"count": "count", "cap": "cap", "fan_kw": "kw", "sa": "sa"},
           "c_fcu": {"count": "count", "cap": "cap", "fan_kw": "kw", "sa": "sa"},
           "c_pumps": {"count": "count", "motor": "kw"}, "c_towers": {"count": "count", "motor": "kw"},
           "i_units": {"count": "count", "cap": "kw", "cspf": "cspf", "grade": "grade_src"},
           "el_rooms": {"count": "n", "watt": "w"}}
# 單位要在原表文字裡看得到其中一種寫法才採用（kW、L/s、燈具 W 是設備表慣例，不必寫）
UNIT_WORDS = {"kW": ("KW",), "W": ("W",), "HP": ("K?HP", "馬力"), "kcal/h": ("KCAL",), "RT": ("RT", "冷凍噸"),
              "Btu/h": ("BTU",), "L/s": ("L/S", "LPS"), "CMH": ("CMH", "M3/H", "M³/H"),
              "CMM": ("CMM", "M3/MIN", "M³/MIN"), "CFM": ("CFM",)}
LOCAL = ("127.0.0.1", "localhost", "::1")

PROMPT = """這是台灣建築空調或照明圖說上的一張設備表，附上表格圖片與文字辨識（OCR）的結果。請把表格內容整理成 JSON。

規則：
1. 只抄表上寫的數值，照原樣寫成字串（例：「≥600」「0.18*4」「1,055」），不要換算、不要推算、不要補數字。看不清楚或表上沒有的欄位寫空字串。
2. category 選一個：c_units 冰水主機／VRF 室外機，c_ahu 空調箱／全熱交換器，c_fcu 送風機（FCU）／VRF 室內機，c_pumps 水泵，c_towers 冷卻水塔，i_units 分離式／窗型冷氣，el_rooms 燈具；都不是寫空字串。
3. 照表上一列寫一列，不要拆開也不要合併，只列表上有的設備。no 照抄表上的設備編號（例如表上寫 PAH-1~5 就寫 PAH-1~5 一列；燈具寫燈具代號或名稱）。一對一分離式的室外機和室內機分成上下兩列時，合成一列、編號用「／」連接。
4. 欄位意思：count 台數或數量；cap 冷氣（製冷、冷凍）能力；power 主機耗電（輸入功率）；fan_kw 空調箱或送風機的風機耗電；motor 水泵或水塔的馬達耗電或馬力；sa 送風量；cspf 主機或冷氣的 CSPF，沒有 CSPF 就寫 COP（不要寫 IPLV）；grade 能源效率等級；watt 燈具每盞功率。
5. units 寫表頭標示的單位：cap、power、fan_kw、motor、watt 從 {kw} 選；sa 從 {sa} 選；表頭沒寫單位寫空字串。
6. 只回 JSON，不要其他文字。"""


def schema() -> dict:
    s = {"type": "string"}
    unit_kw = {"type": "string", "enum": KW_UNITS + [""]}
    return {"type": "object", "required": ["category", "units", "rows"], "properties": {
        "category": {"type": "string", "enum": list(D.CATS) + [""]},
        "units": {"type": "object", "properties": {**{k: unit_kw for k in ("cap", "power", "fan_kw", "motor", "watt")},
                                                    "sa": {"type": "string", "enum": SA_UNITS + [""]}}},
        "rows": {"type": "array", "items": {"type": "object", "required": ["no"],
                                            "properties": {"no": s, **{k: s for k in KEYS}}}}}}


class AIError(Exception):
    """給使用者看的中文錯誤訊息（不含網址、金鑰）。"""


def default_url() -> str:
    return os.environ.get("EEWH_AI_URL", AI_URL).strip()


def check_url(url: str) -> str:
    """只接受 https（本機 127.0.0.1 測試除外）：金鑰和圖說不能明文送，也不能是 file:、UNC 之類。"""
    url = (url or "").strip()
    u = urllib.parse.urlsplit(url)
    try:
        host, _ = u.hostname, u.port
    except ValueError:
        host = None
    if host and not re.search(r"[\s@]", url) and (u.scheme == "https" or u.scheme == "http" and host in LOCAL):
        return url
    raise AIError("AI 伺服器網址要用 https:// 開頭，請到「說明 → AI 讀取設定」確認。")


def check_key(key: str):
    if not re.fullmatch(r"[\x21-\x7e]{1,512}", key or ""):
        raise AIError("金鑰格式不對（只能有英數字與符號，不能有空白或中文），請到「說明 → AI 讀取設定」確認。")


def endpoint(url: str) -> str:
    url = url.strip().rstrip("/")
    if url.endswith("/chat/completions"):
        return url
    return url + ("/chat/completions" if url.endswith("/v1") else "/v1/chat/completions")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None                                 # 不跟轉址：金鑰不會被帶到別的主機


_opener = urllib.request.build_opener(_NoRedirect)
CA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "ai_root.crt")      # 實驗室伺服器的自簽根憑證


def _pinned():
    """內建網址的伺服器只信任內建的根憑證（不用 Windows 憑證庫，也不關驗證）。"""
    try:
        ctx = ssl.create_default_context(cafile=CA)
    except (OSError, ssl.SSLError):
        raise AIError("找不到 AI 伺服器的根憑證，請重新安裝軟體。") from None
    return urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=ctx), urllib.request.ProxyHandler({}))   # 校內主機直連
_local = urllib.request.build_opener(_NoRedirect, urllib.request.ProxyHandler({}))     # 本機測試網址不走 proxy


def png(img) -> bytes:
    """numpy 圖 → PNG，長邊超過 MAX_SIDE 或檔案太大就縮小。"""
    import numpy as np
    from PIL import Image
    a = np.asarray(img)
    if a.size == 0:
        raise AIError("要送出的範圍是空的，請重新框選。")
    im = Image.fromarray(a if a.dtype == np.uint8 else a.clip(0, 255).astype(np.uint8))
    r = min(1.0, MAX_SIDE / max(im.size))
    while True:
        out = im if r >= 1 else im.resize((max(1, round(im.width * r)), max(1, round(im.height * r))), Image.LANCZOS)
        buf = io.BytesIO()
        out.save(buf, "PNG", optimize=True)
        if buf.tell() <= MAX_PNG or r < 0.1:
            return buf.getvalue()
        r *= 0.75


@dataclass
class Src:
    """原表內容：表頭格子（找單位）與每一列的格子（核對編號與數值）。"""
    title: str = ""
    header: list = field(default_factory=list)
    rows: list = field(default_factory=list)

    def text(self) -> str:
        lines = [self.title, " | ".join(self.header)] + [" | ".join(r) for r in self.rows]
        return "\n".join(x for x in lines if x.strip())


def from_table(t: D.Table) -> Src:
    return Src(t.title, list(t.header), [[cells[0] if cells and cells[0].strip() else raw or tag or ""] + list(cells[1:])
                                          for tag, raw, cells, _ in t.rows])


def from_boxes(boxes: list[D.Box]) -> Src:
    """框選範圍的 OCR 文字框依位置排成列、依 x 座標對齊表頭的欄；有設備編號的是資料列，
    緊接著、只有數字的無編號行當成同一列的續行（兩行高的格子）。"""
    lines, cur, y = [], [], None
    for b in sorted(boxes, key=lambda b: (b.cy, b.x0)):
        if y is not None and abs(b.cy - y) > max(b.h, 1) * 0.6:
            lines.append(cur)
            cur = []
        cur.append(b)
        y = b.cy if len(cur) == 1 else y
    if cur:
        lines.append(cur)
    tagged = [any(D.tag_of(b.text) for b in ln) for ln in lines]
    first = tagged.index(True) if True in tagged else len(lines)
    anchors = sorted(b.cx for b in max(lines[:first] or [ln for ln, t in zip(lines, tagged) if t] or [[]], key=len))
    if not anchors:
        return Src()

    def align(ln):
        cells = [""] * len(anchors)
        for b in sorted(ln, key=lambda b: b.x0):
            j = min(range(len(anchors)), key=lambda k: abs(anchors[k] - b.cx))
            cells[j] = (cells[j] + " " + b.text).strip()
        return cells

    src = Src()
    for k, ln in enumerate(lines):
        if k < first:
            src.header = [(a + " " + c).strip() for a, c in zip(src.header or [""] * len(anchors), align(ln))]
            continue
        numeric = all(D.number(b.text) is not None and re.fullmatch(r"[\d\s.,*×≥≧≦≤<>~～%]{1,16}", b.text) for b in ln)
        add = align(ln)
        if not tagged[k] and numeric and src.rows and any(D.tag_of(c) for c in src.rows[-1]) \
                and all(not a or not c for a, c in zip(src.rows[-1], add)):      # 只補上一列空著的格子
            src.rows[-1] = [(a + " " + c).strip() for a, c in zip(src.rows[-1], align(ln))]
            continue
        src.rows.append(align(ln))
    return src


def _read(opener, req, end: float, slow: AIError) -> bytearray:
    with opener.open(req, timeout=max(1.0, end - time.monotonic())) as r:
        buf = bytearray()
        while chunk := r.read1(65536):             # 有多少拿多少，總時間才管得住慢慢送的伺服器
            buf += chunk
            if len(buf) > MAX_REPLY:
                raise AIError("AI 伺服器的回應太大，沒有讀取。")
            if time.monotonic() > end:
                raise slow
    return buf


def request(url: str, key: str, text: str, image: bytes | None, timeout: float) -> str:
    """送一張表，回傳模型的文字回覆。timeout 是整個請求的總時間。"""
    url = check_url(url)
    check_key(key)
    content = [{"type": "text", "text": PROMPT.format(kw="、".join(KW_UNITS), sa="、".join(SA_UNITS)) + "\n\n表格文字（PDF 是 OCR 結果）：\n" + text}]
    if image:
        content.insert(0, {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(image).decode("ascii")}})
    body = {"messages": [{"role": "user", "content": content}], "temperature": 0, "max_tokens": 8192,
            "chat_template_kwargs": {"enable_thinking": False}, "reasoning_effort": "low",     # 抄表不需要長篇思考，快很多
            "response_format": {"type": "json_schema", "json_schema": {"name": "equipment_table", "schema": schema()}}}
    req = urllib.request.Request(endpoint(url), json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 {"Content-Type": "application/json"})
    req.add_unredirected_header("Authorization", "Bearer " + key)
    slow = AIError(f"AI 伺服器超過 {timeout:.0f} 秒沒有回應，可能太忙或表格太大，請稍後再試。")
    end = time.monotonic() + timeout
    try:
        host = urllib.parse.urlsplit(url).hostname
        opener = _pinned() if host == urllib.parse.urlsplit(AI_URL).hostname else _local if host in LOCAL else _opener
        for retry in (True, False):
            try:
                buf = _read(opener, req, end, slow)
                break
            except (http.client.RemoteDisconnected, ConnectionResetError, ConnectionAbortedError, urllib.error.URLError) as e:
                gone = isinstance(e, OSError) and not isinstance(e, urllib.error.URLError) or \
                    isinstance(getattr(e, "reason", None), (ConnectionResetError, ConnectionAbortedError))
                if not (retry and gone and end - time.monotonic() > 5):
                    raise                           # 還沒收到回應就被切斷（學校網路偶爾會）：再送一次
        data = json.loads(buf.decode("utf-8"))
    except AIError:
        raise
    except urllib.error.HTTPError as e:
        if 300 <= e.code < 400:
            raise AIError("AI 伺服器網址被轉到別的地方，為了保護金鑰沒有送出。請確認設定的網址。") from None
        if e.code in (401, 403):
            raise AIError("AI 伺服器拒絕連線：金鑰不對或已停用。請到「說明 → AI 讀取設定」確認金鑰，或向開發者重新申請。") from None
        if e.code == 429:
            raise AIError("AI 伺服器忙碌中（同時使用的人太多），請等一兩分鐘再試。") from None
        if e.code == 503:
            raise AIError("AI 伺服器正在載入模型或忙碌中，請等一兩分鐘再試。") from None
        if e.code in (502, 504):
            raise AIError("AI 伺服器的模型沒有回應（可能還沒啟動或剛停掉），請稍後再試；一直這樣請通知開發者。") from None
        if e.code == 413:
            raise AIError("這張表的圖太大，伺服器不收。請用「AI 讀取其他頁…」框小一點的範圍。") from None
        raise AIError(f"AI 伺服器回應錯誤（HTTP {e.code}），請稍後再試。") from None
    except (socket.timeout, TimeoutError):
        raise slow from None
    except urllib.error.URLError as e:
        if isinstance(e.reason, (socket.timeout, TimeoutError)):
            raise slow from None
        if isinstance(e.reason, ssl.SSLCertVerificationError):
            raise AIError("無法確認 AI 伺服器的憑證（可能電腦日期時間不對，或伺服器換了憑證），請檢查日期時間，或更新軟體、通知開發者。") from None
        raise AIError("連不上 AI 伺服器，可能伺服器沒開機或網路不通，請稍後再試。"
                      + ("（實驗室的 AI 伺服器只限校內網路使用）" if urllib.parse.urlsplit(url).hostname == urllib.parse.urlsplit(AI_URL).hostname else "")) from None
    except ssl.SSLCertVerificationError:
        raise AIError("無法確認 AI 伺服器的憑證（可能電腦日期時間不對，或伺服器換了憑證），請檢查日期時間，或更新軟體、通知開發者。") from None
    except (OSError, ValueError, RecursionError, http.client.HTTPException):
        raise AIError("AI 伺服器的回應不完整，請再試一次。") from None
    try:
        choice = data["choices"][0]
        reason, content = choice.get("finish_reason"), choice["message"]["content"]
    except (KeyError, IndexError, TypeError, AttributeError):
        raise AIError("AI 伺服器的回應不是預期的格式，請再試一次。") from None
    if reason == "length":
        raise AIError("表格太大，AI 一次讀不完。請用「AI 讀取其他頁…」把表分成幾段框選。")
    return content if isinstance(content, str) else ""


def _clean(s: str, n: int = 60) -> str:
    s = re.sub(r"[<>\x00-\x1f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]", "", s)
    return re.sub(r"^[\s=+@]+", "", s).strip()[:n]     # 開頭是 = 的字串匯出 Excel 會被當成公式


def parse(reply) -> dict:
    """模型回覆 → dict。容許前後多了思考段落或 ```json 包起來；型別不對一律當格式錯。"""
    bad = AIError("AI 回傳的內容不是約定的格式，沒有讀出設備表。可以再按一次「AI 讀取這張表」，或照原本方式手動修改。")
    if not isinstance(reply, str):
        raise bad
    s = reply[reply.find("</think>") + 8:] if reply.lstrip().startswith("<think>") and "</think>" in reply else reply
    s = s.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", s, re.S)
    if m:
        s = m.group(1)
    a, b = s.find("{"), s.rfind("}")
    if a < 0 or b < a:
        raise bad
    try:
        d = json.loads(s[a:b + 1])
    except (ValueError, RecursionError):
        raise bad from None
    if not isinstance(d, dict) or not isinstance(d.get("rows"), list):
        raise bad
    cat, units = d.get("category") or "", d.get("units") or {}
    if not isinstance(cat, str) or cat not in list(D.CATS) + [""] or not isinstance(units, dict) \
            or any(not isinstance(v, str) for v in units.values()):
        raise bad
    if len(d["rows"]) > 500:
        raise AIError("AI 回傳的列數太多，沒有讀取。請用「AI 讀取其他頁…」框小一點的範圍。")
    rows = []
    for r in d["rows"]:
        if not isinstance(r, dict) or any(v is not None and (isinstance(v, bool) or not isinstance(v, (str, int, float)))
                                          for v in r.values()):
            raise bad
        rows.append({k: _clean(str(v), 40 if k == "no" else 60) for k, v in r.items() if v is not None and k in ("no", *KEYS)})
    return {"category": cat, "units": {k: _clean(v, 20) for k, v in units.items() if k in KEYS}, "rows": rows}


# ------------------------------------------------------------------ 核對：AI 讀的要在原表同一列找得到
_SKIP_HEAD = ("電源", "電壓", "型號", "型式", "MODEL", "尺寸", "重量", "位置", "編號", "代號", "備註", "廠牌", "管徑", "噪音", "揚程", "靜壓")
_SKIP_CELL = re.compile(r"Φ|Ø|HZ|(?<![A-Z])V(?![A-Z])|\d\s*V\b", re.I)


_NOT_COUNT = ("極數", "排數", "轉數", "轉速", "RPM", "段數", "管數", "片數", "級數")


def tagkey(s: str) -> str:
    """比對設備編號用：去空白、轉大寫，OCR 在數字旁把 0 讀成 O、1 讀成 l／I 的改回來。"""
    s = D.norm(s).replace("－", "-").replace("—", "-")
    return re.sub(r"(?<=[-\d])[OIL]", lambda m: "0" if m.group() == "O" else "1", s)       # 開頭的 L1、I2 不動


def _parts(no: str) -> list[str]:
    return [p for p in re.split(r"[／/、,，\s]+", no) if p.strip()]


def _has(cell: str, part: str) -> bool:
    """整格去空白比（「FC - 08」），也逐段比（一整列併成一格的「CH-1 2 500」）。"""
    pat = r"(?<![A-Z0-9])" + re.escape(tagkey(part)) + r"(?![0-9A-Z])"
    return any(re.search(pat, tagkey(x)) for x in [cell] + cell.split())


def tag_col(src: Src) -> int:
    """設備編號欄：多數資料列第一個出現編號的那一欄。"""
    js = [next((j for j, c in enumerate(r) if D.tag_of(c)), None) for r in src.rows]
    js = [j for j in js if j is not None]
    return max(set(js), key=js.count) if js else 0


def match_rows(no: str, src: Src, used: set, cat: str) -> list[int] | None:
    """AI 的一列對到原表哪一列：編號每一段都要在同一列（一對一分離式可以是上下相鄰兩列）找得到，每列原表只能用一次。"""
    parts = _parts(re.sub(r"\s*[-－]\s*", "-", unicodedata.normalize("NFKC", no)))
    if cat != "el_rooms":                           # 設備編號要有英文字母也有數字；SP、備用這類附註段不比對
        if any(re.search(r"\d", tagkey(p)) and not re.search(r"[A-Z]", tagkey(p)) for p in parts):
            return None
        parts = [p for p in parts if re.search(r"\d", tagkey(p))]
        if not parts:
            return None
    free = [i for i in range(len(src.rows)) if i not in used]
    tc = tag_col(src)

    def has(i, p):                                  # 只比編號欄；備註、說明行提到的編號不算
        c = src.rows[i][tc] if tc < len(src.rows[i]) else ""
        return not re.fullmatch(r"[\d\s.,]*", c) and not re.match(r"\s*(備註|附註|註|說明|NOTE)", c, re.I) and _has(c, p)
    for i in free:
        if all(has(i, p) for p in parts):
            return [i]
    tail = [re.findall(r"\d+", tagkey(p))[-1:] for p in parts]
    if cat == "i_units" and len(parts) == 2 and tail[0] == tail[1]:            # 一對一分離式：上下兩列、尾碼相同
        for i in free:
            if i + 1 in free and has(i, parts[0]) and has(i + 1, parts[1]):
                return [i, i + 1]
    return None


def cell_values(src: Src, idx: list[int], parts: list[str]) -> list[tuple]:
    """這一列可以拿來核對的格子 [(格子代號, 文字)]：去掉設備編號本身與電源、型號這類欄位。"""
    out = []
    for i in idx:
        for j, c in enumerate(src.rows[i]):
            head = D.norm(src.header[j]) if j < len(src.header) else ""
            if any(_has(c, p) for p in parts) or any(w in head for w in _SKIP_HEAD) or _SKIP_CELL.search(c):
                continue
            heads = tuple(D.norm(h) for h in src.header) if head else ()
            out += [((i, j, n), x, head, heads) for n, x in enumerate(c.split() if len(c.split()) > 1 and not re.search(r"[*×xX]", c) else [c])]
    return out


def head_unit(h: str, kind: str) -> float | None | str:
    """表頭寫的單位係數；同一格認出兩種以上單位（「冷凍能力 kW (RT)」）回 "multi"，看不出來回 None。"""
    h = h.replace("USRT", "RT")
    names = [n for n, _ in D.UNITS[kind] if any(re.search(r"(?<![A-Z])" + w + r"(?![A-Z])", h) for w in UNIT_WORDS[n])]
    if len(names) > 1:
        return "multi"
    return dict(D.UNITS[kind])[names[0]] if names else D._unit_factor(h, kind)


def head_ok(head: str, key: str, heads: tuple = ()) -> bool:
    """這一格的表頭和欄位對得上：帶排除字（台數遇到級數、能力遇到暖氣、COP 遇到 IPLV）或認得是別的欄位就不算；
    表頭讀不到不管。"""
    if not head:
        return True
    mine = ("cspf", "cop") if key == "cspf" else (key,)
    if any(w in head for w in _NOT_COUNT) and key in ("count", "motor", "fan_kw"):
        return False
    hit = lambda h, k: any(w in h for w in D._COLS[k][0]) and not any(w in h for w in D._COLS[k][1])
    if any(w in head for k in mine for w in D._COLS[k][1]) and not any(hit(head, k) for k in mine):
        return False
    return any(hit(head, k) for k in mine) or not any(hit(head, k) for k in D._COLS)


def value_ok(raw: str, cells: list[tuple], key: str = "", taken: set | None = None, factor: float | None = None,
             col: tuple | None = None, std: float | None = None) -> bool:
    """拿程式實際會採用的值（drawing.number）和這一列每一格用同一規則讀出的值比，每一格只能對到一個欄位；
    「≥」被辨識成 2 的放寬只給 CSPF／COP（有上限 10，和讀表規則相同）。"""
    v = D.number(unicodedata.normalize("NFKC", raw))
    if v is None or key == "count" and v != int(v):
        return False
    taken = set() if taken is None else taken
    for cid, c, *head in cells:
        if head and not head_ok(head[0], key, *head[1:]):
            continue
        hf = head_unit(head[0], D.unit_kind(key)) if head and head[0] and D.unit_kind(key) else None
        if hf == "multi":
            continue                                # 表頭兩種單位分不出來：不核對，標紅讓人確認
        if col and cid[1] != col[0]:
            # 規則讀表選到的欄才算；並排、單位不同的 RT／kW 子欄，換算後要和選到那欄同一列的值差不到 5%
            same = [D.number(unicodedata.normalize("NFKC", x)) for (i, j, _), x, *_ in cells if i == cid[0] and j == col[0]]
            if not (factor is not None and hf == factor and hf != col[1] and col[1] and head_ok(head[0], key)
                    and any(w in head[0] for w in D._COLS[key][0]) and same and same[0]
                    and v is not None and abs(v * factor - same[0] * col[1]) <= 0.05 * same[0] * col[1]):
                continue
        if factor is not None and head and head[0]:
            kind = D.unit_kind(key)
            hf = head_unit(head[0], kind)
            if hf is None and re.search(r"\d\s*[A-Za-z]", c):
                hf = D._unit_factor(D.norm(c), kind)          # 單位寫在格子裡：0.012kW
            if hf is not None and abs(hf - factor) > 1e-9 * max(1.0, hf) or hf is None and std is not None and factor != std:
                continue                            # 這一欄（或這一格）寫的單位和 AI 說的不同；非慣例單位要看得到
        c = unicodedata.normalize("NFKC", c)
        x = D.number(c)
        cand = [x] + ([D.number(re.sub(r"^\D*2", "", c))] if key == "cspf" and x and x > 10 else [])
        if cid not in taken and any(y is not None and abs(y - v) <= 1e-9 * max(1.0, abs(y)) for y in cand):
            taken.add(cid)
            return True
    return False


def unit_of(unit: str, key: str, header: list[str]) -> tuple[str, float, bool]:
    """（單位名稱, 換算係數, 可否採用）。沒寫單位用慣例；寫了要認得，而且表頭（或格子裡，不含設備編號）看得到。"""
    kind = D.unit_kind(key)
    std = "W" if key == "watt" else "kW" if kind == "kw" else "L/s"
    table = dict(D.UNITS[kind])
    if not unit:
        return std, table[std], True
    f = D._unit_factor(D.norm(unit), kind)
    name = next((n for n, x in D.UNITS[kind] if f is not None and abs(x - f) < 1e-9), None)
    if name is None:
        return std, table[std], False
    if name == std:
        return name, f, True
    for h in header:
        nh = D.norm(h).replace("USRT", "RT")
        if any(re.search(r"(?<![A-Z])" + w + r"(?![A-Z])", nh) for w in UNIT_WORDS[name]) \
                or "/" in nh and D._unit_factor(nh, kind) == f:       # 「風量 m /min」OCR 掉了 ³
            return name, f, True
    return std, table[std], False


@dataclass
class Result:
    found: D.Found
    flagged: int = 0                               # 原表找不到、沒採用的格子數
    warnings: list = field(default_factory=list)


def build(d: dict, src: Src, source: str, image=None, cat: str = "") -> Result:
    """AI 回傳 → Found：照原值組成表格，再用原本的 table_rows 換算單位、判斷機種與備用台數。"""
    from eewh_bers.suite.methods import sanity
    cat = d.get("category") or cat
    if cat not in OUT_KEY:
        raise AIError("AI 判斷這張不是設備表，沒有讀出可填入的資料。")
    keys, units = D.FIELDS[cat], d.get("units") or {}
    warnings, cols, names, bad_unit = [], {}, {}, set()
    picks = {k: D.pick(src.header, k) or (D.pick(src.header, "cop") if k == "cspf" else None) for k in keys}
    for i, k in enumerate(keys, 1):
        if not D.unit_kind(k):
            cols[k] = (i, 1.0)
            continue
        p = D.pick(src.header, k) or (D.pick(src.header, "cop") if k == "cspf" else None)
        if not units.get(k) and p and p[1] is not None and head_unit(D.norm(src.header[p[0]]), D.unit_kind(k)) != "multi":
            # AI 沒寫單位：用這一欄表頭寫的
            units = {**units, k: next((n for n, x in D.UNITS[D.unit_kind(k)] if abs(x - p[1]) < 1e-9), "")}
        names[k], f, ok = unit_of(units.get(k, ""), k, src.header + [c for r in src.rows for c in r if not D.tag_of(c)])
        cols[k] = (i, f)
        if not ok:
            bad_unit.add(k)
            warnings.append(f"「{D.FIELD_NAMES[k]}」AI 說單位是「{units.get(k)}」，原表表頭找不到，這一欄的數值都沒有採用。")
    header = ["設備編號"] + [D.FIELD_NAMES[k] + (f"（{names[k]}）" if k in names else "") for k in keys]
    nokey = "room" if cat == "el_rooms" else "no"
    rows, marks, flagged, ghosts, used = [], {}, 0, 0, set()
    t = D.Table(0, 0, 0, 0, title=src.title, header=header)
    for r in d["rows"]:
        no = r.get("no", "")
        if not no:
            continue
        idx = match_rows(no, src, used, cat)
        ai_no = no
        if idx is not None:                         # 機種、備用台數照原表的編號判斷，不用 AI 加的字
            tc = tag_col(src)
            no = "／".join(src.rows[i][tc] for i in idx)
        cells = [no] + [r.get(k, "") for k in keys]
        out = D.table_rows(D.Table(0, 0, 0, 0, title=src.title, header=header, rows=[(D.tag_of(no), no, cells, (0, 0))]), cat, cols)
        if not out:
            continue
        row, mark, taken = out[0], {}, set()
        if idx is not None and ai_no != no and tagkey(ai_no) == tagkey(no):
            row[nokey] = ai_no                      # 只差 OCR 的 l／1、O／0：顯示 AI 讀的
        if idx is None:
            mark[nokey] = no
            ghosts += 1
            pool = []
        else:
            used.update(idx)
            pool = cell_values(src, idx, _parts(no))
        for i, k in sorted(enumerate(keys, 1), key=lambda x: x[1] == "count"):     # 台數最後核對，不搶數值欄的格子
            ok, raw = OUT_KEY[cat].get(k), cells[i]
            if not ok or not raw:
                continue
            if idx is not None and k not in bad_unit and value_ok(raw, pool, k, taken, cols[k][1] if D.unit_kind(k) else None,
                                                                picks[k], dict(D.UNITS[D.unit_kind(k)]).get("W" if k == "watt" else "kW" if D.unit_kind(k) == "kw" else "L/s") if D.unit_kind(k) else None):
                mark[ok] = None
                continue
            mark[ok] = raw
            cells[i] = ""                          # 表格裡也不留：之後改欄位對應重算時才不會又出現
            row[ok] = ("依 CSPF 判定" if ok == "grade_src" else D._count("", tagkey(no)) if ok in ("count", "n") else None)
            flagged += 1
        marks.update({(len(rows), k): v for k, v in mark.items()})
        rows.append(row)
        t.rows.append((D.tag_of(no), no, cells, (0, 0)))
    if not rows:
        raise AIError("AI 沒有讀出任何設備列。")
    if ghosts:
        warnings.insert(0, f"{ghosts} 列的設備編號在原表找不到、或和其他列重複（可能是 AI 多編或合併的），這幾列不會填入；"
                           "確認原表真的有，改一下編號格就會採用。")
    f = D.Found(source + MARK, t, cat, rows, image, cols, cat, ai=marks)
    real = [x for i, x in enumerate(rows) if not marks.get((i, nokey))]
    return Result(f, flagged, warnings + sanity.check({cat: real}))


# ------------------------------------------------------------------ 自動補空格：規則為主，AI 只補規則沒讀到的格子
NEED = {"c_units": ("count", "cap", "power"), "c_ahu": ("count", "cap", "kw"), "c_fcu": ("count", "cap", "kw"),
        "c_pumps": ("count", "kw"), "c_towers": ("count", "kw"), "i_units": ("count", "kw"), "el_rooms": ("n", "w")}


def needs_help(f: D.Found) -> bool:
    """規則讀出的表有該有的欄位沒讀到，或合理性檢查有警告。整欄都空白時，要表頭有一欄還沒對應、單位又對得上才算
    （全熱交換器本來就沒有冷氣能力，送了也是白等）。"""
    from eewh_bers.suite.methods import sanity
    if f.cat not in NEED or not f.rows:
        return False
    mapped = {c for c, _ in f.cols.values()}
    free = [D.norm(h) for j, h in enumerate(f.table.header) if j not in mapped]
    field_of = {v: k for k, v in OUT_KEY[f.cat].items()}
    for k in NEED[f.cat]:
        blank = [r.get(k) in (None, "") for r in f.rows]
        if not any(blank):
            continue
        kind = D.unit_kind(field_of[k])
        if not all(blank) or not kind or any(head_unit(h, kind) not in (None, "multi") for h in free):
            return True
    return bool(sanity.check({f.cat: f.rows}))


def fill_blanks(f: D.Found, res: Result, keep=()) -> tuple[list, list[str]]:
    """把 AI 讀出、核對過的值填進規則表的空格（f.ai 標藍）；原表找不到的只標紅不填；規則已有的值不動。
    keep：使用者自己改過的格子，就算是空的也不補。回傳（補上的格子 [(列, 欄)], 和規則不同的提醒）。"""
    a = res.found
    if a.cat != f.cat:
        return [], []
    nokey = "room" if f.cat == "el_rooms" else "no"
    seen: dict = {}
    for i, r in enumerate(f.rows):                 # 合併列「SAC-1／DX-1」每一段也能對；編號重複的分不出是哪列，不補
        no = str(r.get(nokey) or "")
        for k in {tagkey(no), *(tagkey(x) for x in no.split("／") if "／" in no)}:
            seen.setdefault(k, []).append(i)
    where = {k: v[0] for k, v in seen.items() if k and len(set(v)) == 1}
    filled, diffs = [], []
    for j, row in enumerate(a.rows):
        i = where.get(tagkey(str(row.get(nokey) or "")))
        if i is None or a.ai.get((j, nokey)):
            continue
        for k in OUT_KEY[f.cat].values():
            if (j, k) not in a.ai or (i, k) in keep or (i, k) in f.ai:
                continue
            mine, mark, v = f.rows[i].get(k), a.ai[(j, k)], row.get(k)
            if mine in (None, ""):
                if mark is None and v not in (None, ""):
                    f.rows[i][k] = v
                    f.ai[(i, k)] = None
                    filled.append((i, k))
                elif mark:
                    f.ai[(i, k)] = mark
            elif mark is None and v not in (None, "") and isinstance(v, (int, float)) and isinstance(mine, (int, float)) \
                    and abs(v - mine) > 0.01 * max(1.0, abs(mine)):
                diffs.append(f"{f.rows[i].get(nokey)} {D.FIELD_NAMES.get(k, k)}：規則讀 {mine:g}，AI 讀 {v:g}")
    return filled, diffs
