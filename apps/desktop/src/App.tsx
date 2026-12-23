import React, { useEffect, useMemo, useState } from 'react';
import { AlertCircle, AlertTriangle, Bug, ChevronDown, ChevronUp, Clock, ImagePlus, Info, RefreshCw, Sparkles, Trash2, X } from 'lucide-react';
import { calculateProject, fetchCrashLog, fetchDemoProject, fetchFeedbackConfig, fetchRulesets, importLegacySuiteProject, saveFeedbackConfig, submitFeedbackReport, type FeedbackConfig } from './api';
import { DrawingImportModal } from './components/DrawingImportModal';
import { ExcelImportModal } from './components/ExcelImportModal';
import { ExportView } from './components/ExportView';
import { OverviewDashboard } from './components/OverviewDashboard';
import { ReviewModePanel } from './components/ReviewModePanel';
import { SchemaGrid } from './components/SchemaGrid';
import { KpiStrip, LeftRail, TopBar } from './components/ShellChrome';
import { SuiteWorkbench } from './components/SuiteWorkbench';
import type { AssessmentMode, CatalogItem, ChillerUnit, DrawingCandidate, EvidenceImage, FanUnit, FormulaProvenance, HourlyLoadRow, HvacConfig, IndividualAcUnit, LightingEntry, NavSection, Project, PumpUnit, RulesetPayload, SavingTechSelection, Scenario, ScenarioComparison, SpaceItem, SuiteProjectState, UpdateCheckResult, VrfSystem } from './types';
import { compressImageFile } from './utils/imageCompress';
import { buildStarterProject, SAVING_TECH_SPEC_TEMPLATES, type StarterTemplateKind } from './utils/templates';

type HvacTab = 'chillers' | 'fans' | 'pumps' | 'vrf' | 'individual' | 'techs' | 'hsc';
const AUTOSAVE_KEY = 'eewh_bers_autosave_v1';
const RECENT_KEY = 'eewh_bers_recent_v1';
interface RecentEntry { name: string; filePath: string; savedAt: string }
const uid = (p: string) => `${p}_${Math.random().toString(36).slice(2, 10)}`;
const num = (v: string | undefined, d = 0) => { const n = parseFloat((v || '').replace(/,/g, '')); return Number.isNaN(n) ? d : n; };

export default function App() {
  const [theme, setTheme] = useState<'light' | 'dark'>('light');
  const [rulesets, setRulesets] = useState<RulesetPayload | null>(null);
  const [project, setProject] = useState<Project | null>(null);
  const [comparisons, setComparisons] = useState<ScenarioComparison[]>([]);
  const [section, setSection] = useState<NavSection>('overview');
  const [hvacTab, setHvacTab] = useState<HvacTab>('chillers');
  const [collapsed, setCollapsed] = useState(false);
  const [diagOpen, setDiagOpen] = useState(false);
  const [calculating, setCalculating] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [bootError, setBootError] = useState<string | null>(null);
  const [showExcel, setShowExcel] = useState(false);
  const [showDrawing, setShowDrawing] = useState(false);
  const [showNewModal, setShowNewModal] = useState(false);
  const [reviewMode, setReviewMode] = useState(false);
  const suiteEdition = project?.suiteState?.activeEdition || null;
  const setSuiteEdition = (ed: string | null) => {
    setProject((p) => {
      if (!p) return p;
      const prev: SuiteProjectState = p.suiteState || { valuesByMid: {}, declaredByMid: {}, projectInfo: {} };
      return { ...p, suiteState: { ...prev, activeEdition: ed } };
    });
  };
  const updateSuiteState = (updater: (prev: SuiteProjectState) => SuiteProjectState) => {
    setDirty(true);
    setProject((p) => {
      if (!p) return p;
      const prev: SuiteProjectState = p.suiteState || { valuesByMid: {}, declaredByMid: {}, projectInfo: {} };
      return { ...p, suiteState: updater(prev) };
    });
  };
  const [provModal, setProvModal] = useState<FormulaProvenance | null>(null);
  const [drawer, setDrawer] = useState<{ kind: 'chiller' | 'vrf'; id: string } | null>(null);
  const [currentFilePath, setCurrentFilePath] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);
  const [undoStack, setUndoStack] = useState<Project[]>([]);
  const [redoStack, setRedoStack] = useState<Project[]>([]);
  const [recentFiles, setRecentFiles] = useState<RecentEntry[]>(() => {
    try { return JSON.parse(localStorage.getItem(RECENT_KEY) || '[]') as RecentEntry[]; } catch { return []; }
  });
  const [updateInfo, setUpdateInfo] = useState<UpdateCheckResult | null>(null);
  const [showUpdateModal, setShowUpdateModal] = useState(false);
  const [showBugModal, setShowBugModal] = useState(false);
  const [crashLog, setCrashLog] = useState<{ path: string; content: string; engineVersion: string } | null>(null);
  const [bugIncludeProject, setBugIncludeProject] = useState(false);
  const [fbCfg, setFbCfg] = useState<FeedbackConfig>({ reportUrl: '', token: '', statsEnabled: false, installId: '' });
  const [fbCategory, setFbCategory] = useState('問題回報');
  const [fbDesc, setFbDesc] = useState('');
  const [fbContact, setFbContact] = useState('');
  const [fbSending, setFbSending] = useState(false);
  const [showFbSettings, setShowFbSettings] = useState(false);
  const [hourlyPasteText, setHourlyPasteText] = useState('');
  const [recoveredCrashBanner, setRecoveredCrashBanner] = useState(false);

  const recordRecent = (name: string, filePath: string | null) => {
    if (!filePath) return;
    setRecentFiles((prev) => {
      const next = [{ name, filePath, savedAt: new Date().toLocaleString() }, ...prev.filter((x) => x.filePath !== filePath)].slice(0, 8);
      try { localStorage.setItem(RECENT_KEY, JSON.stringify(next)); } catch { /* ignore */ }
      return next;
    });
  };

  useEffect(() => {
    if (!window.eewhDesktop?.checkForUpdates) return;
    const t = setTimeout(() => {
      window.eewhDesktop?.checkForUpdates?.().then((res) => { if (res?.hasUpdate) setUpdateInfo(res); }).catch(() => {});
    }, 1500);
    return () => clearTimeout(t);
  }, []);

  useEffect(() => { document.documentElement.setAttribute('data-theme', theme); }, [theme]);
  useEffect(() => {
    let ok = true;
    const boot = async () => {
      try {
        const rs = await fetchRulesets();
        let saved: Project | null = null;
        try {
          const raw = localStorage.getItem(AUTOSAVE_KEY);
          if (raw) {
            const parsed = JSON.parse(raw) as Project;
            if (parsed && parsed.meta && Array.isArray(parsed.scenarios) && parsed.scenarios.length > 0) saved = parsed;
          }
        } catch { /* ignore corrupt autosave */ }
        if (saved) {
          const calc = await calculateProject(saved);
          const wasDirtyCrash = (() => { try { return localStorage.getItem('eewh_bers_dirty_v1') === '1'; } catch { return false; } })();
          if (ok) {
            setRulesets(rs);
            setProject(calc.project);
            setComparisons(calc.comparisons);
            if (wasDirtyCrash) setRecoveredCrashBanner(true);
            else notify('已自動恢復上次未關閉的專案進度。');
          }
        } else {
          const demo = await fetchDemoProject();
          if (ok) { setRulesets(rs); setProject(demo.project); setComparisons(demo.comparisons); }
        }
      } catch (e) {
        if (ok) setBootError(e instanceof Error ? e.message : '無法連線至本機 Python 引擎 (127.0.0.1:8788)');
      }
    };
    boot();
    return () => { ok = false; };
  }, []);

  useEffect(() => {
    if (!project) return;
    try {
      localStorage.setItem(AUTOSAVE_KEY, JSON.stringify(project));
    } catch {
      try {
        const slim: Project = {
          ...project,
          appendixPhotos: [],
          scenarios: project.scenarios.map((s) => ({
            ...s,
            hvac: { ...s.hvac, savingTechs: s.hvac.savingTechs.map((t) => ({ ...t, evidenceImages: [] })) },
          })),
        };
        localStorage.setItem(AUTOSAVE_KEY, JSON.stringify(slim));
      } catch { /* ignore */ }
    }
  }, [project]);

  useEffect(() => {
    try { localStorage.setItem('eewh_bers_dirty_v1', dirty ? '1' : '0'); } catch { /* ignore */ }
    const onUnload = (e: BeforeUnloadEvent) => {
      if (!dirty) return;
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', onUnload);
    return () => window.removeEventListener('beforeunload', onUnload);
  }, [dirty]);

  const activeScn = useMemo(() => project?.scenarios.find((s) => s.id === project.activeScenarioId) || project?.scenarios[0] || null, [project]);
  const notify = (m: string) => { setToast(m); setTimeout(() => setToast((c) => (c === m ? null : c)), 4500); };

  const runCalc = async (override?: Project) => {
    const tgt = override || project;
    if (!tgt) return;
    setCalculating(true);
    try { const r = await calculateProject(tgt); setProject(r.project); setComparisons(r.comparisons); notify('全部方案已完成重算。'); }
    catch (e) { notify(`計算失敗：${e instanceof Error ? e.message : String(e)}`); }
    finally { setCalculating(false); }
  };

  const handleSaveProject = async (saveAs = false) => {
    if (!project) return;
    const safeName = (project.meta.projectName || 'EEWH_BERS_專案').replace(/[\\/:*?"<>|]/g, '_');
    const defaultName = `${safeName}.eewh.json`;
    const content = JSON.stringify(project, null, 2);
    try {
      if (window.eewhDesktop?.saveProjectFile) {
        const res = await window.eewhDesktop.saveProjectFile({ defaultName, content, currentPath: currentFilePath, saveAs });
        if (!res) return;
        setCurrentFilePath(res.filePath);
        setDirty(false);
        recordRecent(project.meta.projectName, res.filePath);
        notify(`已儲存專案檔：${res.filePath}`);
      } else {
        const blob = new Blob([content], { type: 'application/json;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const a = Object.assign(document.createElement('a'), { href: url, download: defaultName });
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
        setDirty(false);
        notify(`已下載專案檔：${defaultName}`);
      }
    } catch (e) {
      notify(`儲存失敗：${e instanceof Error ? e.message : String(e)}`);
    }
  };

  const loadProjectFromRawText = async (text: string, filePath: string | null, sourceLabel = '開啟') => {
    try {
      const parsed = JSON.parse(text) as Record<string, unknown>;
      // Seamless zero-button compatibility with legacy `.eewh` / `.json` format
      if (parsed && typeof parsed === 'object' && 'methods' in parsed && !('scenarios' in parsed)) {
        const res = await importLegacySuiteProject(parsed);
        const calc = await calculateProject(res.project);
        setProject(calc.project);
        setComparisons(calc.comparisons);
        setCurrentFilePath(null);
        setDirty(true);
        setUndoStack([]);
        setRedoStack([]);
        setDrawer(null);
        setRecoveredCrashBanner(false);
        if (res.activeEdition) setSuiteEdition(res.activeEdition);
        notify(res.summary);
        return;
      }
      const studioPrj = parsed as unknown as Project;
      if (!studioPrj || !studioPrj.meta || !Array.isArray(studioPrj.scenarios) || studioPrj.scenarios.length === 0) {
        throw new Error('檔案格式不符（非有效的 EEWH-BERS 或舊版 .eewh 專案檔）。');
      }
      const calc = await calculateProject(studioPrj);
      setProject(calc.project);
      setComparisons(calc.comparisons);
      setCurrentFilePath(filePath);
      setDirty(false);
      setUndoStack([]);
      setRedoStack([]);
      setDrawer(null);
      setRecoveredCrashBanner(false);
      recordRecent(calc.project.meta.projectName, filePath);
      notify(`已${sourceLabel}專案：${calc.project.meta.projectName}`);
    } catch (e) {
      notify(`${sourceLabel}專案失敗：${e instanceof Error ? e.message : String(e)}`);
    }
  };

  const handleOpenProject = async () => {
    if (dirty && !window.confirm('目前專案有尚未儲存的變更，確定要開啟其他專案檔嗎？')) return;
    if (window.eewhDesktop?.openProjectFile) {
      const picked = await window.eewhDesktop.openProjectFile();
      if (picked) await loadProjectFromRawText(picked.content, picked.filePath, '開啟');
    } else {
      const inp = document.createElement('input');
      inp.type = 'file';
      inp.accept = '.json,.eewh.json,.eewh';
      inp.onchange = async () => {
        const file = inp.files?.[0];
        if (!file) return;
        await loadProjectFromRawText(await file.text(), null, '開啟');
      };
      inp.click();
    }
  };

  const handleNewProject = () => {
    if (!project || !rulesets) return;
    if (dirty && !window.confirm('目前專案有尚未儲存的變更，確定要建立新專案嗎？')) return;
    setShowNewModal(true);
  };

  const handleCreateStarter = async (kind: StarterTemplateKind) => {
    if (!project || !rulesets) return;
    const starter = buildStarterProject(kind, project.assessmentMode, project.rulesetId, rulesets.defaultCatalog || []);
    setShowNewModal(false);
    setCurrentFilePath(null);
    setDirty(false);
    setDrawer(null);
    setSection('project');
    await runCalc(starter);
    notify(`已建立「${starter.meta.projectName}」，請依序確認設定與設備表。`);
  };

  const dupItem = <T extends { id: string; tag?: string; name?: string }>(arr: T[], id: string, prefix: string): T[] => {
    const idx = arr.findIndex((x) => x.id === id);
    if (idx < 0) return arr;
    const clone: T = JSON.parse(JSON.stringify(arr[idx]));
    clone.id = uid(prefix);
    if (typeof clone.tag === 'string' && clone.tag) clone.tag = `${clone.tag}-複製`;
    if (typeof clone.name === 'string' && clone.name) clone.name = `${clone.name} (複製)`;
    const next = [...arr];
    next.splice(idx + 1, 0, clone);
    return next;
  };

  const handleOpenRecent = async (filePath: string) => {
    if (!window.eewhDesktop?.readProjectFileByPath) return;
    if (dirty && !window.confirm('目前專案有尚未儲存的變更，確定要切換專案嗎？')) return;
    const picked = await window.eewhDesktop.readProjectFileByPath(filePath);
    if (!picked) { notify('找不到該專案檔（可能已移動或刪除）。'); return; }
    try {
      const parsed = JSON.parse(picked.content) as Project;
      const calc = await calculateProject(parsed);
      setProject(calc.project);
      setComparisons(calc.comparisons);
      setCurrentFilePath(picked.filePath);
      setDirty(false);
      setUndoStack([]);
      setRedoStack([]);
      setShowNewModal(false);
      recordRecent(calc.project.meta.projectName, picked.filePath);
      notify(`已開啟最近專案：${calc.project.meta.projectName}`);
    } catch (e) {
      notify(`開啟失敗：${e instanceof Error ? e.message : String(e)}`);
    }
  };

  const handleUndo = () => {
    if (!project || undoStack.length === 0) return;
    const prev = undoStack[undoStack.length - 1];
    setUndoStack((s) => s.slice(0, -1));
    setRedoStack((s) => [...s.slice(-39), project]);
    setProject(prev);
    setDirty(true);
    notify('已復原上一步變更（Ctrl+Z）。');
  };

  const handleRedo = () => {
    if (!project || redoStack.length === 0) return;
    const next = redoStack[redoStack.length - 1];
    setRedoStack((s) => s.slice(0, -1));
    setUndoStack((s) => [...s.slice(-39), project]);
    setProject(next);
    setDirty(true);
    notify('已重做變更（Ctrl+Y）。');
  };

  const handleApplyDrawingCandidates = (picked: DrawingCandidate[]) => {
    if (!picked.length) return;
    setScn((s) => {
      const h = { ...s.hvac };
      let lgt = [...s.lighting];
      for (const c of picked) {
        const f = c.fields;
        if (c.target === 'chillers') {
          h.chillers = [...h.chillers, { id: uid('ch'), tag: String(f.tag || `CH-${h.chillers.length + 1}`), brandModel: String(f.brandModel || ''), chillerType: String(f.chillerType || '水冷變頻螺旋'), capacityUsrt: Number(f.capacityUsrt || 100), cop: Number(f.cop || 5.5), htFactor: 1, inputPowerKw: Number(f.inputPowerKw || 60), towerPowerKw: 3.7, units: Number(f.units || 1), servedSpaceIds: [], notes: `圖說:${c.location}` }];
        } else if (c.target === 'vrf') {
          h.vrfSystems = [...h.vrfSystems, { id: uid('vrf'), tag: String(f.tag || `VRF-${h.vrfSystems.length + 1}`), brandModel: '', outdoorCapacityKw: Number(f.outdoorCapacityKw || 28), indoorTotalCapacityKw: Number(f.indoorTotalCapacityKw || 28), cspf: Number(f.cspf || 5.2), inputPowerKw: 8, horizontalPipeM: 18, verticalPipeM: 4, bendCount: 4, branchCount: 2, servedAreaM2: Number(f.servedAreaM2 || 180), servedSpaceIds: [], notes: `圖說:${c.location}` }];
        } else if (c.target === 'fans') {
          h.fans = [...h.fans, { id: uid('fan'), tag: String(f.tag || `AHU-${h.fans.length + 1}`), systemType: (String(f.systemType || 'AHU') as FanUnit['systemType']), mode: 'detailed', airflowCmm: Number(f.airflowCmm || 200), staticPressurePa: Number(f.staticPressurePa || 350), motorPowerKw: Number(f.motorPowerKw || 2.2), units: Number(f.units || 1), notes: `圖說:${c.location}` }];
        } else if (c.target === 'pumps') {
          h.pumps = [...h.pumps, { id: uid('pmp'), tag: String(f.tag || `CHP-${h.pumps.length + 1}`), pumpRole: (String(f.pumpRole || 'chilled') as PumpUnit['pumpRole']), flowLpm: Number(f.flowLpm || 500), headM: Number(f.headM || 20), motorPowerKw: Number(f.motorPowerKw || 5.5), units: Number(f.units || 1), notes: `圖說:${c.location}` }];
        } else if (c.target === 'lighting') {
          lgt = [...lgt, { id: uid('lgt'), spaceId: '', spaceName: String(f.spaceName || '圖說空間'), fixtureModel: String(f.fixtureModel || 'LED 燈具'), wattsPerUnit: Number(f.wattsPerUnit || 22), quantity: Number(f.quantity || 10), controlFactor: Number(f.controlFactor || 1), notes: `圖說:${c.location}` }];
        }
      }
      return { ...s, hvac: h, lighting: lgt };
    });
    notify(`已從圖說匯入 ${picked.length} 筆設備，請按【計算】更新結果。`);
  };

  const handleOpenBugModal = async () => {
    setShowBugModal(true);
    try {
      const [log, cfg] = await Promise.all([fetchCrashLog(), fetchFeedbackConfig()]);
      setCrashLog(log);
      setFbCfg(cfg);
    } catch {
      setCrashLog(null);
    }
  };

  const handleManualUpdateCheck = async () => {
    if (!window.eewhDesktop?.checkForUpdates) { notify('目前為瀏覽器開發模式，請於桌面安裝版檢查更新。'); return; }
    const r = await window.eewhDesktop.checkForUpdates();
    setUpdateInfo(r);
    setShowUpdateModal(true);
  };

  const handleWindowDrop = async (e: React.DragEvent<HTMLDivElement>) => {
    const file = e.dataTransfer.files?.[0];
    if (!file) return;
    const lower = file.name.toLowerCase();
    if (lower.endsWith('.json') || lower.endsWith('.eewh')) {
      e.preventDefault();
      await loadProjectFromRawText(await file.text(), null, '透過拖放開啟');
    }
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const inInput = target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT');
      if (e.key === 'Escape') { setProvModal(null); setDrawer(null); setShowExcel(false); setShowDrawing(false); setShowNewModal(false); setShowBugModal(false); setShowUpdateModal(false); }
      else if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); runCalc(); }
      else if ((e.ctrlKey || e.metaKey) && (e.key === 's' || e.key === 'S')) { e.preventDefault(); handleSaveProject(e.shiftKey); }
      else if ((e.ctrlKey || e.metaKey) && (e.key === 'o' || e.key === 'O')) { e.preventDefault(); handleOpenProject(); }
      else if (!inInput && (e.ctrlKey || e.metaKey) && !e.shiftKey && (e.key === 'z' || e.key === 'Z')) { e.preventDefault(); handleUndo(); }
      else if (!inInput && (e.ctrlKey || e.metaKey) && (e.key === 'y' || e.key === 'Y' || (e.shiftKey && (e.key === 'z' || e.key === 'Z')))) { e.preventDefault(); handleRedo(); }
      else if (e.altKey && e.key >= '1' && e.key <= '8') setSection((['project', 'spaces', 'hvac', 'lighting', 'envelope', 'extras', 'overview', 'export'] as NavSection[])[Number(e.key) - 1]);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  });

  if (bootError) return <div className="card" style={{ maxWidth: 620, margin: '40px auto', padding: 28 }}><h2>無法連線至 EEWH-BERS 引擎</h2><p className="status-danger">{bootError}</p><button type="button" className="btn-primary" onClick={() => window.location.reload()}>重新連線</button></div>;
  if (!project || !activeScn || !rulesets) return <div style={{ padding: 40, textAlign: 'center' }}>正在啟動 EEWH-BERS Studio…</div>;

  const setPrj = (fn: (p: Project) => Project) => {
    setDirty(true);
    setProject((p) => {
      if (!p) return p;
      setUndoStack((st) => [...st.slice(-39), p]);
      setRedoStack([]);
      const n = fn(p);
      return { ...n, scenarios: n.scenarios.map((s) => ({ ...s, stale: true })) };
    });
  };
  const setScn = (fn: (s: Scenario) => Scenario) => {
    setDirty(true);
    setProject((p) => {
      if (!p) return p;
      setUndoStack((st) => [...st.slice(-39), p]);
      setRedoStack([]);
      return { ...p, scenarios: p.scenarios.map((s) => s.id === p.activeScenarioId ? { ...fn(s), stale: true } : s) };
    });
  };
  const patchList = <T extends { id: string }>(arr: T[], id: string, patch: Partial<T>) => arr.map((x) => x.id === id ? { ...x, ...patch } : x);

  const applyCatalog = (c: CatalogItem) => {
    if (c.category === 'chiller') { setScn((s) => ({ ...s, hvac: { ...s.hvac, chillers: [...s.hvac.chillers, { id: uid('ch'), tag: `CH-${s.hvac.chillers.length + 1}`, brandModel: `${c.brand} ${c.model}`.trim(), chillerType: c.chillerType || '水冷螺旋', capacityUsrt: c.capacityUsrt || 80, cop: c.cop || 5.5, htFactor: 1, inputPowerKw: c.powerKw || 50, towerPowerKw: 3.7, units: 1, servedSpaceIds: [], notes: c.notes }] } })); setSection('hvac'); setHvacTab('chillers'); }
    else if (c.category === 'vrf') { setScn((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: [...s.hvac.vrfSystems, { id: uid('vrf'), tag: `VRF-${s.hvac.vrfSystems.length + 1}`, brandModel: `${c.brand} ${c.model}`.trim(), outdoorCapacityKw: c.capacityKw || 28, indoorTotalCapacityKw: c.capacityKw || 28, cspf: c.cspf || 4.8, inputPowerKw: c.powerKw || 8, horizontalPipeM: 15, verticalPipeM: 3, bendCount: 4, branchCount: 2, servedAreaM2: 180, servedSpaceIds: [], notes: c.notes }] } })); setSection('hvac'); setHvacTab('vrf'); }
    else if (c.category === 'individual') { setScn((s) => ({ ...s, hvac: { ...s.hvac, individualUnits: [...s.hvac.individualUnits, { id: uid('ind'), tag: `AC-${s.hvac.individualUnits.length + 1}`, brandModel: `${c.brand} ${c.model}`.trim(), acCategory: 'split', capacityKw: c.capacityKw || 7.1, cspf: c.cspf || 5.5, inputPowerKw: c.powerKw || 1.8, efficiencyTier: (c.efficiencyTier || 1) as 1 | 2 | 3 | 4 | 5, units: 1, servedAreaM2: 60, servedSpaceIds: [], notes: c.notes }] } })); setSection('hvac'); setHvacTab('individual'); }
    else { setScn((s) => ({ ...s, lighting: [...s.lighting, { id: uid('lgt'), spaceId: project.spaces[0]?.id || '', spaceName: project.spaces[0]?.name || '', fixtureModel: `${c.brand} ${c.model}`.trim(), wattsPerUnit: c.watts || 36, quantity: 10, controlFactor: 1, notes: c.notes }] })); setSection('lighting'); }
    notify(`已將「${c.model}」帶入目前方案。`);
  };

  const handleSwitchMode = (mode: AssessmentMode) => {
    setSuiteEdition(null);
    if (project.assessmentMode === mode) return;
    const nextRuleset: Project['rulesetId'] =
      mode === 'eac_only'
        ? (project.rulesetId === 'bersn_2024' || project.rulesetId === 'eberse_2024' ? 'eewh_2023_bc' : project.rulesetId)
        : (project.rulesetId === 'eewh_2019_bc' || project.rulesetId === 'eewh_2023_bc' ? 'eberse_2024' : project.rulesetId);
    const updated: Project = {
      ...project,
      assessmentMode: mode,
      rulesetId: nextRuleset,
      scenarios: project.scenarios.map((s) => ({ ...s, stale: true })),
    };
    if (mode === 'eac_only' && (section === 'lighting' || section === 'envelope' || section === 'extras')) {
      setSection('hvac');
    }
    setProject(updated);
    runCalc(updated);
    notify(mode === 'eac_only' ? '已切換為【綠建築空調 EAC / RS42】模式（照明與外殼資料仍保留）。' : '已切換為【完整建築能效 BERS】模式。');
  };

  const handleRenameScenario = (id: string, name: string) => {
    setProject((p) => p ? { ...p, scenarios: p.scenarios.map((s) => s.id === id ? { ...s, name } : s) } : p);
    notify(`已重新命名方案為「${name}」。`);
  };

  const handleDuplicateScenario = (id: string) => {
    const idx = project.scenarios.findIndex((s) => s.id === id);
    if (idx < 0) return;
    const src = project.scenarios[idx];
    const cl: Scenario = { ...JSON.parse(JSON.stringify(src)), id: uid('scn'), name: `${src.name} (複製)`, role: 'option', stale: true };
    const next = [...project.scenarios];
    next.splice(idx + 1, 0, cl);
    setProject({ ...project, scenarios: next, activeScenarioId: cl.id });
    setDrawer(null);
    notify(`已複製「${src.name}」為「${cl.name}」。`);
  };

  const handleDeleteScenario = (id: string) => {
    if (project.scenarios.length <= 1) { notify('至少需保留 1 個評估方案，無法刪除。'); return; }
    const target = project.scenarios.find((s) => s.id === id);
    const next = project.scenarios.filter((s) => s.id !== id);
    const nextActive = project.activeScenarioId === id ? next[0].id : project.activeScenarioId;
    const updated = { ...project, scenarios: next, activeScenarioId: nextActive };
    setProject(updated);
    setDrawer(null);
    runCalc(updated);
    notify(`已刪除方案「${target?.name || ''}」。`);
  };

  const handleReorderScenarios = (fromIdx: number, toIdx: number) => {
    if (fromIdx === toIdx || fromIdx < 0 || toIdx < 0 || fromIdx >= project.scenarios.length || toIdx >= project.scenarios.length) return;
    const next = [...project.scenarios];
    const [moved] = next.splice(fromIdx, 1);
    next.splice(toIdx, 0, moved);
    const updated = { ...project, scenarios: next };
    setProject(updated);
    runCalc(updated);
    notify(`已調整「${moved.name}」排序。`);
  };

  const handleSetScenarioRole = (id: string, role: Scenario['role']) => {
    setProject((p) => p ? { ...p, scenarios: p.scenarios.map((s) => s.id === id ? { ...s, role } : s) } : p);
  };

  const diags = activeScn.result?.diagnostics || [];
  const drawerChiller = drawer?.kind === 'chiller' ? activeScn.hvac.chillers.find((x) => x.id === drawer.id) : undefined;
  const drawerVrf = drawer?.kind === 'vrf' ? activeScn.hvac.vrfSystems.find((x) => x.id === drawer.id) : undefined;

  return (
    <div className="app-shell" onDragOver={(e) => { if (e.dataTransfer.types.includes('Files')) e.preventDefault(); }} onDrop={handleWindowDrop}>
      <TopBar
        project={project} theme={theme} calculating={calculating} dirty={dirty} currentFilePath={currentFilePath}
        reviewMode={reviewMode} canUndo={undoStack.length > 0} canRedo={redoStack.length > 0}
        onToggleTheme={() => setTheme((t) => t === 'light' ? 'dark' : 'light')}
        onSwitchMode={handleSwitchMode}
        onToggleReviewMode={() => { setSuiteEdition(null); setReviewMode((v) => !v); }}
        onUndo={handleUndo}
        onRedo={handleRedo}
        onNewProject={handleNewProject}
        onOpenProject={handleOpenProject}
        onSaveProject={handleSaveProject}
        onSelectScenario={(id) => { setProject({ ...project, activeScenarioId: id }); setDrawer(null); }}
        onAddScenario={() => { const cl: Scenario = { ...JSON.parse(JSON.stringify(activeScn)), id: uid('scn'), name: `方案 ${project.scenarios.length + 1}`, role: 'option', stale: true }; setProject({ ...project, scenarios: [...project.scenarios, cl], activeScenarioId: cl.id }); notify(`已建立「${cl.name}」（右鍵可改名/複製/刪除，可拖曳排序）。`); }}
        onRenameScenario={handleRenameScenario}
        onDuplicateScenario={handleDuplicateScenario}
        onDeleteScenario={handleDeleteScenario}
        onReorderScenarios={handleReorderScenarios}
        onSetScenarioRole={handleSetScenarioRole}
        onOpenCompare={() => { setReviewMode(false); setSection('overview'); }}
        onOpenExcelImport={() => setShowExcel(true)}
        onOpenDrawingImport={() => setShowDrawing(true)}
        onCalculate={() => runCalc()}
        onOpenExport={() => { setReviewMode(false); setSection('export'); }}
      />

      <div className={`shell-body ${collapsed ? 'rail-collapsed' : ''}`}>
        <LeftRail project={project} activeScenario={activeScn} activeSection={section} collapsed={collapsed} onSelectSection={(s) => { setSuiteEdition(null); setReviewMode(false); setSection(s); setDrawer(null); }} onToggleCollapse={() => setCollapsed((c) => !c)} onEnableFullBers={() => handleSwitchMode('bers_full')} />

        <div className="main-column">
          {!suiteEdition && <KpiStrip project={project} scenario={activeScn} onInspectMetric={setProvModal} />}
          <div className="workspace-split">
            <main className="workspace-content">
              {toast && <div className="badge-ok" style={{ padding: '7px 12px', borderRadius: 6, alignSelf: 'flex-start' }}>{toast}</div>}
              {updateInfo?.hasUpdate && (
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '8px 12px', borderRadius: 8, background: 'var(--status-warn-bg)', color: 'var(--status-warn-fg)', fontSize: 12.5 }}>
                  <span>發現新版本 <strong>{updateInfo.latestVersion}</strong>（目前 {updateInfo.currentVersion}）</span>
                  <button type="button" style={{ fontSize: 12, padding: '3px 10px' }} onClick={() => setShowUpdateModal(true)}>查看更新說明與下載</button>
                </div>
              )}

              {/* Unified contextual edition strip inside the 2 main modes (EEWH vs BERS) */}
              <div style={{ display: 'flex', alignItems: 'center', gap: 5, flexWrap: 'wrap', padding: '6px 10px', borderRadius: 8, background: 'var(--surface-elevated)', border: '1px solid var(--color-border)' }}>
                <span style={{ fontSize: 11.5, fontWeight: 700, color: 'var(--color-muted-foreground)', marginRight: 2 }}>
                  {project.assessmentMode === 'eac_only' ? '綠建築模組：' : '能效模組：'}
                </span>
                <button
                  type="button"
                  className={`subtab-btn ${!suiteEdition ? 'active' : ''}`}
                  style={{ padding: '4px 9px', fontSize: 12 }}
                  onClick={() => setSuiteEdition(null)}
                >
                  {project.assessmentMode === 'eac_only' ? '多方案空調工作台（照片嵌圖＋14頁Excel）' : '多方案 BERS 工作台（比較＋PASC匯入）'}
                </button>
                {(project.assessmentMode === 'eac_only'
                  ? [
                      ['2026 綠建築', '2026 EEWH 綠建築評估手冊'],
                      ['2023 綠建築', '2023 EEWH 綠建築評估手冊'],
                      ['2019 綠建築', '2019 EEWH 綠建築評估手冊'],
                      ['2015 綠建築', '2015 EEWH 綠建築評估手冊'],
                      ['2012 綠建築', '2012 EEWH 綠建築評估手冊'],
                      ['技術規則', '建築技術規則 綠建築專章（節能）'],
                    ]
                  : [
                      ['2024 BERS 全法（BERSe電費單／R-BERSn／RU／ERP）', '2024 BERS 建築能效評估手冊'],
                      ['2022 BERS／EB', '2022 BERS／EEWH-EB'],
                      ['計算工具（EEV／EAC／EL）', '計算工具（EEV／EAC／EL）'],
                    ]
                ).map(([label, ed]) => (
                  <button
                    key={ed}
                    type="button"
                    className={`subtab-btn ${suiteEdition === ed ? 'active' : ''}`}
                    style={{ padding: '4px 9px', fontSize: 12 }}
                    onClick={() => { setReviewMode(false); setSuiteEdition(ed); }}
                  >
                    {label}
                  </button>
                ))}
              </div>

              {recoveredCrashBanner && (
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, padding: '8px 12px', borderRadius: 8, background: 'var(--status-warn-bg)', color: 'var(--status-warn-fg)', border: '1px solid var(--status-warn-fg)', fontSize: 12.5 }}>
                  <span><strong>已自動還原上次異常關閉前尚未存檔的專案進度</strong>（建議按 <code>Ctrl+S</code> 正式存檔）。</span>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <button type="button" style={{ fontSize: 12, padding: '3px 9px' }} onClick={() => setRecoveredCrashBanner(false)}>保留並繼續</button>
                    <button type="button" style={{ fontSize: 12, padding: '3px 9px' }} onClick={async () => {
                      setRecoveredCrashBanner(false);
                      try { localStorage.removeItem(AUTOSAVE_KEY); localStorage.setItem('eewh_bers_dirty_v1', '0'); } catch { /* ignore */ }
                      const demo = await fetchDemoProject();
                      setProject(demo.project);
                      setComparisons(demo.comparisons);
                      setDirty(false);
                      notify('已放棄自動復原進度並回到預設示範專案。');
                    }}>放棄並載入範例</button>
                  </div>
                </div>
              )}

              {suiteEdition ? (
                <SuiteWorkbench
                  project={project}
                  selectedEdition={suiteEdition}
                  activeScenarioResult={activeScn?.result || null}
                  onChangeSuiteState={updateSuiteState}
                  onNotify={notify}
                />
              ) : reviewMode ? (
                <ReviewModePanel project={project} scenario={activeScn} onNotify={notify} />
              ) : (
                <>
              {section === 'project' && (
                <div className="card">
                  <div className="card-header">
                    <h2 className="card-title">01 專案與法規設定</h2>
                    <div className="segmented">
                      <button type="button" className={project.assessmentMode === 'eac_only' ? 'active' : ''} onClick={() => handleSwitchMode('eac_only')}>僅算綠建築空調 EAC / RS42</button>
                      <button type="button" className={project.assessmentMode === 'bers_full' ? 'active' : ''} onClick={() => handleSwitchMode('bers_full')}>完整建築能效 BERS</button>
                    </div>
                  </div>
                  <div className="form-grid">
                    <div className="field"><label>評估制度與法規版本</label><select value={project.rulesetId} onChange={(e) => setPrj((p) => ({ ...p, rulesetId: e.target.value as Project['rulesetId'] }))}>{rulesets.rulesets.map((r) => <option key={r.id} value={r.id}>{r.label}</option>)}</select></div>
                    <div className="field"><label>綠建築空調計分類別（RS42 / Ren2）</label><select value={project.meta.eewhCategory || 'BC'} onChange={(e) => setPrj((p) => ({ ...p, meta: { ...p.meta, eewhCategory: e.target.value as Project['meta']['eewhCategory'] } }))}><option value="BC">EEWH-BC 基本型（滿分 16 分）</option><option value="RS_DETACHED">{project.rulesetId === 'eewh_2019_bc' ? 'EEWH-2019 RS 住宿類（滿分 6 分，基準 0.80）' : 'EEWH-RS 透天住宅（滿分 5 分）'}</option><option value="RS_APARTMENT">{project.rulesetId === 'eewh_2019_bc' ? 'EEWH-2019 RS 集合住宅（同 6 分制，基準 0.80）' : 'EEWH-RS 集合住宅（滿分 4 分）'}</option><option value="GF">EEWH-GF 廠房類（Ren2×18/9 分）</option></select></div>
                    <div className="field"><label>建築類別</label><select value={project.meta.buildingType} onChange={(e) => setPrj((p) => ({ ...p, meta: { ...p.meta, buildingType: e.target.value as 'non_residential' | 'residential' } }))}><option value="non_residential">非住宅類建築</option><option value="residential">住宅類建築</option></select></div>
                    <div className="field"><label>案件名稱</label><input type="text" value={project.meta.projectName} onChange={(e) => setPrj((p) => ({ ...p, meta: { ...p.meta, projectName: e.target.value } }))} /></div>
                    <div className="field"><label>縣市（自動帶入 UR）</label><select value={project.meta.city} onChange={(e) => { const city = e.target.value; setPrj((p) => ({ ...p, meta: { ...p.meta, city, ur: rulesets.cities.find((c) => c.name === city)?.ur ?? p.meta.ur } })); }}>{rulesets.cities.map((c) => <option key={c.name} value={c.name}>{c.name} (UR={c.ur})</option>)}</select></div>
                    <div className="field"><label>城鄉係數 UR</label><input type="number" step="0.05" value={project.meta.ur} onChange={(e) => setPrj((p) => ({ ...p, meta: { ...p.meta, ur: num(e.target.value, 0.8) } }))} /></div>
                    <div className="field"><label>電力排碳係數 β1</label><input type="number" step="0.001" value={project.meta.beta1} onChange={(e) => setPrj((p) => ({ ...p, meta: { ...p.meta, beta1: num(e.target.value, 0.494) } }))} /></div>
                    <div className="field"><label>校正係數 CFe</label><input type="number" step="0.05" value={project.meta.cfe} onChange={(e) => setPrj((p) => ({ ...p, meta: { ...p.meta, cfe: num(e.target.value, 0.8) } }))} /></div>
                    <div className="field"><label>設計冷房熱負荷 (kW，HSC 檢核用)</label><input type="number" step="1" placeholder="選填或自動加總空間負荷" value={project.meta.designCoolingLoadKw ?? ''} onChange={(e) => setPrj((p) => ({ ...p, meta: { ...p.meta, designCoolingLoadKw: e.target.value ? num(e.target.value) : null } }))} /></div>
                    <div className="field"><label>HSC 主機容量檢核建築類別</label><select value={project.meta.hscBuildingClass || 'general'} onChange={(e) => setPrj((p) => ({ ...p, meta: { ...p.meta, hscBuildingClass: e.target.value as Project['meta']['hscBuildingClass'] } }))}><option value="general">一般建築（上限 ≤ 1.35）</option><option value="high_load">高負荷建築（上限 ≤ 1.50）</option><option value="special">特殊場所（上限 ≤ 2.00）</option></select></div>
                    <div className="field"><label>建築地址</label><input type="text" value={project.meta.address} onChange={(e) => setPrj((p) => ({ ...p, meta: { ...p.meta, address: e.target.value } }))} /></div>
                  </div>
                </div>
              )}

              {section === 'spaces' && (
                <div className="card">
                  <SchemaGrid<SpaceItem>
                    title="02 樓層與空間耗能分區（全方案共用）"
                    rows={project.spaces}
                    pasteHint="支援從 Excel 複製「樓層/名稱/面積/間數」Ctrl+V 貼上"
                    addLabel="新增空間"
                    extraToolbar={<button type="button" onClick={() => setShowExcel(true)}>匯入 Excel</button>}
                    columns={[
                      { key: 'floor', label: '樓層', type: 'text', width: 68 },
                      { key: 'name', label: '空間名稱', type: 'text' },
                      { key: 'count', label: '間數', type: 'number', width: 68, min: 1 },
                      { key: 'areaM2', label: '單間面積(m²)', type: 'number', width: 100, step: '0.1', min: 0, cellTone: (r) => r.areaM2 <= 0 ? 'danger' : undefined },
                      { key: 'tot', label: '合計(m²)', type: 'computed', width: 92, render: (r) => <strong>{(r.areaM2 * r.count).toFixed(1)}</strong> },
                      { key: 'zoneCode', label: '耗能分區', type: 'select', width: 205, options: rulesets.zones.map((z) => ({ value: z.code, label: z.label })), onPatch: (_r, v) => ({ zoneCode: String(v), isExempt: Boolean(rulesets.zones.find((z) => z.code === v)?.exempt) }) },
                      { key: 'isAirConditioned', label: '空調', type: 'checkbox', width: 52 },
                      { key: 'isExempt', label: '免評', type: 'checkbox', width: 52 },
                      { key: 'designCoolingLoadKw', label: '負荷kW', type: 'number', width: 85, step: '0.1', placeholder: '選填' },
                    ]}
                    onUpdateRow={(id, patch) => setPrj((p) => ({ ...p, spaces: patchList(p.spaces, id, patch) }))}
                    onAddRow={() => setPrj((p) => ({ ...p, spaces: [...p.spaces, { id: uid('spc'), floor: '1F', name: `新空間 ${p.spaces.length + 1}`, count: 1, areaM2: 100, ceilingHeightM: 3, zoneCode: 'B2_OFFICE', isAirConditioned: true, isExempt: false, sourceTag: 'manual' }] }))}
                    onDuplicateRow={(id) => setPrj((p) => ({ ...p, spaces: dupItem(p.spaces, id, 'spc') }))}
                    onDeleteRow={(id) => setPrj((p) => ({ ...p, spaces: p.spaces.filter((x) => x.id !== id) }))}
                    onPasteRows={(lines) => { const add = lines.map((c) => ({ id: uid('spc'), floor: c[0] || '1F', name: c[1] || '貼上空間', count: Math.max(1, parseInt(c[3] || '1', 10) || 1), areaM2: Math.max(0, num(c[2] || c[1])), ceilingHeightM: 3, zoneCode: 'B2_OFFICE', isAirConditioned: true, isExempt: false, sourceTag: 'paste' })); setPrj((p) => ({ ...p, spaces: [...p.spaces, ...add] })); notify(`已貼上 ${add.length} 筆空間。`); }}
                  />
                </div>
              )}

              {section === 'hvac' && (() => {
                const is2019 = project.rulesetId === 'eewh_2019_bc';
                const verKey: '2019' | '2023' = is2019 ? '2019' : '2023';
                const activeSavingTechRules = rulesets.savingTechsByVersion?.[verKey] || rulesets.savingTechs;
                const activePdTable = rulesets.pdTablesByVersion?.[verKey] || [];
                const pdPaMap = Object.fromEntries(activePdTable.map((x) => [x.code, x.pdPa]));
                const chillerAreaSum = activeScn.hvac.chillers.reduce((acc, ch) => acc + (ch.servedAreaM2 || 0), 0) || activeScn.hvac.centralServedAreaM2 || 0;
                const vrfAreaSum = activeScn.hvac.vrfSystems.reduce((acc, v) => acc + (v.servedAreaM2 || 0), 0);
                const totalCentralArea = chillerAreaSum + vrfAreaSum;
                const totalChillerUsrt = activeScn.hvac.chillers.reduce((acc, ch) => acc + ch.capacityUsrt * Math.max(1, ch.units), 0);
                const waterCooledUsrt = activeScn.hvac.chillers.reduce((acc, ch) => acc + ((ch.chillerType || '').includes('氣冷') ? 0 : ch.capacityUsrt * Math.max(1, ch.units)), 0);
                const climateIdx = ['台北市', '新北市', '基隆市', '桃園市', '新竹市', '新竹縣', '宜蘭縣'].includes(project.meta.city) ? 0
                  : ['苗栗縣', '台中市', '彰化縣', '南投縣', '雲林縣', '花蓮縣'].includes(project.meta.city) ? 1 : 2;
                const computeFanPfci = (f: FanUnit) => {
                  const sub = (f.fanSubType === 'ahu' || !f.fanSubType) && f.systemType === 'FCU' ? 'fcu_concealed' : (f.fanSubType || 'ahu');
                  const saiLps = (f.airflowCmm || 0) * 1000 / 60;
                  if (saiLps <= 0) return 0;
                  const coeffMap: Record<string, number> = { ahu: 0.0021, fcu_concealed: 0.000841, fcu_exposed: 0.000663, split_concealed: 0.000448, split_exposed: 0.000194 };
                  let pwi = saiLps * (coeffMap[sub] ?? 0.0021);
                  if (sub === 'ahu') {
                    const pdPa = (f.pdItems || []).reduce((s, c) => s + (pdPaMap[c] || 0), 0) + (f.pdCustomPa || 0);
                    pwi += (pdPa * saiLps) / 650000;
                  }
                  const fme = Math.max(0.5, Math.min(1.0, f.fmeEfficiency || (sub === 'ahu' ? 0.865 : 1.0)));
                  return (pwi / fme) * Math.max(1, f.units);
                };
                const computePumpPpci = (p: PumpUnit) => {
                  const isCond = p.pumpRole === 'condenser';
                  const rt = (p.servedCapacityUsrt && p.servedCapacityUsrt > 0) ? p.servedCapacityUsrt * Math.max(1, p.units) : (isCond ? (waterCooledUsrt || totalChillerUsrt) : totalChillerUsrt);
                  const kw = rt * 3.516;
                  return isCond ? (0.372 * 0.0427 * kw) : (0.698 * 0.0379 * kw);
                };
                const activeDepSet = new Set<string>();
                for (const r of activeSavingTechRules) {
                  const sel = activeScn.hvac.savingTechs.find((t) => t.code === r.code && t.enabled && t.areaRatio > 0);
                  if (sel && r.depGroup) activeDepSet.add(r.depGroup);
                }
                const depCount = activeDepSet.size;
                return (
                <div className="card">
                  <div className="card-header">
                    <h2 className="card-title">03 空調系統 EAC（{activeScn.name}）</h2>
                    <div style={{ display: 'flex', gap: 10, fontSize: 12.5, alignItems: 'center', flexWrap: 'wrap' }}>
                      <span
                        title="由冰水主機各列面積與 VRF 各列面積自動加總"
                        style={{ padding: '4px 10px', borderRadius: 6, background: 'var(--surface-elevated)', border: '1px solid var(--color-border)', fontWeight: 600 }}
                      >
                        總中央空調面積：{totalCentralArea.toFixed(1)} m²
                        <span style={{ fontWeight: 400, color: 'var(--color-muted-foreground)', marginLeft: 6 }}>
                          (冰水 {chillerAreaSum.toFixed(1)} + VRF {vrfAreaSum.toFixed(1)})
                        </span>
                      </span>
                      {is2019 ? (
                        <>
                          <label title="2019 BC 選填倍率 (1+0.1×T×Rs)">2019 T: <input type="number" step="0.1" min={0} max={1} className="num" style={{ width: 58 }} value={activeScn.hvac.eewh2019TFactor ?? 0} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, eewh2019TFactor: num(e.target.value) } }))} /></label>
                          <label title="2019 BC 選填倍率 (1+0.1×T×Rs)">Rs: <input type="number" step="0.1" min={0} max={1} className="num" style={{ width: 58 }} value={activeScn.hvac.eewh2019RsFactor ?? 0} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, eewh2019RsFactor: num(e.target.value) } }))} /></label>
                        </>
                      ) : (
                        <label>INAC: <select value={activeScn.hvac.inacFactor} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, inacFactor: num(e.target.value, 1) } }))}><option value={1}>1.0</option><option value={1.2}>1.2 (既有)</option></select></label>
                      )}
                    </div>
                  </div>
                  <div className="subtabs">
                    {([['chillers', `2.1 主機(${activeScn.hvac.chillers.length})`], ['fans', `2.2 風機(${activeScn.hvac.fans.length})`], ['pumps', `2.3 水泵(${activeScn.hvac.pumps.length})`], ['vrf', `VRF(${activeScn.hvac.vrfSystems.length})`], ['individual', `個別/箱型(${activeScn.hvac.individualUnits.length})`], ['techs', `${is2019 ? '表2-4.10' : '表2-4.8'}(${activeScn.hvac.savingTechs.filter((t) => t.enabled).length})`], ['hsc', 'HSC 逐時負荷']] as [HvacTab, string][]).map(([k, l]) => (
                      <button key={k} type="button" className={`subtab-btn ${hvacTab === k ? 'active' : ''}`} onClick={() => setHvacTab(k)}>{l}</button>
                    ))}
                  </div>

                  {hvacTab === 'chillers' && (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                      {totalChillerUsrt > 0 && totalChillerUsrt <= 50 && (
                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10, padding: '8px 12px', borderRadius: 8, background: 'var(--status-warn-bg)', color: 'var(--status-warn-fg)', fontSize: 12.5 }}>
                          <div>
                            <strong>≤ 50 USRT 中央空調簡易公式（式 2-4.15）</strong>：目前主機總容量 {totalChillerUsrt.toFixed(1)} USRT ≤ 50 USRT，預設套用 <code>EAC = 1.0 - EE</code>（無須另填大於 50RT 送風／送水功率比）。
                          </div>
                          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                            <label>計算模式:
                              <select style={{ marginLeft: 4 }} value={activeScn.hvac.smallCentralMode || 'auto'} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, smallCentralMode: e.target.value as HvacConfig['smallCentralMode'] } }))}>
                                <option value="auto">自動（≤50RT 用式 2-4.15）</option>
                                <option value="force_small">強制套用式 2-4.15</option>
                                <option value="force_standard">改用 &gt;50RT 標準詳算法</option>
                              </select>
                            </label>
                            <label>EE 值:
                              <input type="number" step="0.01" min={0} max={0.6} placeholder="自動估算" className="num" style={{ width: 76, marginLeft: 4 }} value={activeScn.hvac.smallCentralEe || ''} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, smallCentralEe: num(e.target.value, 0) } }))} />
                            </label>
                          </div>
                        </div>
                      )}
                      <SchemaGrid<ChillerUnit>
                        rows={activeScn.hvac.chillers} selectedId={drawer?.id} addLabel="新增主機" pasteHint="點列於右側編輯水塔/COPci，各主機服務面積自動彙整至頂部總中央空調面積"
                        columns={[
                          { key: 'tag', label: '編號', type: 'text', width: 86 }, { key: 'brandModel', label: '廠牌型號', type: 'text' },
                          { key: 'chillerType', label: '型式', type: 'select', width: 124, options: ['水冷離心', '水冷變頻螺旋', '水冷螺旋', '水冷渦卷', '氣冷螺旋'].map((v) => ({ value: v, label: v })) },
                          { key: 'capacityUsrt', label: '冷凍噸RT', type: 'number', width: 82, step: '0.5', min: 0 }, { key: 'cop', label: 'COP', type: 'number', width: 72, step: '0.05', min: 0, cellTone: (r) => r.cop < 0.1 ? 'danger' : r.cop < 4.5 ? 'warn' : undefined },
                          { key: 'htFactor', label: 'HTi', type: 'number', width: 62, step: '0.01', min: 0.1 }, { key: 'inputPowerKw', label: '功率kW', type: 'number', width: 76, step: '0.1', min: 0 },
                          { key: 'units', label: '台數', type: 'number', width: 52, min: 1 },
                          { key: 'backupUnits', label: '備載', type: 'number', width: 52, min: 0 },
                          { key: 'heatRejFactor', label: '散熱修正', type: 'select', width: 88, options: [{ value: 1, label: '1.0 尚可' }, { value: 0.9, label: '0.9 不良' }, { value: 0.8, label: '0.8 極差' }] },
                          { key: 'servedAreaM2', label: '面積m²', type: 'number', width: 78, step: '1', min: 0 },
                        ]}
                        onSelectRow={(r) => setDrawer({ kind: 'chiller', id: r.id })}
                        onUpdateRow={(id, patch) => setScn((s) => ({ ...s, hvac: { ...s.hvac, chillers: patchList(s.hvac.chillers, id, patch) } }))}
                        onAddRow={() => setScn((s) => ({ ...s, hvac: { ...s.hvac, chillers: [...s.hvac.chillers, { id: uid('ch'), tag: `CH-${s.hvac.chillers.length + 1}`, brandModel: '', chillerType: '水冷變頻螺旋', capacityUsrt: 100, cop: 5.8, htFactor: 1, inputPowerKw: 60.6, towerPowerKw: 3.7, units: 1, backupUnits: 0, heatRejFactor: 1, servedAreaM2: 0, servedSpaceIds: [], notes: '' }] } }))}
                        onDuplicateRow={(id) => setScn((s) => ({ ...s, hvac: { ...s.hvac, chillers: dupItem(s.hvac.chillers, id, 'ch') } }))}
                        onDeleteRow={(id) => setScn((s) => ({ ...s, hvac: { ...s.hvac, chillers: s.hvac.chillers.filter((x) => x.id !== id) } }))}
                        onPasteRows={(ls) => { setScn((s) => ({ ...s, hvac: { ...s.hvac, chillers: [...s.hvac.chillers, ...ls.map((c, i) => ({ id: uid('ch'), tag: c[0] || `CH-${i + 1}`, brandModel: c[1] || '', chillerType: c[2] || '水冷螺旋', capacityUsrt: num(c[3], 80), cop: num(c[4], 5.2), htFactor: 1, inputPowerKw: num(c[5]), towerPowerKw: 3.7, units: Math.max(1, parseInt(c[6] || '1', 10) || 1), backupUnits: 0, heatRejFactor: 1, servedAreaM2: num(c[7], 0), servedSpaceIds: [], notes: '' }))] } })); notify(`已貼上 ${ls.length} 台主機。`); }}
                      />
                      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center', fontSize: 12, padding: '6px 10px', borderRadius: 6, background: 'var(--surface-elevated)', border: '1px solid var(--color-border)' }}>
                        <strong>開窗負荷懲罰 BW（2024 BERS 附錄二式 7，TOR ≥ 0.50 時生效）</strong>
                        <label>TOR: <input type="number" step="0.05" min={0} max={1} className="num" style={{ width: 62 }} value={activeScn.hvac.bwTorRatio ?? 0} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, bwTorRatio: num(e.target.value, 0) } }))} /></label>
                        <label>HOR: <input type="number" step="0.05" min={0} max={1} className="num" style={{ width: 62 }} value={activeScn.hvac.bwHorRatio ?? 0} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, bwHorRatio: num(e.target.value, 0) } }))} /></label>
                        <label>樓層 Fn: <input type="number" step="1" min={1} className="num" style={{ width: 54 }} value={activeScn.hvac.bwFloors ?? 1} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, bwFloors: Math.max(1, Math.round(num(e.target.value, 1))) } }))} /></label>
                        <span style={{ color: 'var(--color-muted-foreground)' }}>
                          → BW = {((activeScn.hvac.bwTorRatio || 0) >= 0.5 ? (1 + ((activeScn.hvac.bwTorRatio || 0) - 0.5) / 1.5 + (activeScn.hvac.bwHorRatio || 0) / Math.max(1, activeScn.hvac.bwFloors || 1)) : 1).toFixed(3)}（備載主機計入 HC、不計入 Ps 與 PPc）
                        </span>
                      </div>
                    </div>
                  )}
                  {hvacTab === 'fans' && (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                      <div style={{ fontSize: 12, color: 'var(--color-muted-foreground)', padding: '6px 10px', borderRadius: 6, background: 'var(--surface-elevated)', border: '1px solid var(--color-border)' }}>
                        <strong>法定基準鎖定（式 2-4.13b / 2-4.14）</strong>：PFci = PWi / FMe 由後台依送風機型式、風量與 <strong>{is2019 ? '2019 表 2-4.9' : '2023 表 2-4.7'} 壓降調整值 PD</strong> 自動計算，不可手動修改。
                      </div>
                      <SchemaGrid<FanUnit>
                        rows={activeScn.hvac.fans} addLabel="新增風機"
                        columns={[
                          { key: 'tag', label: '編號', type: 'text', width: 84 },
                          { key: 'fanSubType', label: '送風機型式(式2-4.14)', type: 'select', width: 170, options: [
                            { value: 'ahu', label: '空調箱 AHU (0.0021+PD)' },
                            { value: 'fcu_concealed', label: '隱藏式 FCU (0.000841)' },
                            { value: 'fcu_exposed', label: '露明式 FCU (0.000663)' },
                            { value: 'split_concealed', label: '隱藏分離室內機 (0.000448)' },
                            { value: 'split_exposed', label: '露明分離室內機 (0.000194)' },
                          ] },
                          { key: 'airflowCmm', label: '風量CMM', type: 'number', min: 0, width: 84 },
                          { key: 'motorPowerKw', label: 'PFi(kW)', type: 'number', step: '0.1', min: 0, width: 80 },
                          { key: 'fmeEfficiency', label: 'FMe', type: 'number', step: '0.005', min: 0.5, max: 1, width: 70 },
                          { key: 'units', label: '台數', type: 'number', width: 58, min: 1 },
                          { key: 'pfciCalc', label: '標準PFci(kW)', type: 'computed', width: 100, render: (f) => <strong style={{ color: 'var(--color-primary)' }}>{computeFanPfci(f).toFixed(3)}</strong> },
                        ]}
                        onUpdateRow={(id, patch) => setScn((s) => ({ ...s, hvac: { ...s.hvac, fans: patchList(s.hvac.fans, id, patch) } }))}
                        onAddRow={() => setScn((s) => ({ ...s, hvac: { ...s.hvac, fans: [...s.hvac.fans, { id: uid('fan'), tag: `AHU-${s.hvac.fans.length + 1}`, systemType: 'AHU', fanSubType: 'ahu', mode: 'detailed', airflowCmm: 200, staticPressurePa: 400, motorPowerKw: 3.7, fmeEfficiency: 0.865, pdItems: ['PD_RET', 'PD_MERV9'], pdCustomPa: 0, units: 1, notes: '' }] } }))}
                        onDuplicateRow={(id) => setScn((s) => ({ ...s, hvac: { ...s.hvac, fans: dupItem(s.hvac.fans, id, 'fan') } }))}
                        onDeleteRow={(id) => setScn((s) => ({ ...s, hvac: { ...s.hvac, fans: s.hvac.fans.filter((x) => x.id !== id) } }))}
                      />
                      {activeScn.hvac.fans.some((f) => (!f.fanSubType || f.fanSubType === 'ahu') && f.systemType !== 'FCU') && (
                        <div style={{ border: '1px solid var(--color-border)', borderRadius: 8, padding: 10, background: 'var(--surface-elevated)', display: 'flex', flexDirection: 'column', gap: 8 }}>
                          <div style={{ fontSize: 12.5, fontWeight: 700, color: 'var(--color-primary)' }}>
                            空調箱壓降調整值 PD 設定（依 {is2019 ? '2019 版表 2-4.9' : '2023 版表 2-4.7'} 自動連動）
                          </div>
                          {activeScn.hvac.fans.filter((f) => (!f.fanSubType || f.fanSubType === 'ahu') && f.systemType !== 'FCU').map((f) => {
                            const selected = new Set(f.pdItems || []);
                            const pdSum = (f.pdItems || []).reduce((s, c) => s + (pdPaMap[c] || 0), 0) + (f.pdCustomPa || 0);
                            return (
                              <div key={f.id} style={{ fontSize: 12, padding: '6px 8px', borderRadius: 6, background: 'var(--color-surface)', border: '1px solid var(--color-border)' }}>
                                <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, marginBottom: 6 }}>
                                  <strong>{f.tag}（合計 PD = {(pdSum + (f.heatRecoveryEff ? Math.max(0, 550 * (f.heatRecoveryEff > 1 ? f.heatRecoveryEff / 100 : f.heatRecoveryEff) - 125) : 0)).toFixed(0)} Pa）</strong>
                                  <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
                                    <label title="冷凍能力視為全顯熱，SAi 取設計風量與 11℃ 溫差風量之大者">
                                      <input type="checkbox" checked={Boolean(f.useSa11Correction)} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, fans: patchList(s.hvac.fans, f.id, { useSa11Correction: e.target.checked }) } }))} /> 11℃修正
                                    </label>
                                    {f.useSa11Correction && (
                                      <label>冷房kW: <input type="number" min={0} step="1" className="num" style={{ width: 62 }} value={f.coolingCapacityKw || 0} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, fans: patchList(s.hvac.fans, f.id, { coolingCapacityKw: num(e.target.value, 0) }) } }))} /></label>
                                    )}
                                    <label title="依表 7 馬達額定輸出與極數自動查 FMe">
                                      <input type="checkbox" checked={Boolean(f.autoMotorEff)} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, fans: patchList(s.hvac.fans, f.id, { autoMotorEff: e.target.checked }) } }))} /> 表7自動FMe
                                    </label>
                                    <label title="熱回收壓降 = max(550×焓值效率 - 125, 0) Pa">熱回收(%): <input type="number" min={0} max={100} step="5" className="num" style={{ width: 56 }} value={f.heatRecoveryEff || 0} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, fans: patchList(s.hvac.fans, f.id, { heatRecoveryEff: num(e.target.value, 0) }) } }))} /></label>
                                    <label>自訂PD(Pa): <input type="number" min={0} step="5" className="num" style={{ width: 62 }} value={f.pdCustomPa || 0} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, fans: patchList(s.hvac.fans, f.id, { pdCustomPa: num(e.target.value, 0) }) } }))} /></label>
                                  </div>
                                </div>
                                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px 12px' }}>
                                  {activePdTable.map((item) => (
                                    <label key={item.code} style={{ display: 'inline-flex', alignItems: 'center', gap: 4, cursor: 'pointer' }}>
                                      <input
                                        type="checkbox"
                                        checked={selected.has(item.code)}
                                        onChange={(e) => {
                                          const next = e.target.checked ? [...selected, item.code] : [...selected].filter((x) => x !== item.code);
                                          setScn((s) => ({ ...s, hvac: { ...s.hvac, fans: patchList(s.hvac.fans, f.id, { pdItems: next }) } }));
                                        }}
                                      />
                                      {item.label} ({item.pdPa} Pa)
                                    </label>
                                  ))}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  )}
                  {hvacTab === 'pumps' && (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                      <div style={{ fontSize: 12, color: 'var(--color-muted-foreground)', padding: '6px 10px', borderRadius: 6, background: 'var(--surface-elevated)', border: '1px solid var(--color-border)' }}>
                        <strong>法定基準鎖定（式 2-4.13a）</strong>：PPci = 0.698 × SWci + 0.372 × SWhi（SWci = 0.0379 L/s/kW、SWhi = 0.0427 L/s/kW），由後台依製冷能力自動計算不可手動修改。
                      </div>
                      <SchemaGrid<PumpUnit>
                        rows={activeScn.hvac.pumps} addLabel="新增水泵"
                        columns={[
                          { key: 'tag', label: '編號', type: 'text', width: 84 },
                          { key: 'pumpRole', label: '用途', type: 'select', width: 105, options: [{ value: 'chilled', label: '冰水泵' }, { value: 'condenser', label: '冷卻水泵' }, { value: 'secondary', label: '二次泵' }] },
                          { key: 'servedCapacityUsrt', label: '對應噸位RT(選填)', type: 'number', min: 0, placeholder: '自動帶總RT', width: 118 },
                          { key: 'flowLpm', label: '流量LPM', type: 'number', min: 0, width: 84 }, { key: 'headM', label: '揚程m', type: 'number', min: 0, width: 72 },
                          { key: 'motorPowerKw', label: 'PPi(kW)', type: 'number', step: '0.1', min: 0, width: 80 },
                          { key: 'units', label: '台數', type: 'number', width: 58, min: 1 },
                          { key: 'ppciCalc', label: '標準PPci(kW)', type: 'computed', width: 100, render: (p) => <strong style={{ color: 'var(--color-primary)' }}>{computePumpPpci(p).toFixed(2)}</strong> },
                        ]}
                        onUpdateRow={(id, patch) => setScn((s) => ({ ...s, hvac: { ...s.hvac, pumps: patchList(s.hvac.pumps, id, patch) } }))}
                        onAddRow={() => setScn((s) => ({ ...s, hvac: { ...s.hvac, pumps: [...s.hvac.pumps, { id: uid('pmp'), tag: `CHP-${s.hvac.pumps.length + 1}`, pumpRole: 'chilled', flowLpm: 600, headM: 22, motorPowerKw: 5.5, units: 1, notes: '' }] } }))}
                        onDuplicateRow={(id) => setScn((s) => ({ ...s, hvac: { ...s.hvac, pumps: dupItem(s.hvac.pumps, id, 'pmp') } }))}
                        onDeleteRow={(id) => setScn((s) => ({ ...s, hvac: { ...s.hvac, pumps: s.hvac.pumps.filter((x) => x.id !== id) } }))}
                      />
                    </div>
                  )}
                  {hvacTab === 'vrf' && (
                    <SchemaGrid<VrfSystem>
                      rows={activeScn.hvac.vrfSystems} selectedId={drawer?.id} addLabel="新增 VRF" pasteHint="點列於右側編輯管長、彎頭/分歧管數與原廠型錄管損係數覆寫"
                      columns={[
                        { key: 'tag', label: '編號', type: 'text', width: 88 }, { key: 'brandModel', label: '廠牌型號', type: 'text' },
                        { key: 'outdoorCapacityKw', label: '外機kW', type: 'number', step: '0.5', min: 0, width: 78 }, { key: 'indoorTotalCapacityKw', label: '內機kW', type: 'number', step: '0.5', min: 0, width: 78 },
                        { key: 'ratio', label: '搭配比', type: 'computed', width: 68, cellTone: (v) => { const r = v.outdoorCapacityKw > 0 ? (v.indoorTotalCapacityKw / v.outdoorCapacityKw) * 100 : 0; return (r > 130 || (r > 0 && r < 50)) ? 'warn' : undefined; }, render: (v) => { const r = v.outdoorCapacityKw > 0 ? (v.indoorTotalCapacityKw / v.outdoorCapacityKw) * 100 : 0; return <span style={{ color: r > 130 || r < 50 ? 'var(--status-warn-fg)' : undefined, fontWeight: 600 }}>{r.toFixed(0)}%</span>; } },
                        { key: 'leq', label: '相當管長', type: 'computed', width: 76, render: (v) => `${(v.horizontalPipeM + v.verticalPipeM + 0.5 * (v.bendCount + v.branchCount)).toFixed(1)}m` },
                        { key: 'cspf', label: '出廠CSPF', type: 'number', step: '0.05', min: 0, width: 78 },
                        { key: 'effCspf', label: '實際CSPF', type: 'computed', width: 80, render: (v) => { const leq = v.horizontalPipeM + v.verticalPipeM + 0.5 * (v.bendCount + v.branchCount); const fp = (v.pipeLossOverride != null && v.pipeLossOverride >= 0.5 && v.pipeLossOverride <= 1) ? v.pipeLossOverride : Math.max(0.75, Math.min(1, 1 - 0.0012 * Math.max(0, leq - 7.5) - 0.0015 * v.verticalPipeM)); return <strong style={{ color: 'var(--color-primary)' }}>{(v.cspf * fp).toFixed(2)}</strong>; } },
                        { key: 'servedAreaM2', label: '面積m²', type: 'number', min: 0, width: 78 },
                      ]}
                      onSelectRow={(r) => setDrawer({ kind: 'vrf', id: r.id })}
                      onUpdateRow={(id, patch) => setScn((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: patchList(s.hvac.vrfSystems, id, patch) } }))}
                      onAddRow={() => setScn((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: [...s.hvac.vrfSystems, { id: uid('vrf'), tag: `VRF-${s.hvac.vrfSystems.length + 1}`, brandModel: '', outdoorCapacityKw: 28, indoorTotalCapacityKw: 30, cspf: 5.1, inputPowerKw: 8.5, horizontalPipeM: 18, verticalPipeM: 4, bendCount: 4, branchCount: 2, servedAreaM2: 180, servedSpaceIds: [], notes: '' }] } }))}
                      onDuplicateRow={(id) => setScn((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: dupItem(s.hvac.vrfSystems, id, 'vrf') } }))}
                      onDeleteRow={(id) => setScn((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: s.hvac.vrfSystems.filter((x) => x.id !== id) } }))}
                    />
                  )}
                  {hvacTab === 'individual' && (
                    <SchemaGrid<IndividualAcUnit>
                      rows={activeScn.hvac.individualUnits} addLabel="新增個別／箱型"
                      columns={[
                        { key: 'tag', label: '編號', type: 'text', width: 88 }, { key: 'brandModel', label: '廠牌型號', type: 'text' },
                        { key: 'acCategory', label: '類別', type: 'select', options: [{ value: 'split', label: '分離式' }, { value: 'packaged', label: '箱型' }, { value: 'window', label: '窗型' }, { value: 'ducted_exempt', label: '吊隱/無標章' }] },
                        { key: 'efficiencyTier', label: '能效', type: 'select', options: [1, 2, 3, 4, 5].map((n) => ({ value: n, label: `${n} 級` })) },
                        { key: 'capacityKw', label: '能力kW', type: 'number', step: '0.1', min: 0 }, { key: 'cspf', label: 'CSPF', type: 'number', step: '0.1', min: 0 },
                        { key: 'units', label: '台數', type: 'number', width: 62, min: 1 }, { key: 'servedAreaM2', label: '面積m²', type: 'number', min: 0 },
                      ]}
                      onUpdateRow={(id, patch) => setScn((s) => ({ ...s, hvac: { ...s.hvac, individualUnits: patchList(s.hvac.individualUnits, id, patch) } }))}
                      onAddRow={() => setScn((s) => ({ ...s, hvac: { ...s.hvac, individualUnits: [...s.hvac.individualUnits, { id: uid('ind'), tag: `AC-${s.hvac.individualUnits.length + 1}`, brandModel: '', acCategory: 'split', capacityKw: 7.1, cspf: 5.5, inputPowerKw: 1.8, efficiencyTier: 1, units: 1, servedAreaM2: 60, servedSpaceIds: [], notes: '' }] } }))}
                      onDuplicateRow={(id) => setScn((s) => ({ ...s, hvac: { ...s.hvac, individualUnits: dupItem(s.hvac.individualUnits, id, 'ind') } }))}
                      onDeleteRow={(id) => setScn((s) => ({ ...s, hvac: { ...s.hvac, individualUnits: s.hvac.individualUnits.filter((x) => x.id !== id) } }))}
                    />
                  )}
                  {hvacTab === 'techs' && (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, fontSize: 12, padding: '6px 10px', borderRadius: 6, background: 'var(--surface-elevated)', border: '1px solid var(--color-border)' }}>
                        <span>目前法規連動：<strong>{is2019 ? 'EEWH 2019 版（表 2-4.10）' : 'EEWH 2023 / BERS 2024 版（表 2-4.8）'}</strong>，氣候分區：<strong>{['北部', '中部', '南部'][climateIdx]}</strong>（依專案縣市 {project.meta.city}）</span>
                        {depCount >= 2 && (
                          <span style={{ color: 'var(--status-warn-fg)', fontWeight: 700 }}>
                            ※ 已觸發 *1 相依折扣：同時採用 {depCount} 項（α3～α5），後台自動以 {depCount >= 3 ? '80%' : '90%'} 計！
                          </span>
                        )}
                      </div>
                      <div className="table-wrap">
                        <table className="data-grid">
                          <thead><tr><th style={{ width: 46 }}>採用</th><th style={{ width: 54 }}>代號</th><th>{is2019 ? '表 2-4.10 空調節能技術（2019年版）' : '表 2-4.8 空調節能技術（2023年版）'}</th><th style={{ width: 82 }}>次系統</th><th className="num" style={{ width: 66 }}>α 值</th><th className="num" style={{ width: 88 }}>採用率 γ</th><th>採用率定義與佐證提醒</th></tr></thead>
                          <tbody>
                            {activeSavingTechRules.map((rule) => {
                              const ex = activeScn.hvac.savingTechs.find((t) => t.code === rule.code);
                              const en = Boolean(ex?.enabled), ratio = ex?.areaRatio ?? 1;
                              const sysKind = ex?.systemKind || (rule.alphaAhu != null ? 'ahu' : (rule.alphaFcu != null ? 'fcu' : 'vrf'));
                              const baseAlpha = rule.isClimateA5 && rule.climateAlphas
                                ? rule.climateAlphas[climateIdx]
                                : (sysKind === 'fcu' && rule.alphaFcu != null ? rule.alphaFcu : sysKind === 'vrf' && rule.alphaVrf != null ? rule.alphaVrf : rule.alphaAhu ?? rule.alpha);
                              const dispAlpha = (rule.isBems && ex?.bemsHeatSourceOnly) ? baseAlpha * 0.6 : baseAlpha;
                              const upsertTech = (patch: Partial<SavingTechSelection>) => setScn((s) => {
                                const prev = s.hvac.savingTechs.find((t) => t.code === rule.code) || { code: rule.code, enabled: false, areaRatio: 1, systemKind: sysKind, bemsHeatSourceOnly: false, controlSpecNote: '', evidenceImages: [] };
                                return { ...s, hvac: { ...s.hvac, savingTechs: [...s.hvac.savingTechs.filter((t) => t.code !== rule.code), { ...prev, ...patch }] } };
                              });
                              return (
                                <tr key={rule.code}>
                                  <td style={{ textAlign: 'center' }}><input type="checkbox" checked={en} onChange={(e) => upsertTech({ enabled: e.target.checked, areaRatio: ratio })} /></td>
                                  <td className="mono">{rule.alphaCode || rule.code}</td>
                                  <td style={{ fontWeight: en ? 600 : 400 }}>
                                    {rule.label}
                                    {rule.isBems && en && (
                                      <label style={{ display: 'inline-flex', alignItems: 'center', gap: 4, marginLeft: 8, fontSize: 11.5, color: 'var(--status-warn-fg)', cursor: 'pointer' }}>
                                        <input type="checkbox" checked={Boolean(ex?.bemsHeatSourceOnly)} onChange={(e) => upsertTech({ bemsHeatSourceOnly: e.target.checked })} />
                                        僅控熱源(×60%)
                                      </label>
                                    )}
                                  </td>
                                  <td>
                                    <select disabled={!en} value={sysKind} style={{ fontSize: 11.5, padding: '2px 4px' }} onChange={(e) => upsertTech({ systemKind: e.target.value as 'ahu' | 'fcu' | 'vrf' })}>
                                      {rule.alphaAhu != null && <option value="ahu">AHU</option>}
                                      {rule.alphaFcu != null && <option value="fcu">FCU</option>}
                                      {rule.alphaVrf != null && <option value="vrf">VRF</option>}
                                    </select>
                                  </td>
                                  <td className="num">
                                    {rule.code === 'A12_CUSTOM' ? (
                                      <input type="number" step="0.01" min={0} max={0.3} disabled={!en} className="num" style={{ width: 58 }} value={ex?.customAlpha ?? 0} onChange={(e) => upsertTech({ customAlpha: num(e.target.value, 0) })} />
                                    ) : dispAlpha.toFixed(3).replace(/0$/, '')}
                                  </td>
                                  <td className="num"><input type="number" step="0.05" min={0} max={1} className="num" disabled={!en} value={ratio} onChange={(e) => upsertTech({ enabled: en, areaRatio: Math.min(1, Math.max(0, num(e.target.value))) })} /></td>
                                  <td style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)', lineHeight: 1.4 }}>{rule.evidenceHint}</td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>

                      {activeScn.hvac.savingTechs.some((t) => t.enabled) && (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                          <div style={{ fontSize: 13, fontWeight: 700, color: 'var(--color-primary)' }}>
                            空調節能技術優惠計算申請表 — 系統簡圖／照片上傳與控制規範說明（匯出 Word 時自動嵌圖成 3 欄申請表）
                          </div>
                          {activeSavingTechRules.map((rule) => {
                            const sel = activeScn.hvac.savingTechs.find((t) => t.code === rule.code && t.enabled);
                            if (!sel) return null;
                            const imgs = sel.evidenceImages || [];
                            const patchTech = (patch: Partial<SavingTechSelection>) => setScn((s) => ({
                              ...s,
                              hvac: { ...s.hvac, savingTechs: s.hvac.savingTechs.map((t) => t.code === rule.code ? { ...t, ...patch } : t) },
                            }));
                            const onPickImages = async (fileList: FileList | null) => {
                              if (!fileList || !fileList.length) return;
                              const added: EvidenceImage[] = [];
                              for (const f of Array.from(fileList)) {
                                if (f.type.startsWith('image/')) added.push(await compressImageFile(f));
                              }
                              if (added.length) {
                                patchTech({ evidenceImages: [...imgs, ...added] });
                                notify(`已加入 ${added.length} 張「${rule.label}」佐證圖片（已自動壓縮以保持 Word 與存檔輕量）。`);
                              }
                            };
                            return (
                              <div key={rule.code} style={{ border: '1px solid var(--color-border)', borderRadius: 8, padding: 12, background: 'var(--surface-elevated)', display: 'flex', flexDirection: 'column', gap: 8 }}>
                                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                                  <strong style={{ fontSize: 13 }}>{rule.alphaCode || rule.code} {rule.label}（γ={sel.areaRatio.toFixed(2)}）</strong>
                                  <div style={{ display: 'flex', gap: 6 }}>
                                    <button
                                      type="button"
                                      style={{ fontSize: 11.5, padding: '3px 8px' }}
                                      onClick={() => patchTech({ controlSpecNote: SAVING_TECH_SPEC_TEMPLATES[rule.code] || rule.evidenceHint })}
                                    >
                                      <Sparkles size={12} />套用標準審查規範範本
                                    </button>
                                    <label style={{ fontSize: 11.5, padding: '3px 8px', border: '1px solid var(--color-border)', borderRadius: 6, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 4, background: 'var(--color-surface)' }}>
                                      <ImagePlus size={12} />上傳簡圖／照片
                                      <input type="file" accept="image/*" multiple style={{ display: 'none' }} onChange={(e) => { onPickImages(e.target.files); e.target.value = ''; }} />
                                    </label>
                                  </div>
                                </div>
                                <textarea
                                  rows={2}
                                  placeholder="請填寫控制規範說明（可點右上方「套用標準審查規範範本」快速帶入後微調）"
                                  value={sel.controlSpecNote || ''}
                                  onChange={(e) => patchTech({ controlSpecNote: e.target.value })}
                                  style={{ width: '100%', padding: 8, borderRadius: 6, border: '1px solid var(--color-border)', background: 'var(--color-surface)', color: 'var(--color-foreground)', fontSize: 12.5, resize: 'vertical' }}
                                />
                                {imgs.length > 0 && (
                                  <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                                    {imgs.map((img) => (
                                      <div key={img.id} style={{ width: 168, border: '1px solid var(--color-border)', borderRadius: 6, padding: 6, background: 'var(--color-surface)', display: 'flex', flexDirection: 'column', gap: 4 }}>
                                        <img src={img.dataUrl} alt={img.caption || img.name} style={{ width: '100%', height: 96, objectFit: 'contain', background: '#fff', borderRadius: 4 }} />
                                        <input
                                          type="text"
                                          value={img.caption}
                                          placeholder="圖說"
                                          onChange={(e) => patchTech({ evidenceImages: imgs.map((x) => x.id === img.id ? { ...x, caption: e.target.value } : x) })}
                                          style={{ fontSize: 11, padding: '2px 4px' }}
                                        />
                                        <button type="button" className="btn-danger" style={{ fontSize: 11, padding: '2px 6px' }} onClick={() => patchTech({ evidenceImages: imgs.filter((x) => x.id !== img.id) })}>
                                          <Trash2 size={11} />移除
                                        </button>
                                      </div>
                                    ))}
                                  </div>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  )}
                  {hvacTab === 'hsc' && (() => {
                    const hl = activeScn.hvac.hourlyLoad || { enabled: false, peakHourLabel: '', peakLoadKw: 0, hourlyRows: [], notes: '' };
                    const patchHl = (patch: Partial<typeof hl>) => setScn((s) => ({ ...s, hvac: { ...s.hvac, hourlyLoad: { ...(s.hvac.hourlyLoad || hl), ...patch } } }));
                    const parseHourlyPaste = () => {
                      const lines = hourlyPasteText.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
                      const rows: HourlyLoadRow[] = [];
                      for (const l of lines) {
                        const cols = l.split(/[\t,]+/).map((x) => x.trim());
                        if (cols.length >= 2) {
                          const label = cols[0];
                          const nums = cols.slice(1).map((x) => parseFloat(x.replace(/,/g, ''))).filter((x) => !Number.isNaN(x));
                          if (!nums.length) continue;
                          const sens = nums[0];
                          const lat = nums.length >= 3 ? nums[1] : 0;
                          const tot = nums.length >= 3 ? nums[2] : (nums.length === 2 ? (nums[1] >= nums[0] ? nums[1] : nums[0] + nums[1]) : nums[0]);
                          rows.push({ hourLabel: label, sensibleKw: sens, latentKw: lat, totalKw: tot });
                        }
                      }
                      if (!rows.length) { notify('未解析到有效逐時負荷列（格式：時刻 [Tab] 顯熱kW [Tab] 潛熱kW [Tab] 總負荷kW）。'); return; }
                      const peak = rows.reduce((best, r) => (r.totalKw > best.totalKw ? r : best), rows[0]);
                      setPrj((p) => ({
                        ...p,
                        meta: { ...p.meta, designCoolingLoadKw: Number(peak.totalKw.toFixed(2)) },
                        scenarios: p.scenarios.map((s) => s.id === p.activeScenarioId ? { ...s, hvac: { ...s.hvac, hourlyLoad: { ...hl, enabled: true, hourlyRows: rows, peakHourLabel: peak.hourLabel, peakLoadKw: Number(peak.totalKw.toFixed(2)) } } } : s),
                      }));
                      notify(`已解析 ${rows.length} 筆逐時負荷，自動抓出尖峰時刻「${peak.hourLabel}」= ${peak.totalKw.toFixed(2)} kW 並同步至 HSC 設計負荷！`);
                    };
                    return (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                        <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600, fontSize: 13 }}>
                          <input type="checkbox" checked={hl.enabled} onChange={(e) => patchHl({ enabled: e.target.checked })} />
                          附空調負荷計算資料（匯出空調計畫書第 6 章時自動填入查核表 1、2、3、5；未勾選則輸出空白查核表）
                        </label>
                        <div className="form-grid">
                          <div className="field"><label>尖峰時刻（自動抓取或手填）</label><input type="text" placeholder="如 7月 14:00" value={hl.peakHourLabel} onChange={(e) => patchHl({ peakHourLabel: e.target.value })} /></div>
                          <div className="field"><label>尖峰設計冷房負荷 (kW)</label><input type="number" step="0.1" value={hl.peakLoadKw} onChange={(e) => { const v = num(e.target.value); patchHl({ peakLoadKw: v }); setPrj((p) => ({ ...p, meta: { ...p.meta, designCoolingLoadKw: v } })); }} /></div>
                          <div className="field" style={{ gridColumn: '1 / -1' }}><label>HSC 設計合理性備註</label><input type="text" placeholder="寫入查核表 5 技師簽認說明" value={hl.notes} onChange={(e) => patchHl({ notes: e.target.value })} /></div>
                        </div>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                          <label style={{ fontSize: 12.5, fontWeight: 600 }}>從 Excel 貼上逐時負荷表（每行：時刻 [Tab] 顯熱kW [Tab] 潛熱kW [Tab] 總負荷kW）</label>
                          <textarea rows={4} placeholder={"09:00\t120.5\t35.2\t155.7\n14:00\t240.0\t62.5\t302.5"} value={hourlyPasteText} onChange={(e) => setHourlyPasteText(e.target.value)} style={{ width: '100%', padding: 8, borderRadius: 6, border: '1px solid var(--color-border)', fontFamily: 'monospace', fontSize: 12 }} />
                          <div><button type="button" className="btn-primary" onClick={parseHourlyPaste}>解析逐時表並自動抓尖峰時刻</button></div>
                        </div>
                        {hl.hourlyRows.length > 0 && (
                          <div className="table-wrap">
                            <table className="data-grid">
                              <thead><tr><th>時刻</th><th className="num">顯熱 (kW)</th><th className="num">潛熱 (kW)</th><th className="num">總負荷 (kW)</th></tr></thead>
                              <tbody>
                                {hl.hourlyRows.map((r, i) => (
                                  <tr key={i} style={r.hourLabel === hl.peakHourLabel ? { background: 'var(--status-warn-bg)', fontWeight: 700 } : undefined}>
                                    <td>{r.hourLabel}{r.hourLabel === hl.peakHourLabel ? ' ★尖峰' : ''}</td>
                                    <td className="num">{r.sensibleKw.toFixed(2)}</td>
                                    <td className="num">{r.latentKw.toFixed(2)}</td>
                                    <td className="num">{r.totalKw.toFixed(2)}</td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        )}
                      </div>
                    );
                  })()}
                </div>
                );
              })()}

              {section === 'lighting' && (
                <div className="card">
                  <SchemaGrid<LightingEntry>
                    title={`04 照明系統 EL（${activeScn.name}）`}
                    rows={activeScn.lighting} addLabel="新增燈具列" pasteHint="支援從 Excel 複製「空間/燈具/瓦數/數量/控制係數」Ctrl+V 貼上"
                    columns={[
                      { key: 'spaceName', label: '空間名稱', type: 'text', width: 165 }, { key: 'fixtureModel', label: '燈具型號規格', type: 'text' },
                      { key: 'wattsPerUnit', label: '單盞W', type: 'number', width: 86, step: '0.5', min: 0 }, { key: 'quantity', label: '數量', type: 'number', width: 76, min: 0 },
                      { key: 'tw', label: '總瓦數W', type: 'computed', width: 88, render: (r) => (r.wattsPerUnit * r.quantity).toFixed(0) },
                      { key: 'controlFactor', label: '控制係數', type: 'number', width: 82, step: '0.05', min: 0.5, max: 1 },
                      { key: 'sampledAreaM2', label: '取樣面積', type: 'number', width: 82, step: '0.1', placeholder: '選填' },
                      { key: 'lpdBaseOverride', label: '基準LPD', type: 'number', width: 76, step: '0.5', placeholder: '分區' },
                      { key: 'ew', label: '有效瓦數W', type: 'computed', width: 88, render: (r) => <strong>{(r.wattsPerUnit * r.quantity * r.controlFactor).toFixed(0)}</strong> },
                    ]}
                    onUpdateRow={(id, patch) => setScn((s) => ({ ...s, lighting: patchList(s.lighting, id, patch) }))}
                    onAddRow={() => setScn((s) => ({ ...s, lighting: [...s.lighting, { id: uid('lgt'), spaceId: project.spaces[0]?.id || '', spaceName: project.spaces[0]?.name || '', fixtureModel: 'LED 平板燈 32W', wattsPerUnit: 32, quantity: 10, controlFactor: 1, notes: '' }] }))}
                    onDuplicateRow={(id) => setScn((s) => ({ ...s, lighting: dupItem(s.lighting, id, 'lgt') }))}
                    onDeleteRow={(id) => setScn((s) => ({ ...s, lighting: s.lighting.filter((x) => x.id !== id) }))}
                    onPasteRows={(ls) => { const add = ls.map((c) => ({ id: uid('lgt'), spaceId: '', spaceName: c[0] || '', fixtureModel: c[1] || '貼上燈具', wattsPerUnit: Math.max(0, num(c[2])), quantity: Math.max(0, parseInt(c[3] || '1', 10) || 1), controlFactor: Math.min(1, Math.max(0.5, num(c[4], 1))), notes: '' })); setScn((s) => ({ ...s, lighting: [...s.lighting, ...add] })); notify(`已貼上 ${add.length} 筆燈具。`); }}
                  />
                </div>
              )}

              {section === 'envelope' && (
                <div className="card">
                  <div className="card-header">
                    <h2 className="card-title">05 建築外殼 EEV（雙軌模式，切換保留雙方數值）</h2>
                    <div className="segmented">
                      <button type="button" className={activeScn.envelope.mode === 'direct_input' ? 'active' : ''} onClick={() => setScn((s) => ({ ...s, envelope: { ...s.envelope, mode: 'direct_input' } }))}>模式 A：直接填入外部算好值</button>
                      <button type="button" className={activeScn.envelope.mode === 'simplified_calc' ? 'active' : ''} onClick={() => setScn((s) => ({ ...s, envelope: { ...s.envelope, mode: 'simplified_calc' } }))}>模式 B：內建簡易外殼自算</button>
                    </div>
                  </div>
                  {activeScn.envelope.mode === 'direct_input' ? (
                    <div className="form-grid">
                      <div className="field"><label>外殼節能效率 EEV（預設 0.20）</label><input type="number" step="0.01" value={activeScn.envelope.direct.eevValue} onChange={(e) => setScn((s) => ({ ...s, envelope: { ...s.envelope, direct: { ...s.envelope.direct, eevValue: num(e.target.value) } } }))} /></div>
                      <div className="field"><label>ENVLOAD（選填參考）</label><input type="number" step="0.1" placeholder="建築師提供" value={activeScn.envelope.direct.envload ?? ''} onChange={(e) => setScn((s) => ({ ...s, envelope: { ...s.envelope, direct: { ...s.envelope.direct, envload: e.target.value ? num(e.target.value) : null } } }))} /></div>
                      <div className="field" style={{ gridColumn: '1 / -1' }}><label>來源備註</label><input type="text" value={activeScn.envelope.direct.sourceNote} onChange={(e) => setScn((s) => ({ ...s, envelope: { ...s.envelope, direct: { ...s.envelope.direct, sourceNote: e.target.value } } }))} /></div>
                    </div>
                  ) : (
                    <div className="form-grid">
                      {([['roofAreaM2', '屋頂面積(m²)', '1'], ['roofUValue', '屋頂 U 值(基準0.8)', '0.05'], ['wallAreaM2', '外牆總面積(m²)', '1'], ['windowAreaM2', '開窗總面積(m²)', '1'], ['windowShgc', '玻璃 SHGC', '0.02'], ['shadingFactorKi', '外遮陽係數 Ki', '0.05']] as const).map(([k, lbl, st]) => (
                        <div className="field" key={k}><label>{lbl}</label><input type="number" step={st} value={activeScn.envelope.simplified[k]} onChange={(e) => setScn((s) => ({ ...s, envelope: { ...s.envelope, simplified: { ...s.envelope.simplified, [k]: num(e.target.value) } } }))} /></div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {section === 'extras' && (
                <div className="card">
                  <h2 className="card-title">06 再生能源與其他項目（{activeScn.name}）</h2>
                  <div className="form-grid">
                    <div className="field"><label>屋頂太陽光電年發電量 (kWh/yr)</label><input type="number" step="100" value={activeScn.extras.pvAnnualKwh} onChange={(e) => setScn((s) => ({ ...s, extras: { ...s.extras, pvAnnualKwh: num(e.target.value) } }))} /></div>
                    <div className="field"><label>再生能源優惠係數 γ（如 0.029）</label><input type="number" step="0.001" min={0} max={0.5} value={activeScn.extras.renewableBonusFactor ?? 0} onChange={(e) => setScn((s) => ({ ...s, extras: { ...s.extras, renewableBonusFactor: num(e.target.value) } }))} /></div>
                    <div className="field"><label>再生能源額外加分 (SCORE)</label><input type="number" step="0.5" value={activeScn.extras.renewableBonusScore} onChange={(e) => setScn((s) => ({ ...s, extras: { ...s.extras, renewableBonusScore: num(e.target.value) } }))} /></div>
                    <div className="field"><label>電梯耗電比 EF（全案共用）</label><input type="number" step="0.01" value={project.meta.elevatorEf} onChange={(e) => setPrj((p) => ({ ...p, meta: { ...p.meta, elevatorEf: num(e.target.value) } }))} /></div>
                    <div className="field"><label>中央熱水熱泵 HPC (kW)</label><input type="number" step="0.5" value={project.meta.hotWaterHpcKw} onChange={(e) => setPrj((p) => ({ ...p, meta: { ...p.meta, hotWaterHpcKw: num(e.target.value) } }))} /></div>
                    <div className="field" style={{ gridColumn: '1 / -1' }}><label>備註</label><input type="text" value={activeScn.extras.notes} onChange={(e) => setScn((s) => ({ ...s, extras: { ...s.extras, notes: e.target.value } }))} /></div>
                  </div>
                </div>
              )}

              {section === 'overview' && <OverviewDashboard project={project} scenario={activeScn} comparisons={comparisons} onInspectMetric={setProvModal} />}
              {section === 'export' && (
                <ExportView
                  project={project}
                  scenario={activeScn}
                  onUpdateMeta={(patch) => setPrj((p) => ({ ...p, meta: { ...p.meta, ...patch } }))}
                  onUpdateAppendixPhotos={(photos) => setPrj((p) => ({ ...p, appendixPhotos: photos }))}
                  onJumpToModule={(m) => setSection((m as NavSection) || 'spaces')}
                />
              )}

              {section === 'catalog' && (
                <div className="card">
                  <SchemaGrid<CatalogItem>
                    title="我的常用跨品牌空調／燈具庫"
                    rows={project.catalog} addLabel="新增型號"
                    columns={[
                      { key: 'category', label: '類別', type: 'select', width: 100, options: ['chiller', 'vrf', 'individual', 'lighting'].map((v) => ({ value: v, label: v })) },
                      { key: 'brand', label: '廠牌／分類', type: 'text' }, { key: 'model', label: '型號', type: 'text' },
                      { key: 'spec', label: '規格', type: 'computed', width: 95, render: (c) => c.capacityUsrt ? `${c.capacityUsrt} RT` : c.capacityKw ? `${c.capacityKw} kW` : c.watts ? `${c.watts} W` : '—' },
                      { key: 'eff', label: '效率', type: 'computed', width: 100, render: (c) => c.cop ? `COP ${c.cop}` : c.cspf ? `CSPF ${c.cspf}` : c.efficacyLmW ? `${c.efficacyLmW} lm/W` : '—' },
                      { key: 'notes', label: '備註', type: 'text' },
                    ]}
                    onUpdateRow={(id, patch) => setProject({ ...project, catalog: patchList(project.catalog, id, patch) })}
                    onAddRow={() => setProject({ ...project, catalog: [...project.catalog, { id: uid('cat'), category: 'lighting', brand: '自訂廠牌', model: 'NEW-LED-28W', watts: 28, efficacyLmW: 130, notes: '' }] })}
                    rowAction={(c) => <button type="button" style={{ fontSize: 12, padding: '3px 8px' }} onClick={() => applyCatalog(c)}>帶入方案</button>}
                  />
                </div>
              )}
                </>
              )}
            </main>

            {(drawerChiller || drawerVrf) && (
              <aside className="detail-drawer" aria-label="設備詳細參數">
                <div className="card-header">
                  <h3 className="card-title">{drawerChiller ? `冰水主機：${drawerChiller.tag}` : `VRF 配管：${drawerVrf?.tag}`}</h3>
                  <button type="button" className="btn-ghost" onClick={() => setDrawer(null)} aria-label="關閉"><X size={15} /></button>
                </div>
                {drawerChiller && (
                  <>
                    <div className="field"><label>冷卻水塔功率 Pt (kW)</label><input type="number" step="0.1" value={drawerChiller.towerPowerKw} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, chillers: patchList(s.hvac.chillers, drawerChiller.id, { towerPowerKw: num(e.target.value) }) } }))} /></div>
                    <div className="field"><label>覆寫法定基準 COPci（留空查表 2-4.3）</label><input type="number" step="0.05" placeholder="自動" value={drawerChiller.copciOverride ?? ''} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, chillers: patchList(s.hvac.chillers, drawerChiller.id, { copciOverride: e.target.value ? num(e.target.value) : null }) } }))} /></div>
                    <div className="field"><label>備註</label><textarea rows={3} value={drawerChiller.notes} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, chillers: patchList(s.hvac.chillers, drawerChiller.id, { notes: e.target.value }) } }))} /></div>
                  </>
                )}
                {drawerVrf && (() => {
                  const totL = drawerVrf.horizontalPipeM + drawerVrf.verticalPipeM;
                  const eqL = totL + 0.5 * (drawerVrf.bendCount + drawerVrf.branchCount);
                  const hasOvr = drawerVrf.pipeLossOverride != null && drawerVrf.pipeLossOverride >= 0.5 && drawerVrf.pipeLossOverride <= 1.0;
                  const fPipe = hasOvr ? drawerVrf.pipeLossOverride! : Math.max(0.75, Math.min(1.0, 1.0 - 0.0012 * Math.max(0, eqL - 7.5) - 0.0015 * drawerVrf.verticalPipeM));
                  return (
                    <>
                      <div style={{ padding: 10, borderRadius: 8, background: 'var(--color-rail)', border: '1px solid var(--color-border)', fontSize: 12.5, display: 'flex', flexDirection: 'column', gap: 4 }}>
                        <div className="mono">總管長 <strong>{totL.toFixed(2)} m</strong> ｜ 相當管長 <strong>{eqL.toFixed(2)} m</strong></div>
                        <div className="mono">管損修正係數 <strong>{fPipe.toFixed(4)}</strong>（{hasOvr ? '型錄覆寫' : '自動估算'}）</div>
                        <div className="mono" style={{ color: 'var(--color-primary)' }}>出廠 CSPF {drawerVrf.cspf.toFixed(2)} → 實際 <strong>{(drawerVrf.cspf * fPipe).toFixed(3)}</strong></div>
                      </div>
                      <div className="field"><label>使用空間（管損表用）</label><input type="text" placeholder="例：2F 辦公室" value={drawerVrf.indoorLocation || ''} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: patchList(s.hvac.vrfSystems, drawerVrf.id, { indoorLocation: e.target.value }) } }))} /></div>
                      <div className="field"><label>室外機位置（管損表用）</label><input type="text" placeholder="例：RF / 1F 平台" value={drawerVrf.outdoorLocation || ''} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: patchList(s.hvac.vrfSystems, drawerVrf.id, { outdoorLocation: e.target.value }) } }))} /></div>
                      {([['horizontalPipeM', '水平管長 (m)', '1'], ['verticalPipeM', '垂直管長／落差 (m)', '0.5'], ['bendCount', '轉彎數（彎頭）', '1'], ['branchCount', '分歧管接頭數', '1']] as const).map(([k, lbl, st]) => (
                        <div className="field" key={k}><label>{lbl}</label><input type="number" step={st} value={drawerVrf[k]} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: patchList(s.hvac.vrfSystems, drawerVrf.id, { [k]: num(e.target.value) }) } }))} /></div>
                      ))}
                      <div className="field"><label>管損修正係數覆寫（留空自動算，或填型錄值如 0.975 / 0.91）</label><input type="number" step="0.001" min={0.5} max={1.0} placeholder="自動估算" value={drawerVrf.pipeLossOverride ?? ''} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: patchList(s.hvac.vrfSystems, drawerVrf.id, { pipeLossOverride: e.target.value ? Math.min(1, Math.max(0.5, num(e.target.value, 1))) : null }) } }))} /></div>
                      <div className="field"><label>備註</label><textarea rows={3} value={drawerVrf.notes} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: patchList(s.hvac.vrfSystems, drawerVrf.id, { notes: e.target.value }) } }))} /></div>
                    </>
                  );
                })()}
              </aside>
            )}
          </div>
        </div>
      </div>

      <footer className="diagnostics-dock">
        <div className="diagnostics-header" onClick={() => setDiagOpen((o) => !o)} role="button" tabIndex={0}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <strong>檢核訊息 ({diags.length})</strong>
            {diags.filter((d) => d.severity === 'error').length > 0 && <span className="badge-danger">錯誤 {diags.filter((d) => d.severity === 'error').length}</span>}
            {diags.filter((d) => d.severity === 'warning').length > 0 && <span className="badge-warn">提醒 {diags.filter((d) => d.severity === 'warning').length}</span>}
            {diags.length === 0 && <span className="status-ok">無異常</span>}
            {diags[0] && !diagOpen && <span style={{ color: 'var(--color-muted-foreground)' }}>{diags[0].message}</span>}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, color: 'var(--color-muted-foreground)' }}>
            <button type="button" className="btn-ghost" style={{ fontSize: 11.5, padding: '2px 6px' }} onClick={(e) => { e.stopPropagation(); handleManualUpdateCheck(); }} title="檢查 GitHub Releases 是否有新版"><RefreshCw size={12} /> 檢查更新</button>
            <button type="button" className="btn-ghost" style={{ fontSize: 11.5, padding: '2px 6px' }} onClick={(e) => { e.stopPropagation(); handleOpenBugModal(); }} title="查看本機 crash.log 或匯出除錯包"><Bug size={12} /> 回報／除錯</button>
            <span className="mono" style={{ fontSize: 11.5 }}>v{activeScn.result?.engineVersion || '1.0.2'} · {activeScn.result?.inputHash || '—'}</span>
            {diagOpen ? <ChevronDown size={15} /> : <ChevronUp size={15} />}
          </div>
        </div>
        {diagOpen && diags.length > 0 && (
          <div className="diagnostics-list" role="alert">
            {diags.map((d) => (
              <div key={d.id} className="diag-row">
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>{d.severity === 'error' ? <AlertCircle size={14} className="status-danger" /> : <AlertTriangle size={14} className="status-warn" />}{d.message}</span>
                <button type="button" style={{ fontSize: 11.5, padding: '2px 8px' }} onClick={() => setSection((d.module as NavSection) || 'spaces')}>前往</button>
              </div>
            ))}
          </div>
        )}
      </footer>

      {showNewModal && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={() => setShowNewModal(false)}>
          <div className="modal-card" style={{ width: 'min(520px, 94vw)' }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3 className="card-title">選擇新專案起手範本</h3>
              <button type="button" className="btn-ghost" onClick={() => setShowNewModal(false)}><X size={15} /></button>
            </div>
            <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <button type="button" style={{ textAlign: 'left', padding: 12, display: 'flex', flexDirection: 'column', gap: 3 }} onClick={() => handleCreateStarter('blank')}>
                <strong>1. 完全空白專案</strong>
                <span style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>僅保留 1 筆預設空間，適合從頭手動建立或直接匯入 Excel。</span>
              </button>
              <button type="button" style={{ textAlign: 'left', padding: 12, display: 'flex', flexDirection: 'column', gap: 3 }} onClick={() => handleCreateStarter('office_chiller')}>
                <strong>2. 中央冰水辦公大樓範本</strong>
                <span style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>內建大廳／標準辦公／免評估停車場、離心主機、AHU、冰水／冷卻泵與表 2-4.8 規範範本。</span>
              </button>
              <button type="button" style={{ textAlign: 'left', padding: 12, display: 'flex', flexDirection: 'column', gap: 3 }} onClick={() => handleCreateStarter('vrf_residential')}>
                <strong>3. VRF 多聯式住宅／教學樓範本</strong>
                <span style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>內建多組 VRF 冷媒管損表（含彎頭／分歧管／型錄管損係數）與一級分離式個別空調。</span>
              </button>
              {recentFiles.length > 0 && (
                <div style={{ marginTop: 8, borderTop: '1px solid var(--color-border)', paddingTop: 10 }}>
                  <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 6, display: 'flex', alignItems: 'center', gap: 5 }}><Clock size={13} /> 最近開啟的專案（可直接拖放 .eewh.json 至視窗開檔）</div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                    {recentFiles.map((rf) => (
                      <button key={rf.filePath} type="button" style={{ textAlign: 'left', padding: '6px 10px', fontSize: 12, display: 'flex', justifyContent: 'space-between', gap: 8 }} onClick={() => handleOpenRecent(rf.filePath)}>
                        <span style={{ fontWeight: 600 }}>{rf.name}</span>
                        <span className="mono" style={{ fontSize: 11, color: 'var(--color-muted-foreground)' }}>{rf.savedAt}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {showDrawing && <DrawingImportModal onClose={() => setShowDrawing(false)} onApplyCandidates={handleApplyDrawingCandidates} />}

      {showUpdateModal && updateInfo && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={() => setShowUpdateModal(false)}>
          <div className="modal-card" style={{ width: 'min(540px, 94vw)' }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3 className="card-title"><RefreshCw size={15} /> 版本更新檢查</h3>
              <button type="button" className="btn-ghost" onClick={() => setShowUpdateModal(false)}><X size={15} /></button>
            </div>
            <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {updateInfo.hasUpdate ? (
                <>
                  <div>目前版本：<strong>v{updateInfo.currentVersion}</strong> → 最新版本：<strong>{updateInfo.latestVersion}</strong></div>
                  <div style={{ maxHeight: 240, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 8 }}>
                    {updateInfo.releases.map((r) => (
                      <div key={r.tag} style={{ padding: 8, borderRadius: 6, background: 'var(--surface-elevated)', fontSize: 12 }}>
                        <strong>{r.name} ({r.tag})</strong>
                        <div style={{ whiteSpace: 'pre-wrap', marginTop: 4, color: 'var(--color-muted-foreground)' }}>{r.body || '無更新說明'}</div>
                      </div>
                    ))}
                  </div>
                  {updateInfo.releaseUrl && (
                    <button type="button" className="btn-primary" onClick={() => window.eewhDesktop?.openExternal?.(updateInfo.releaseUrl!)}>前往下載最新版本</button>
                  )}
                </>
              ) : (
                <div style={{ fontSize: 13 }}>
                  目前版本（<strong>v{updateInfo.currentVersion}</strong>）已是最新，或目前處於離線／私有倉庫環境。
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {showBugModal && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={() => setShowBugModal(false)}>
          <div className="modal-card" style={{ width: 'min(640px, 94vw)', maxHeight: '88vh', overflowY: 'auto' }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3 className="card-title"><Bug size={15} /> 問題回報與除錯紀錄（專屬獨立端點・未設定時 100% 離線）</h3>
              <button type="button" className="btn-ghost" onClick={() => setShowBugModal(false)}><X size={15} /></button>
            </div>
            <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12, padding: '6px 10px', borderRadius: 6, background: 'var(--surface-elevated)', border: '1px solid var(--color-border)' }}>
                <span>專屬 Google Apps Script 端點：{fbCfg.reportUrl ? <strong style={{ color: 'var(--status-ok-fg)' }}>已設定</strong> : <span style={{ color: 'var(--color-muted-foreground)' }}>尚未設定（目前純離線）</span>}</span>
                <button type="button" style={{ fontSize: 11.5, padding: '3px 8px' }} onClick={() => setShowFbSettings((v) => !v)}>
                  {showFbSettings ? '收合端點設定' : '設定 Apps Script 端點'}
                </button>
              </div>

              {showFbSettings && (
                <div style={{ border: '1px solid var(--color-border)', borderRadius: 8, padding: 10, background: 'var(--surface-elevated)', display: 'flex', flexDirection: 'column', gap: 8 }}>
                  <div style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)' }}>
                    請依 <code>docs/google-apps-script/README.md</code> 部署自己的 <code>Code.gs</code> 後，將 <code>/exec</code> 網址貼在下方：
                  </div>
                  <div className="field"><label>Google Apps Script 網頁應用程式網址（https://.../exec）</label><input type="text" placeholder="https://script.google.com/macros/s/.../exec" value={fbCfg.reportUrl} onChange={(e) => setFbCfg({ ...fbCfg, reportUrl: e.target.value })} /></div>
                  <div className="field"><label>自訂密鑰 APP_TOKEN（選填，對應 Code.gs 內的 APP_TOKEN）</label><input type="password" placeholder="留空表示不驗密鑰" value={fbCfg.token} onChange={(e) => setFbCfg({ ...fbCfg, token: e.target.value })} /></div>
                  <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 12 }}>
                    <input type="checkbox" checked={fbCfg.statsEnabled} onChange={(e) => setFbCfg({ ...fbCfg, statsEnabled: e.target.checked })} />
                    允許傳送匿名版本／系統啟動統計（預設關閉，不含任何案件或個資）
                  </label>
                  <div style={{ textAlign: 'right' }}>
                    <button type="button" className="btn-primary" style={{ fontSize: 12 }} onClick={async () => {
                      try {
                        const saved = await saveFeedbackConfig({ reportUrl: fbCfg.reportUrl, token: fbCfg.token, statsEnabled: fbCfg.statsEnabled });
                        setFbCfg(saved);
                        setShowFbSettings(false);
                        notify(saved.reportUrl ? '已儲存專屬 Google Apps Script 回報端點！' : '已清除回報端點，恢復 100% 離線模式。');
                      } catch (e) { notify(e instanceof Error ? e.message : String(e)); }
                    }}>儲存端點設定</button>
                  </div>
                </div>
              )}

              <div className="form-grid">
                <div className="field">
                  <label>回報分類</label>
                  <select value={fbCategory} onChange={(e) => setFbCategory(e.target.value)}>
                    <option value="問題回報">問題回報 / Bug</option>
                    <option value="法規計算建議">法規計算建議</option>
                    <option value="報表格式回饋">報表格式回饋</option>
                    <option value="功能建議">新功能建議</option>
                  </select>
                </div>
                <div className="field"><label>聯絡方式（選填，方便團隊回覆）</label><input type="text" placeholder="姓名或 Email（可留空）" value={fbContact} onChange={(e) => setFbContact(e.target.value)} /></div>
              </div>
              <div className="field">
                <label>問題或建議說明</label>
                <textarea rows={3} placeholder="請簡述遇到的問題、操作步驟或法規建議…" value={fbDesc} onChange={(e) => setFbDesc(e.target.value)} style={{ width: '100%', padding: 8, borderRadius: 6, border: '1px solid var(--color-border)', background: 'var(--color-surface)', color: 'var(--color-foreground)', fontSize: 12.5 }} />
              </div>

              <div style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>
                本機錯誤紀錄檔：<span className="mono">{crashLog?.path || '尚未產生錯誤紀錄'}</span>
              </div>
              <pre style={{ maxHeight: 150, overflow: 'auto', padding: 10, borderRadius: 6, background: 'var(--color-muted)', fontSize: 11.5, margin: 0 }}>
                {crashLog?.content || '目前無任何錯誤或匯出異常紀錄。'}
              </pre>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 12.5 }}>
                <input type="checkbox" checked={bugIncludeProject} onChange={(e) => setBugIncludeProject(e.target.checked)} />
                匯出本機除錯包時一併附加目前專案檔（預設不附加，保護業主隱私）
              </label>
              <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                <div style={{ display: 'flex', gap: 6 }}>
                  <button
                    type="button"
                    onClick={() => {
                      navigator.clipboard?.writeText(`EEWH-BERS Studio v${crashLog?.engineVersion || '1.0.2'}\n${fbDesc}\n${crashLog?.content || 'No crash log'}`);
                      notify('已複製錯誤紀錄至剪貼簿。');
                    }}
                  >
                    複製紀錄
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      const bundle = { exportedAt: new Date().toISOString(), engineVersion: crashLog?.engineVersion || '1.0.2', category: fbCategory, description: fbDesc, crashLog: crashLog?.content || '', ...(bugIncludeProject ? { project } : {}) };
                      const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: 'application/json' });
                      const url = URL.createObjectURL(blob);
                      const a = Object.assign(document.createElement('a'), { href: url, download: `eewh_debug_${Date.now()}.json` });
                      document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
                      notify('已匯出本機除錯包 (.json)。');
                    }}
                  >
                    匯出除錯包 (.json)
                  </button>
                </div>
                <button
                  type="button"
                  className="btn-primary"
                  disabled={fbSending || !fbDesc.trim() || !fbCfg.reportUrl}
                  title={!fbCfg.reportUrl ? '請先點上方「設定 Apps Script 端點」填入你部署的 /exec 網址' : '直接送出至你的專屬回報 Google Sheet'}
                  onClick={async () => {
                    setFbSending(true);
                    try {
                      const r = await submitFeedbackReport({ category: fbCategory, description: fbDesc, contact: fbContact, includeCrashLog: true });
                      notify(r.message);
                      if (r.ok) { setFbDesc(''); setShowBugModal(false); }
                    } catch (e) { notify(e instanceof Error ? e.message : String(e)); }
                    finally { setFbSending(false); }
                  }}
                >
                  {fbSending ? '傳送中…' : '送出至專屬回報表'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {showExcel && <ExcelImportModal project={project} scenarioId={activeScn.id} onClose={() => setShowExcel(false)} onImported={(p, c, m) => { setProject(p); setComparisons(c); notify(m); }} />}
      {provModal && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={() => setProvModal(null)}>
          <div className="modal-card" style={{ width: 'min(560px, 94vw)' }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header"><h3 className="card-title"><Info size={16} />公式追溯：{provModal.label}</h3><button type="button" className="btn-ghost" onClick={() => setProvModal(null)}><X size={15} /></button></div>
            <div className="modal-body">
              <div className="mono" style={{ fontSize: 22, fontWeight: 700, color: 'var(--color-primary)' }}>{provModal.value} {provModal.unit}</div>
              <div className="mono" style={{ padding: 10, borderRadius: 6, background: 'var(--color-muted)', fontSize: 12.5 }}>{provModal.formula}</div>
              <div className="mono" style={{ padding: 10, borderRadius: 6, background: 'var(--color-muted)', fontSize: 12.5 }}>{provModal.substituted}</div>
              <div style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>依據：{provModal.citation}</div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
