"""Table-driven Excel (.xlsx) inspection & smart import engine."""

from __future__ import annotations

from io import BytesIO
from typing import Any, Callable
import openpyxl

from eewh_bers.models import ChillerUnit, FanUnit, IndividualAcUnit, LightingEntry, Project, PumpUnit, SpaceItem, VrfSystem


def _s(v: Any) -> str:
    return str(v or "").strip()


def _f(v: Any, d: float = 0.0) -> float:
    if v is None or v == "":
        return d
    try:
        s = str(v)
        for tok in (",", "m2", "㎡", "kW", "W"):
            s = s.replace(tok, "")
        return float(s.strip())
    except (TypeError, ValueError):
        return d


def _i(v: Any, d: int = 1) -> int:
    return max(0, int(round(_f(v, float(d)))))


_TARGET_KEYWORDS: dict[str, dict[str, list[str]]] = {
    "spaces": {"floor": ["樓層", "floor"], "name": ["空間", "名稱", "房名", "name", "用途"], "areaM2": ["面積", "area", "m2", "㎡"], "count": ["數量", "間數", "count"], "designCoolingLoadKw": ["負荷", "load", "冷房"]},
    "chillers": {"tag": ["編號", "tag", "項次", "設備"], "brandModel": ["型號", "廠牌", "規格", "model"], "chillerType": ["型式", "種類", "type"], "capacityUsrt": ["噸", "usrt", "冷凍", "能力", "容量"], "cop": ["cop", "iplv", "效率"], "inputPowerKw": ["功率", "kw", "耗電"], "units": ["台數", "數量", "qty"]},
    "fans": {"tag": ["編號", "名稱", "設備", "tag"], "airflowCmm": ["風量", "cmm", "cmh"], "staticPressurePa": ["靜壓", "pa"], "motorPowerKw": ["功率", "pfi", "kw", "馬力"], "baselinePowerKw": ["pfci", "基準"], "units": ["台數", "數量"]},
    "pumps": {"tag": ["編號", "名稱", "設備", "tag"], "flowLpm": ["流量", "lpm"], "headM": ["揚程", "head"], "motorPowerKw": ["功率", "ppi", "kw"], "baselinePowerKw": ["ppci", "基準"], "units": ["台數", "數量"]},
    "vrf": {"tag": ["編號", "系統", "tag"], "brandModel": ["型號", "廠牌", "model"], "outdoorCapacityKw": ["外機", "能力", "容量", "kw"], "cspf": ["cspf", "eer", "效率"], "servedAreaM2": ["面積", "area"]},
    "individual": {"tag": ["編號", "項次", "tag"], "brandModel": ["型號", "廠牌", "設備", "model"], "capacityKw": ["能力", "容量", "kw"], "cspf": ["cspf", "eer", "效率"], "inputPowerKw": ["功率", "用電", "耗電"], "efficiencyTier": ["能效", "級", "tier"], "units": ["數量", "台數"], "servedAreaM2": ["面積", "area"]},
    "lighting": {"spaceName": ["空間", "區域", "樓層", "位置"], "fixtureModel": ["燈具", "型號", "規格", "名稱"], "wattsPerUnit": ["瓦", "w", "功率"], "quantity": ["盞", "數量", "qty"], "controlFactor": ["控制", "係數"]},
}


def _guess_target(name: str, headers: list[str]) -> str:
    s = (name + " " + " ".join(headers)).lower()
    for tgt, kws in (("chillers", ("主機", "chiller", "usrt", "cop")), ("fans", ("風機", "ahu", "fcu", "cmm", "pfi")), ("pumps", ("水泵", "pump", "lpm", "ppi")), ("vrf", ("vrf", "多聯")), ("individual", ("個別", "分離", "箱型", "cspf")), ("lighting", ("照明", "燈具", "瓦數", "lpd"))):
        if any(k in s for k in kws):
            return tgt
    return "spaces"


def _suggest_map(target: str, headers: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    used: set[int] = set()
    for field, kws in _TARGET_KEYWORDS.get(target, {}).items():
        for i, h in enumerate(headers):
            if i not in used and any(k in h.lower() for k in kws):
                out[field] = i
                used.add(i)
                break
    return out


def inspect_excel_workbook(file_bytes: bytes, filename: str) -> dict[str, Any]:
    wb = openpyxl.load_workbook(BytesIO(file_bytes), data_only=True, read_only=True)
    sheets = []
    for name in wb.sheetnames:
        ws = wb[name]
        rows = list(ws.iter_rows(max_row=24, max_col=20, values_only=True))
        header_row, headers, best_n = 1, [], 0
        for idx, row in enumerate(rows[:15], start=1):
            vals = [_s(v) for v in row]
            n = sum(1 for v in vals if v)
            if n > best_n and n >= 2:
                best_n, header_row = n, idx
                headers = [v or f"欄{c+1}" for c, v in enumerate(vals)]
        while headers and headers[-1].startswith("欄"):
            headers.pop()
        tgt = _guess_target(name, headers)
        preview = [[_s(r[c]) if c < len(r) else "" for c in range(len(headers))] for r in rows[header_row:header_row + 8] if any(_s(x) for x in r)]
        sheets.append({"sheetName": name, "rowCount": max(0, (ws.max_row or len(rows)) - header_row), "headerRow": header_row, "headers": headers, "suggestedTarget": tgt, "suggestedMapping": _suggest_map(tgt, headers), "previewRows": preview})
    wb.close()
    return {"filename": filename, "sheets": sheets}


def _build_row(target: str, get: Callable[[str], Any], r: int, n: int, sheet: str) -> Any | None:
    if target == "spaces":
        nm, area = _s(get("name")), _f(get("areaM2"))
        return None if (not nm and area <= 0) else SpaceItem(floor=_s(get("floor")) or "1F", name=nm or f"空間 {r}", areaM2=max(0.0, area), count=max(1, _i(get("count"), 1)), designCoolingLoadKw=_f(get("designCoolingLoadKw")) or None, sourceTag=f"excel:{sheet}")
    if target == "chillers":
        usrt, cop = _f(get("capacityUsrt")), _f(get("cop"))
        return None if (usrt <= 0 and cop <= 0) else ChillerUnit(tag=_s(get("tag")) or f"CH-{n+1}", brandModel=_s(get("brandModel")), chillerType=_s(get("chillerType")) or "水冷螺旋", capacityUsrt=usrt, cop=cop or 5.0, inputPowerKw=_f(get("inputPowerKw")), units=max(1, _i(get("units"), 1)))
    if target == "fans":
        kw, cmm = _f(get("motorPowerKw")), _f(get("airflowCmm"))
        return None if (kw <= 0 and cmm <= 0) else FanUnit(tag=_s(get("tag")) or f"FAN-{n+1}", airflowCmm=cmm, staticPressurePa=_f(get("staticPressurePa")), motorPowerKw=kw, baselinePowerKw=_f(get("baselinePowerKw")) or None, units=max(1, _i(get("units"), 1)))
    if target == "pumps":
        kw, lpm = _f(get("motorPowerKw")), _f(get("flowLpm"))
        return None if (kw <= 0 and lpm <= 0) else PumpUnit(tag=_s(get("tag")) or f"PMP-{n+1}", flowLpm=lpm, headM=_f(get("headM")), motorPowerKw=kw, baselinePowerKw=_f(get("baselinePowerKw")) or None, units=max(1, _i(get("units"), 1)))
    if target == "vrf":
        kw = _f(get("outdoorCapacityKw"))
        return None if kw <= 0 else VrfSystem(tag=_s(get("tag")) or f"VRF-{n+1}", brandModel=_s(get("brandModel")), outdoorCapacityKw=kw, cspf=_f(get("cspf"), 4.8) or 4.8, servedAreaM2=_f(get("servedAreaM2")))
    if target == "individual":
        m, kw, pwr = _s(get("brandModel")), _f(get("capacityKw")), _f(get("inputPowerKw"))
        if not m and kw <= 0 and pwr <= 0:
            return None
        return IndividualAcUnit(tag=_s(get("tag")) or f"AC-{n+1}", brandModel=m, capacityKw=kw or round(pwr * 3.5, 2), cspf=_f(get("cspf"), 5.0) or 5.0, inputPowerKw=pwr, efficiencyTier=min(5, max(1, _i(get("efficiencyTier"), 1))), units=max(1, _i(get("units"), 1)), servedAreaM2=_f(get("servedAreaM2")))  # type: ignore[arg-type]
    if target == "lighting":
        m, w = _s(get("fixtureModel")), _f(get("wattsPerUnit"))
        return None if (not m and w <= 0) else LightingEntry(spaceName=_s(get("spaceName")), fixtureModel=m or "匯入燈具", wattsPerUnit=w, quantity=max(1, _i(get("quantity"), 1)), controlFactor=min(1.0, max(0.5, _f(get("controlFactor"), 1.0) or 1.0)))
    return None


def import_excel_sheet(project: Project, *, scenario_id: str, file_bytes: bytes, sheet_name: str, target: str, header_row: int, column_map: dict[str, int], mode: str = "append") -> tuple[Project, dict[str, Any]]:
    wb = openpyxl.load_workbook(BytesIO(file_bytes), data_only=True, read_only=True)
    if sheet_name not in wb.sheetnames:
        wb.close()
        raise ValueError(f"找不到工作表：{sheet_name}")
    ws = wb[sheet_name]

    scn_idx = next((i for i, s in enumerate(project.scenarios) if s.id == scenario_id), 0)
    scn = project.scenarios[scn_idx].model_copy(deep=True)
    spaces = list(project.spaces)
    buckets: dict[str, list[Any]] = {"spaces": spaces, "chillers": scn.hvac.chillers, "fans": scn.hvac.fans, "pumps": scn.hvac.pumps, "vrf": scn.hvac.vrfSystems, "individual": scn.hvac.individualUnits, "lighting": scn.lighting}
    dest = buckets[target]
    if mode == "replace":
        dest.clear()

    imported = skipped = 0
    valid_cols = [c for c in column_map.values() if c is not None and c >= 0]
    for r, row in enumerate(ws.iter_rows(min_row=header_row + 1, values_only=True), start=header_row + 1):
        vals = [row[c] if c < len(row) else None for c in valid_cols]
        if not any(_s(v) for v in vals):
            continue
        first_txt = _s(vals[0]).lower() if vals else ""
        if any(k in first_txt for k in ("小計", "總計", "合計", "total", "subtotal")):
            skipped += 1
            continue
        item = _build_row(target, lambda k: row[column_map[k]] if (k in column_map and 0 <= column_map[k] < len(row)) else None, r, imported, sheet_name)
        if item is None:
            skipped += 1
        else:
            dest.append(item)
            imported += 1

    wb.close()
    scn.stale = True
    scenarios = list(project.scenarios)
    scenarios[scn_idx] = scn
    return project.model_copy(update={"spaces": spaces, "scenarios": scenarios}), {"sheetName": sheet_name, "target": target, "importedCount": imported, "skippedCount": skipped, "warnings": []}
