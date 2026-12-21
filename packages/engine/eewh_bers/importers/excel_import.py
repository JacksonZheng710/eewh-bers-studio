"""Excel (.xlsx) direct inspection & smart import engine.

Supports:
1. Inspecting any workbook to list sheets, preview rows, and auto-detect target entity type
   (spaces / chillers / fans / pumps / vrf / individual / lighting) + column mapping.
2. Importing mapped rows into a project/scenario with unit normalization and non-destructive warnings.
"""

from __future__ import annotations

from io import BytesIO
from typing import Any
import openpyxl

from eewh_bers.models import (
    ChillerUnit,
    FanUnit,
    IndividualAcUnit,
    LightingEntry,
    Project,
    PumpUnit,
    SpaceItem,
    VrfSystem,
)


def _norm(val: Any) -> str:
    return str(val or "").strip()


def _float(val: Any, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    try:
        s = str(val).replace(",", "").replace("m2", "").replace("㎡", "").replace("kW", "").replace("W", "").strip()
        return float(s)
    except (TypeError, ValueError):
        return default


def _int(val: Any, default: int = 1) -> int:
    return max(0, int(round(_float(val, float(default)))))


def _guess_sheet_target(sheet_name: str, headers: list[str]) -> str:
    s = (sheet_name + " " + " ".join(headers)).lower()
    if "主機" in s or "chiller" in s or "usrt" in s or "cop" in s:
        return "chillers"
    if "風機" in s or "ahu" in s or "fcu" in s or "cmm" in s or "pfi" in s:
        return "fans"
    if "水泵" in s or "pump" in s or "lpm" in s or "ppi" in s:
        return "pumps"
    if "vrf" in s or "多聯" in s:
        return "vrf"
    if "個別" in s or "分離" in s or "箱型" in s or "cspf" in s:
        return "individual"
    if "照明" in s or "燈具" in s or "瓦數" in s or "lpd" in s:
        return "lighting"
    return "spaces"


def _find_header_row(ws: Any, max_scan: int = 15) -> tuple[int, list[str]]:
    best_row = 1
    best_headers: list[str] = []
    best_non_empty = 0
    for r in range(1, min(ws.max_row + 1, max_scan + 1)):
        row_vals = [_norm(ws.cell(r, c).value) for c in range(1, min(ws.max_column + 1, 20))]
        non_empty = sum(1 for v in row_vals if v)
        if non_empty > best_non_empty and non_empty >= 2:
            best_non_empty = non_empty
            best_row = r
            best_headers = [v or f"欄{idx+1}" for idx, v in enumerate(row_vals)]
    # Trim trailing empty columns
    while best_headers and best_headers[-1].startswith("欄"):
        best_headers.pop()
    return best_row, best_headers


def _suggest_column_map(target: str, headers: list[str]) -> dict[str, int]:
    """Auto-match header keywords to field indices."""
    patterns: dict[str, dict[str, list[str]]] = {
        "spaces": {
            "floor": ["樓層", "floor"],
            "name": ["空間", "名稱", "房名", "name", "用途"],
            "areaM2": ["面積", "area", "m2", "㎡"],
            "count": ["數量", "間數", "count"],
            "designCoolingLoadKw": ["負荷", "load", "冷房"],
        },
        "chillers": {
            "tag": ["編號", "tag", "項次", "設備"],
            "brandModel": ["型號", "廠牌", "規格", "model"],
            "chillerType": ["型式", "種類", "type"],
            "capacityUsrt": ["噸", "usrt", "冷凍", "能力", "容量"],
            "cop": ["cop", "iplv", "效率"],
            "inputPowerKw": ["功率", "kw", "耗電"],
            "units": ["台數", "數量", "qty"],
        },
        "fans": {
            "tag": ["編號", "名稱", "設備", "tag"],
            "airflowCmm": ["風量", "cmm", "cmh"],
            "staticPressurePa": ["靜壓", "pa"],
            "motorPowerKw": ["功率", "pfi", "kw", "馬力"],
            "baselinePowerKw": ["pfci", "基準"],
            "units": ["台數", "數量"],
        },
        "pumps": {
            "tag": ["編號", "名稱", "設備", "tag"],
            "flowLpm": ["流量", "lpm"],
            "headM": ["揚程", "head"],
            "motorPowerKw": ["功率", "ppi", "kw"],
            "baselinePowerKw": ["ppci", "基準"],
            "units": ["台數", "數量"],
        },
        "vrf": {
            "tag": ["編號", "系統", "tag"],
            "brandModel": ["型號", "廠牌", "model"],
            "outdoorCapacityKw": ["外機", "能力", "容量", "kw"],
            "cspf": ["cspf", "eer", "效率"],
            "servedAreaM2": ["面積", "area"],
        },
        "individual": {
            "tag": ["編號", "項次", "tag"],
            "brandModel": ["型號", "廠牌", "設備", "model"],
            "capacityKw": ["能力", "容量", "kw"],
            "cspf": ["cspf", "eer", "效率"],
            "inputPowerKw": ["功率", "用電", "耗電"],
            "efficiencyTier": ["能效", "級", "tier"],
            "units": ["數量", "台數"],
            "servedAreaM2": ["面積", "area"],
        },
        "lighting": {
            "spaceName": ["空間", "區域", "樓層", "位置"],
            "fixtureModel": ["燈具", "型號", "規格", "名稱"],
            "wattsPerUnit": ["瓦", "w", "功率"],
            "quantity": ["盞", "數量", "qty"],
            "controlFactor": ["控制", "係數"],
        },
    }
    mapping: dict[str, int] = {}
    used: set[int] = set()
    for field_name, kws in patterns.get(target, {}).items():
        for idx, h in enumerate(headers):
            if idx in used:
                continue
            hl = h.lower()
            if any(kw in hl for kw in kws):
                mapping[field_name] = idx
                used.add(idx)
                break
    return mapping


def inspect_excel_workbook(file_bytes: bytes, filename: str) -> dict[str, Any]:
    wb = openpyxl.load_workbook(BytesIO(file_bytes), data_only=True)
    sheets_info: list[dict[str, Any]] = []
    for name in wb.sheetnames:
        ws = wb[name]
        header_row, headers = _find_header_row(ws)
        target = _guess_sheet_target(name, headers)
        suggested_map = _suggest_column_map(target, headers)
        preview_rows: list[list[str]] = []
        for r in range(header_row + 1, min(ws.max_row + 1, header_row + 9)):
            vals = [_norm(ws.cell(r, c + 1).value) for c in range(len(headers))]
            if any(vals):
                preview_rows.append(vals)
        sheets_info.append(
            {
                "sheetName": name,
                "rowCount": max(0, ws.max_row - header_row),
                "headerRow": header_row,
                "headers": headers,
                "suggestedTarget": target,
                "suggestedMapping": suggested_map,
                "previewRows": preview_rows,
            }
        )
    wb.close()
    return {"filename": filename, "sheets": sheets_info}


def import_excel_sheet(
    project: Project,
    *,
    scenario_id: str,
    file_bytes: bytes,
    sheet_name: str,
    target: str,
    header_row: int,
    column_map: dict[str, int],
    mode: str = "append",
) -> tuple[Project, dict[str, Any]]:
    wb = openpyxl.load_workbook(BytesIO(file_bytes), data_only=True)
    if sheet_name not in wb.sheetnames:
        wb.close()
        raise ValueError(f"找不到工作表：{sheet_name}")
    ws = wb[sheet_name]

    def cell(r: int, field_name: str) -> Any:
        col_idx = column_map.get(field_name)
        if col_idx is None or col_idx < 0:
            return None
        return ws.cell(r, col_idx + 1).value

    warnings: list[str] = []
    imported = 0
    skipped = 0

    scn_idx = next((i for i, s in enumerate(project.scenarios) if s.id == scenario_id), 0)
    scn = project.scenarios[scn_idx].model_copy(deep=True)
    new_spaces = list(project.spaces)

    if mode == "replace":
        if target == "spaces":
            new_spaces = []
        elif target == "chillers":
            scn.hvac.chillers = []
        elif target == "fans":
            scn.hvac.fans = []
        elif target == "pumps":
            scn.hvac.pumps = []
        elif target == "vrf":
            scn.hvac.vrfSystems = []
        elif target == "individual":
            scn.hvac.individualUnits = []
        elif target == "lighting":
            scn.lighting = []

    for r in range(header_row + 1, ws.max_row + 1):
        row_values = [ws.cell(r, c + 1).value for c in column_map.values() if c is not None and c >= 0]
        if not any(_norm(v) for v in row_values):
            continue
        # Skip obvious subtotal/total rows
        first_txt = _norm(row_values[0]) if row_values else ""
        if any(k in first_txt for k in ("小計", "總計", "合計", "total", "subtotal")):
            skipped += 1
            continue

        if target == "spaces":
            name = _norm(cell(r, "name"))
            area = _float(cell(r, "areaM2"), 0.0)
            if not name and area <= 0:
                skipped += 1
                continue
            new_spaces.append(
                SpaceItem(
                    floor=_norm(cell(r, "floor")) or "1F",
                    name=name or f"空間 {r}",
                    areaM2=max(0.0, area),
                    count=max(1, _int(cell(r, "count"), 1)),
                    designCoolingLoadKw=_float(cell(r, "designCoolingLoadKw"), 0.0) or None,
                    sourceTag=f"excel:{sheet_name}",
                )
            )
            imported += 1

        elif target == "chillers":
            tag = _norm(cell(r, "tag")) or f"CH-{imported+1}"
            usrt = _float(cell(r, "capacityUsrt"), 0.0)
            cop = _float(cell(r, "cop"), 0.0)
            if usrt <= 0 and cop <= 0:
                skipped += 1
                continue
            scn.hvac.chillers.append(
                ChillerUnit(
                    tag=tag,
                    brandModel=_norm(cell(r, "brandModel")),
                    chillerType=_norm(cell(r, "chillerType")) or "水冷螺旋",
                    capacityUsrt=usrt,
                    cop=cop if cop > 0 else 5.0,
                    inputPowerKw=_float(cell(r, "inputPowerKw"), 0.0),
                    units=max(1, _int(cell(r, "units"), 1)),
                )
            )
            imported += 1

        elif target == "fans":
            tag = _norm(cell(r, "tag")) or f"FAN-{imported+1}"
            kw = _float(cell(r, "motorPowerKw"), 0.0)
            cmm = _float(cell(r, "airflowCmm"), 0.0)
            if kw <= 0 and cmm <= 0:
                skipped += 1
                continue
            scn.hvac.fans.append(
                FanUnit(
                    tag=tag,
                    airflowCmm=cmm,
                    staticPressurePa=_float(cell(r, "staticPressurePa"), 0.0),
                    motorPowerKw=kw,
                    baselinePowerKw=_float(cell(r, "baselinePowerKw"), 0.0) or None,
                    units=max(1, _int(cell(r, "units"), 1)),
                )
            )
            imported += 1

        elif target == "pumps":
            tag = _norm(cell(r, "tag")) or f"PMP-{imported+1}"
            kw = _float(cell(r, "motorPowerKw"), 0.0)
            lpm = _float(cell(r, "flowLpm"), 0.0)
            if kw <= 0 and lpm <= 0:
                skipped += 1
                continue
            scn.hvac.pumps.append(
                PumpUnit(
                    tag=tag,
                    flowLpm=lpm,
                    headM=_float(cell(r, "headM"), 0.0),
                    motorPowerKw=kw,
                    baselinePowerKw=_float(cell(r, "baselinePowerKw"), 0.0) or None,
                    units=max(1, _int(cell(r, "units"), 1)),
                )
            )
            imported += 1

        elif target == "vrf":
            tag = _norm(cell(r, "tag")) or f"VRF-{imported+1}"
            kw = _float(cell(r, "outdoorCapacityKw"), 0.0)
            if kw <= 0:
                skipped += 1
                continue
            scn.hvac.vrfSystems.append(
                VrfSystem(
                    tag=tag,
                    brandModel=_norm(cell(r, "brandModel")),
                    outdoorCapacityKw=kw,
                    cspf=_float(cell(r, "cspf"), 4.8) or 4.8,
                    servedAreaM2=_float(cell(r, "servedAreaM2"), 0.0),
                )
            )
            imported += 1

        elif target == "individual":
            tag = _norm(cell(r, "tag")) or f"AC-{imported+1}"
            model = _norm(cell(r, "brandModel"))
            kw = _float(cell(r, "capacityKw"), 0.0)
            pwr = _float(cell(r, "inputPowerKw"), 0.0)
            if not model and kw <= 0 and pwr <= 0:
                skipped += 1
                continue
            tier_raw = _int(cell(r, "efficiencyTier"), 1)
            tier = min(5, max(1, tier_raw))
            scn.hvac.individualUnits.append(
                IndividualAcUnit(
                    tag=tag,
                    brandModel=model,
                    capacityKw=kw if kw > 0 else round(pwr * 3.5, 2),
                    cspf=_float(cell(r, "cspf"), 5.0) or 5.0,
                    inputPowerKw=pwr,
                    efficiencyTier=tier,  # type: ignore[arg-type]
                    units=max(1, _int(cell(r, "units"), 1)),
                    servedAreaM2=_float(cell(r, "servedAreaM2"), 0.0),
                )
            )
            imported += 1

        elif target == "lighting":
            model = _norm(cell(r, "fixtureModel"))
            watts = _float(cell(r, "wattsPerUnit"), 0.0)
            qty = _int(cell(r, "quantity"), 0)
            if not model and watts <= 0:
                skipped += 1
                continue
            scn.lighting.append(
                LightingEntry(
                    spaceName=_norm(cell(r, "spaceName")),
                    fixtureModel=model or "匯入燈具",
                    wattsPerUnit=watts,
                    quantity=max(1, qty),
                    controlFactor=min(1.0, max(0.5, _float(cell(r, "controlFactor"), 1.0) or 1.0)),
                )
            )
            imported += 1

    wb.close()
    scn.stale = True
    scenarios = list(project.scenarios)
    scenarios[scn_idx] = scn
    updated = project.model_copy(update={"spaces": new_spaces, "scenarios": scenarios})
    return updated, {
        "sheetName": sheet_name,
        "target": target,
        "importedCount": imported,
        "skippedCount": skipped,
        "warnings": warnings,
    }
