"""Portable folder persistence and anonymized demo project builder."""

from __future__ import annotations

import json
from pathlib import Path

from eewh_bers.models import (
    BuildingMeta, CatalogItem, ChillerUnit, EnvelopeConfig, EnvelopeDirectInput,
    EnvelopeSimplifiedInput, ExtrasConfig, FanUnit, HvacConfig, IndividualAcUnit,
    LightingEntry, Project, PumpUnit, SavingTechSelection, Scenario, SpaceItem, VrfSystem,
)
from eewh_bers.rulesets.registry import DEFAULT_CATALOG_ITEMS


def create_demo_project() -> Project:
    spaces = [
        SpaceItem(id="spc_1f_hall", floor="1F", name="服務大廳與洽公區", areaM2=420.0, zoneCode="B2_OFFICE"),
        SpaceItem(id="spc_1f_lib", floor="1F", name="閱覽室", areaM2=260.0, zoneCode="D2_LIBRARY"),
        SpaceItem(id="spc_2f_off", floor="2F", name="行政辦公區", areaM2=580.0, zoneCode="B2_OFFICE"),
        SpaceItem(id="spc_3f_mtg", floor="3F", name="多功能會議室", areaM2=240.0, zoneCode="A1_ASSEMBLY"),
        SpaceItem(id="spc_b1_pkg", floor="B1", name="地下停車場與機房", areaM2=450.0, zoneCode="EXEMPT_PARKING", isAirConditioned=False, isExempt=True),
    ]
    baseline = Scenario(
        id="scn_baseline", name="改善前（現況）", role="baseline", description="既有定頻冰機＋傳統 T8 螢光燈具",
        hvac=HvacConfig(
            centralServedAreaM2=1000.0, inacFactor=1.0,
            chillers=[ChillerUnit(id="ch_old_1", tag="CH-1 (既有)", brandModel="既有定頻螺旋冰機 80RT", chillerType="水冷螺旋", capacityUsrt=80.0, cop=4.35, inputPowerKw=64.7, towerPowerKw=5.5, servedSpaceIds=["spc_1f_hall", "spc_2f_off"])],
            fans=[FanUnit(id="fan_old_1", tag="AHU-1~2", systemType="AHU", airflowCmm=420.0, staticPressurePa=480.0, motorPowerKw=11.0, baselinePowerKw=9.5), FanUnit(id="fan_old_2", tag="FCU 群組", systemType="FCU", mode="no_airside", airflowCmm=240.0, motorPowerKw=4.2, baselinePowerKw=3.6)],
            pumps=[PumpUnit(id="pmp_old_1", tag="CHP-1 冰水泵", flowLpm=780.0, headM=26.0, motorPowerKw=7.5, baselinePowerKw=6.2), PumpUnit(id="pmp_old_2", tag="CWP-1 冷卻泵", pumpRole="condenser", flowLpm=980.0, headM=22.0, motorPowerKw=7.5, baselinePowerKw=6.4)],
            individualUnits=[IndividualAcUnit(id="ind_old_1", tag="SPLIT-舊", brandModel="既有定頻分離式 (4級)", capacityKw=7.1, cspf=3.40, inputPowerKw=2.35, efficiencyTier=4, units=8, servedAreaM2=500.0, servedSpaceIds=["spc_1f_lib", "spc_3f_mtg"])],
        ),
        lighting=[
            LightingEntry(id="lgt_b1", spaceId="spc_1f_hall", spaceName="服務大廳與洽公區", fixtureModel="傳統 T8 雙管 80W", wattsPerUnit=80.0, quantity=62),
            LightingEntry(id="lgt_b2", spaceId="spc_1f_lib", spaceName="閱覽室", fixtureModel="傳統 T8 雙管 80W", wattsPerUnit=80.0, quantity=42),
            LightingEntry(id="lgt_b3", spaceId="spc_2f_off", spaceName="行政辦公區", fixtureModel="傳統 T8 雙管 80W", wattsPerUnit=80.0, quantity=85),
            LightingEntry(id="lgt_b4", spaceId="spc_3f_mtg", spaceName="多功能會議室", fixtureModel="傳統格柵燈 80W", wattsPerUnit=80.0, quantity=38),
        ],
        envelope=EnvelopeConfig(direct=EnvelopeDirectInput(eevValue=0.20, sourceNote="既有建築預設 EEV = 0.20"), simplified=EnvelopeSimplifiedInput(roofAreaM2=520.0, roofUValue=1.20, wallAreaM2=980.0, windowAreaM2=290.0, windowShgc=0.62, shadingFactorKi=0.95)),
    )
    improved = Scenario(
        id="scn_improved", name="改善後（能效升級案）", role="improved", description="變頻冰機＋水泵變頻＋VRF＋LED 平板燈",
        hvac=HvacConfig(
            centralServedAreaM2=1000.0, inacFactor=1.2,
            chillers=[ChillerUnit(id="ch_new_1", tag="CH-1 (新設)", brandModel="高效率變頻螺旋冰機 80RT", chillerType="水冷變頻螺旋", capacityUsrt=80.0, cop=6.15, htFactor=1.08, inputPowerKw=45.7, towerPowerKw=3.7, servedSpaceIds=["spc_1f_hall", "spc_2f_off"])],
            fans=[FanUnit(id="fan_new_1", tag="AHU-1~2 (EC變頻)", systemType="AHU", airflowCmm=420.0, staticPressurePa=420.0, motorPowerKw=7.5, baselinePowerKw=9.5), FanUnit(id="fan_new_2", tag="DC-FCU 群組", systemType="FCU", mode="no_airside", airflowCmm=240.0, motorPowerKw=2.6, baselinePowerKw=3.6)],
            pumps=[PumpUnit(id="pmp_new_1", tag="CHP-1 變頻冰水泵", flowLpm=780.0, headM=22.0, motorPowerKw=5.5, baselinePowerKw=6.2), PumpUnit(id="pmp_new_2", tag="CWP-1 變頻冷卻泵", pumpRole="condenser", flowLpm=980.0, headM=18.0, motorPowerKw=5.5, baselinePowerKw=6.4)],
            vrfSystems=[VrfSystem(id="vrf_new_1", tag="VRF-1 (會議室)", brandModel="高效率變頻 VRF 16HP", outdoorCapacityKw=45.0, indoorTotalCapacityKw=48.0, cspf=5.45, inputPowerKw=11.2, horizontalPipeM=22.0, verticalPipeM=6.0, bendCount=6, branchCount=3, servedAreaM2=240.0, servedSpaceIds=["spc_3f_mtg"])],
            individualUnits=[IndividualAcUnit(id="ind_new_1", tag="SPLIT-新 (閱覽室)", brandModel="1級變頻分離式 7.1kW", capacityKw=7.1, cspf=6.10, inputPowerKw=1.65, efficiencyTier=1, units=4, servedAreaM2=260.0, servedSpaceIds=["spc_1f_lib"])],
            savingTechs=[SavingTechSelection(code="T01", enabled=True, areaRatio=1.0), SavingTechSelection(code="T02", enabled=True, areaRatio=1.0), SavingTechSelection(code="T04", enabled=True, areaRatio=0.75)],
        ),
        lighting=[
            LightingEntry(id="lgt_i1", spaceId="spc_1f_hall", spaceName="服務大廳與洽公區", fixtureModel="LED 平板燈 32W", wattsPerUnit=32.0, quantity=62, controlFactor=0.90),
            LightingEntry(id="lgt_i2", spaceId="spc_1f_lib", spaceName="閱覽室", fixtureModel="LED 平板燈 32W", wattsPerUnit=32.0, quantity=42, controlFactor=0.85),
            LightingEntry(id="lgt_i3", spaceId="spc_2f_off", spaceName="行政辦公區", fixtureModel="LED 平板燈 32W", wattsPerUnit=32.0, quantity=85, controlFactor=0.90),
            LightingEntry(id="lgt_i4", spaceId="spc_3f_mtg", spaceName="多功能會議室", fixtureModel="LED 平板燈 36W", wattsPerUnit=36.0, quantity=32, controlFactor=0.85),
        ],
        envelope=EnvelopeConfig(direct=EnvelopeDirectInput(eevValue=0.35, sourceNote="屋頂隔熱塗料＋西向玻璃隔熱貼膜"), simplified=EnvelopeSimplifiedInput(roofAreaM2=520.0, roofUValue=0.55, wallAreaM2=980.0, windowAreaM2=290.0, windowShgc=0.35, shadingFactorKi=0.75)),
        extras=ExtrasConfig(pvAnnualKwh=18500.0, renewableBonusScore=2.0, notes="屋頂增設 15 kWp 太陽光電"),
    )
    return Project(
        meta=BuildingMeta(projectName="示範公部門既有建築能效改善案", applicationNo="DEMO-2026-001", address="台中市西區示範路 100 號", buildingSummary="地下 1 層、地上 3 層，RC 構造，綜合辦公與圖書館用途", applicant="示範機關", assessor="空調／建築能效顧問團隊"),
        spaces=spaces, scenarios=[baseline, improved], activeScenarioId=improved.id,
        catalog=[CatalogItem.model_validate(item) for item in DEFAULT_CATALOG_ITEMS],
    )


def save_project_folder(project: Project, target_dir: str | Path) -> Path:
    root = Path(target_dir).resolve()
    (root / "scenarios").mkdir(parents=True, exist_ok=True)
    (root / "exports").mkdir(exist_ok=True)
    pc = project.model_copy(update={"projectPath": str(root)})
    manifest = pc.model_dump(mode="json", exclude={"scenarios"})
    manifest["scenarioFiles"] = [f"scenarios/{s.id}.json" for s in pc.scenarios]
    (root / "project.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    for s in pc.scenarios:
        (root / "scenarios" / f"{s.id}.json").write_text(json.dumps(s.model_dump(mode="json"), ensure_ascii=False, indent=2), encoding="utf-8")
    return root


def load_project_folder(folder_dir: str | Path) -> Project:
    root = Path(folder_dir).resolve()
    mp = root / "project.json"
    if not mp.exists():
        raise FileNotFoundError(f"找不到專案檔：{mp}")
    manifest = json.loads(mp.read_text(encoding="utf-8"))
    manifest["scenarios"] = [json.loads((root / rel).read_text(encoding="utf-8")) for rel in manifest.pop("scenarioFiles", []) if (root / rel).exists()]
    manifest["projectPath"] = str(root)
    return Project.model_validate(manifest)
