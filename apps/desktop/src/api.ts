import type {
  ExcelInspectResponse,
  Project,
  RulesetPayload,
  ScenarioComparison,
} from './types';

function resolveBaseUrl(): string {
  const params = new URLSearchParams(window.location.search);
  const port = params.get('enginePort') || '8788';
  return `http://127.0.0.1:${port}`;
}

export const ENGINE_BASE = resolveBaseUrl();

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${ENGINE_BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      detail = err.detail || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export async function fetchHealth(): Promise<{ status: string; engineVersion: string }> {
  return requestJson('/health');
}

export async function fetchRulesets(): Promise<RulesetPayload> {
  return requestJson('/rulesets');
}

export async function fetchDemoProject(): Promise<{ project: Project; comparisons: ScenarioComparison[] }> {
  return requestJson('/project/demo', { method: 'POST' });
}

export async function calculateProject(project: Project): Promise<{ project: Project; comparisons: ScenarioComparison[] }> {
  return requestJson('/project/calculate', {
    method: 'POST',
    body: JSON.stringify(project),
  });
}

export async function saveProjectToFolder(project: Project, targetDir: string): Promise<{ savedPath: string }> {
  return requestJson('/project/save', {
    method: 'POST',
    body: JSON.stringify({ project, targetDir }),
  });
}

export async function loadProjectFromFolder(folderDir: string): Promise<{ project: Project; comparisons: ScenarioComparison[] }> {
  return requestJson('/project/load', {
    method: 'POST',
    body: JSON.stringify({ folderDir }),
  });
}

export async function importPascFolder(folderDir: string): Promise<{ project: Project; comparisons: ScenarioComparison[]; summary: Record<string, unknown> }> {
  return requestJson('/import/pasc', {
    method: 'POST',
    body: JSON.stringify({ folderDir }),
  });
}

export async function inspectExcelFile(filename: string, contentBase64: string): Promise<ExcelInspectResponse> {
  return requestJson('/import/excel/inspect', {
    method: 'POST',
    body: JSON.stringify({ filename, contentBase64 }),
  });
}

export async function applyExcelImport(payload: {
  project: Project;
  scenarioId: string;
  contentBase64: string;
  sheetName: string;
  target: string;
  headerRow: number;
  columnMap: Record<string, number>;
  mode: string;
}): Promise<{ project: Project; comparisons: ScenarioComparison[]; summary: { importedCount: number; skippedCount: number } }> {
  return requestJson('/import/excel/apply', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function exportReportsToFolder(
  project: Project,
  scenarioId: string,
  outputDir: string,
  formats: string[],
): Promise<{ outputDir: string; files: Record<string, string> }> {
  return requestJson('/export', {
    method: 'POST',
    body: JSON.stringify({ project, scenarioId, outputDir, formats }),
  });
}

export async function downloadReportBlob(project: Project, scenarioId: string, fmt: 'xlsx' | 'docx' | 'pdf'): Promise<void> {
  const res = await fetch(`${ENGINE_BASE}/export/download/${fmt}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ project, scenarioId }),
  });
  if (!res.ok) throw new Error(`下載 ${fmt.toUpperCase()} 失敗 (HTTP ${res.status})`);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `${project.meta.projectName || 'EEWH_BERS'}_${project.meta.revisionLabel}.${fmt}`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result || '');
      const comma = result.indexOf(',');
      resolve(comma >= 0 ? result.slice(comma + 1) : result);
    };
    reader.onerror = () => reject(new Error('讀取本機檔案失敗'));
    reader.readAsDataURL(file);
  });
}
