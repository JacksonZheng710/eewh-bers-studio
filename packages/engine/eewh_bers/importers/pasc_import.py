"""PASC-TW Next project folder (.pasc / project.json + spaces/*.json) importer."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from eewh_bers.models import BuildingMeta, CatalogItem, LightingEntry, Project, Scenario, SpaceItem, VrfSystem
from eewh_bers.rulesets.registry import CITY_UR_DEFAULTS, DEFAULT_CATALOG_ITEMS

_ZONE_RULES = (
    (("停車", "機房", "倉庫", "梯廳", "廁"), ("EXEMPT_PARKING", True)),
    (("圖書", "閱覽"), ("D2_LIBRARY", False)),
    (("教室", "學校"), ("D3_SCHOOL", False)),
    (("體育", "運動", "健身"), ("D1_GYM", False)),
    (("會議", "禮堂", "集會", "大廳"), ("A1_ASSEMBLY", False)),
    (("店", "商場", "餐廳", "咖啡"), ("B1_RETAIL", False)),
    (("宿舍", "臥室", "客房"), ("H1_DORM", False)),
)


def _map_zone(space_type: str) -> tuple[str, bool]:
    st = (space_type or "").lower()
    for kws, res in _ZONE_RULES:
        if any(k in st for k in kws):
            return res
    return "B2_OFFICE", False


def import_pasc_project_folder(folder_path: str | Path) -> tuple[Project, dict[str, Any]]:
    root = Path(folder_path).resolve()
    mf = root / "project.json"
    if not mf.exists():
        raise FileNotFoundError(f"在路徑中找不到 PASC-TW project.json：{root}")
    manifest = json.loads(mf.read_text(encoding="utf-8"))
    city = str(manifest.get("city") or "台中市")

    spaces: list[SpaceItem] = []
    lighting: list[LightingEntry] = []
    for entry in manifest.get("spaces", []):
        sp = json.loads((root / entry["file"]).read_text(encoding="utf-8")) if (isinstance(entry, dict) and entry.get("file") and (root / entry["file"]).exists()) else (entry if isinstance(entry, dict) else {})
        area = max(0.0, float(sp.get("floorAreaM2") or sp.get("area") or 0.0))
        cnt = max(1, int(round(float(sp.get("count") or 1))))
        zc, exempt = _map_zone(str(sp.get("spaceType") or ""))
        res = sp.get("results") if isinstance(sp.get("results"), dict) else {}
        peak_w = res.get("coolingDesignPeakW") or res.get("coolingPeakW")
        geom = sp.get("dxfSource") or sp.get("geometry") or {}
        spc = SpaceItem(
            floor=str(sp.get("floor") or "1F"), name=str(sp.get("name") or "未命名空間"), count=cnt, areaM2=area,
            ceilingHeightM=float(sp.get("ceilingHeightM") or sp.get("floorHeightM") or 3.0), zoneCode=zc,
            isAirConditioned=not exempt, isExempt=exempt, designCoolingLoadKw=round(float(peak_w) / 1000.0, 2) if peak_w else None,
            sourceTag="pasc-tw", geometryPolygon=geom.get("polygon") if isinstance(geom, dict) and isinstance(geom.get("polygon"), list) else None,
        )
        spaces.append(spc)
        lgt = sp.get("lighting") if isinstance(sp.get("lighting"), dict) else {}
        w_m2 = float(lgt.get("wattsPerM2") or 0.0)
        if w_m2 > 0 and area > 0 and not exempt:
            lighting.append(LightingEntry(spaceId=spc.id, spaceName=spc.name, fixtureModel=f"自 PASC 匯入（{w_m2:.1f} W/m²）", wattsPerUnit=round(w_m2 * area * cnt, 1), quantity=1))

    vrf = [
        VrfSystem(
            tag=str(g.get("name") or f"VRF-{i+1}"), brandModel=str((g.get("machine") or {}).get("outdoorModel") or "PASC 選機匯入"),
            outdoorCapacityKw=float((g.get("machine") or {}).get("outdoorCapacityKw") or (g.get("machine") or {}).get("totalCapacityKw") or 0.0),
            indoorTotalCapacityKw=float((g.get("machine") or {}).get("indoorTotalCapacityKw") or (g.get("machine") or {}).get("outdoorCapacityKw") or 0.0),
            notes="自 PASC-TW 匯入（請覆核 CSPF 與配管）",
        )
        for i, g in enumerate(manifest.get("machineGroups") or [])
        if isinstance(g, dict) and float((g.get("machine") or {}).get("outdoorCapacityKw") or (g.get("machine") or {}).get("totalCapacityKw") or 0.0) > 0
    ]
    scn = Scenario(name="自 PASC-TW 匯入方案", description=f"來源：{root.name}", lighting=lighting)
    scn.hvac.vrfSystems = vrf
    prj = Project(
        rulesetId="bersn_2024",
        meta=BuildingMeta(projectName=str(manifest.get("name") or root.name), address=str(manifest.get("address") or ""), city=city, applicant=str(manifest.get("companyName") or ""), ur=CITY_UR_DEFAULTS.get(city, 0.90)),
        spaces=spaces, scenarios=[scn], activeScenarioId=scn.id, catalog=[CatalogItem.model_validate(c) for c in DEFAULT_CATALOG_ITEMS],
    )
    return prj, {"sourceFolder": str(root), "spacesImported": len(spaces), "lightingImported": len(lighting), "vrfImported": len(vrf), "warnings": ["請至 02 空間頁確認耗能分區與免評估分區。"] if spaces else []}
