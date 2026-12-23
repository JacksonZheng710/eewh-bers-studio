"""輸入值合理性檢查：找出常見的單位或打字錯誤（RT 當 kW、W 當 kW、面積對不上、編號重複），只提醒不擋計算。"""
from __future__ import annotations

import re
import unicodedata

from eewh_bers.suite.data import bers2024_app2 as A

TABLES = {"c_units": "主機", "i_units": "個別空調", "c_ahu": "空調箱", "c_fcu": "冰水送風機", "c_pumps": "水泵",
          "c_towers": "冷卻水塔", "el_rooms": "照明"}
# 耗電 kW 超過這個值，多半是把 W 填進 kW 欄
KW_MAX = {"c_ahu": 200, "c_fcu": 10, "c_pumps": 300, "c_towers": 100}


def _f(x):
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


def _name(r, i):
    return r.get("no") or r.get("room") or f"第 {i + 1} 列"


def check(v: dict, fields=None) -> list[str]:
    """fields：方法的欄位規格，有給就略過目前隱藏的表格（例如取消勾選中央空調後留下的舊資料）。"""
    from eewh_bers.suite.methods.core import visible
    hidden = {f.key for f in fields or [] if not visible(f, v)}
    out = []
    total = _f(v.get("af")) if "af" not in hidden else 0.0      # afu 只算地上，照明表常含地下空間，不比
    for key, rows in v.items():
        if not isinstance(rows, list) or key in hidden:
            continue
        base = next((t for t in TABLES if key.endswith(t)), None)
        if base is None or not re.fullmatch(r"(?:[a-z]\d?_)?", key[:-len(base)]):     # 前綴：a_、b_、p1_…
            continue
        what = TABLES[base]
        seen = {}
        for i, r in enumerate(rows):
            if not isinstance(r, dict):
                continue
            no = str(r.get("no") or "").strip()
            if no:                                  # 同編號分列（CSPF、年份不同）是正常的，整列一樣才像重複貼上
                k = (no, tuple(sorted((a, str(b)) for a, b in r.items())))
                seen[k] = seen.get(k, 0) + 1
            n = _name(r, i)
            if base == "c_units":
                cap, power, cspf = _f(r.get("cap")), _f(r.get("power")), _f(r.get("cspf"))
                vrf = str(r.get("kind", "")).startswith("VRF")
                if cap and power and not vrf and not str(r.get("kind", "")).startswith("吸收"):     # 吸收式 COP 約 0.7～1.4
                    cop = cap / power
                    if not 2 <= cop <= 9:
                        out.append(f"{what} {n}：製冷容量 ÷ 耗電 = {cop:.2f}，不在常見範圍（2～9），請確認單位"
                                   f"（容量要用 kW，1 RT = 3.517 kW）。")
                    elif cspf and abs(cop - cspf) > 0.15 * cspf:
                        out.append(f"{what} {n}：設備表 COP {cspf:g} 和 製冷容量 ÷ 耗電 = {cop:.2f} 差很多"
                                   "（填的若是 IPLV 可不理），冰水主機的計算採後者，請確認容量或耗電。")
                if vrf and cspf and not 2.5 <= cspf <= 10:
                    out.append(f"{what} {n}：CSPF {cspf:g} 不在常見範圍（2.5～10），請確認。")
                if int(_f(r.get("backup"))) > int(_f(r.get("count"))):
                    out.append(f"{what} {n}：備用台數大於台數。")
            elif base == "i_units":
                cspf, kw = _f(r.get("cspf")), _f(r.get("kw"))
                if cspf and not 2.5 <= cspf <= 10:
                    out.append(f"{what} {n}：CSPF {cspf:g} 不在常見範圍（2.5～10），請確認。")
                if kw > 100:
                    out.append(f"{what} {n}：冷氣能力 {kw:g} kW 偏大，是否把 W 填進 kW 欄？")
            elif base == "el_rooms":
                area, cnt, w = _f(r.get("area")), _f(r.get("n")), _f(r.get("w"))
                if w > 1000:
                    out.append(f"{what} {n}：每盞 {w:g} W 偏大，請確認是每盞瓦數。")
                elif area and cnt and w:
                    lpd = cnt * w / area
                    std = _f(r.get("lpd")) or (A.LPD.get(r.get("space"), (0,))[0])
                    if lpd > (max(3 * std, 30) if std else 40):
                        out.append(f"{what} {n}：照明功率密度 {lpd:.1f} W/m² 偏高，請確認燈具數、瓦數或面積。")
            elif base in KW_MAX and _f(r.get("kw")) > KW_MAX[base]:
                out.append(f"{what} {n}：耗電 {_f(r.get('kw')):g} kW 偏大，是否把 W 填進 kW 欄？")
        dup = [k[0] for k, c in seen.items() if c > 1]
        if dup:
            out.append(f"{what}表有內容完全相同的列：{'、'.join(dup[:5])}{'…' if len(dup) > 5 else ''}，是否重複貼上？")
    if total:
        for key, label in (("el_rooms", "照明空間面積合計"), ("ezones", "耗能分區面積合計")):
            if key in hidden:
                continue
            areas = {}                              # 同名空間分列填不同燈具時，面積只算一次（計算也只取第一列）
            for i, r in enumerate(v.get(key) or []):
                if isinstance(r, dict) and _f(r.get("area")):
                    areas.setdefault(r.get("room") or i, _f(r.get("area")))
            s = sum(areas.values())
            if s > total * 1.02:
                out.append(f"{label} {s:g} m² 大於總樓地板面積 {total:g} m²，請確認。")
        if "c_area" not in hidden and _f(v.get("c_area")) > total * 1.02:
            out.append(f"中央空調服務面積 {_f(v.get('c_area')):g} m² 大於總樓地板面積 {total:g} m²，請確認。")
    return out


# 審查：設備列一定要有的數值（VRF 主機看 CSPF，其他主機看容量與耗電）
REQ = {"c_units": ("cap", "power"), "i_units": ("kw", "cspf"), "el_rooms": ("area", "n", "w"),
       "c_ahu": ("kw",), "c_fcu": ("kw",), "c_pumps": ("kw",), "c_towers": ("kw",),
       "c_ch": ("rt", "kw"), "lamps": ("n", "w")}
TABLES_ALL = {**TABLES, "c_ch": "冰水主機", "lamps": "燈具"}


def _plain(s):
    return re.sub(r"<[^>]+>", "", str(s))


def _blank(r, cols):
    return all(r.get(c.key) in (None, "", 0, c.default) for c in cols if c.kind not in ("choice", "bool"))


def missing(v: dict, fields) -> list[tuple[str, str, bool]]:
    """審查用：目前顯示的欄位還是 0、表格沒有資料、設備列缺主要數值。選填（收合）卡片不列。
    回傳 [(欄位 key, 說明, 確定缺)]：設備列缺數值是確定缺；欄位為 0、表格空白可能是本案沒有，只列出供核對。"""
    from eewh_bers.suite.methods.core import visible
    out, head, skip = [], "基本資料", False
    for f in fields:
        if f.kind == "header":
            head, skip = _plain(f.label), f.fold or not visible(f, v)
            continue
        if skip or f.optional or not visible(f, v):
            continue
        x, lab = v.get(f.key), _plain(f.label)
        if f.kind in ("float", "int") and not _f(x):
            if not re.search(r"免評估|備載", lab):          # 這兩種通常本來就是 0
                out.append((f.key, f"{head}：{lab}", False))
        elif f.kind == "table":
            cols = f.options or []
            rows = [(i, r) for i, r in enumerate(x or []) if isinstance(r, dict) and not _blank(r, cols)]
            if not rows:
                out.append((f.key, f"{head}：{lab}", False))
                continue
            base = next((t for t in REQ if f.key.endswith(t) and re.fullmatch(r"(?:[a-z]\d?_)?", f.key[:-len(t)])), None)
            if not base:
                continue
            names = {c.key: _plain(c.label) for c in cols}
            for i, r in rows:
                need = REQ[base]
                if base == "c_units" and str(r.get("kind", "")).startswith("VRF"):
                    need = ("cspf",)
                lack = [names.get(c, c) for c in need if c in names and not _f(r.get(c))]
                if base == "i_units" and not str(r.get("grade_src") or "依").startswith("依"):     # 直接選等級：有能力或面積就好
                    lack = [] if _f(r.get("kw")) or _f(r.get("area")) else ["冷氣能力或服務面積"]
                if lack:
                    no = str(r.get("no") or r.get("room") or r.get("name") or "").strip()
                    out.append((f.key, f"{head}：第 {i + 1} 列" + (f"（{no}）" if no else "") + f" 缺 {'、'.join(lack)}", True))
    return out


CN = str.maketrans("一二三四五六七", "1234567")


def _num(s):
    m = re.search(r"-?(?:\d+(?:\.\d+)?|\.\d+)", re.sub(r"[,\s]", "", str(s)))
    return m.group() if m else None


def _norm(s):
    return unicodedata.normalize("NFKC", str(s or "")).replace("−", "-").strip()


def compare(items, declared: dict) -> list[tuple[str, str, str]]:
    """申請書數值和軟體計算比對，回傳不符的 [(項目, 申請書, 軟體)]。
    數字依兩邊寫到的位數比（申請書寫 52.3、軟體 52.31，容許 ±0.055），文字（等級）去掉「第」「級」和空白後比。"""
    out = []
    for label, calc in items:
        raw = str(declared.get(label) or "").strip()
        d = _norm(raw)                                          # 全形數字、Unicode 減號
        if not d:
            continue
        a, b = _num(d), _num(calc)
        if a is not None and b is not None and "等級" not in label and not re.search(r"\d\s*\+", d + str(calc)):
            dec = lambda t: len(t.split(".")[1]) if "." in t else 0      # noqa: E731
            # 兩邊各自四捨五入的誤差；軟體值是整數（台數、等級）就不放寬
            tol = 0.5 * 10 ** -dec(a) + (0.5 * 10 ** -dec(b) if dec(b) else 0) + 1e-9
            if abs(float(a) - float(b)) > tol:
                out.append((label, raw, str(calc)))
        elif re.sub(r"[\s第級]", "", d.translate(CN)) != re.sub(r"[\s第級]", "", _norm(calc)):
            out.append((label, raw, str(calc)))
    return out
