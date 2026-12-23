import type {
  AuditClaim, DrawingInspectResponse, ExcelInspectResponse, Project, ReviewAuditResult, RulesetPayload, ScenarioComparison,
  SuiteAssessmentParseResult, SuiteComputeResult, SuiteDrawingParseResult, SuiteExportCheckResult, SuiteLegacyImportResult,
  SuiteManualInfo, SuiteMethodsPayload, SuiteSchemeCompareResult, SuiteSchemeItem, SuiteSourcesPayload,
} from './types';

const port = new URLSearchParams(window.location.search).get('enginePort') || '8788';
export const ENGINE_BASE = `http://127.0.0.1:${port}`;

async function req<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(`${ENGINE_BASE}${path}`, body !== undefined
    ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
    : undefined);
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try { msg = (await res.json()).detail || msg; } catch { /* ignore */ }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export type CalcResp = { project: Project; comparisons: ScenarioComparison[] };
export const fetchRulesets = () => req<RulesetPayload>('/rulesets');
export const fetchDemoProject = () => req<CalcResp>('/project/demo', {});
export const calculateProject = (project: Project) => req<CalcResp>('/project/calculate', project);
export const importPascFolder = (folderDir: string) => req<CalcResp & { summary: Record<string, unknown> }>('/import/pasc', { folderDir });
export const inspectExcelFile = (filename: string, contentBase64: string) => req<ExcelInspectResponse>('/import/excel/inspect', { filename, contentBase64 });
export const inspectDrawingFile = (filename: string, contentBase64: string) => req<DrawingInspectResponse>('/import/drawing/inspect', { filename, contentBase64 });
export const runReviewAudit = (project: Project, scenarioId: string, claim: AuditClaim) => req<ReviewAuditResult>('/review/audit', { project, scenarioId, claim });
export const fetchCrashLog = () => req<{ path: string; content: string; engineVersion: string }>('/diagnostics/crash-log');
export interface FeedbackConfig { reportUrl: string; token: string; statsEnabled: boolean; installId: string }
export const fetchFeedbackConfig = () => req<FeedbackConfig>('/feedback/config');
export const saveFeedbackConfig = (cfg: { reportUrl: string; token: string; statsEnabled: boolean }) => req<FeedbackConfig>('/feedback/config', cfg);
export const submitFeedbackReport = (payload: { kind?: string; category?: string; description: string; contact?: string; includeCrashLog?: boolean }) =>
  req<{ ok: boolean; message: string; reason?: string }>('/feedback/submit', payload);

export async function downloadReviewOpinionXlsx(project: Project, scenarioId: string, claim: AuditClaim): Promise<void> {
  const res = await fetch(`${ENGINE_BASE}/review/export-xlsx`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ project, scenarioId, claim }),
  });
  if (!res.ok) throw new Error(`匯出審查意見表失敗 (HTTP ${res.status})`);
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement('a'), { href: url, download: `${project.meta.projectName || 'EEWH_BERS'}_審查意見表.xlsx` });
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
export const applyExcelImport = (payload: { project: Project; scenarioId: string; contentBase64: string; sheetName: string; target: string; headerRow: number; columnMap: Record<string, number>; mode: string }) =>
  req<CalcResp & { summary: { importedCount: number; skippedCount: number } }>('/import/excel/apply', payload);
export interface ExportBundleItem {
  id: string;
  format: 'xlsx' | 'docx' | 'pdf';
  profile: string;
  suffix: string;
}

export interface ExportTemplateOptions {
  excelProfile?: 'eewh_2023_official' | 'ebers_official' | 'studio_standard';
  docxProfile?: 'ebers_application_official' | 'eewh_bc_application_official' | 'eewh_hvac_plan_official' | 'hvac_appendix_official' | 'studio_standard';
  customExcelTemplatePath?: string | null;
  customDocxTemplatePath?: string | null;
  bundleItems?: ExportBundleItem[];
}

export const exportReportsToFolder = (project: Project, scenarioId: string, outputDir: string, formats: string[], opts?: ExportTemplateOptions) =>
  req<{ outputDir: string; files: Record<string, string> }>('/export', { project, scenarioId, outputDir, formats, ...(opts || {}) });

export async function downloadReportBlob(
  project: Project,
  scenarioId: string,
  fmt: 'xlsx' | 'docx' | 'pdf',
  templateProfile?: string,
  customTemplatePath?: string | null,
  filenameSuffix?: string,
): Promise<void> {
  const res = await fetch(`${ENGINE_BASE}/export/download/${fmt}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ project, scenarioId, templateProfile, customTemplatePath: customTemplatePath || null }),
  });
  if (!res.ok) throw new Error(`下載 ${fmt.toUpperCase()} 失敗 (HTTP ${res.status})`);
  const url = URL.createObjectURL(await res.blob());
  const sfx = filenameSuffix ? `_${filenameSuffix}` : '';
  const a = Object.assign(document.createElement('a'), { href: url, download: `${project.meta.projectName || 'EEWH_BERS'}_${project.meta.revisionLabel}${sfx}.${fmt}` });
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export const fileToBase64 = (file: File): Promise<string> =>
  new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result || '').split(',')[1] || '');
    r.onerror = () => reject(new Error('讀取檔案失敗'));
    r.readAsDataURL(file);
  });

// --- Vendored 47-method / 30-template All-Editions Suite API ---
export const fetchSuiteMethods = () => req<SuiteMethodsPayload>('/suite/methods');
export const computeSuiteMethod = (mid: string, values: Record<string, unknown>, declared?: Record<string, string>) =>
  req<SuiteComputeResult>('/suite/compute', { mid, values, declared: declared || {} });
export const reuseSuiteInputs = (srcMid: string, srcValues: Record<string, unknown>, dstMid: string) =>
  req<{ reusedCount: number; values: Record<string, unknown> }>('/suite/reuse', { srcMid, srcValues, dstMid });
export const fetchSuiteSources = (mid: string) => req<SuiteSourcesPayload>(`/suite/sources?mid=${encodeURIComponent(mid)}`);
export const checkSuiteExportBlanks = (
  mid: string,
  values: Record<string, unknown>,
  projectInfo: Record<string, string>,
  templateKey?: string | null,
  declared?: Record<string, string>,
  reviewMode = false,
) =>
  req<SuiteExportCheckResult>('/suite/export-check', { mid, values, projectInfo, templateKey: templateKey || null, declared: declared || {}, reviewMode });
export const compareSuiteSchemes = (mid: string, currentValues: Record<string, unknown>, schemes: SuiteSchemeItem[]) =>
  req<SuiteSchemeCompareResult>('/suite/schemes/compare', { mid, currentValues, schemes });
export const fetchManualConfig = () =>
  req<{ manualRoot: string; availableManualCount: number; totalManualCount: number; manuals: SuiteManualInfo[] }>('/suite/manuals/config');
export const saveManualConfig = (manualRoot: string) =>
  req<{ manualRoot: string; availableManualCount: number; totalManualCount: number; manuals: SuiteManualInfo[] }>('/suite/manuals/config', { manualRoot });
export const getManualPdfUrl = (manualKey: string, pageNum?: number | null) =>
  `${ENGINE_BASE}/suite/manuals/pdf?key=${encodeURIComponent(manualKey)}${pageNum ? `#page=${pageNum}` : ''}`;
export const importLegacySuiteProject = (payload: Record<string, unknown>) =>
  req<SuiteLegacyImportResult>('/suite/import-legacy-project', { payload });
export const parseSuiteAssessment = (filename: string, contentBase64: string) =>
  req<SuiteAssessmentParseResult>('/suite/assessment/parse', { filename, contentBase64 });
export const parseSuiteDrawing = (payload: { filename: string; contentBase64: string; aiEnabled?: boolean; aiUrl?: string; aiKey?: string; aiModel?: string }) =>
  req<SuiteDrawingParseResult>('/suite/drawing/parse', payload);

async function downloadSuiteBlob(endpoint: string, body: unknown, filename: string): Promise<void> {
  const res = await fetch(`${ENGINE_BASE}${endpoint}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try { msg = (await res.json()).detail || msg; } catch { /* ignore */ }
    throw new Error(msg);
  }
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement('a'), { href: url, download: filename });
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export const downloadSuiteDocx = (mid: string, values: Record<string, unknown>, projectInfo: Record<string, string>, templateKey?: string | null, label?: string) =>
  downloadSuiteBlob('/suite/export-docx', { mid, values, projectInfo, templateKey: templateKey || null }, `${projectInfo['案名'] || 'EEWH'}_${label || templateKey || '評定書'}.docx`);

export const downloadSuiteXlsx = (mid: string, values: Record<string, unknown>, projectInfo: Record<string, string>) =>
  downloadSuiteBlob('/suite/export-xlsx', { mid, values, projectInfo }, `${projectInfo['案名'] || 'EEWH'}_官方計算表.xlsx`);

export const downloadSuiteReviewXlsx = (mid: string, values: Record<string, unknown>, declared: Record<string, string>, projectInfo: Record<string, string>) =>
  downloadSuiteBlob('/suite/export-review-xlsx', { mid, values, declared, projectInfo }, `${projectInfo['案名'] || 'EEWH'}_審查意見表.xlsx`);
