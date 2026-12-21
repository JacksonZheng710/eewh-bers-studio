"""Pydantic v2 domain models for EEWH-BERS Studio.

Architecture highlights (per ADR-001 ~ ADR-011):
- Shared Building geometry/floors/spaces across scenarios
- Native multi-scenario support (baseline / improved / option)
- Hybrid HVAC (chiller + fan + pump + VRF + individual/packaged + Table 2-4.8)
- Full Lighting (EL) & Dual-track Envelope (EEV: direct_input | simplified_calc)
- Formula Provenance + inputHash stale detection + clickable Diagnostics
"""

from __future__ import annotations

from typing import Any, Literal
from uuid import uuid4
from pydantic import BaseModel, Field


def _uid(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:8]}"


AssessmentMode = Literal["eac_only", "bers_full"]
RulesetId = Literal["eewh_2023_bc", "bersn_2024", "eberse_2024"]
ScenarioRole = Literal["baseline", "improved", "option"]
EnvelopeMode = Literal["direct_input", "simplified_calc"]
DiagnosticSeverity = Literal["error", "warning", "info"]


class BuildingMeta(BaseModel):
    projectName: str = "未命名建築能效專案"
    applicationNo: str = ""
    address: str = ""
    city: str = "台中市"
    buildingType: Literal["non_residential", "residential"] = "non_residential"
    buildingSummary: str = ""
    applicant: str = ""
    assessor: str = ""
    stage: Literal["candidate", "revision", "certified"] = "candidate"
    revisionLabel: str = "V1 初評"
    ur: float = 0.90  # 城鄉係數 UR
    cfe: float = 0.80  # 耗電量校正係數 CFe
    beta1: float = 0.494  # 電力排碳係數 kgCO2e/kWh
    weightA: float = 0.50  # 空調用電權重 a
    weightB: float = 0.50  # 照明用電權重 b
    weightC: float = 0.0  # 熱水用電權重 c
    es: float = 0.06  # 外殼最大空調節能效率 Es
    elevatorEf: float = 0.0  # 電梯耗電比 EF
    hotWaterHpcKw: float = 0.0  # 中央熱水熱泵功率 HPC (kW)
    ehwe: float = 1.0  # 中央熱水系統減碳效率 EHWe


class SpaceItem(BaseModel):
    id: str = Field(default_factory=lambda: _uid("spc"))
    floor: str = "1F"
    name: str = "新空間"
    count: int = Field(default=1, ge=1)
    areaM2: float = Field(default=0.0, ge=0.0)
    ceilingHeightM: float = Field(default=3.0, ge=0.0)
    zoneCode: str = "B2_OFFICE"
    isAirConditioned: bool = True
    isExempt: bool = False
    designCoolingLoadKw: float | None = None
    sourceTag: str = "manual"
    geometryPolygon: list[list[float]] | None = None


class ChillerUnit(BaseModel):
    id: str = Field(default_factory=lambda: _uid("ch"))
    tag: str = "CH-1"
    brandModel: str = ""
    chillerType: str = "水冷變頻螺旋"
    capacityUsrt: float = Field(default=0.0, ge=0.0)
    cop: float = Field(default=5.5, ge=0.0)
    copciOverride: float | None = None
    htFactor: float = Field(default=1.0, ge=0.1)  # 熱傳／變頻修正 HTi
    inputPowerKw: float = Field(default=0.0, ge=0.0)
    towerPowerKw: float = Field(default=0.0, ge=0.0)
    units: int = Field(default=1, ge=1)
    servedSpaceIds: list[str] = Field(default_factory=list)
    notes: str = ""


class FanUnit(BaseModel):
    id: str = Field(default_factory=lambda: _uid("fan"))
    tag: str = "AHU-1"
    systemType: Literal["AHU", "FCU", "PAU", "ERV"] = "AHU"
    mode: Literal["detailed", "no_airside"] = "detailed"
    airflowCmm: float = Field(default=0.0, ge=0.0)
    staticPressurePa: float = Field(default=0.0, ge=0.0)
    motorPowerKw: float = Field(default=0.0, ge=0.0)  # PFi
    baselinePowerKw: float | None = None  # PFci (auto-estimated if None)
    units: int = Field(default=1, ge=1)
    notes: str = ""


class PumpUnit(BaseModel):
    id: str = Field(default_factory=lambda: _uid("pmp"))
    tag: str = "CHP-1"
    pumpRole: Literal["chilled", "condenser", "secondary"] = "chilled"
    flowLpm: float = Field(default=0.0, ge=0.0)
    headM: float = Field(default=0.0, ge=0.0)
    motorPowerKw: float = Field(default=0.0, ge=0.0)  # PPi
    baselinePowerKw: float | None = None  # PPci (auto-estimated if None)
    units: int = Field(default=1, ge=1)
    notes: str = ""


class VrfSystem(BaseModel):
    id: str = Field(default_factory=lambda: _uid("vrf"))
    tag: str = "VRF-1"
    brandModel: str = ""
    outdoorCapacityKw: float = Field(default=0.0, ge=0.0)
    indoorTotalCapacityKw: float = Field(default=0.0, ge=0.0)
    cspf: float = Field(default=4.8, ge=0.0)
    cspfBaseOverride: float | None = None
    inputPowerKw: float = Field(default=0.0, ge=0.0)
    horizontalPipeM: float = Field(default=15.0, ge=0.0)
    verticalPipeM: float = Field(default=3.0, ge=0.0)
    bendCount: int = Field(default=4, ge=0)
    branchCount: int = Field(default=2, ge=0)
    servedAreaM2: float = Field(default=0.0, ge=0.0)
    servedSpaceIds: list[str] = Field(default_factory=list)
    notes: str = ""


class IndividualAcUnit(BaseModel):
    id: str = Field(default_factory=lambda: _uid("ind"))
    tag: str = "AC-1"
    brandModel: str = ""
    acCategory: Literal["split", "packaged", "window", "ducted_exempt"] = "split"
    capacityKw: float = Field(default=0.0, ge=0.0)
    cspf: float = Field(default=5.2, ge=0.0)
    inputPowerKw: float = Field(default=0.0, ge=0.0)
    efficiencyTier: Literal[1, 2, 3, 4, 5] = 1
    units: int = Field(default=1, ge=1)
    servedAreaM2: float = Field(default=0.0, ge=0.0)
    servedSpaceIds: list[str] = Field(default_factory=list)
    notes: str = ""


class SavingTechSelection(BaseModel):
    code: str
    enabled: bool = False
    areaRatio: float = Field(default=1.0, ge=0.0, le=1.0)  # r_k
    customAlpha: float | None = None


class HvacConfig(BaseModel):
    centralServedAreaM2: float = Field(default=0.0, ge=0.0)
    inacFactor: float = Field(default=1.0, ge=1.0, le=1.2)  # E-BERSe 個別空調係數 (1.0 or 1.2)
    chillers: list[ChillerUnit] = Field(default_factory=list)
    fans: list[FanUnit] = Field(default_factory=list)
    pumps: list[PumpUnit] = Field(default_factory=list)
    vrfSystems: list[VrfSystem] = Field(default_factory=list)
    individualUnits: list[IndividualAcUnit] = Field(default_factory=list)
    savingTechs: list[SavingTechSelection] = Field(default_factory=list)


class LightingEntry(BaseModel):
    id: str = Field(default_factory=lambda: _uid("lgt"))
    spaceId: str = ""
    spaceName: str = ""
    fixtureModel: str = "LED 平板燈 36W"
    wattsPerUnit: float = Field(default=36.0, ge=0.0)
    quantity: int = Field(default=1, ge=0)
    controlFactor: float = Field(default=1.0, ge=0.5, le=1.0)  # 自動調光／感應控制係數
    notes: str = ""


class EnvelopeDirectInput(BaseModel):
    eevValue: float = Field(default=0.20, ge=0.0, le=2.0)
    envload: float | None = None
    req: float | None = None
    sourceNote: str = "建築師提供或 E-BERSe 預設值 0.20"


class EnvelopeSimplifiedInput(BaseModel):
    roofAreaM2: float = Field(default=0.0, ge=0.0)
    roofUValue: float = Field(default=0.80, ge=0.1)  # W/(m2·K), statutory baseline ~0.8
    wallAreaM2: float = Field(default=0.0, ge=0.0)
    windowAreaM2: float = Field(default=0.0, ge=0.0)
    windowShgc: float = Field(default=0.45, ge=0.05, le=1.0)
    shadingFactorKi: float = Field(default=0.85, ge=0.2, le=1.0)


class EnvelopeConfig(BaseModel):
    mode: EnvelopeMode = "direct_input"
    direct: EnvelopeDirectInput = Field(default_factory=EnvelopeDirectInput)
    simplified: EnvelopeSimplifiedInput = Field(default_factory=EnvelopeSimplifiedInput)


class ExtrasConfig(BaseModel):
    pvAnnualKwh: float = Field(default=0.0, ge=0.0)  # 屋頂太陽光電年發電量 kWh/yr
    renewableBonusScore: float = Field(default=0.0, ge=0.0, le=15.0)
    notes: str = ""


class FormulaProvenance(BaseModel):
    metric: str
    label: str
    value: float
    unit: str = ""
    formula: str
    substituted: str
    citation: str


class DiagnosticItem(BaseModel):
    id: str
    severity: DiagnosticSeverity
    module: str  # "project" | "spaces" | "hvac" | "lighting" | "envelope" | "report"
    targetId: str | None = None
    field: str | None = None
    message: str


class ScenarioCalculationResult(BaseModel):
    engineVersion: str
    rulesetId: str
    inputHash: str
    calculatedAt: str
    # Totals
    totalFloorAreaM2: float
    evaluatedAreaM2: float
    exemptAreaM2: float
    acAreaM2: float
    # EAC breakdown
    eacCentral: float | None = None
    eacVrf: float | None = None
    eacIndividual: float | None = None
    eacFinal: float
    eacPass: bool
    eacChillerRatio: float | None = None
    eacFanRatio: float | None = None
    eacPumpRatio: float | None = None
    eacRmCredit: float = 0.0
    totalChillerUsrt: float = 0.0
    totalHvacPowerKw: float = 0.0
    # Lighting EL
    totalLightingWatts: float
    averageLpd: float
    baselineLpd: float
    elFinal: float
    # Envelope EEV
    eevFinal: float
    eevModeUsed: EnvelopeMode
    # BERS
    siStar: float
    score: float
    grade: str
    gradeLabel: str
    nextGrade: str | None = None
    pointsToNextGrade: float | None = None
    aeui: float
    leui: float
    eeui: float
    htEui: float
    hpEui: float
    euin: float
    euig: float
    euimax: float
    euiStar: float
    ceiStar: float
    teui: float
    pvOffsetEui: float
    # Transparency & checks
    provenance: list[FormulaProvenance] = Field(default_factory=list)
    diagnostics: list[DiagnosticItem] = Field(default_factory=list)


class Scenario(BaseModel):
    id: str = Field(default_factory=lambda: _uid("scn"))
    name: str = "方案一"
    role: ScenarioRole = "improved"
    description: str = ""
    hvac: HvacConfig = Field(default_factory=HvacConfig)
    lighting: list[LightingEntry] = Field(default_factory=list)
    envelope: EnvelopeConfig = Field(default_factory=EnvelopeConfig)
    extras: ExtrasConfig = Field(default_factory=ExtrasConfig)
    result: ScenarioCalculationResult | None = None
    stale: bool = True


class CatalogItem(BaseModel):
    id: str = Field(default_factory=lambda: _uid("cat"))
    category: Literal["chiller", "vrf", "individual", "lighting"]
    brand: str = ""
    model: str = ""
    chillerType: str = ""
    capacityUsrt: float | None = None
    capacityKw: float | None = None
    cop: float | None = None
    cspf: float | None = None
    powerKw: float | None = None
    efficiencyTier: int | None = None
    watts: float | None = None
    efficacyLmW: float | None = None
    notes: str = ""


class Project(BaseModel):
    schemaVersion: int = 1
    id: str = Field(default_factory=lambda: _uid("prj"))
    assessmentMode: AssessmentMode = "bers_full"
    rulesetId: RulesetId = "eberse_2024"
    meta: BuildingMeta = Field(default_factory=BuildingMeta)
    spaces: list[SpaceItem] = Field(default_factory=list)
    scenarios: list[Scenario] = Field(default_factory=list)
    activeScenarioId: str = ""
    catalog: list[CatalogItem] = Field(default_factory=list)
    projectPath: str | None = None
