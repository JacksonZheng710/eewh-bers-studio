import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  BookOpen,
  ChevronDown,
  ChevronUp,
  ClipboardPaste,
  Info,
  Plus,
  Trash2,
  X,
} from 'lucide-react';
import {
  calculateProject,
  fetchDemoProject,
  fetchRulesets,
  importPascFolder,
} from './api';
import { ExcelImportModal } from './components/ExcelImportModal';
import { ExportView } from './components/ExportView';
import { KpiStrip } from './components/KpiStrip';
import { LeftRail } from './components/LeftRail';
import { OverviewDashboard } from './components/OverviewDashboard';
import { TopBar } from './components/TopBar';
import type {
  CatalogItem,
  ChillerUnit,
  FanUnit,
  FormulaProvenance,
  IndividualAcUnit,
  LightingEntry,
  NavSection,
  Project,
  PumpUnit,
  RulesetPayload,
  Scenario,
  ScenarioComparison,
  SpaceItem,
  VrfSystem,
} from './types';

type HvacTab = 'overview' | 'chillers' | 'fans' | 'pumps' | 'vrf' | 'individual' | 'techs';

function uid(prefix: string): string {
  return `${prefix}_${Math.random().toString(36).slice(2, 10)}`;
}

export default function App() {
  const [theme, setTheme] = useState<'light' | 'dark'>('light');
  const [rulesets, setRulesets] = useState<RulesetPayload | null>(null);
  const [project, setProject] = useState<Project | null>(null);
  const [comparisons, setComparisons] = useState<ScenarioComparison[]>([]);
  const [activeSection, setActiveSection] = useState<NavSection>('overview');
  const [hvacTab, setHvacTab] = useState<HvacTab>('chillers');
  const [railCollapsed, setRailCollapsed] = useState(false);
  const [diagOpen, setDiagOpen] = useState(false);
  const [calculating, setCalculating] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [bootError, setBootError] = useState<string | null>(null);

  const [showExcelModal, setShowExcelModal] = useState(false);
  const [inspectedProv, setInspectedProv] = useState<FormulaProvenance | null>(null);
  const [selectedDrawerItem, setSelectedDrawerItem] = useState<{ kind: 'chiller' | 'vrf'; id: string } | null>(null);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
  }, [theme]);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const [rs, demo] = await Promise.all([fetchRulesets(), fetchDemoProject()]);
        if (!active) return;
        setRulesets(rs);
        setProject(demo.project);
        setComparisons(demo.comparisons);
      } catch (err) {
        if (!active) return;
        setBootError(err instanceof Error ? err.message : '無法連線至本機 Python 引擎 (127.0.0.1:8788)');
      }
    })();
    return () => { active = false; };
  }, []);

  const activeScenario = useMemo<Scenario | null>(() => {
    if (!project) return null;
    return project.scenarios.find((s) => s.id === project.activeScenarioId) || project.scenarios[0] || null;
  }, [project]);

  const showToast = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast((cur) => (cur === msg ? null : cur)), 4500);
  };

  const handleCalculate = async (overrideProject?: Project) => {
    const target = overrideProject || project;
    if (!target) return;
    setCalculating(true);
    try {
      const res = await calculateProject(target);
      setProject(res.project);
      setComparisons(res.comparisons);
      showToast('全部方案已完成重算。');
    } catch (err) {
      showToast(`計算失敗：${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setCalculating(false);
    }
  };

  // Global keyboard shortcuts (Ctrl+Enter calculate, Alt+1..8 nav, Esc close drawer/popover)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setInspectedProv(null);
        setSelectedDrawerItem(null);
        setShowExcelModal(false);
      } else if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
        e.preventDefault();
        handleCalculate();
      } else if (e.altKey && e.key >= '1' && e.key <= '8') {
        const map: NavSection[] = ['project', 'spaces', 'hvac', 'lighting', 'envelope', 'extras', 'overview', 'export'];
        const next = map[Number(e.key) - 1];
        if (next) setActiveSection(next);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });

  if (bootError) {
    return (
      <div style={{ padding: 40, maxWidth: 640, margin: '40px auto' }} className="card">
        <h2>無法連線至 EEWH-BERS Python 計算引擎</h2>
        <p style={{ color: 'var(--status-danger-fg)' }}>{bootError}</p>
        <p style={{ color: 'var(--color-muted-foreground)', fontSize: 13 }}>
          請確認本機引擎已啟動：<code>cd packages/engine && python -m eewh_bers</code>
        </p>
        <button type="button" className="btn-primary" onClick={() => window.location.reload()}>重新連線</button>
      </div>
    );
  }

  if (!project || !activeScenario || !rulesets) {
    return <div style={{ padding: 40, textAlign: 'center' }}>正在啟動 EEWH-BERS Studio 引擎…</div>;
  }

  // Immutable state helpers (always mark scenarios stale on edit)
  const mutateProject = (fn: (p: Project) => Project) => {
    setProject((prev) => {
      if (!prev) return prev;
      const next = fn(prev);
      return {
        ...next,
        scenarios: next.scenarios.map((s) => ({ ...s, stale: true })),
      };
    });
  };

  const mutateActiveScenario = (fn: (s: Scenario) => Scenario) => {
    setProject((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        scenarios: prev.scenarios.map((s) => (s.id === prev.activeScenarioId ? { ...fn(s), stale: true } : s)),
      };
    });
  };

  const handleAddScenario = () => {
    const clone: Scenario = JSON.parse(JSON.stringify(activeScenario));
    clone.id = uid('scn');
    clone.name = `方案 ${project.scenarios.length + 1}`;
    clone.role = 'option';
    clone.stale = true;
    setProject({
      ...project,
      scenarios: [...project.scenarios, clone],
      activeScenarioId: clone.id,
    });
    showToast(`已從「${activeScenario.name}」複製建立「${clone.name}」。`);
  };

  const handleImportPasc = async () => {
    let dir: string | null = null;
    if (window.eewhDesktop?.selectFolder) {
      dir = await window.eewhDesktop.selectFolder('選擇 PASC-TW 專案資料夾（含 project.json）');
    } else {
      dir = window.prompt('請輸入本機 PASC-TW 專案資料夾完整路徑（內含 project.json）：');
    }
    if (!dir) return;
    try {
      const res = await importPascFolder(dir);
      setProject(res.project);
      setComparisons(res.comparisons);
      setActiveSection('spaces');
      showToast(`已匯入 PASC-TW 專案（共 ${res.project.spaces.length} 個空間）。`);
    } catch (err) {
      showToast(`匯入失敗：${err instanceof Error ? err.message : String(err)}`);
    }
  };

  // Multi-row Excel Ctrl+V paste handler for Spaces & Lighting tables
  const handleSpacesPaste = (e: React.ClipboardEvent<HTMLDivElement>) => {
    const text = e.clipboardData.getData('text/plain');
    if (!text.includes('\t') && !text.includes('\n')) return;
    e.preventDefault();
    const lines = text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    const added: SpaceItem[] = [];
    for (const line of lines) {
      const cols = line.split('\t');
      const area = parseFloat((cols[2] || cols[1] || '0').replace(/,/g, ''));
      if (Number.isNaN(area) && cols.length < 2) continue;
      added.push({
        id: uid('spc'),
        floor: cols[0] || '1F',
        name: cols[1] || '貼上空間',
        count: Math.max(1, parseInt(cols[3] || '1', 10) || 1),
        areaM2: Number.isNaN(area) ? 0 : Math.max(0, area),
        ceilingHeightM: 3.0,
        zoneCode: 'B2_OFFICE',
        isAirConditioned: true,
        isExempt: false,
        sourceTag: 'paste',
      });
    }
    if (added.length > 0) {
      mutateProject((p) => ({ ...p, spaces: [...p.spaces, ...added] }));
      showToast(`已從剪貼簿貼上 ${added.length} 筆空間資料。`);
    }
  };

  const handleLightingPaste = (e: React.ClipboardEvent<HTMLDivElement>) => {
    const text = e.clipboardData.getData('text/plain');
    if (!text.includes('\t') && !text.includes('\n')) return;
    e.preventDefault();
    const lines = text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    const added: LightingEntry[] = [];
    for (const line of lines) {
      const cols = line.split('\t');
      const watts = parseFloat((cols[2] || '0').replace(/,/g, ''));
      const qty = parseInt(cols[3] || '1', 10);
      if (Number.isNaN(watts) && cols.length < 2) continue;
      added.push({
        id: uid('lgt'),
        spaceId: '',
        spaceName: cols[0] || '',
        fixtureModel: cols[1] || '貼上燈具',
        wattsPerUnit: Number.isNaN(watts) ? 0 : watts,
        quantity: Number.isNaN(qty) ? 1 : Math.max(0, qty),
        controlFactor: Math.min(1, Math.max(0.5, parseFloat(cols[4] || '1') || 1)),
        notes: '',
      });
    }
    if (added.length > 0) {
      mutateActiveScenario((s) => ({ ...s, lighting: [...s.lighting, ...added] }));
      showToast(`已從剪貼簿貼上 ${added.length} 筆燈具資料。`);
    }
  };

  const applyCatalogItem = (item: CatalogItem) => {
    if (item.category === 'chiller') {
      const ch: ChillerUnit = {
        id: uid('ch'),
        tag: `CH-${activeScenario.hvac.chillers.length + 1}`,
        brandModel: `${item.brand} ${item.model}`.trim(),
        chillerType: item.chillerType || '水冷螺旋',
        capacityUsrt: item.capacityUsrt || 80,
        cop: item.cop || 5.5,
        htFactor: 1.0,
        inputPowerKw: item.powerKw || 50,
        towerPowerKw: 3.7,
        units: 1,
        servedSpaceIds: [],
        notes: item.notes,
      };
      mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, chillers: [...s.hvac.chillers, ch] } }));
      setActiveSection('hvac');
      setHvacTab('chillers');
    } else if (item.category === 'vrf') {
      const v: VrfSystem = {
        id: uid('vrf'),
        tag: `VRF-${activeScenario.hvac.vrfSystems.length + 1}`,
        brandModel: `${item.brand} ${item.model}`.trim(),
        outdoorCapacityKw: item.capacityKw || 28,
        indoorTotalCapacityKw: item.capacityKw || 28,
        cspf: item.cspf || 4.8,
        inputPowerKw: item.powerKw || 8,
        horizontalPipeM: 15,
        verticalPipeM: 3,
        bendCount: 4,
        branchCount: 2,
        servedAreaM2: 180,
        servedSpaceIds: [],
        notes: item.notes,
      };
      mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: [...s.hvac.vrfSystems, v] } }));
      setActiveSection('hvac');
      setHvacTab('vrf');
    } else if (item.category === 'individual') {
      const u: IndividualAcUnit = {
        id: uid('ind'),
        tag: `AC-${activeScenario.hvac.individualUnits.length + 1}`,
        brandModel: `${item.brand} ${item.model}`.trim(),
        acCategory: 'split',
        capacityKw: item.capacityKw || 7.1,
        cspf: item.cspf || 5.5,
        inputPowerKw: item.powerKw || 1.8,
        efficiencyTier: (item.efficiencyTier || 1) as 1 | 2 | 3 | 4 | 5,
        units: 1,
        servedAreaM2: 60,
        servedSpaceIds: [],
        notes: item.notes,
      };
      mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, individualUnits: [...s.hvac.individualUnits, u] } }));
      setActiveSection('hvac');
      setHvacTab('individual');
    } else if (item.category === 'lighting') {
      const l: LightingEntry = {
        id: uid('lgt'),
        spaceId: project.spaces[0]?.id || '',
        spaceName: project.spaces[0]?.name || '',
        fixtureModel: `${item.brand} ${item.model}`.trim(),
        wattsPerUnit: item.watts || 36,
        quantity: 10,
        controlFactor: 1.0,
        notes: item.notes,
      };
      mutateActiveScenario((s) => ({ ...s, lighting: [...s.lighting, l] }));
      setActiveSection('lighting');
    }
    showToast(`已將「${item.model}」帶入目前方案。`);
  };

  const diagnostics = activeScenario.result?.diagnostics || [];
  const errCount = diagnostics.filter((d) => d.severity === 'error').length;
  const warnCount = diagnostics.filter((d) => d.severity === 'warning').length;

  const selectedChiller =
    selectedDrawerItem?.kind === 'chiller'
      ? activeScenario.hvac.chillers.find((c) => c.id === selectedDrawerItem.id)
      : undefined;
  const selectedVrf =
    selectedDrawerItem?.kind === 'vrf'
      ? activeScenario.hvac.vrfSystems.find((v) => v.id === selectedDrawerItem.id)
      : undefined;

  return (
    <div className="app-shell">
      <TopBar
        project={project}
        theme={theme}
        calculating={calculating}
        onToggleTheme={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))}
        onSelectScenario={(id) => {
          setProject({ ...project, activeScenarioId: id });
          setSelectedDrawerItem(null);
        }}
        onAddScenario={handleAddScenario}
        onOpenCompare={() => setActiveSection('overview')}
        onOpenExcelImport={() => setShowExcelModal(true)}
        onImportPasc={handleImportPasc}
        onCalculate={() => handleCalculate()}
        onOpenExport={() => setActiveSection('export')}
      />

      <div className={`shell-body ${railCollapsed ? 'rail-collapsed' : ''}`}>
        <LeftRail
          project={project}
          activeScenario={activeScenario}
          activeSection={activeSection}
          collapsed={railCollapsed}
          onSelectSection={(sec) => {
            setActiveSection(sec);
            setSelectedDrawerItem(null);
          }}
          onToggleCollapse={() => setRailCollapsed((c) => !c)}
          onEnableFullBers={() => mutateProject((p) => ({ ...p, assessmentMode: 'bers_full' }))}
        />

        <div className="main-column">
          <KpiStrip
            project={project}
            scenario={activeScenario}
            onInspectMetric={(prov) => setInspectedProv(prov)}
          />

          <div className="workspace-split">
            <main className="workspace-content">
              {toast && (
                <div className="badge-ok" style={{ padding: '7px 12px', borderRadius: 6, alignSelf: 'flex-start' }}>
                  {toast}
                </div>
              )}

              {/* 01 專案與法規設定 */}
              {activeSection === 'project' && (
                <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                  <div className="card-header">
                    <h2 className="card-title">01 專案與法規設定</h2>
                    <div className="segmented">
                      <button
                        type="button"
                        className={project.assessmentMode === 'eac_only' ? 'active' : ''}
                        onClick={() => mutateProject((p) => ({ ...p, assessmentMode: 'eac_only' }))}
                      >
                        僅算綠建築空調 EAC
                      </button>
                      <button
                        type="button"
                        className={project.assessmentMode === 'bers_full' ? 'active' : ''}
                        onClick={() => mutateProject((p) => ({ ...p, assessmentMode: 'bers_full' }))}
                      >
                        完整建築能效 BERS
                      </button>
                    </div>
                  </div>

                  <div className="form-grid">
                    <div className="field">
                      <label>評估制度與法規版本</label>
                      <select
                        value={project.rulesetId}
                        onChange={(e) => mutateProject((p) => ({ ...p, rulesetId: e.target.value as Project['rulesetId'] }))}
                      >
                        {rulesets.rulesets.map((r) => (
                          <option key={r.id} value={r.id}>{r.label}</option>
                        ))}
                      </select>
                    </div>
                    <div className="field">
                      <label>建築物類別</label>
                      <select
                        value={project.meta.buildingType}
                        onChange={(e) => mutateProject((p) => ({ ...p, meta: { ...p.meta, buildingType: e.target.value as 'non_residential' | 'residential' } }))}
                      >
                        <option value="non_residential">非住宅類建築（辦公／學校／圖書館／商場）</option>
                        <option value="residential">住宅類建築</option>
                      </select>
                    </div>
                    <div className="field">
                      <label>案件名稱</label>
                      <input type="text" value={project.meta.projectName} onChange={(e) => mutateProject((p) => ({ ...p, meta: { ...p.meta, projectName: e.target.value } }))} />
                    </div>
                    <div className="field">
                      <label>所在縣市（自動帶入城鄉係數 UR）</label>
                      <select
                        value={project.meta.city}
                        onChange={(e) => {
                          const city = e.target.value;
                          const ur = rulesets.cities.find((c) => c.name === city)?.ur ?? project.meta.ur;
                          mutateProject((p) => ({ ...p, meta: { ...p.meta, city, ur } }));
                        }}
                      >
                        {rulesets.cities.map((c) => (
                          <option key={c.name} value={c.name}>{c.name} (UR={c.ur})</option>
                        ))}
                      </select>
                    </div>
                    <div className="field">
                      <label>城鄉係數 UR</label>
                      <input type="number" step="0.05" value={project.meta.ur} onChange={(e) => mutateProject((p) => ({ ...p, meta: { ...p.meta, ur: parseFloat(e.target.value) || 0.8 } }))} />
                    </div>
                    <div className="field">
                      <label>電力排碳係數 β1 (kgCO2e/kWh)</label>
                      <input type="number" step="0.001" value={project.meta.beta1} onChange={(e) => mutateProject((p) => ({ ...p, meta: { ...p.meta, beta1: parseFloat(e.target.value) || 0.494 } }))} />
                    </div>
                    <div className="field">
                      <label>耗電量校正係數 CFe</label>
                      <input type="number" step="0.05" value={project.meta.cfe} onChange={(e) => mutateProject((p) => ({ ...p, meta: { ...p.meta, cfe: parseFloat(e.target.value) || 0.8 } }))} />
                    </div>
                    <div className="field">
                      <label>建築地址</label>
                      <input type="text" value={project.meta.address} onChange={(e) => mutateProject((p) => ({ ...p, meta: { ...p.meta, address: e.target.value } }))} />
                    </div>
                  </div>
                </div>
              )}

              {/* 02 樓層與空間分區 */}
              {activeSection === 'spaces' && (
                <div className="card" onPaste={handleSpacesPaste}>
                  <div className="card-header">
                    <h2 className="card-title">02 樓層與空間耗能分區（全方案共用）</h2>
                    <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                      <span className="paste-hint">
                        <ClipboardPaste size={13} /> 支援從 Excel 複製「樓層 / 名稱 / 面積 / 間數」直接 Ctrl+V 貼上
                      </span>
                      <button type="button" onClick={() => setShowExcelModal(true)}>匯入 Excel</button>
                      <button
                        type="button"
                        className="btn-primary"
                        onClick={() =>
                          mutateProject((p) => ({
                            ...p,
                            spaces: [
                              ...p.spaces,
                              {
                                id: uid('spc'),
                                floor: '1F',
                                name: `新空間 ${p.spaces.length + 1}`,
                                count: 1,
                                areaM2: 100,
                                ceilingHeightM: 3.0,
                                zoneCode: 'B2_OFFICE',
                                isAirConditioned: true,
                                isExempt: false,
                                sourceTag: 'manual',
                              },
                            ],
                          }))
                        }
                      >
                        <Plus size={14} /> 新增空間
                      </button>
                    </div>
                  </div>

                  <div className="table-wrap">
                    <table className="data-grid">
                      <thead>
                        <tr>
                          <th style={{ width: 70 }}>樓層</th>
                          <th>空間名稱</th>
                          <th className="num" style={{ width: 72 }}>間數</th>
                          <th className="num" style={{ width: 105 }}>單間面積(m²)</th>
                          <th className="num" style={{ width: 105 }}>合計(m²)</th>
                          <th style={{ width: 210 }}>耗能分區類別</th>
                          <th style={{ width: 65 }}>空調區</th>
                          <th style={{ width: 65 }}>免評估</th>
                          <th className="num" style={{ width: 95 }}>負荷(kW)</th>
                          <th style={{ width: 42 }}></th>
                        </tr>
                      </thead>
                      <tbody>
                        {project.spaces.map((sp) => (
                          <tr key={sp.id}>
                            <td>
                              <input type="text" value={sp.floor} onChange={(e) => mutateProject((p) => ({ ...p, spaces: p.spaces.map((x) => x.id === sp.id ? { ...x, floor: e.target.value } : x) }))} />
                            </td>
                            <td>
                              <input type="text" value={sp.name} onChange={(e) => mutateProject((p) => ({ ...p, spaces: p.spaces.map((x) => x.id === sp.id ? { ...x, name: e.target.value } : x) }))} />
                            </td>
                            <td className="num">
                              <input type="number" min={1} className="num" value={sp.count} onChange={(e) => mutateProject((p) => ({ ...p, spaces: p.spaces.map((x) => x.id === sp.id ? { ...x, count: Math.max(1, parseInt(e.target.value, 10) || 1) } : x) }))} />
                            </td>
                            <td className="num">
                              <input type="number" step="0.1" className="num" value={sp.areaM2} onChange={(e) => mutateProject((p) => ({ ...p, spaces: p.spaces.map((x) => x.id === sp.id ? { ...x, areaM2: Math.max(0, parseFloat(e.target.value) || 0) } : x) }))} />
                            </td>
                            <td className="num" style={{ fontWeight: 600 }}>{(sp.areaM2 * sp.count).toFixed(1)}</td>
                            <td>
                              <select
                                value={sp.zoneCode}
                                onChange={(e) => {
                                  const zc = e.target.value;
                                  const z = rulesets.zones.find((item) => item.code === zc);
                                  mutateProject((p) => ({
                                    ...p,
                                    spaces: p.spaces.map((x) => x.id === sp.id ? { ...x, zoneCode: zc, isExempt: Boolean(z?.exempt) } : x),
                                  }));
                                }}
                              >
                                {rulesets.zones.map((z) => (
                                  <option key={z.code} value={z.code}>{z.label}</option>
                                ))}
                              </select>
                            </td>
                            <td style={{ textAlign: 'center' }}>
                              <input type="checkbox" checked={sp.isAirConditioned} onChange={(e) => mutateProject((p) => ({ ...p, spaces: p.spaces.map((x) => x.id === sp.id ? { ...x, isAirConditioned: e.target.checked } : x) }))} />
                            </td>
                            <td style={{ textAlign: 'center' }}>
                              <input type="checkbox" checked={sp.isExempt} onChange={(e) => mutateProject((p) => ({ ...p, spaces: p.spaces.map((x) => x.id === sp.id ? { ...x, isExempt: e.target.checked } : x) }))} />
                            </td>
                            <td className="num">
                              <input
                                type="number"
                                step="0.1"
                                className="num"
                                placeholder="選填"
                                value={sp.designCoolingLoadKw ?? ''}
                                onChange={(e) => mutateProject((p) => ({ ...p, spaces: p.spaces.map((x) => x.id === sp.id ? { ...x, designCoolingLoadKw: e.target.value ? parseFloat(e.target.value) : null } : x) }))}
                              />
                            </td>
                            <td>
                              <button type="button" className="btn-danger" aria-label="刪除空間" onClick={() => mutateProject((p) => ({ ...p, spaces: p.spaces.filter((x) => x.id !== sp.id) }))}>
                                <Trash2 size={14} />
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* 03 空調系統 EAC */}
              {activeSection === 'hvac' && (
                <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  <div className="card-header" style={{ marginBottom: 0 }}>
                    <h2 className="card-title">03 空調系統 EAC（方案：{activeScenario.name}）</h2>
                    <div style={{ display: 'flex', gap: 10, alignItems: 'center', fontSize: 12.5 }}>
                      <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                        中央冰水服務面積(m²)：
                        <input
                          type="number"
                          className="num"
                          style={{ width: 92 }}
                          value={activeScenario.hvac.centralServedAreaM2}
                          onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, centralServedAreaM2: parseFloat(e.target.value) || 0 } }))}
                        />
                      </label>
                      <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                        個別 INAC：
                        <select
                          value={activeScenario.hvac.inacFactor}
                          onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, inacFactor: parseFloat(e.target.value) || 1.0 } }))}
                        >
                          <option value={1.0}>1.0（標準）</option>
                          <option value={1.2}>1.2（既有 E-BERSe 加權）</option>
                        </select>
                      </label>
                    </div>
                  </div>

                  <div className="subtabs">
                    {([
                      ['chillers', `2.1 冰水主機 (${activeScenario.hvac.chillers.length})`],
                      ['fans', `2.2 送風機 (${activeScenario.hvac.fans.length})`],
                      ['pumps', `2.3 水泵 (${activeScenario.hvac.pumps.length})`],
                      ['vrf', `VRF 多聯式 (${activeScenario.hvac.vrfSystems.length})`],
                      ['individual', `個別／箱型 (${activeScenario.hvac.individualUnits.length})`],
                      ['techs', `表 2-4.8 節能技術 (${activeScenario.hvac.savingTechs.filter((t) => t.enabled).length})`],
                    ] as [HvacTab, string][]).map(([key, label]) => (
                      <button key={key} type="button" className={`subtab-btn ${hvacTab === key ? 'active' : ''}`} onClick={() => setHvacTab(key)}>
                        {label}
                      </button>
                    ))}
                  </div>

                  {/* 2.1 Chillers */}
                  {hvacTab === 'chillers' && (
                    <>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>點擊任一主機列可在右側展開詳細參數（水塔功率、修正係數 HTi、備註）</span>
                        <button
                          type="button"
                          className="btn-primary"
                          onClick={() =>
                            mutateActiveScenario((s) => ({
                              ...s,
                              hvac: {
                                ...s.hvac,
                                chillers: [
                                  ...s.hvac.chillers,
                                  {
                                    id: uid('ch'),
                                    tag: `CH-${s.hvac.chillers.length + 1}`,
                                    brandModel: '',
                                    chillerType: '水冷變頻螺旋',
                                    capacityUsrt: 100,
                                    cop: 5.8,
                                    htFactor: 1.0,
                                    inputPowerKw: 60.6,
                                    towerPowerKw: 3.7,
                                    units: 1,
                                    servedSpaceIds: [],
                                    notes: '',
                                  },
                                ],
                              },
                            }))
                          }
                        >
                          <Plus size={14} /> 新增主機
                        </button>
                      </div>
                      <div className="table-wrap">
                        <table className="data-grid">
                          <thead>
                            <tr>
                              <th style={{ width: 95 }}>編號</th>
                              <th>廠牌型號</th>
                              <th style={{ width: 130 }}>型式</th>
                              <th className="num" style={{ width: 90 }}>冷凍噸 RT</th>
                              <th className="num" style={{ width: 80 }}>COP</th>
                              <th className="num" style={{ width: 75 }}>HTi</th>
                              <th className="num" style={{ width: 95 }}>功率 kW</th>
                              <th className="num" style={{ width: 65 }}>台數</th>
                              <th style={{ width: 42 }}></th>
                            </tr>
                          </thead>
                          <tbody>
                            {activeScenario.hvac.chillers.map((ch) => (
                              <tr
                                key={ch.id}
                                className={selectedDrawerItem?.id === ch.id ? 'selected' : ''}
                                onClick={() => setSelectedDrawerItem({ kind: 'chiller', id: ch.id })}
                              >
                                <td><input type="text" value={ch.tag} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, chillers: s.hvac.chillers.map((x) => x.id === ch.id ? { ...x, tag: e.target.value } : x) } }))} /></td>
                                <td><input type="text" value={ch.brandModel} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, chillers: s.hvac.chillers.map((x) => x.id === ch.id ? { ...x, brandModel: e.target.value } : x) } }))} /></td>
                                <td>
                                  <select value={ch.chillerType} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, chillers: s.hvac.chillers.map((x) => x.id === ch.id ? { ...x, chillerType: e.target.value } : x) } }))}>
                                    <option value="水冷離心">水冷離心</option>
                                    <option value="水冷變頻螺旋">水冷變頻螺旋</option>
                                    <option value="水冷螺旋">水冷螺旋</option>
                                    <option value="水冷渦卷">水冷渦卷</option>
                                    <option value="氣冷螺旋">氣冷螺旋</option>
                                  </select>
                                </td>
                                <td className="num"><input type="number" step="0.5" className="num" value={ch.capacityUsrt} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, chillers: s.hvac.chillers.map((x) => x.id === ch.id ? { ...x, capacityUsrt: parseFloat(e.target.value) || 0 } : x) } }))} /></td>
                                <td className="num"><input type="number" step="0.05" className="num" value={ch.cop} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, chillers: s.hvac.chillers.map((x) => x.id === ch.id ? { ...x, cop: parseFloat(e.target.value) || 0 } : x) } }))} /></td>
                                <td className="num"><input type="number" step="0.01" className="num" value={ch.htFactor} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, chillers: s.hvac.chillers.map((x) => x.id === ch.id ? { ...x, htFactor: parseFloat(e.target.value) || 1 } : x) } }))} /></td>
                                <td className="num"><input type="number" step="0.1" className="num" value={ch.inputPowerKw} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, chillers: s.hvac.chillers.map((x) => x.id === ch.id ? { ...x, inputPowerKw: parseFloat(e.target.value) || 0 } : x) } }))} /></td>
                                <td className="num"><input type="number" min={1} className="num" value={ch.units} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, chillers: s.hvac.chillers.map((x) => x.id === ch.id ? { ...x, units: Math.max(1, parseInt(e.target.value, 10) || 1) } : x) } }))} /></td>
                                <td>
                                  <button type="button" className="btn-danger" onClick={(e) => { e.stopPropagation(); mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, chillers: s.hvac.chillers.filter((x) => x.id !== ch.id) } })); }}>
                                    <Trash2 size={14} />
                                  </button>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </>
                  )}

                  {/* 2.2 Fans */}
                  {hvacTab === 'fans' && (
                    <>
                      <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
                        <button
                          type="button"
                          className="btn-primary"
                          onClick={() =>
                            mutateActiveScenario((s) => ({
                              ...s,
                              hvac: {
                                ...s.hvac,
                                fans: [...s.hvac.fans, { id: uid('fan'), tag: `AHU-${s.hvac.fans.length + 1}`, systemType: 'AHU', mode: 'detailed', airflowCmm: 200, staticPressurePa: 400, motorPowerKw: 3.7, baselinePowerKw: 4.5, units: 1, notes: '' }],
                              },
                            }))
                          }
                        >
                          <Plus size={14} /> 新增風機
                        </button>
                      </div>
                      <div className="table-wrap">
                        <table className="data-grid">
                          <thead>
                            <tr>
                              <th>編號</th>
                              <th>型式</th>
                              <th>計算模式</th>
                              <th className="num">風量 CMM</th>
                              <th className="num">靜壓 Pa</th>
                              <th className="num">設計功率 PFi (kW)</th>
                              <th className="num">基準功率 PFci (kW)</th>
                              <th className="num">台數</th>
                              <th style={{ width: 42 }}></th>
                            </tr>
                          </thead>
                          <tbody>
                            {activeScenario.hvac.fans.map((f) => (
                              <tr key={f.id}>
                                <td><input type="text" value={f.tag} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, fans: s.hvac.fans.map((x) => x.id === f.id ? { ...x, tag: e.target.value } : x) } }))} /></td>
                                <td>
                                  <select value={f.systemType} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, fans: s.hvac.fans.map((x) => x.id === f.id ? { ...x, systemType: e.target.value as FanUnit['systemType'] } : x) } }))}>
                                    <option value="AHU">AHU</option>
                                    <option value="FCU">FCU</option>
                                    <option value="PAU">PAU</option>
                                    <option value="ERV">ERV</option>
                                  </select>
                                </td>
                                <td>
                                  <select value={f.mode} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, fans: s.hvac.fans.map((x) => x.id === f.id ? { ...x, mode: e.target.value as FanUnit['mode'] } : x) } }))}>
                                    <option value="detailed">2.2 有詳細資料</option>
                                    <option value="no_airside">2.2.2 無空氣側資料</option>
                                  </select>
                                </td>
                                <td className="num"><input type="number" className="num" value={f.airflowCmm} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, fans: s.hvac.fans.map((x) => x.id === f.id ? { ...x, airflowCmm: parseFloat(e.target.value) || 0 } : x) } }))} /></td>
                                <td className="num"><input type="number" className="num" value={f.staticPressurePa} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, fans: s.hvac.fans.map((x) => x.id === f.id ? { ...x, staticPressurePa: parseFloat(e.target.value) || 0 } : x) } }))} /></td>
                                <td className="num"><input type="number" step="0.1" className="num" value={f.motorPowerKw} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, fans: s.hvac.fans.map((x) => x.id === f.id ? { ...x, motorPowerKw: parseFloat(e.target.value) || 0 } : x) } }))} /></td>
                                <td className="num"><input type="number" step="0.1" className="num" placeholder="自動" value={f.baselinePowerKw ?? ''} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, fans: s.hvac.fans.map((x) => x.id === f.id ? { ...x, baselinePowerKw: e.target.value ? parseFloat(e.target.value) : null } : x) } }))} /></td>
                                <td className="num"><input type="number" min={1} className="num" value={f.units} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, fans: s.hvac.fans.map((x) => x.id === f.id ? { ...x, units: Math.max(1, parseInt(e.target.value, 10) || 1) } : x) } }))} /></td>
                                <td><button type="button" className="btn-danger" onClick={() => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, fans: s.hvac.fans.filter((x) => x.id !== f.id) } }))}><Trash2 size={14} /></button></td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </>
                  )}

                  {/* 2.3 Pumps */}
                  {hvacTab === 'pumps' && (
                    <>
                      <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
                        <button
                          type="button"
                          className="btn-primary"
                          onClick={() =>
                            mutateActiveScenario((s) => ({
                              ...s,
                              hvac: {
                                ...s.hvac,
                                pumps: [...s.hvac.pumps, { id: uid('pmp'), tag: `CHP-${s.hvac.pumps.length + 1}`, pumpRole: 'chilled', flowLpm: 600, headM: 22, motorPowerKw: 5.5, baselinePowerKw: 6.2, units: 1, notes: '' }],
                              },
                            }))
                          }
                        >
                          <Plus size={14} /> 新增水泵
                        </button>
                      </div>
                      <div className="table-wrap">
                        <table className="data-grid">
                          <thead>
                            <tr>
                              <th>編號</th>
                              <th>用途</th>
                              <th className="num">流量 LPM</th>
                              <th className="num">揚程 m</th>
                              <th className="num">設計功率 PPi (kW)</th>
                              <th className="num">基準功率 PPci (kW)</th>
                              <th className="num">台數</th>
                              <th style={{ width: 42 }}></th>
                            </tr>
                          </thead>
                          <tbody>
                            {activeScenario.hvac.pumps.map((pmp) => (
                              <tr key={pmp.id}>
                                <td><input type="text" value={pmp.tag} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, pumps: s.hvac.pumps.map((x) => x.id === pmp.id ? { ...x, tag: e.target.value } : x) } }))} /></td>
                                <td>
                                  <select value={pmp.pumpRole} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, pumps: s.hvac.pumps.map((x) => x.id === pmp.id ? { ...x, pumpRole: e.target.value as PumpUnit['pumpRole'] } : x) } }))}>
                                    <option value="chilled">冰水泵</option>
                                    <option value="condenser">冷卻水泵</option>
                                    <option value="secondary">二次區域泵</option>
                                  </select>
                                </td>
                                <td className="num"><input type="number" className="num" value={pmp.flowLpm} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, pumps: s.hvac.pumps.map((x) => x.id === pmp.id ? { ...x, flowLpm: parseFloat(e.target.value) || 0 } : x) } }))} /></td>
                                <td className="num"><input type="number" className="num" value={pmp.headM} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, pumps: s.hvac.pumps.map((x) => x.id === pmp.id ? { ...x, headM: parseFloat(e.target.value) || 0 } : x) } }))} /></td>
                                <td className="num"><input type="number" step="0.1" className="num" value={pmp.motorPowerKw} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, pumps: s.hvac.pumps.map((x) => x.id === pmp.id ? { ...x, motorPowerKw: parseFloat(e.target.value) || 0 } : x) } }))} /></td>
                                <td className="num"><input type="number" step="0.1" className="num" placeholder="自動" value={pmp.baselinePowerKw ?? ''} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, pumps: s.hvac.pumps.map((x) => x.id === pmp.id ? { ...x, baselinePowerKw: e.target.value ? parseFloat(e.target.value) : null } : x) } }))} /></td>
                                <td className="num"><input type="number" min={1} className="num" value={pmp.units} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, pumps: s.hvac.pumps.map((x) => x.id === pmp.id ? { ...x, units: Math.max(1, parseInt(e.target.value, 10) || 1) } : x) } }))} /></td>
                                <td><button type="button" className="btn-danger" onClick={() => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, pumps: s.hvac.pumps.filter((x) => x.id !== pmp.id) } }))}><Trash2 size={14} /></button></td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </>
                  )}

                  {/* VRF */}
                  {hvacTab === 'vrf' && (
                    <>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>點擊任一 VRF 列可在右側編輯配管水平長／垂直落差／彎頭與分歧管數</span>
                        <button
                          type="button"
                          className="btn-primary"
                          onClick={() =>
                            mutateActiveScenario((s) => ({
                              ...s,
                              hvac: {
                                ...s.hvac,
                                vrfSystems: [...s.hvac.vrfSystems, { id: uid('vrf'), tag: `VRF-${s.hvac.vrfSystems.length + 1}`, brandModel: '', outdoorCapacityKw: 28, indoorTotalCapacityKw: 30, cspf: 5.1, inputPowerKw: 8.5, horizontalPipeM: 18, verticalPipeM: 4, bendCount: 4, branchCount: 2, servedAreaM2: 180, servedSpaceIds: [], notes: '' }],
                              },
                            }))
                          }
                        >
                          <Plus size={14} /> 新增 VRF 系統
                        </button>
                      </div>
                      <div className="table-wrap">
                        <table className="data-grid">
                          <thead>
                            <tr>
                              <th>系統編號</th>
                              <th>廠牌型號</th>
                              <th className="num">外機 kW</th>
                              <th className="num">內機合計 kW</th>
                              <th className="num">連結率</th>
                              <th className="num">CSPF</th>
                              <th className="num">服務面積 m²</th>
                              <th style={{ width: 42 }}></th>
                            </tr>
                          </thead>
                          <tbody>
                            {activeScenario.hvac.vrfSystems.map((v) => {
                              const ratio = v.outdoorCapacityKw > 0 ? (v.indoorTotalCapacityKw / v.outdoorCapacityKw) * 100 : 0;
                              return (
                                <tr
                                  key={v.id}
                                  className={selectedDrawerItem?.id === v.id ? 'selected' : ''}
                                  onClick={() => setSelectedDrawerItem({ kind: 'vrf', id: v.id })}
                                >
                                  <td><input type="text" value={v.tag} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: s.hvac.vrfSystems.map((x) => x.id === v.id ? { ...x, tag: e.target.value } : x) } }))} /></td>
                                  <td><input type="text" value={v.brandModel} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: s.hvac.vrfSystems.map((x) => x.id === v.id ? { ...x, brandModel: e.target.value } : x) } }))} /></td>
                                  <td className="num"><input type="number" step="0.5" className="num" value={v.outdoorCapacityKw} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: s.hvac.vrfSystems.map((x) => x.id === v.id ? { ...x, outdoorCapacityKw: parseFloat(e.target.value) || 0 } : x) } }))} /></td>
                                  <td className="num"><input type="number" step="0.5" className="num" value={v.indoorTotalCapacityKw} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: s.hvac.vrfSystems.map((x) => x.id === v.id ? { ...x, indoorTotalCapacityKw: parseFloat(e.target.value) || 0 } : x) } }))} /></td>
                                  <td className="num" style={{ color: ratio > 130 || ratio < 50 ? 'var(--status-warn-fg)' : undefined, fontWeight: 600 }}>{ratio.toFixed(0)}%</td>
                                  <td className="num"><input type="number" step="0.05" className="num" value={v.cspf} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: s.hvac.vrfSystems.map((x) => x.id === v.id ? { ...x, cspf: parseFloat(e.target.value) || 0 } : x) } }))} /></td>
                                  <td className="num"><input type="number" step="1" className="num" value={v.servedAreaM2} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: s.hvac.vrfSystems.map((x) => x.id === v.id ? { ...x, servedAreaM2: parseFloat(e.target.value) || 0 } : x) } }))} /></td>
                                  <td><button type="button" className="btn-danger" onClick={(e) => { e.stopPropagation(); mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: s.hvac.vrfSystems.filter((x) => x.id !== v.id) } })); }}><Trash2 size={14} /></button></td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    </>
                  )}

                  {/* Individual / Packaged */}
                  {hvacTab === 'individual' && (
                    <>
                      <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
                        <button
                          type="button"
                          className="btn-primary"
                          onClick={() =>
                            mutateActiveScenario((s) => ({
                              ...s,
                              hvac: {
                                ...s.hvac,
                                individualUnits: [...s.hvac.individualUnits, { id: uid('ind'), tag: `AC-${s.hvac.individualUnits.length + 1}`, brandModel: '', acCategory: 'split', capacityKw: 7.1, cspf: 5.5, inputPowerKw: 1.8, efficiencyTier: 1, units: 1, servedAreaM2: 60, servedSpaceIds: [], notes: '' }],
                              },
                            }))
                          }
                        >
                          <Plus size={14} /> 新增個別／箱型空調
                        </button>
                      </div>
                      <div className="table-wrap">
                        <table className="data-grid">
                          <thead>
                            <tr>
                              <th>編號</th>
                              <th>廠牌型號</th>
                              <th>類別</th>
                              <th>能效分級</th>
                              <th className="num">能力 kW</th>
                              <th className="num">CSPF</th>
                              <th className="num">台數</th>
                              <th className="num">服務面積 m²</th>
                              <th style={{ width: 42 }}></th>
                            </tr>
                          </thead>
                          <tbody>
                            {activeScenario.hvac.individualUnits.map((u) => (
                              <tr key={u.id}>
                                <td><input type="text" value={u.tag} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, individualUnits: s.hvac.individualUnits.map((x) => x.id === u.id ? { ...x, tag: e.target.value } : x) } }))} /></td>
                                <td><input type="text" value={u.brandModel} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, individualUnits: s.hvac.individualUnits.map((x) => x.id === u.id ? { ...x, brandModel: e.target.value } : x) } }))} /></td>
                                <td>
                                  <select value={u.acCategory} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, individualUnits: s.hvac.individualUnits.map((x) => x.id === u.id ? { ...x, acCategory: e.target.value as IndividualAcUnit['acCategory'] } : x) } }))}>
                                    <option value="split">分離式</option>
                                    <option value="packaged">箱型</option>
                                    <option value="window">窗型</option>
                                    <option value="ducted_exempt">吊隱接風管／無標章</option>
                                  </select>
                                </td>
                                <td>
                                  <select value={u.efficiencyTier} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, individualUnits: s.hvac.individualUnits.map((x) => x.id === u.id ? { ...x, efficiencyTier: Number(e.target.value) as 1 | 2 | 3 | 4 | 5 } : x) } }))}>
                                    <option value={1}>1 級能效</option>
                                    <option value={2}>2 級能效</option>
                                    <option value={3}>3 級能效</option>
                                    <option value={4}>4 級能效</option>
                                    <option value={5}>5 級／無標章</option>
                                  </select>
                                </td>
                                <td className="num"><input type="number" step="0.1" className="num" value={u.capacityKw} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, individualUnits: s.hvac.individualUnits.map((x) => x.id === u.id ? { ...x, capacityKw: parseFloat(e.target.value) || 0 } : x) } }))} /></td>
                                <td className="num"><input type="number" step="0.1" className="num" value={u.cspf} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, individualUnits: s.hvac.individualUnits.map((x) => x.id === u.id ? { ...x, cspf: parseFloat(e.target.value) || 0 } : x) } }))} /></td>
                                <td className="num"><input type="number" min={1} className="num" value={u.units} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, individualUnits: s.hvac.individualUnits.map((x) => x.id === u.id ? { ...x, units: Math.max(1, parseInt(e.target.value, 10) || 1) } : x) } }))} /></td>
                                <td className="num"><input type="number" step="1" className="num" value={u.servedAreaM2} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, individualUnits: s.hvac.individualUnits.map((x) => x.id === u.id ? { ...x, servedAreaM2: parseFloat(e.target.value) || 0 } : x) } }))} /></td>
                                <td><button type="button" className="btn-danger" onClick={() => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, individualUnits: s.hvac.individualUnits.filter((x) => x.id !== u.id) } }))}><Trash2 size={14} /></button></td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </>
                  )}

                  {/* Table 2-4.8 Saving Technologies */}
                  {hvacTab === 'techs' && (
                    <div className="table-wrap">
                      <table className="data-grid">
                        <thead>
                          <tr>
                            <th style={{ width: 55 }}>採用</th>
                            <th style={{ width: 65 }}>代碼</th>
                            <th>表 2-4.8 空調節能技術項目</th>
                            <th className="num" style={{ width: 85 }}>優惠 α</th>
                            <th className="num" style={{ width: 105 }}>面積比 r (0~1)</th>
                            <th>審查檢附佐證提醒</th>
                          </tr>
                        </thead>
                        <tbody>
                          {rulesets.savingTechs.map((rule) => {
                            const existing = activeScenario.hvac.savingTechs.find((t) => t.code === rule.code);
                            const enabled = Boolean(existing?.enabled);
                            const ratio = existing?.areaRatio ?? 1.0;
                            const upsert = (nextEnabled: boolean, nextRatio: number) => {
                              mutateActiveScenario((s) => {
                                const rest = s.hvac.savingTechs.filter((t) => t.code !== rule.code);
                                return {
                                  ...s,
                                  hvac: { ...s.hvac, savingTechs: [...rest, { code: rule.code, enabled: nextEnabled, areaRatio: nextRatio }] },
                                };
                              });
                            };
                            return (
                              <tr key={rule.code}>
                                <td style={{ textAlign: 'center' }}>
                                  <input type="checkbox" checked={enabled} onChange={(e) => upsert(e.target.checked, ratio)} />
                                </td>
                                <td className="mono">{rule.code}</td>
                                <td style={{ fontWeight: enabled ? 600 : 400 }}>{rule.label}</td>
                                <td className="num">{rule.alpha.toFixed(2)}</td>
                                <td className="num">
                                  <input type="number" step="0.05" min={0} max={1} className="num" disabled={!enabled} value={ratio} onChange={(e) => upsert(enabled, Math.min(1, Math.max(0, parseFloat(e.target.value) || 0)))} />
                                </td>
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

              {/* 04 照明系統 EL */}
              {activeSection === 'lighting' && (
                <div className="card" onPaste={handleLightingPaste}>
                  <div className="card-header">
                    <h2 className="card-title">04 照明系統 EL（方案：{activeScenario.name}）</h2>
                    <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                      <span className="paste-hint">
                        <ClipboardPaste size={13} /> 支援從 Excel 複製「空間 / 燈具 / 瓦數 / 數量 / 控制係數」Ctrl+V 貼上
                      </span>
                      <button
                        type="button"
                        className="btn-primary"
                        onClick={() =>
                          mutateActiveScenario((s) => ({
                            ...s,
                            lighting: [
                              ...s.lighting,
                              { id: uid('lgt'), spaceId: project.spaces[0]?.id || '', spaceName: project.spaces[0]?.name || '', fixtureModel: 'LED 平板燈 32W', wattsPerUnit: 32, quantity: 10, controlFactor: 1.0, notes: '' },
                            ],
                          }))
                        }
                      >
                        <Plus size={14} /> 新增燈具列
                      </button>
                    </div>
                  </div>
                  <div className="table-wrap">
                    <table className="data-grid">
                      <thead>
                        <tr>
                          <th style={{ width: 170 }}>空間名稱</th>
                          <th>燈具型號規格</th>
                          <th className="num" style={{ width: 95 }}>單盞瓦數(W)</th>
                          <th className="num" style={{ width: 80 }}>數量(盞)</th>
                          <th className="num" style={{ width: 95 }}>總瓦數(W)</th>
                          <th className="num" style={{ width: 95 }}>控制係數</th>
                          <th className="num" style={{ width: 100 }}>有效瓦數(W)</th>
                          <th style={{ width: 42 }}></th>
                        </tr>
                      </thead>
                      <tbody>
                        {activeScenario.lighting.map((lgt) => (
                          <tr key={lgt.id}>
                            <td><input type="text" value={lgt.spaceName} onChange={(e) => mutateActiveScenario((s) => ({ ...s, lighting: s.lighting.map((x) => x.id === lgt.id ? { ...x, spaceName: e.target.value } : x) }))} /></td>
                            <td><input type="text" value={lgt.fixtureModel} onChange={(e) => mutateActiveScenario((s) => ({ ...s, lighting: s.lighting.map((x) => x.id === lgt.id ? { ...x, fixtureModel: e.target.value } : x) }))} /></td>
                            <td className="num"><input type="number" step="0.5" className="num" value={lgt.wattsPerUnit} onChange={(e) => mutateActiveScenario((s) => ({ ...s, lighting: s.lighting.map((x) => x.id === lgt.id ? { ...x, wattsPerUnit: parseFloat(e.target.value) || 0 } : x) }))} /></td>
                            <td className="num"><input type="number" min={0} className="num" value={lgt.quantity} onChange={(e) => mutateActiveScenario((s) => ({ ...s, lighting: s.lighting.map((x) => x.id === lgt.id ? { ...x, quantity: Math.max(0, parseInt(e.target.value, 10) || 0) } : x) }))} /></td>
                            <td className="num">{(lgt.wattsPerUnit * lgt.quantity).toFixed(0)}</td>
                            <td className="num"><input type="number" step="0.05" min={0.5} max={1} className="num" value={lgt.controlFactor} onChange={(e) => mutateActiveScenario((s) => ({ ...s, lighting: s.lighting.map((x) => x.id === lgt.id ? { ...x, controlFactor: Math.min(1, Math.max(0.5, parseFloat(e.target.value) || 1)) } : x) }))} /></td>
                            <td className="num" style={{ fontWeight: 600 }}>{(lgt.wattsPerUnit * lgt.quantity * lgt.controlFactor).toFixed(0)}</td>
                            <td><button type="button" className="btn-danger" onClick={() => mutateActiveScenario((s) => ({ ...s, lighting: s.lighting.filter((x) => x.id !== lgt.id) }))}><Trash2 size={14} /></button></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* 05 雙軌建築外殼 EEV */}
              {activeSection === 'envelope' && (
                <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                  <div className="card-header" style={{ marginBottom: 0 }}>
                    <h2 className="card-title">05 建築外殼 EEV（雙軌模式，切換保留雙方數值）</h2>
                    <div className="segmented">
                      <button
                        type="button"
                        className={activeScenario.envelope.mode === 'direct_input' ? 'active' : ''}
                        onClick={() => mutateActiveScenario((s) => ({ ...s, envelope: { ...s.envelope, mode: 'direct_input' } }))}
                      >
                        模式 A：直接填入外部算好值
                      </button>
                      <button
                        type="button"
                        className={activeScenario.envelope.mode === 'simplified_calc' ? 'active' : ''}
                        onClick={() => mutateActiveScenario((s) => ({ ...s, envelope: { ...s.envelope, mode: 'simplified_calc' } }))}
                      >
                        模式 B：內建簡易外殼自算
                      </button>
                    </div>
                  </div>

                  {activeScenario.envelope.mode === 'direct_input' ? (
                    <div className="form-grid">
                      <div className="field">
                        <label>外殼節能效率 EEV（既有資料不足預設 0.20）</label>
                        <input
                          type="number"
                          step="0.01"
                          value={activeScenario.envelope.direct.eevValue}
                          onChange={(e) => mutateActiveScenario((s) => ({ ...s, envelope: { ...s.envelope, direct: { ...s.envelope.direct, eevValue: parseFloat(e.target.value) || 0 } } }))}
                        />
                      </div>
                      <div className="field">
                        <label>ENVLOAD（選填參考）</label>
                        <input
                          type="number"
                          step="0.1"
                          placeholder="建築師提供"
                          value={activeScenario.envelope.direct.envload ?? ''}
                          onChange={(e) => mutateActiveScenario((s) => ({ ...s, envelope: { ...s.envelope, direct: { ...s.envelope.direct, envload: e.target.value ? parseFloat(e.target.value) : null } } }))}
                        />
                      </div>
                      <div className="field" style={{ gridColumn: '1 / -1' }}>
                        <label>來源備註（圖說／計算書編號）</label>
                        <input
                          type="text"
                          value={activeScenario.envelope.direct.sourceNote}
                          onChange={(e) => mutateActiveScenario((s) => ({ ...s, envelope: { ...s.envelope, direct: { ...s.envelope.direct, sourceNote: e.target.value } } }))}
                        />
                      </div>
                    </div>
                  ) : (
                    <div className="form-grid">
                      <div className="field">
                        <label>屋頂面積 (m²)</label>
                        <input type="number" value={activeScenario.envelope.simplified.roofAreaM2} onChange={(e) => mutateActiveScenario((s) => ({ ...s, envelope: { ...s.envelope, simplified: { ...s.envelope.simplified, roofAreaM2: parseFloat(e.target.value) || 0 } } }))} />
                      </div>
                      <div className="field">
                        <label>屋頂熱傳透率 U 值 (W/m²·K，基準 0.80)</label>
                        <input type="number" step="0.05" value={activeScenario.envelope.simplified.roofUValue} onChange={(e) => mutateActiveScenario((s) => ({ ...s, envelope: { ...s.envelope, simplified: { ...s.envelope.simplified, roofUValue: parseFloat(e.target.value) || 0.8 } } }))} />
                      </div>
                      <div className="field">
                        <label>外牆總面積 (m²)</label>
                        <input type="number" value={activeScenario.envelope.simplified.wallAreaM2} onChange={(e) => mutateActiveScenario((s) => ({ ...s, envelope: { ...s.envelope, simplified: { ...s.envelope.simplified, wallAreaM2: parseFloat(e.target.value) || 0 } } }))} />
                      </div>
                      <div className="field">
                        <label>開窗總面積 (m²)</label>
                        <input type="number" value={activeScenario.envelope.simplified.windowAreaM2} onChange={(e) => mutateActiveScenario((s) => ({ ...s, envelope: { ...s.envelope, simplified: { ...s.envelope.simplified, windowAreaM2: parseFloat(e.target.value) || 0 } } }))} />
                      </div>
                      <div className="field">
                        <label>玻璃太陽熱得係數 SHGC</label>
                        <input type="number" step="0.02" value={activeScenario.envelope.simplified.windowShgc} onChange={(e) => mutateActiveScenario((s) => ({ ...s, envelope: { ...s.envelope, simplified: { ...s.envelope.simplified, windowShgc: parseFloat(e.target.value) || 0.45 } } }))} />
                      </div>
                      <div className="field">
                        <label>外遮陽係數 Ki</label>
                        <input type="number" step="0.05" value={activeScenario.envelope.simplified.shadingFactorKi} onChange={(e) => mutateActiveScenario((s) => ({ ...s, envelope: { ...s.envelope, simplified: { ...s.envelope.simplified, shadingFactorKi: parseFloat(e.target.value) || 0.85 } } }))} />
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* 06 再生能源與其他 */}
              {activeSection === 'extras' && (
                <div className="card">
                  <h2 className="card-title" style={{ marginBottom: 12 }}>06 再生能源與其他項目（方案：{activeScenario.name}）</h2>
                  <div className="form-grid">
                    <div className="field">
                      <label>屋頂太陽光電預估年發電量 (kWh/yr)</label>
                      <input type="number" step="100" value={activeScenario.extras.pvAnnualKwh} onChange={(e) => mutateActiveScenario((s) => ({ ...s, extras: { ...s.extras, pvAnnualKwh: parseFloat(e.target.value) || 0 } }))} />
                    </div>
                    <div className="field">
                      <label>再生能源能效加分 (SCORE 分)</label>
                      <input type="number" step="0.5" min={0} max={15} value={activeScenario.extras.renewableBonusScore} onChange={(e) => mutateActiveScenario((s) => ({ ...s, extras: { ...s.extras, renewableBonusScore: parseFloat(e.target.value) || 0 } }))} />
                    </div>
                    <div className="field">
                      <label>電梯耗電比 EF（全案共用）</label>
                      <input type="number" step="0.01" value={project.meta.elevatorEf} onChange={(e) => mutateProject((p) => ({ ...p, meta: { ...p.meta, elevatorEf: parseFloat(e.target.value) || 0 } }))} />
                    </div>
                    <div className="field">
                      <label>中央熱水熱泵功率 HPC (kW)</label>
                      <input type="number" step="0.5" value={project.meta.hotWaterHpcKw} onChange={(e) => mutateProject((p) => ({ ...p, meta: { ...p.meta, hotWaterHpcKw: parseFloat(e.target.value) || 0 } }))} />
                    </div>
                    <div className="field" style={{ gridColumn: '1 / -1' }}>
                      <label>備註說明</label>
                      <input type="text" value={activeScenario.extras.notes} onChange={(e) => mutateActiveScenario((s) => ({ ...s, extras: { ...s.extras, notes: e.target.value } }))} />
                    </div>
                  </div>
                </div>
              )}

              {/* 07 能效總評與比較 */}
              {activeSection === 'overview' && (
                <OverviewDashboard
                  project={project}
                  scenario={activeScenario}
                  comparisons={comparisons}
                  onInspectMetric={(prov) => setInspectedProv(prov)}
                />
              )}

              {/* 08 報表預覽與輸出 */}
              {activeSection === 'export' && (
                <ExportView
                  project={project}
                  scenario={activeScenario}
                  onUpdateMeta={(patch) => mutateProject((p) => ({ ...p, meta: { ...p.meta, ...patch } }))}
                  onJumpToModule={(mod) => setActiveSection((mod as NavSection) || 'spaces')}
                />
              )}

              {/* 跨品牌設備／燈具庫 */}
              {activeSection === 'catalog' && (
                <div className="card">
                  <div className="card-header">
                    <h2 className="card-title"><BookOpen size={17} /> 我的常用跨品牌空調／燈具庫</h2>
                    <button
                      type="button"
                      className="btn-primary"
                      onClick={() =>
                        setProject({
                          ...project,
                          catalog: [
                            ...project.catalog,
                            { id: uid('cat'), category: 'lighting', brand: '自訂廠牌', model: 'NEW-LED-28W', watts: 28, efficacyLmW: 130, notes: '' },
                          ],
                        })
                      }
                    >
                      <Plus size={14} /> 新增常用型號
                    </button>
                  </div>
                  <div className="table-wrap">
                    <table className="data-grid">
                      <thead>
                        <tr>
                          <th>類別</th>
                          <th>廠牌／分類</th>
                          <th>型號</th>
                          <th className="num">規格（RT / kW / W）</th>
                          <th className="num">效率（COP / CSPF）</th>
                          <th>備註</th>
                          <th style={{ width: 105 }}>操作</th>
                        </tr>
                      </thead>
                      <tbody>
                        {project.catalog.map((c) => (
                          <tr key={c.id}>
                            <td className="mono">{c.category}</td>
                            <td><input type="text" value={c.brand} onChange={(e) => setProject({ ...project, catalog: project.catalog.map((x) => x.id === c.id ? { ...x, brand: e.target.value } : x) })} /></td>
                            <td><input type="text" value={c.model} onChange={(e) => setProject({ ...project, catalog: project.catalog.map((x) => x.id === c.id ? { ...x, model: e.target.value } : x) })} /></td>
                            <td className="num">{c.capacityUsrt ? `${c.capacityUsrt} RT` : c.capacityKw ? `${c.capacityKw} kW` : c.watts ? `${c.watts} W` : '—'}</td>
                            <td className="num">{c.cop ? `COP ${c.cop}` : c.cspf ? `CSPF ${c.cspf}` : c.efficacyLmW ? `${c.efficacyLmW} lm/W` : '—'}</td>
                            <td><input type="text" value={c.notes} onChange={(e) => setProject({ ...project, catalog: project.catalog.map((x) => x.id === c.id ? { ...x, notes: e.target.value } : x) })} /></td>
                            <td>
                              <button type="button" style={{ fontSize: 12, padding: '3px 8px' }} onClick={() => applyCatalogItem(c)}>
                                帶入方案
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </main>

            {/* Right Detail Drawer for Chiller or VRF deep parameters */}
            {(selectedChiller || selectedVrf) && (
              <aside className="detail-drawer" aria-label="設備詳細參數抽屜">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <h3 className="card-title">{selectedChiller ? `冰水主機詳情：${selectedChiller.tag}` : `VRF 配管詳情：${selectedVrf?.tag}`}</h3>
                  <button type="button" className="btn-ghost" onClick={() => setSelectedDrawerItem(null)} aria-label="關閉抽屜">
                    <X size={15} />
                  </button>
                </div>

                {selectedChiller && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                    <div className="field">
                      <label>冷卻水塔總功率 Pt (kW)</label>
                      <input type="number" step="0.1" value={selectedChiller.towerPowerKw} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, chillers: s.hvac.chillers.map((x) => x.id === selectedChiller.id ? { ...x, towerPowerKw: parseFloat(e.target.value) || 0 } : x) } }))} />
                    </div>
                    <div className="field">
                      <label>手動覆寫法定基準 COPci（留空則自動查表 2-4.3）</label>
                      <input type="number" step="0.05" placeholder="自動依型式與噸數查表" value={selectedChiller.copciOverride ?? ''} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, chillers: s.hvac.chillers.map((x) => x.id === selectedChiller.id ? { ...x, copciOverride: e.target.value ? parseFloat(e.target.value) : null } : x) } }))} />
                    </div>
                    <div className="field">
                      <label>備註／銘牌佐證頁碼</label>
                      <textarea rows={3} value={selectedChiller.notes} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, chillers: s.hvac.chillers.map((x) => x.id === selectedChiller.id ? { ...x, notes: e.target.value } : x) } }))} />
                    </div>
                  </div>
                )}

                {selectedVrf && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                    <div className="field">
                      <label>冷媒水平管長 (m)</label>
                      <input type="number" step="1" value={selectedVrf.horizontalPipeM} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: s.hvac.vrfSystems.map((x) => x.id === selectedVrf.id ? { ...x, horizontalPipeM: parseFloat(e.target.value) || 0 } : x) } }))} />
                    </div>
                    <div className="field">
                      <label>冷媒垂直高低差 (m)</label>
                      <input type="number" step="0.5" value={selectedVrf.verticalPipeM} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: s.hvac.vrfSystems.map((x) => x.id === selectedVrf.id ? { ...x, verticalPipeM: parseFloat(e.target.value) || 0 } : x) } }))} />
                    </div>
                    <div className="field">
                      <label>彎頭數（個）</label>
                      <input type="number" min={0} value={selectedVrf.bendCount} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: s.hvac.vrfSystems.map((x) => x.id === selectedVrf.id ? { ...x, bendCount: parseInt(e.target.value, 10) || 0 } : x) } }))} />
                    </div>
                    <div className="field">
                      <label>分歧管數（組）</label>
                      <input type="number" min={0} value={selectedVrf.branchCount} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: s.hvac.vrfSystems.map((x) => x.id === selectedVrf.id ? { ...x, branchCount: parseInt(e.target.value, 10) || 0 } : x) } }))} />
                    </div>
                    <div className="field">
                      <label>備註</label>
                      <textarea rows={3} value={selectedVrf.notes} onChange={(e) => mutateActiveScenario((s) => ({ ...s, hvac: { ...s.hvac, vrfSystems: s.hvac.vrfSystems.map((x) => x.id === selectedVrf.id ? { ...x, notes: e.target.value } : x) } }))} />
                    </div>
                  </div>
                )}
              </aside>
            )}
          </div>
        </div>
      </div>

      {/* Bottom Diagnostics Dock */}
      <footer className="diagnostics-dock">
        <div className="diagnostics-header" onClick={() => setDiagOpen((o) => !o)} role="button" tabIndex={0}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <strong>檢核訊息 ({diagnostics.length})</strong>
            {errCount > 0 && <span className="badge-danger">錯誤 {errCount}</span>}
            {warnCount > 0 && <span className="badge-warn">提醒 {warnCount}</span>}
            {diagnostics.length === 0 && <span className="status-ok">目前方案無檢核異常</span>}
            {diagnostics[0] && !diagOpen && (
              <span style={{ color: 'var(--color-muted-foreground)' }}>{diagnostics[0].message}</span>
            )}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12, color: 'var(--color-muted-foreground)' }}>
            <span className="mono" style={{ fontSize: 11.5 }}>
              引擎 v{activeScenario.result?.engineVersion || '0.1.0'} · Hash {activeScenario.result?.inputHash || '—'}
            </span>
            {diagOpen ? <ChevronDown size={15} /> : <ChevronUp size={15} />}
          </div>
        </div>
        {diagOpen && diagnostics.length > 0 && (
          <div className="diagnostics-list" role="alert">
            {diagnostics.map((d) => (
              <div key={d.id} className="diag-row">
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                  {d.severity === 'error' ? <AlertCircle size={14} className="status-danger" /> : <AlertTriangle size={14} className="status-warn" />}
                  {d.message}
                </span>
                <button type="button" style={{ fontSize: 11.5, padding: '2px 8px' }} onClick={() => setActiveSection((d.module as NavSection) || 'spaces')}>
                  前往
                </button>
              </div>
            ))}
          </div>
        )}
      </footer>

      {/* Excel Import Wizard Modal */}
      {showExcelModal && (
        <ExcelImportModal
          project={project}
          scenarioId={activeScenario.id}
          onClose={() => setShowExcelModal(false)}
          onImported={(nextPrj, nextComps, msg) => {
            setProject(nextPrj);
            setComparisons(nextComps);
            showToast(msg);
          }}
        />
      )}

      {/* Formula Provenance Popover Modal */}
      {inspectedProv && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="計算公式與法規依據" onClick={() => setInspectedProv(null)}>
          <div className="modal-card" style={{ width: 'min(580px, 94vw)' }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3 className="card-title"><Info size={16} /> 公式追溯：{inspectedProv.label}</h3>
              <button type="button" className="btn-ghost" onClick={() => setInspectedProv(null)} aria-label="關閉"><X size={15} /></button>
            </div>
            <div className="modal-body">
              <div>
                <div style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>計算結果</div>
                <div className="mono" style={{ fontSize: 22, fontWeight: 700, color: 'var(--color-primary)' }}>
                  {inspectedProv.value} {inspectedProv.unit}
                </div>
              </div>
              <div>
                <div style={{ fontSize: 12, color: 'var(--color-muted-foreground)', marginBottom: 4 }}>法規公式</div>
                <div className="mono" style={{ padding: 10, borderRadius: 6, background: 'var(--color-muted)', fontSize: 12.5 }}>
                  {inspectedProv.formula}
                </div>
              </div>
              <div>
                <div style={{ fontSize: 12, color: 'var(--color-muted-foreground)', marginBottom: 4 }}>本案代入驗算</div>
                <div className="mono" style={{ padding: 10, borderRadius: 6, background: 'var(--color-muted)', fontSize: 12.5 }}>
                  {inspectedProv.substituted}
                </div>
              </div>
              <div style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>
                依據：{inspectedProv.citation}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
