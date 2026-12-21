import React, { useEffect, useMemo, useState } from 'react';
import { AlertCircle, AlertTriangle, ChevronDown, ChevronUp, Info, X } from 'lucide-react';
import { calculateProject, fetchDemoProject, fetchRulesets } from './api';
import { ExcelImportModal } from './components/ExcelImportModal';
import { ExportView } from './components/ExportView';
import { OverviewDashboard } from './components/OverviewDashboard';
import { SchemaGrid } from './components/SchemaGrid';
import { KpiStrip, LeftRail, TopBar } from './components/ShellChrome';
import type { AssessmentMode, CatalogItem, ChillerUnit, FanUnit, FormulaProvenance, IndividualAcUnit, LightingEntry, NavSection, Project, PumpUnit, RulesetPayload, Scenario, ScenarioComparison, SpaceItem, VrfSystem } from './types';

type HvacTab = 'chillers' | 'fans' | 'pumps' | 'vrf' | 'individual' | 'techs';
const AUTOSAVE_KEY = 'eewh_bers_autosave_v1';
const uid = (p: string) => `${p}_${Math.random().toString(36).slice(2, 10)}`;
const num = (v: string | undefined, d = 0) => { const n = parseFloat((v || '').replace(/,/g, '')); return Number.isNaN(n) ? d : n; };

function createBlankProject(mode: AssessmentMode, rulesetId: Project['rulesetId'], defaultCatalog: CatalogItem[]): Project {
  const scnId = uid('scn');
  return {
    schemaVersion: 1,
    id: uid('prj'),
    assessmentMode: mode,
    rulesetId,
    meta: {
      projectName: '未命名新建／改善案件',
      applicationNo: '',
      applicant: '',
      assessor: '',
      address: '',
      city: '台北市',
      buildingType: 'non_residential',
      eewhCategory: 'BC',
      hscBuildingClass: 'general',
      stage: 'candidate',
      buildingSummary: '',
      ur: 1.0,
      beta1: 0.494,
      cfe: 0.8,
      elevatorEf: 0,
      es: 0.06,
      weightA: 0.5,
      weightB: 0.5,
      weightC: 0,
      ehwe: 0,
      hotWaterHpcKw: 0,
      designCoolingLoadKw: 0,
      revisionLabel: 'V1 初評',
    },
    spaces: [
      { id: uid('sp'), floor: '1F', name: '主要辦公空間', count: 1, areaM2: 500, ceilingHeightM: 3.2, zoneCode: 'B2_OFFICE', isAirConditioned: true, isExempt: false, sourceTag: 'manual' },
    ],
    catalog: defaultCatalog,
    scenarios: [
      {
        id: scnId,
        name: '基準方案',
        role: 'baseline',
        description: '',
        stale: true,
        hvac: { chillers: [], fans: [], pumps: [], vrfSystems: [], individualUnits: [], savingTechs: [], inacFactor: 1.0, centralServedAreaM2: 0 },
        lighting: [],
        envelope: {
          mode: 'direct_input',
          direct: { eevValue: 0.2, sourceNote: '專家診斷預設 0.20' },
          simplified: { roofAreaM2: 0, roofUValue: 0.72, wallAreaM2: 0, windowAreaM2: 0, windowShgc: 0.45, shadingFactorKi: 0.8 },
        },
        extras: { pvAnnualKwh: 0, renewableBonusFactor: 0, renewableBonusScore: 0, notes: '' },
      },
    ],
    activeScenarioId: scnId,
  };
}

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
  const [provModal, setProvModal] = useState<FormulaProvenance | null>(null);
  const [drawer, setDrawer] = useState<{ kind: 'chiller' | 'vrf'; id: string } | null>(null);
  const [currentFilePath, setCurrentFilePath] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);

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
          if (ok) { setRulesets(rs); setProject(calc.project); setComparisons(calc.comparisons); notify('已自動恢復上次未關閉的專案進度。'); }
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
    try { localStorage.setItem(AUTOSAVE_KEY, JSON.stringify(project)); } catch { /* ignore quota */ }
  }, [project]);

  useEffect(() => {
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

  const handleOpenProject = async () => {
    if (dirty && !window.confirm('目前專案有尚未儲存的變更，確定要開啟其他專案檔嗎？')) return;
    const loadFromText = async (text: string, filePath: string | null) => {
      try {
        const parsed = JSON.parse(text) as Project;
        if (!parsed || !parsed.meta || !Array.isArray(parsed.scenarios) || parsed.scenarios.length === 0) {
          throw new Error('檔案格式不符（非有效的 EEWH-BERS 專案檔）。');
        }
        const calc = await calculateProject(parsed);
        setProject(calc.project);
        setComparisons(calc.comparisons);
        setCurrentFilePath(filePath);
        setDirty(false);
        setDrawer(null);
        notify(`已開啟專案：${calc.project.meta.projectName}`);
      } catch (e) {
        notify(`開啟專案失敗：${e instanceof Error ? e.message : String(e)}`);
      }
    };
    if (window.eewhDesktop?.openProjectFile) {
      const picked = await window.eewhDesktop.openProjectFile();
      if (picked) await loadFromText(picked.content, picked.filePath);
    } else {
      const inp = document.createElement('input');
      inp.type = 'file';
      inp.accept = '.json,.eewh.json';
      inp.onchange = async () => {
        const file = inp.files?.[0];
        if (!file) return;
        await loadFromText(await file.text(), null);
      };
      inp.click();
    }
  };

  const handleNewProject = async () => {
    if (!project || !rulesets) return;
    if (dirty && !window.confirm('目前專案有尚未儲存的變更，確定要建立全新空白專案嗎？')) return;
    const blank = createBlankProject(project.assessmentMode, project.rulesetId, rulesets.defaultCatalog || []);
    setCurrentFilePath(null);
    setDirty(false);
    setDrawer(null);
    setSection('project');
    await runCalc(blank);
    notify('已建立全新空白專案，請從「01 專案與法規設定」開始填寫。');
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { setProvModal(null); setDrawer(null); setShowExcel(false); }
      else if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); runCalc(); }
      else if ((e.ctrlKey || e.metaKey) && (e.key === 's' || e.key === 'S')) { e.preventDefault(); handleSaveProject(e.shiftKey); }
      else if ((e.ctrlKey || e.metaKey) && (e.key === 'o' || e.key === 'O')) { e.preventDefault(); handleOpenProject(); }
      else if (e.altKey && e.key >= '1' && e.key <= '8') setSection((['project', 'spaces', 'hvac', 'lighting', 'envelope', 'extras', 'overview', 'export'] as NavSection[])[Number(e.key) - 1]);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  });

  if (bootError) return <div className="card" style={{ maxWidth: 620, margin: '40px auto', padding: 28 }}><h2>無法連線至 EEWH-BERS 引擎</h2><p className="status-danger">{bootError}</p><button type="button" className="btn-primary" onClick={() => window.location.reload()}>重新連線</button></div>;
  if (!project || !activeScn || !rulesets) return <div style={{ padding: 40, textAlign: 'center' }}>正在啟動 EEWH-BERS Studio…</div>;

  const setPrj = (fn: (p: Project) => Project) => { setDirty(true); setProject((p) => { if (!p) return p; const n = fn(p); return { ...n, scenarios: n.scenarios.map((s) => ({ ...s, stale: true })) }; }); };
  const setScn = (fn: (s: Scenario) => Scenario) => { setDirty(true); setProject((p) => p ? { ...p, scenarios: p.scenarios.map((s) => s.id === p.activeScenarioId ? { ...fn(s), stale: true } : s) } : p); };
  const patchList = <T extends { id: string }>(arr: T[], id: string, patch: Partial<T>) => arr.map((x) => x.id === id ? { ...x, ...patch } : x);

  const applyCatalog = (c: CatalogItem) => {
    if (c.category === 'chiller') { setScn((s) => ({ ...s, hvac: { ...s.hvac, chillers: [...s.hvac.chillers, { id: uid('ch'), tag: `CH-${s.hvac.chillers.length + 1}`, brandModel: `${c.brand} ${c.model}`.trim(), chillerType: c.chillerType || '水冷螺旋', capacityUsrt: c.capacityUsrt || 80, cop: c.cop || 5.5, htFactor: 1, inputPowerKw: c.powerKw || 50, towerPowerKw: 3.7, units: 1, servedSpaceIds: [], notes: c.notes }] } })); setSection('hvac'); setHvacTab('chillers'); }
    else if (c.category === 'vrf') { setScn((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: [...s.hvac.vrfSystems, { id: uid('vrf'), tag: `VRF-${s.hvac.vrfSystems.length + 1}`, brandModel: `${c.brand} ${c.model}`.trim(), outdoorCapacityKw: c.capacityKw || 28, indoorTotalCapacityKw: c.capacityKw || 28, cspf: c.cspf || 4.8, inputPowerKw: c.powerKw || 8, horizontalPipeM: 15, verticalPipeM: 3, bendCount: 4, branchCount: 2, servedAreaM2: 180, servedSpaceIds: [], notes: c.notes }] } })); setSection('hvac'); setHvacTab('vrf'); }
    else if (c.category === 'individual') { setScn((s) => ({ ...s, hvac: { ...s.hvac, individualUnits: [...s.hvac.individualUnits, { id: uid('ind'), tag: `AC-${s.hvac.individualUnits.length + 1}`, brandModel: `${c.brand} ${c.model}`.trim(), acCategory: 'split', capacityKw: c.capacityKw || 7.1, cspf: c.cspf || 5.5, inputPowerKw: c.powerKw || 1.8, efficiencyTier: (c.efficiencyTier || 1) as 1 | 2 | 3 | 4 | 5, units: 1, servedAreaM2: 60, servedSpaceIds: [], notes: c.notes }] } })); setSection('hvac'); setHvacTab('individual'); }
    else { setScn((s) => ({ ...s, lighting: [...s.lighting, { id: uid('lgt'), spaceId: project.spaces[0]?.id || '', spaceName: project.spaces[0]?.name || '', fixtureModel: `${c.brand} ${c.model}`.trim(), wattsPerUnit: c.watts || 36, quantity: 10, controlFactor: 1, notes: c.notes }] })); setSection('lighting'); }
    notify(`已將「${c.model}」帶入目前方案。`);
  };

  const handleSwitchMode = (mode: AssessmentMode) => {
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
    <div className="app-shell">
      <TopBar
        project={project} theme={theme} calculating={calculating} dirty={dirty} currentFilePath={currentFilePath}
        onToggleTheme={() => setTheme((t) => t === 'light' ? 'dark' : 'light')}
        onSwitchMode={handleSwitchMode}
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
        onOpenCompare={() => setSection('overview')} onOpenExcelImport={() => setShowExcel(true)}
        onCalculate={() => runCalc()} onOpenExport={() => setSection('export')}
      />

      <div className={`shell-body ${collapsed ? 'rail-collapsed' : ''}`}>
        <LeftRail project={project} activeScenario={activeScn} activeSection={section} collapsed={collapsed} onSelectSection={(s) => { setSection(s); setDrawer(null); }} onToggleCollapse={() => setCollapsed((c) => !c)} onEnableFullBers={() => handleSwitchMode('bers_full')} />

        <div className="main-column">
          <KpiStrip project={project} scenario={activeScn} onInspectMetric={setProvModal} />
          <div className="workspace-split">
            <main className="workspace-content">
              {toast && <div className="badge-ok" style={{ padding: '7px 12px', borderRadius: 6, alignSelf: 'flex-start' }}>{toast}</div>}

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
                    onDeleteRow={(id) => setPrj((p) => ({ ...p, spaces: p.spaces.filter((x) => x.id !== id) }))}
                    onPasteRows={(lines) => { const add = lines.map((c) => ({ id: uid('spc'), floor: c[0] || '1F', name: c[1] || '貼上空間', count: Math.max(1, parseInt(c[3] || '1', 10) || 1), areaM2: Math.max(0, num(c[2] || c[1])), ceilingHeightM: 3, zoneCode: 'B2_OFFICE', isAirConditioned: true, isExempt: false, sourceTag: 'paste' })); setPrj((p) => ({ ...p, spaces: [...p.spaces, ...add] })); notify(`已貼上 ${add.length} 筆空間。`); }}
                  />
                </div>
              )}

              {section === 'hvac' && (
                <div className="card">
                  <div className="card-header">
                    <h2 className="card-title">03 空調系統 EAC（{activeScn.name}）</h2>
                    <div style={{ display: 'flex', gap: 10, fontSize: 12.5, alignItems: 'center', flexWrap: 'wrap' }}>
                      <label>中央面積(m²): <input type="number" className="num" style={{ width: 88 }} value={activeScn.hvac.centralServedAreaM2} onChange={(e) => setScn((s) => ({ ...s, hvac: { ...s.hvac, centralServedAreaM2: num(e.target.value) } }))} /></label>
                      {project.rulesetId === 'eewh_2019_bc' ? (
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
                    {([['chillers', `2.1 主機(${activeScn.hvac.chillers.length})`], ['fans', `2.2 風機(${activeScn.hvac.fans.length})`], ['pumps', `2.3 水泵(${activeScn.hvac.pumps.length})`], ['vrf', `VRF(${activeScn.hvac.vrfSystems.length})`], ['individual', `個別/箱型(${activeScn.hvac.individualUnits.length})`], ['techs', `表2-4.8(${activeScn.hvac.savingTechs.filter((t) => t.enabled).length})`]] as [HvacTab, string][]).map(([k, l]) => (
                      <button key={k} type="button" className={`subtab-btn ${hvacTab === k ? 'active' : ''}`} onClick={() => setHvacTab(k)}>{l}</button>
                    ))}
                  </div>

                  {hvacTab === 'chillers' && (
                    <SchemaGrid<ChillerUnit>
                      rows={activeScn.hvac.chillers} selectedId={drawer?.id} addLabel="新增主機" pasteHint="點列於右側編輯水塔/COPci，支援 Ctrl+V 貼上"
                      columns={[
                        { key: 'tag', label: '編號', type: 'text', width: 92 }, { key: 'brandModel', label: '廠牌型號', type: 'text' },
                        { key: 'chillerType', label: '型式', type: 'select', width: 128, options: ['水冷離心', '水冷變頻螺旋', '水冷螺旋', '水冷渦卷', '氣冷螺旋'].map((v) => ({ value: v, label: v })) },
                        { key: 'capacityUsrt', label: '冷凍噸RT', type: 'number', width: 86, step: '0.5', min: 0 }, { key: 'cop', label: 'COP', type: 'number', width: 76, step: '0.05', min: 0, cellTone: (r) => r.cop < 0.1 ? 'danger' : r.cop < 4.5 ? 'warn' : undefined },
                        { key: 'htFactor', label: 'HTi', type: 'number', width: 72, step: '0.01', min: 0.1 }, { key: 'inputPowerKw', label: '功率kW', type: 'number', width: 88, step: '0.1', min: 0 },
                        { key: 'units', label: '台數', type: 'number', width: 62, min: 1 },
                      ]}
                      onSelectRow={(r) => setDrawer({ kind: 'chiller', id: r.id })}
                      onUpdateRow={(id, patch) => setScn((s) => ({ ...s, hvac: { ...s.hvac, chillers: patchList(s.hvac.chillers, id, patch) } }))}
                      onAddRow={() => setScn((s) => ({ ...s, hvac: { ...s.hvac, chillers: [...s.hvac.chillers, { id: uid('ch'), tag: `CH-${s.hvac.chillers.length + 1}`, brandModel: '', chillerType: '水冷變頻螺旋', capacityUsrt: 100, cop: 5.8, htFactor: 1, inputPowerKw: 60.6, towerPowerKw: 3.7, units: 1, servedSpaceIds: [], notes: '' }] } }))}
                      onDeleteRow={(id) => setScn((s) => ({ ...s, hvac: { ...s.hvac, chillers: s.hvac.chillers.filter((x) => x.id !== id) } }))}
                      onPasteRows={(ls) => { setScn((s) => ({ ...s, hvac: { ...s.hvac, chillers: [...s.hvac.chillers, ...ls.map((c, i) => ({ id: uid('ch'), tag: c[0] || `CH-${i + 1}`, brandModel: c[1] || '', chillerType: c[2] || '水冷螺旋', capacityUsrt: num(c[3], 80), cop: num(c[4], 5.2), htFactor: 1, inputPowerKw: num(c[5]), towerPowerKw: 3.7, units: Math.max(1, parseInt(c[6] || '1', 10) || 1), servedSpaceIds: [], notes: '' }))] } })); notify(`已貼上 ${ls.length} 台主機。`); }}
                    />
                  )}
                  {hvacTab === 'fans' && (
                    <SchemaGrid<FanUnit>
                      rows={activeScn.hvac.fans} addLabel="新增風機"
                      columns={[
                        { key: 'tag', label: '編號', type: 'text' },
                        { key: 'systemType', label: '型式', type: 'select', options: ['AHU', 'FCU', 'PAU', 'ERV'].map((v) => ({ value: v, label: v })) },
                        { key: 'mode', label: '模式', type: 'select', options: [{ value: 'detailed', label: '2.2 有詳細資料' }, { value: 'no_airside', label: '2.2.2 無空氣側' }] },
                        { key: 'airflowCmm', label: '風量CMM', type: 'number', min: 0 }, { key: 'staticPressurePa', label: '靜壓Pa', type: 'number', min: 0 },
                        { key: 'motorPowerKw', label: 'PFi(kW)', type: 'number', step: '0.1', min: 0 }, { key: 'baselinePowerKw', label: 'PFci(kW)', type: 'number', step: '0.1', placeholder: '自動' },
                        { key: 'units', label: '台數', type: 'number', width: 65, min: 1 },
                      ]}
                      onUpdateRow={(id, patch) => setScn((s) => ({ ...s, hvac: { ...s.hvac, fans: patchList(s.hvac.fans, id, patch) } }))}
                      onAddRow={() => setScn((s) => ({ ...s, hvac: { ...s.hvac, fans: [...s.hvac.fans, { id: uid('fan'), tag: `AHU-${s.hvac.fans.length + 1}`, systemType: 'AHU', mode: 'detailed', airflowCmm: 200, staticPressurePa: 400, motorPowerKw: 3.7, baselinePowerKw: 4.5, units: 1, notes: '' }] } }))}
                      onDeleteRow={(id) => setScn((s) => ({ ...s, hvac: { ...s.hvac, fans: s.hvac.fans.filter((x) => x.id !== id) } }))}
                    />
                  )}
                  {hvacTab === 'pumps' && (
                    <SchemaGrid<PumpUnit>
                      rows={activeScn.hvac.pumps} addLabel="新增水泵"
                      columns={[
                        { key: 'tag', label: '編號', type: 'text' },
                        { key: 'pumpRole', label: '用途', type: 'select', options: [{ value: 'chilled', label: '冰水泵' }, { value: 'condenser', label: '冷卻水泵' }, { value: 'secondary', label: '二次泵' }] },
                        { key: 'flowLpm', label: '流量LPM', type: 'number', min: 0 }, { key: 'headM', label: '揚程m', type: 'number', min: 0 },
                        { key: 'motorPowerKw', label: 'PPi(kW)', type: 'number', step: '0.1', min: 0 }, { key: 'baselinePowerKw', label: 'PPci(kW)', type: 'number', step: '0.1', placeholder: '自動' },
                        { key: 'units', label: '台數', type: 'number', width: 65, min: 1 },
                      ]}
                      onUpdateRow={(id, patch) => setScn((s) => ({ ...s, hvac: { ...s.hvac, pumps: patchList(s.hvac.pumps, id, patch) } }))}
                      onAddRow={() => setScn((s) => ({ ...s, hvac: { ...s.hvac, pumps: [...s.hvac.pumps, { id: uid('pmp'), tag: `CHP-${s.hvac.pumps.length + 1}`, pumpRole: 'chilled', flowLpm: 600, headM: 22, motorPowerKw: 5.5, baselinePowerKw: 6.2, units: 1, notes: '' }] } }))}
                      onDeleteRow={(id) => setScn((s) => ({ ...s, hvac: { ...s.hvac, pumps: s.hvac.pumps.filter((x) => x.id !== id) } }))}
                    />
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
                      onDeleteRow={(id) => setScn((s) => ({ ...s, hvac: { ...s.hvac, individualUnits: s.hvac.individualUnits.filter((x) => x.id !== id) } }))}
                    />
                  )}
                  {hvacTab === 'techs' && (
                    <div className="table-wrap">
                      <table className="data-grid">
                        <thead><tr><th style={{ width: 52 }}>採用</th><th style={{ width: 60 }}>代碼</th><th>表 2-4.8 空調節能技術</th><th className="num" style={{ width: 78 }}>α</th><th className="num" style={{ width: 96 }}>面積比 r</th><th>佐證提醒</th></tr></thead>
                        <tbody>
                          {rulesets.savingTechs.map((rule) => {
                            const ex = activeScn.hvac.savingTechs.find((t) => t.code === rule.code);
                            const en = Boolean(ex?.enabled), ratio = ex?.areaRatio ?? 1;
                            const upsert = (nextEn: boolean, nextR: number) => setScn((s) => ({ ...s, hvac: { ...s.hvac, savingTechs: [...s.hvac.savingTechs.filter((t) => t.code !== rule.code), { code: rule.code, enabled: nextEn, areaRatio: nextR }] } }));
                            return (
                              <tr key={rule.code}>
                                <td style={{ textAlign: 'center' }}><input type="checkbox" checked={en} onChange={(e) => upsert(e.target.checked, ratio)} /></td>
                                <td className="mono">{rule.code}</td><td style={{ fontWeight: en ? 600 : 400 }}>{rule.label}</td>
                                <td className="num">{rule.alpha.toFixed(2)}</td>
                                <td className="num"><input type="number" step="0.05" min={0} max={1} className="num" disabled={!en} value={ratio} onChange={(e) => upsert(en, Math.min(1, Math.max(0, num(e.target.value))))} /></td>
                                <td style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>{rule.evidenceHint}</td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              )}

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
              {section === 'export' && <ExportView project={project} scenario={activeScn} onUpdateMeta={(patch) => setPrj((p) => ({ ...p, meta: { ...p.meta, ...patch } }))} onJumpToModule={(m) => setSection((m as NavSection) || 'spaces')} />}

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
            <span className="mono" style={{ fontSize: 11.5 }}>v{activeScn.result?.engineVersion || '0.1.0'} · {activeScn.result?.inputHash || '—'}</span>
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
