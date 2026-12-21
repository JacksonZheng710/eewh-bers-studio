"""100% Offline Local Drawing Reader (PDF & DXF) for HVAC & Lighting Equipment Schedules.

Extracts candidate Chiller, Fan/AHU, Pump, VRF, Individual AC, and Lighting entries from
engineering PDFs (via pypdf / PyMuPDF) and ASCII DXF drawings (pure Python, zero external deps).
Never sends any drawing or user data over the network.
"""
from __future__ import annotations

from io import BytesIO
import re
from typing import Any


def _extract_pdf_lines(file_bytes: bytes) -> list[tuple[str, str]]:
    """Return list of (page_label, line_text) from a PDF using pypdf or fitz."""
    lines: list[tuple[str, str]] = []
    try:
        import fitz  # type: ignore

        doc = fitz.open(stream=file_bytes, filetype="pdf")
        for idx, page in enumerate(doc, start=1):
            text = page.get_text("text") or ""
            for raw in text.splitlines():
                s = raw.strip()
                if s:
                    lines.append((f"P.{idx}", s))
        doc.close()
        return lines
    except Exception:
        pass
    try:
        from pypdf import PdfReader  # type: ignore

        reader = PdfReader(BytesIO(file_bytes))
        for idx, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            for raw in text.splitlines():
                s = raw.strip()
                if s:
                    lines.append((f"P.{idx}", s))
        return lines
    except Exception as exc:
        raise ValueError(f"無法解析 PDF 圖說文字（請確認非純掃描影像 PDF）：{exc}") from exc


def _extract_dxf_lines(file_bytes: bytes) -> list[tuple[str, str]]:
    """Pure-Python ASCII DXF parser reading TEXT & MTEXT entities (group codes 1 & 3, layer 8)."""
    try:
        text = file_bytes.decode("utf-8", errors="ignore")
    except Exception:
        text = file_bytes.decode("big5", errors="ignore")
    raw_lines = [l.strip() for l in text.splitlines()]
    out: list[tuple[str, str]] = []
    i = 0
    n = len(raw_lines)
    in_text_entity = False
    layer = "0"
    buf_text: list[str] = []

    while i + 1 < n:
        code = raw_lines[i]
        val = raw_lines[i + 1]
        i += 2
        if code == "0":
            if in_text_entity and buf_text:
                joined = "".join(buf_text)
                # Strip DXF MTEXT formatting codes like {\f...; ...} or \P
                joined = re.sub(r"\\P", " ", joined)
                joined = re.sub(r"\\[A-Za-z][^;]*;", "", joined)
                joined = joined.replace("{", "").replace("}", "").strip()
                if joined:
                    out.append((f"圖層:{layer}", joined))
            in_text_entity = val in ("TEXT", "MTEXT", "ATTRIB")
            layer = "0"
            buf_text = []
        elif in_text_entity:
            if code == "8":
                layer = val or "0"
            elif code in ("1", "3"):
                buf_text.append(val)
    if in_text_entity and buf_text:
        joined = re.sub(r"\\P", " ", "".join(buf_text)).strip()
        if joined:
            out.append((f"圖層:{layer}", joined))
    return out


def _first_float(pattern: str, text: str) -> float | None:
    m = re.search(pattern, text, flags=re.IGNORECASE)
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", ""))
    except Exception:
        return None


def inspect_drawing_bytes(file_bytes: bytes, filename: str) -> dict[str, Any]:
    """Parse PDF or DXF drawing text and extract candidate HVAC/Lighting schedule items."""
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if ext == "pdf":
        source_lines = _extract_pdf_lines(file_bytes)
    elif ext == "dxf":
        source_lines = _extract_dxf_lines(file_bytes)
    elif ext == "dwg":
        raise ValueError("DWG 為 AutoCAD 專有二進位格式，請先於 AutoCAD「另存為 DXF」或「列印為文字型 PDF」後再匯入讀取。")
    else:
        raise ValueError(f"不支援的圖說格式：.{ext}（請上傳 .pdf 或 .dxf 檔）")

    candidates: list[dict[str, Any]] = []
    seen_raw: set[str] = set()

    for loc, line in source_lines:
        if len(line) < 4 or line in seen_raw:
            continue
        up = line.upper()

        # 1. Chiller candidate
        usrt = _first_float(r"(\d+(?:\.\d+)?)\s*(?:USRT|RT)\b", line)
        cop = _first_float(r"COP\s*[:=＝]?\s*(\d+(?:\.\d+)?)", line)
        kw = _first_float(r"(\d+(?:\.\d+)?)\s*kW\b", line)
        if usrt is not None and (any(k in up for k in ("CH", "CHILLER", "冰水主機", "離心", "螺旋", "主機")) or cop is not None):
            tag_m = re.search(r"\b(CH[-\w]*)\b", line, re.I)
            candidates.append({
                "id": f"drw_{len(candidates) + 1}",
                "location": loc,
                "target": "chillers",
                "targetLabel": "2.1 冰水主機",
                "rawText": line[:160],
                "fields": {
                    "tag": tag_m.group(1) if tag_m else f"CH-{len(candidates) + 1}",
                    "brandModel": "",
                    "chillerType": "水冷離心" if "離心" in line else ("氣冷螺旋" if "氣冷" in line else "水冷變頻螺旋"),
                    "capacityUsrt": usrt,
                    "cop": cop or 5.5,
                    "inputPowerKw": kw or round(usrt * 3.516 / (cop or 5.5), 2),
                    "units": int(_first_float(r"(\d+)\s*(?:台|組|SET|EA)", line) or 1),
                },
            })
            seen_raw.add(line)
            continue

        # 2. VRF candidate
        cspf = _first_float(r"CSPF\s*[:=＝]?\s*(\d+(?:\.\d+)?)", line)
        if any(k in up for k in ("VRF", "VRV", "OU-", "OU1", "OU2", "多聯式")) and (kw is not None or cspf is not None):
            tag_m = re.search(r"\b((?:VRF|VRV|OU)[-\w]*)\b", line, re.I)
            candidates.append({
                "id": f"drw_{len(candidates) + 1}",
                "location": loc,
                "target": "vrf",
                "targetLabel": "VRF 多聯式",
                "rawText": line[:160],
                "fields": {
                    "tag": tag_m.group(1) if tag_m else f"VRF-{len(candidates) + 1}",
                    "outdoorCapacityKw": kw or 28.0,
                    "indoorTotalCapacityKw": kw or 28.0,
                    "cspf": cspf or 5.2,
                    "servedAreaM2": _first_float(r"(\d+(?:\.\d+)?)\s*(?:m2|㎡)", line) or 180.0,
                },
            })
            seen_raw.add(line)
            continue

        # 3. Fan / AHU / PAU / FCU / ERV candidate
        cmm = _first_float(r"(\d+(?:\.\d+)?)\s*CMM\b", line)
        cmh = _first_float(r"(\d+(?:\.\d+)?)\s*CMH\b", line)
        pa = _first_float(r"(\d+(?:\.\d+)?)\s*Pa\b", line)
        if (cmm is not None or cmh is not None) and any(k in up for k in ("AHU", "FCU", "PAU", "PAH", "MAU", "ERV", "HRV", "空調箱", "送風機", "全熱")):
            tag_m = re.search(r"\b((?:AHU|FCU|PAU|PAH|MAU|ERV|HRV|AH)[-\w]*)\b", line, re.I)
            sys_t = "FCU" if "FCU" in up else ("PAU" if any(x in up for x in ("PAU", "PAH", "MAU")) else ("ERV" if any(x in up for x in ("ERV", "HRV", "全熱")) else "AHU"))
            candidates.append({
                "id": f"drw_{len(candidates) + 1}",
                "location": loc,
                "target": "fans",
                "targetLabel": "2.2 送風機",
                "rawText": line[:160],
                "fields": {
                    "tag": tag_m.group(1) if tag_m else f"{sys_t}-{len(candidates) + 1}",
                    "systemType": sys_t,
                    "airflowCmm": round(cmm if cmm is not None else (cmh or 0.0) / 60.0, 2),
                    "staticPressurePa": pa or 350.0,
                    "motorPowerKw": kw or 2.2,
                    "units": int(_first_float(r"(\d+)\s*(?:台|組|SET|EA)", line) or 1),
                },
            })
            seen_raw.add(line)
            continue

        # 4. Pump candidate
        lpm = _first_float(r"(\d+(?:\.\d+)?)\s*LPM\b", line)
        head = _first_float(r"(\d+(?:\.\d+)?)\s*(?:mH2O|m\b|公尺)", line)
        if any(k in up for k in ("CHP", "CWP", "PUMP", "冰水泵", "冷卻水泵", "水泵")) and (lpm is not None or kw is not None):
            tag_m = re.search(r"\b((?:CHP|CWP|WP|P)[-\w]*)\b", line, re.I)
            role = "condenser" if ("CWP" in up or "冷卻" in line) else "chilled"
            candidates.append({
                "id": f"drw_{len(candidates) + 1}",
                "location": loc,
                "target": "pumps",
                "targetLabel": "2.3 水泵",
                "rawText": line[:160],
                "fields": {
                    "tag": tag_m.group(1) if tag_m else f"{'CWP' if role == 'condenser' else 'CHP'}-{len(candidates) + 1}",
                    "pumpRole": role,
                    "flowLpm": lpm or 500.0,
                    "headM": head or 20.0,
                    "motorPowerKw": kw or 5.5,
                    "units": int(_first_float(r"(\d+)\s*(?:台|組|SET|EA)", line) or 1),
                },
            })
            seen_raw.add(line)
            continue

        # 5. Lighting candidate
        watts = _first_float(r"(\d+(?:\.\d+)?)\s*W\b", line)
        if watts is not None and watts <= 300 and any(k in up for k in ("LED", "平板燈", "嵌燈", "燈具", "T-BAR", "輕鋼架", "格柵燈")):
            qty = int(_first_float(r"(\d+)\s*(?:盞|組|具|PCS|EA)", line) or 10)
            candidates.append({
                "id": f"drw_{len(candidates) + 1}",
                "location": loc,
                "target": "lighting",
                "targetLabel": "04 照明燈具",
                "rawText": line[:160],
                "fields": {
                    "spaceName": "圖說匯入空間",
                    "fixtureModel": line[:40],
                    "wattsPerUnit": watts,
                    "quantity": qty,
                    "controlFactor": 1.0,
                },
            })
            seen_raw.add(line)

    return {
        "filename": filename,
        "format": ext.upper(),
        "totalTextLines": len(source_lines),
        "candidates": candidates[:200],
    }
