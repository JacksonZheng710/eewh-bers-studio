"""PASC-TW Next project folder (.pasc / project.json + spaces/*.json) importer.

Bridges thermal load & DXF room data from PASC-TW into EEWH-BERS Studio without
coupling the two codebases (ADR-003).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from eewh_bers.models import (
    BuildingMeta,
    CatalogItem,
    LightingEntry,
    Project,
    Scenario,
    SpaceItem,
    VrfSystem,
)
from eewh_bers.rulesets.registry import CITY_UR_DEFAULTS, DEFAULT_CATALOG_ITEMS


def _map_space_type_to_zone(space_type: str) -> tuple[str, bool]:
    st = (space_type or "").lower()
    if any(k in st for k in ("停車", "機房", "倉庫", "梯廳", "廁所", "廁")):
        return "EXEMPT_PARKING", True
    if any(k in st for k in ("圖書", "閱覽")):
        return "D2_LIBRARY", False
    if any(k in st for k in ("教室", "學校")):
        return "D3_SCHOOL", False
    if any(k in st for k in ("體育", "運動", "健身")):
        return "D1_GYM", False
    if any(k in st for k in ("會議", "禮堂", "集會", "大廳")):
        return "A1_ASSEMBLY", False
    if any(k in st for k in ("店", "商場", "餐廳", "咖啡")):
        return "B1_RETAIL", False
    if any(k in st for k in ("宿舍", "臥室", "客房")):
        return "H1_DORM", False
    return "B2_OFFICE", False


def import_pasc_project_folder(folder_path: str | Path) -> tuple[Project, dict[str, Any]]:
    root = Path(folder_path).resolve()
    manifest_file = root / "project.json"
    if not manifest_file.exists():
        raise FileNotFoundError(f"在路徑中找不到 PASC-TW project.json：{root}")

    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    city = str(manifest.get("city") or "台中市")
    ur = CITY_UR_DEFAULTS.get(city, 0.90)

    spaces: list[SpaceItem] = []
    lighting: list[LightingEntry] = []
    warnings: list[str] = []

    raw_spaces = manifest.get("spaces", [])
    for entry in raw_spaces:
        if isinstance(entry, dict) and entry.get("file"):
            sp_path = root / entry["file"]
            sp_data = json.loads(sp_path.read_text(encoding="utf-8")) if sp_path.exists() else entry
        else:
            sp_data = entry if isinstance(entry, dict) else {}

        area = float(sp_data.get("floorAreaM2") or sp_data.get("area") or 0.0)
        count = max(1, int(round(float(sp_data.get("count") or 1))))
        floor = str(sp_data.get("floor") or "1F")
        name = str(sp_data.get("name") or "未命名空間")
        zone_code, is_exempt = _map_space_type_to_zone(str(sp_data.get("spaceType") or ""))

        # Extract design cooling peak if present in results
        cooling_kw = None
        results = sp_data.get("results") or {}
        if isinstance(results, dict):
            peak_w = results.get("coolingDesignPeakW") or results.get("coolingPeakW")
            if peak_w:
                cooling_kw = round(float(peak_w) / 1000.0, 2)

        poly = None
        dxf_meta = sp_data.get("dxfSource") or sp_data.get("geometry") or {}
        if isinstance(dxf_meta, dict) and isinstance(dxf_meta.get("polygon"), list):
            poly = dxf_meta["polygon"]

        spc = SpaceItem(
            floor=floor,
            name=name,
            count=count,
            areaM2=max(0.0, area),
            ceilingHeightM=float(sp_data.get("ceilingHeightM") or sp_data.get("floorHeightM") or 3.0),
            zoneCode=zone_code,
            isAirConditioned=not is_exempt,
            isExempt=is_exempt,
            designCoolingLoadKw=cooling_kw,
            sourceTag="pasc-tw",
            geometryPolygon=poly,
        )
        spaces.append(spc)

        # Pull lighting seed if PASC space had watts/m2 or fixture watts
        lgt = sp_data.get("lighting") or {}
        if isinstance(lgt, dict):
            w_m2 = float(lgt.get("wattsPerM2") or 0.0)
            if w_m2 > 0 and area > 0 and not is_exempt:
                est_watts = round(w_m2 * area * count, 1)
                lighting.append(
                    LightingEntry(
                        spaceId=spc.id,
                        spaceName=spc.name,
                        fixtureModel=f"自 PASC 匯入（{w_m2:.1f} W/m²）",
                        wattsPerUnit=est_watts,
                        quantity=1,
                        controlFactor=1.0,
                    )
                )

    vrf_systems: list[VrfSystem] = []
    for grp in manifest.get("machineGroups", []) or []:
        if not isinstance(grp, dict):
            continue
        machine = grp.get("machine") or {}
        outdoor_kw = float(machine.get("outdoorCapacityKw") or machine.get("totalCapacityKw") or 0.0)
        if outdoor_kw > 0:
            vrf_systems.append(
                VrfSystem(
                    tag=str(grp.get("name") or f"VRF-{len(vrf_systems)+1}"),
                    brandModel=str(machine.get("outdoorModel") or "PASC 選機匯入"),
                    outdoorCapacityKw=outdoor_kw,
                    indoorTotalCapacityKw=float(machine.get("indoorTotalCapacityKw") or outdoor_kw),
                    cspf=4.8,
                    notes="自 PASC-TW 專案選機匯入（請覆核 CSPF 與配管長度）",
                )
            )

    if spaces:
        warnings.append("已依空間屬性初判耗能分區類別，請至「02 樓層與空間分區」確認免評估分區與分區代碼。")

    scn = Scenario(
        name="自 PASC-TW 匯入方案",
        role="improved",
        description=f"來源：{root.name}",
        lighting=lighting,
    )
    scn.hvac.vrfSystems = vrf_systems

    prj = Project(
        assessmentMode="bers_full",
        rulesetId="bersn_2024",
        meta=BuildingMeta(
            projectName=str(manifest.get("name") or root.name),
            address=str(manifest.get("address") or ""),
            city=city,
            applicant=str(manifest.get("companyName") or ""),
            ur=ur,
        ),
        spaces=spaces,
        scenarios=[scn],
        activeScenarioId=scn.id,
        catalog=[CatalogItem.model_validate(c) for c in DEFAULT_CATALOG_ITEMS],
    )
    return prj, {
        "sourceFolder": str(root),
        "spacesImported": len(spaces),
        "lightingImported": len(lighting),
        "vrfImported": len(vrf_systems),
        "warnings": warnings,
    }
