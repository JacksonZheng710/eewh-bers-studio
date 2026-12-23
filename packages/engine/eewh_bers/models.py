"""Pydantic v2 domain models for EEWH-BERS Studio (multi-scenario, hybrid HVAC, dual-track EEV)."""

from __future__ import annotations

from typing import Any, Literal
from uuid import uuid4
from pydantic import BaseModel, Field


def _uid(p: str) -> str:
    return f"{p}_{uuid4().hex[:8]}"


AssessmentMode = Literal["eac_only", "bers_full"]
RulesetId = Literal["eewh_2019_bc", "eewh_2023_bc", "eewh_2026_bc", "eewh_2026_rs", "bersn_2024", "eberse_2024"]
EewhCategory = Literal["BC", "RS_DETACHED", "RS_APARTMENT", "GF"]
HscBuildingClass = Literal["general", "high_load", "special"]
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
    ur: float = 0.90
    cfe: float = 0.80
    beta1: float = 0.494
    weightA: float = 0.50
    weightB: float = 0.50
    weightC: float = 0.0
    es: float = 0.06
    elevatorEf: float = 0.0
    hotWaterHpcKw: float = 0.0
    ehwe: float = 1.0
    eewhCategory: EewhCategory = "BC"
    designCoolingLoadKw: float | None = Field(default=None, ge=0.0)
    hscBuildingClass: HscBuildingClass = "general"
    landLotNo: str = ""
    doorplateNo: str = ""
    buildingPermitNo: str = ""
    usagePermitNo: str = ""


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
    aeuiOverride: float | None = Field(default=None, ge=0.0)
    leuiOverride: float | None = Field(default=None, ge=0.0)
    eeuiOverride: float | None = Field(default=None, ge=0.0)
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
    htFactor: float = Field(default=1.0, ge=0.1)
    inputPowerKw: float = Field(default=0.0, ge=0.0)
    towerPowerKw: float = Field(default=0.0, ge=0.0)
    units: int = Field(default=1, ge=1)
    backupUnits: int = Field(default=0, ge=0)
    heatRejFactor: float = Field(default=1.0, ge=0.5, le=1.0)
    servedAreaM2: float = Field(default=0.0, ge=0.0)
    servedSpaceIds: list[str] = Field(default_factory=list)
    notes: str = ""


class FanUnit(BaseModel):
    id: str = Field(default_factory=lambda: _uid("fan"))
    tag: str = "AHU-1"
    systemType: Literal["AHU", "FCU", "PAU", "ERV"] = "AHU"
    fanSubType: Literal["ahu", "fcu_concealed", "fcu_exposed", "split_concealed", "split_exposed"] = "ahu"
    mode: Literal["detailed", "no_airside"] = "detailed"
    airflowCmm: float = Field(default=0.0, ge=0.0)
    coolingCapacityKw: float = Field(default=0.0, ge=0.0)
    useSa11Correction: bool = False
    staticPressurePa: float = Field(default=0.0, ge=0.0)
    motorPowerKw: float = Field(default=0.0, ge=0.0)
    motorPoles: Literal[2, 4, 6] = 4
    autoMotorEff: bool = False
    fmeEfficiency: float = Field(default=0.865, gt=0.0, le=1.0)
    pdItems: list[str] = Field(default_factory=list)
    heatRecoveryEff: float = Field(default=0.0, ge=0.0, le=100.0)
    pdCustomPa: float = Field(default=0.0, ge=0.0)
    baselinePowerKw: float | None = None  # Deprecated: PFci is strictly computed by backend per eq. (2-4.13b)/(2-4.14)
    units: int = Field(default=1, ge=1)
    notes: str = ""


class PumpUnit(BaseModel):
    id: str = Field(default_factory=lambda: _uid("pmp"))
    tag: str = "CHP-1"
    pumpRole: Literal["chilled", "condenser", "secondary"] = "chilled"
    servedCapacityUsrt: float | None = Field(default=None, ge=0.0)
    flowLpm: float = Field(default=0.0, ge=0.0)
    headM: float = Field(default=0.0, ge=0.0)
    motorPowerKw: float = Field(default=0.0, ge=0.0)
    baselinePowerKw: float | None = None  # Deprecated: PPci is strictly computed by backend per eq. (2-4.13a)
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
    pipeLossOverride: float | None = Field(default=None, ge=0.5, le=1.0)
    indoorLocation: str = ""
    outdoorLocation: str = ""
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


class EvidenceImage(BaseModel):
    id: str = Field(default_factory=lambda: _uid("img"))
    name: str = ""
    caption: str = ""
    dataUrl: str = ""


class SavingTechSelection(BaseModel):
    code: str
    enabled: bool = False
    areaRatio: float = Field(default=1.0, ge=0.0, le=1.0)
    systemKind: Literal["ahu", "fcu", "vrf"] = "ahu"
    bemsHeatSourceOnly: bool = False
    opStatusFactor: float = Field(default=1.0, ge=0.0, le=1.0)
    customAlpha: float | None = None
    controlSpecNote: str = ""
    evidenceImages: list[EvidenceImage] = Field(default_factory=list)


class HourlyLoadRow(BaseModel):
    hourLabel: str = ""
    sensibleKw: float = Field(default=0.0, ge=0.0)
    latentKw: float = Field(default=0.0, ge=0.0)
    totalKw: float = Field(default=0.0, ge=0.0)


class HourlyLoadConfig(BaseModel):
    enabled: bool = False
    peakHourLabel: str = ""
    peakLoadKw: float = Field(default=0.0, ge=0.0)
    hourlyRows: list[HourlyLoadRow] = Field(default_factory=list)
    notes: str = ""


class AuditClaim(BaseModel):
    claimedEac: float | None = None
    claimedRs42: float | None = None
    claimedEl: float | None = None
    claimedScore: float | None = None
    claimedGrade: str = ""
    claimedHsc: float | None = None
    reviewerName: str = ""
    reviewRound: str = "初審"
    customFindings: list[str] = Field(default_factory=list)


class ReviewFinding(BaseModel):
    index: int
    category: str
    severity: Literal["error", "warning", "ok"]
    item: str
    claimed: str
    calculated: str
    delta: str
    comment: str


class HvacConfig(BaseModel):
    centralServedAreaM2: float = Field(default=0.0, ge=0.0)
    inacFactor: float = Field(default=1.0, ge=1.0, le=1.2)
    eewh2019TFactor: float = Field(default=0.0, ge=0.0, le=1.0)
    eewh2019RsFactor: float = Field(default=0.0, ge=0.0, le=1.0)
    smallCentralMode: Literal["auto", "force_small", "force_standard"] = "auto"
    smallCentralEe: float = Field(default=0.0, ge=0.0, le=0.60)
    bwTorRatio: float = Field(default=0.0, ge=0.0, le=1.0)
    bwHorRatio: float = Field(default=0.0, ge=0.0, le=1.0)
    bwFloors: int = Field(default=1, ge=1)
    bwFactorOverride: float | None = Field(default=None, ge=1.0, le=3.0)
    chillers: list[ChillerUnit] = Field(default_factory=list)
    fans: list[FanUnit] = Field(default_factory=list)
    pumps: list[PumpUnit] = Field(default_factory=list)
    vrfSystems: list[VrfSystem] = Field(default_factory=list)
    individualUnits: list[IndividualAcUnit] = Field(default_factory=list)
    savingTechs: list[SavingTechSelection] = Field(default_factory=list)
    hourlyLoad: HourlyLoadConfig = Field(default_factory=HourlyLoadConfig)


class LightingEntry(BaseModel):
    id: str = Field(default_factory=lambda: _uid("lgt"))
    spaceId: str = ""
    spaceName: str = ""
    fixtureModel: str = "LED 平板燈 36W"
    wattsPerUnit: float = Field(default=36.0, ge=0.0)
    quantity: int = Field(default=1, ge=0)
    controlFactor: float = Field(default=1.0, ge=0.5, le=1.0)
    sampledAreaM2: float | None = Field(default=None, ge=0.0)
    lpdBaseOverride: float | None = Field(default=None, ge=0.0)
    notes: str = ""


class EnvelopeDirectInput(BaseModel):
    eevValue: float = Field(default=0.20, ge=0.0, le=2.0)
    envload: float | None = None
    req: float | None = None
    sourceNote: str = "建築師提供或 E-BERSe 預設值 0.20"


class EnvelopeSimplifiedInput(BaseModel):
    roofAreaM2: float = Field(default=0.0, ge=0.0)
    roofUValue: float = Field(default=0.80, ge=0.1)
    wallAreaM2: float = Field(default=0.0, ge=0.0)
    windowAreaM2: float = Field(default=0.0, ge=0.0)
    windowShgc: float = Field(default=0.45, ge=0.05, le=1.0)
    shadingFactorKi: float = Field(default=0.85, ge=0.2, le=1.0)


class EnvelopeConfig(BaseModel):
    mode: EnvelopeMode = "direct_input"
    direct: EnvelopeDirectInput = Field(default_factory=EnvelopeDirectInput)
    simplified: EnvelopeSimplifiedInput = Field(default_factory=EnvelopeSimplifiedInput)


class ExtrasConfig(BaseModel):
    pvAnnualKwh: float = Field(default=0.0, ge=0.0)
    renewableBonusFactor: float = Field(default=0.0, ge=0.0, le=0.5)  # 再生能源優惠係數 γ (SCORE × (1+γ))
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
    module: str
    targetId: str | None = None
    field: str | None = None
    message: str


class ScenarioCalculationResult(BaseModel):
    engineVersion: str
    rulesetId: str
    inputHash: str
    calculatedAt: str
    totalFloorAreaM2: float
    evaluatedAreaM2: float
    exemptAreaM2: float
    acAreaM2: float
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
    rs42Central: float | None = None
    rs42Vrf: float | None = None
    rs42Individual: float | None = None
    rs42ByEac: float = 0.0
    rs42Weighted: float = 0.0
    rs42Max: float = 16.0
    gfRen2: float | None = None
    gfIsCentralDominant: bool | None = None
    rs3Bers2026: float = 0.0
    rs3Max: float = 34.0
    acsM2PerUsrt: float | None = None
    hscRatio: float | None = None
    hscLimit: float = 1.35
    hscPass: bool | None = None
    totalLightingWatts: float
    averageLpd: float
    baselineLpd: float
    elFinal: float
    eevFinal: float
    eevModeUsed: EnvelopeMode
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


class SuiteProjectState(BaseModel):
    activeEdition: str | None = None
    activeMid: str = ""
    valuesByMid: dict[str, dict[str, Any]] = Field(default_factory=dict)
    declaredByMid: dict[str, dict[str, str]] = Field(default_factory=dict)
    schemesByMid: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)
    projectInfo: dict[str, str] = Field(default_factory=dict)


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
    appendixPhotos: list[EvidenceImage] = Field(default_factory=list)
    suiteState: SuiteProjectState = Field(default_factory=SuiteProjectState)
    projectPath: str | None = None
