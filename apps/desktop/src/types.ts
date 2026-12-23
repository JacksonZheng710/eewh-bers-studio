export type AssessmentMode = 'eac_only' | 'bers_full';
export type RulesetId = 'eewh_2019_bc' | 'eewh_2023_bc' | 'eewh_2026_bc' | 'eewh_2026_rs' | 'bersn_2024' | 'eberse_2024';
export type EewhCategory = 'BC' | 'RS_DETACHED' | 'RS_APARTMENT' | 'GF';
export type HscBuildingClass = 'general' | 'high_load' | 'special';
export type EnvelopeMode = 'direct_input' | 'simplified_calc';
export type NavSection = 'project' | 'spaces' | 'hvac' | 'lighting' | 'envelope' | 'extras' | 'overview' | 'export' | 'catalog';

export interface BuildingMeta {
  projectName: string; applicationNo: string; address: string; city: string;
  buildingType: 'non_residential' | 'residential'; buildingSummary: string;
  applicant: string; assessor: string; stage: 'candidate' | 'revision' | 'certified';
  revisionLabel: string; ur: number; cfe: number; beta1: number;
  weightA: number; weightB: number; weightC: number; es: number;
  elevatorEf: number; hotWaterHpcKw: number; ehwe: number;
  eewhCategory: EewhCategory; designCoolingLoadKw?: number | null; hscBuildingClass: HscBuildingClass;
  landLotNo?: string; doorplateNo?: string; buildingPermitNo?: string; usagePermitNo?: string;
}

export interface SpaceItem {
  id: string; floor: string; name: string; count: number; areaM2: number;
  ceilingHeightM: number; zoneCode: string; isAirConditioned: boolean;
  isExempt: boolean; aeuiOverride?: number | null; leuiOverride?: number | null; eeuiOverride?: number | null;
  designCoolingLoadKw?: number | null; sourceTag: string;
}

export interface ChillerUnit {
  id: string; tag: string; brandModel: string; chillerType: string;
  capacityUsrt: number; cop: number; copciOverride?: number | null; htFactor: number;
  inputPowerKw: number; towerPowerKw: number; units: number;
  backupUnits?: number; heatRejFactor?: number;
  servedAreaM2?: number; servedSpaceIds: string[]; notes: string;
}

export type FanSubType = 'ahu' | 'fcu_concealed' | 'fcu_exposed' | 'split_concealed' | 'split_exposed';

export interface FanUnit {
  id: string; tag: string; systemType: 'AHU' | 'FCU' | 'PAU' | 'ERV';
  fanSubType?: FanSubType;
  mode: 'detailed' | 'no_airside';
  airflowCmm: number; coolingCapacityKw?: number; useSa11Correction?: boolean;
  staticPressurePa: number; motorPowerKw: number;
  motorPoles?: 2 | 4 | 6; autoMotorEff?: boolean;
  fmeEfficiency?: number; pdItems?: string[]; heatRecoveryEff?: number; pdCustomPa?: number;
  baselinePowerKw?: number | null; units: number; notes: string;
}

export interface PumpUnit {
  id: string; tag: string; pumpRole: 'chilled' | 'condenser' | 'secondary';
  servedCapacityUsrt?: number | null;
  flowLpm: number; headM: number; motorPowerKw: number; baselinePowerKw?: number | null; units: number; notes: string;
}

export interface VrfSystem {
  id: string; tag: string; brandModel: string; outdoorCapacityKw: number; indoorTotalCapacityKw: number;
  cspf: number; cspfBaseOverride?: number | null; inputPowerKw: number;
  horizontalPipeM: number; verticalPipeM: number; bendCount: number; branchCount: number;
  pipeLossOverride?: number | null; indoorLocation?: string; outdoorLocation?: string;
  servedAreaM2: number; servedSpaceIds: string[]; notes: string;
}

export interface IndividualAcUnit {
  id: string; tag: string; brandModel: string; acCategory: 'split' | 'packaged' | 'window' | 'ducted_exempt';
  capacityKw: number; cspf: number; inputPowerKw: number; efficiencyTier: 1 | 2 | 3 | 4 | 5;
  units: number; servedAreaM2: number; servedSpaceIds: string[]; notes: string;
}

export interface EvidenceImage {
  id: string;
  name: string;
  caption: string;
  dataUrl: string;
}

export interface SavingTechSelection {
  code: string;
  enabled: boolean;
  areaRatio: number;
  systemKind?: 'ahu' | 'fcu' | 'vrf';
  bemsHeatSourceOnly?: boolean;
  opStatusFactor?: number;
  customAlpha?: number | null;
  controlSpecNote?: string;
  evidenceImages?: EvidenceImage[];
}

export interface HourlyLoadRow {
  hourLabel: string;
  sensibleKw: number;
  latentKw: number;
  totalKw: number;
}

export interface HourlyLoadConfig {
  enabled: boolean;
  peakHourLabel: string;
  peakLoadKw: number;
  hourlyRows: HourlyLoadRow[];
  notes: string;
}

export interface HvacConfig {
  centralServedAreaM2: number; inacFactor: number; eewh2019TFactor?: number; eewh2019RsFactor?: number;
  smallCentralMode?: 'auto' | 'force_small' | 'force_standard';
  smallCentralEe?: number;
  bwTorRatio?: number; bwHorRatio?: number; bwFloors?: number; bwFactorOverride?: number | null;
  chillers: ChillerUnit[]; fans: FanUnit[];
  pumps: PumpUnit[]; vrfSystems: VrfSystem[]; individualUnits: IndividualAcUnit[]; savingTechs: SavingTechSelection[];
  hourlyLoad?: HourlyLoadConfig;
}

export interface LightingEntry {
  id: string; spaceId: string; spaceName: string; fixtureModel: string;
  wattsPerUnit: number; quantity: number; controlFactor: number;
  sampledAreaM2?: number | null; lpdBaseOverride?: number | null; notes: string;
}

export interface EnvelopeConfig {
  mode: EnvelopeMode;
  direct: { eevValue: number; envload?: number | null; req?: number | null; sourceNote: string };
  simplified: { roofAreaM2: number; roofUValue: number; wallAreaM2: number; windowAreaM2: number; windowShgc: number; shadingFactorKi: number };
}

export interface ExtrasConfig { pvAnnualKwh: number; renewableBonusFactor: number; renewableBonusScore: number; notes: string; }
export interface FormulaProvenance { metric: string; label: string; value: number; unit: string; formula: string; substituted: string; citation: string; }
export interface DiagnosticItem { id: string; severity: 'error' | 'warning' | 'info'; module: string; targetId?: string | null; field?: string | null; message: string; }

export interface ScenarioCalculationResult {
  engineVersion: string; rulesetId: string; inputHash: string; calculatedAt: string;
  totalFloorAreaM2: number; evaluatedAreaM2: number; exemptAreaM2: number; acAreaM2: number;
  eacCentral?: number | null; eacVrf?: number | null; eacIndividual?: number | null;
  eacFinal: number; eacPass: boolean; eacChillerRatio?: number | null; eacFanRatio?: number | null;
  eacPumpRatio?: number | null; eacRmCredit: number; totalChillerUsrt: number; totalHvacPowerKw: number;
  rs42Central?: number | null; rs42Vrf?: number | null; rs42Individual?: number | null;
  rs42ByEac: number; rs42Weighted: number; rs42Max: number;
  gfRen2?: number | null; gfIsCentralDominant?: boolean | null;
  rs3Bers2026: number; rs3Max: number;
  acsM2PerUsrt?: number | null; hscRatio?: number | null; hscLimit: number; hscPass?: boolean | null;
  totalLightingWatts: number; averageLpd: number; baselineLpd: number; elFinal: number;
  eevFinal: number; eevModeUsed: EnvelopeMode; siStar: number; score: number;
  grade: string; gradeLabel: string; nextGrade?: string | null; pointsToNextGrade?: number | null;
  aeui: number; leui: number; eeui: number; htEui: number; hpEui: number;
  euin: number; euig: number; euimax: number; euiStar: number; ceiStar: number; teui: number; pvOffsetEui: number;
  provenance: FormulaProvenance[]; diagnostics: DiagnosticItem[];
}

export interface Scenario {
  id: string; name: string; role: 'baseline' | 'improved' | 'option'; description: string;
  hvac: HvacConfig; lighting: LightingEntry[]; envelope: EnvelopeConfig; extras: ExtrasConfig;
  result?: ScenarioCalculationResult | null; stale: boolean;
}

export interface CatalogItem {
  id: string; category: 'chiller' | 'vrf' | 'individual' | 'lighting'; brand: string; model: string;
  chillerType?: string; capacityUsrt?: number | null; capacityKw?: number | null; cop?: number | null;
  cspf?: number | null; powerKw?: number | null; efficiencyTier?: number | null; watts?: number | null; efficacyLmW?: number | null; notes: string;
}

export interface SuiteSchemeItem {
  name: string;
  values: Record<string, unknown>;
}

export interface SuiteProjectState {
  activeEdition?: string | null;
  activeMid?: string;
  valuesByMid: Record<string, Record<string, unknown>>;
  declaredByMid: Record<string, Record<string, string>>;
  schemesByMid?: Record<string, SuiteSchemeItem[]>;
  projectInfo: Record<string, string>;
}

export interface Project {
  schemaVersion: number; id: string; assessmentMode: AssessmentMode; rulesetId: RulesetId;
  meta: BuildingMeta; spaces: SpaceItem[]; scenarios: Scenario[]; activeScenarioId: string;
  catalog: CatalogItem[]; appendixPhotos?: EvidenceImage[]; suiteState?: SuiteProjectState; projectPath?: string | null;
}

export interface ScenarioComparison {
  ready: boolean; message?: string; baseName?: string; targetName?: string; baseGrade?: string; targetGrade?: string;
  scoreDelta?: number; eacDelta?: number; elDelta?: number; eevDelta?: number; euiDelta?: number; ceiDelta?: number;
  energySavingPct?: number; annualKwhSaved?: number; annualCo2SavedKg?: number;
}

export interface SavingTechRuleDef {
  code: string;
  alphaCode?: string;
  label: string;
  alpha: number;
  alphaAhu?: number | null;
  alphaFcu?: number | null;
  alphaVrf?: number | null;
  evidenceHint: string;
  ratioDefinition?: string;
  depGroup?: string | null;
  isBems?: boolean;
  isClimateA5?: boolean;
  climateAlphas?: [number, number, number] | null;
}

export interface PdAdjustmentDef {
  code: string;
  label: string;
  pdPa: number;
  note: string;
}

export interface RulesetPayload {
  rulesets: { id: RulesetId; label: string; reference: string }[];
  zones: { code: string; label: string; aeui: number; leui: number; eeui: number; lpdBase: number; exempt: boolean }[];
  savingTechs: SavingTechRuleDef[];
  savingTechsByVersion?: Record<'2023' | '2019', SavingTechRuleDef[]>;
  pdTablesByVersion?: Record<'2023' | '2019', PdAdjustmentDef[]>;
  fanSubTypes?: { code: FanSubType; label: string; coeff: number; defaultFme: number; supportsPd: boolean; formula: string }[];
  ratingTiers: { grade: string; label: string; min_score: number }[];
  cities: { name: string; ur: number }[];
  eewhCategories?: { code: EewhCategory; label: string; coeff: number; baseline: number; max_score: number; formula: string }[];
  hscLimits?: Record<HscBuildingClass, number>;
  defaultCatalog: CatalogItem[];
}

export interface ExcelInspectResponse {
  filename: string;
  sheets: { sheetName: string; rowCount: number; headerRow: number; headers: string[]; suggestedTarget: string; suggestedMapping: Record<string, number>; previewRows: string[][] }[];
}

export interface AuditClaim {
  claimedEac?: number | null;
  claimedRs42?: number | null;
  claimedEl?: number | null;
  claimedScore?: number | null;
  claimedGrade?: string;
  claimedHsc?: number | null;
  reviewerName?: string;
  reviewRound?: string;
  customFindings?: string[];
}

export interface ReviewFinding {
  index: number;
  category: string;
  severity: 'error' | 'warning' | 'ok';
  item: string;
  claimed: string;
  calculated: string;
  delta: string;
  comment: string;
}

export interface ReviewAuditResult {
  verdict: string;
  errorCount: number;
  warningCount: number;
  okCount: number;
  missingFields: string[];
  calculated: { eacFinal: number; rs42ByEac: number; elFinal: number; score: number; grade: string; gradeLabel: string; hscRatio?: number | null };
  findings: ReviewFinding[];
}

export interface DrawingCandidate {
  id: string;
  location: string;
  target: 'chillers' | 'vrf' | 'fans' | 'pumps' | 'lighting';
  targetLabel: string;
  rawText: string;
  fields: Record<string, unknown>;
}

export interface DrawingInspectResponse {
  filename: string;
  format: string;
  totalTextLines: number;
  candidates: DrawingCandidate[];
}

export interface SuiteFieldSpec {
  key: string;
  label: string;
  kind: 'float' | 'int' | 'choice' | 'bool' | 'text' | 'table' | 'header';
  default: unknown;
  unit: string;
  tip: string;
  decimals: number;
  optional: boolean;
  rows: number;
  show: [string, unknown[]][];
  guide: string;
  fold: boolean;
  hint: string;
  multiline: boolean;
  rowLabels: string[];
  options?: string[];
  columns?: SuiteFieldSpec[];
}

export interface SuiteMethodSpec {
  mid: string;
  edition: string;
  btype: string;
  name: string;
  desc: string;
  fields: SuiteFieldSpec[];
  defaults: Record<string, unknown>;
}

export interface SuiteTypoNote {
  source: string;
  original: string;
  fixed: string;
  basis: string;
}

export interface SuiteMethodsPayload {
  suiteVersion: string;
  aiDefaultUrl: string;
  editionTabs: { short: string; edition: string; btypes: string[] }[];
  methods: SuiteMethodSpec[];
  docFields: { group: string; key: string; hint: string }[];
  typoNotes: SuiteTypoNote[];
}

export interface SuiteComputeResult {
  ok: boolean;
  error?: string;
  errorFieldKey?: string | null;
  title?: string;
  summary?: { label: string; value: string }[];
  sections?: { title: string; headers: string[] | null; rows: string[][] }[];
  checks?: { item: string; passed: boolean; detail: string }[];
  notes?: string[];
  outputs?: Record<string, unknown>;
  sanityWarnings: string[];
  missingItems: { key: string; label: string; definite: boolean }[];
  untouchedFields?: { key: string; label: string }[];
  declaredDiffs?: { item: string; declared: string; calculated: string }[];
  templateKey?: string | null;
  templateName?: string;
  extraKey?: string | null;
  extraName?: string;
}

export interface SuiteSchemeCompareResult {
  mid: string;
  methodName: string;
  columns: string[];
  summaryRows: { label: string; values: string[]; changed: boolean }[];
  errors: string[];
  diffRows: { key: string; label: string; values: string[] }[];
  extraDiffCount: number;
}

export interface SuiteSourceRow {
  group: string;
  manualKey: string;
  manual: string;
  item: string;
  value: string;
  reference: string;
  page: string;
  pageNum: number | null;
  pdfAvailable: boolean;
  note: string;
}

export interface SuiteManualInfo {
  key: string;
  name: string;
  relPath: string;
  available: boolean;
}

export interface SuiteSourcesPayload {
  mid: string;
  manualRoot: string;
  availableManualCount: number;
  totalManualCount: number;
  manuals: SuiteManualInfo[];
  rows: SuiteSourceRow[];
  allRows: SuiteSourceRow[];
  typoNotes: SuiteTypoNote[];
}

export interface SuiteExportCheckResult {
  templateKey: string | null;
  templateName: string;
  missing: { key: string; label: string; hint: string }[];
  untouchedFields: { key: string; label: string }[];
  missingInputs: { key: string; label: string; definite: boolean }[];
  sanityWarnings: string[];
  undeclaredCount: number;
}

export interface SuiteLegacyImportResult {
  project: Project;
  importedMethods: number;
  importedSchemes: number;
  importedDeclared: number;
  activeEdition: string | null;
  activeMid: string;
  summary: string;
}

export interface SuiteAssessmentParseResult {
  filename: string;
  pageCount: number;
  hasText: boolean;
  detectedMid: string | null;
  methodWhy: string;
  items: { kind: string; key: string; label: string; value: string; page: number; context: string }[];
  tableCount: number;
  tables: { category: string; title: string; page: number; rows: Record<string, unknown>[] }[];
}

export interface SuiteDrawingParseResult {
  filename: string;
  pageCount?: number;
  tables: { category: string; title: string; page: number; rows: Record<string, unknown>[] }[];
  fallbackCandidates?: DrawingCandidate[];
  notes: string[];
}

export interface UpdateCheckResult {
  hasUpdate: boolean;
  currentVersion: string;
  latestVersion: string;
  releaseUrl?: string;
  offlineOrPrivate?: boolean;
  releases: { tag: string; name: string; body: string; date: string }[];
}

declare global {
  interface Window {
    eewhDesktop?: {
      selectFolder: (title?: string) => Promise<string | null>;
      saveProjectFile?: (opts: { defaultName: string; content: string; currentPath?: string | null; saveAs?: boolean }) => Promise<{ filePath: string } | null>;
      openProjectFile?: () => Promise<{ filePath: string; content: string } | null>;
      readProjectFileByPath?: (filePath: string) => Promise<{ filePath: string; content: string } | null>;
      openFolderInExplorer?: (folderPath: string) => Promise<boolean>;
      checkForUpdates?: () => Promise<UpdateCheckResult>;
      openExternal?: (url: string) => Promise<void>;
    };
  }
}
