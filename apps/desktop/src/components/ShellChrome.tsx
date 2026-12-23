import React, { useEffect, useState } from 'react';
import {
  AlertCircle, AlertTriangle, ArrowLeft, ArrowLeftRight, ArrowRight, BarChart3, BookOpen, Building2, Calculator,
  CheckCircle2, ClipboardCheck, Copy, Download, FileOutput, FilePlus2, FileSearch, FileSpreadsheet, FolderOpen, Info, Layers, Leaf, Lightbulb,
  MinusCircle, Moon, PanelLeftClose, PanelLeftOpen, Pencil, Plus, Redo2, Save, Settings2, Sun, SunMedium, Trash2, Undo2, Wind, Zap,
} from 'lucide-react';
import appIcon from '../assets/app-icon.png';
import logoAceLab from '../assets/logo-acelab.png';
import logoNcut from '../assets/logo-ncut.png';
import logoNknu from '../assets/logo-nknu.png';
import type { AssessmentMode, FormulaProvenance, NavSection, Project, Scenario } from '../types';

export function gradeColor(grade: string): string {
  return ({ '1+': 'var(--bers-1plus-bg)', '1': 'var(--bers-1-bg)', '2': 'var(--bers-2-bg)', '3': 'var(--bers-3-bg)', '4': 'var(--bers-4-bg)', '5': 'var(--bers-5-bg)', '6': 'var(--bers-6-bg)' } as Record<string, string>)[grade] || 'var(--bers-7-bg)';
}

export const TopBar: React.FC<{
  project: Project; theme: 'light' | 'dark'; calculating: boolean; dirty?: boolean; currentFilePath?: string | null;
  reviewMode?: boolean; canUndo?: boolean; canRedo?: boolean;
  onToggleTheme: () => void; onSwitchMode: (mode: AssessmentMode) => void;
  onToggleReviewMode?: () => void; onUndo?: () => void; onRedo?: () => void;
  onNewProject: () => void; onOpenProject: () => void; onSaveProject: (saveAs?: boolean) => void;
  onSelectScenario: (id: string) => void; onAddScenario: () => void;
  onRenameScenario: (id: string, name: string) => void; onDuplicateScenario: (id: string) => void;
  onDeleteScenario: (id: string) => void; onReorderScenarios: (fromIdx: number, toIdx: number) => void;
  onSetScenarioRole: (id: string, role: Scenario['role']) => void;
  onOpenCompare: () => void; onOpenExcelImport: () => void; onOpenDrawingImport?: () => void;
  onCalculate: () => void; onOpenExport: () => void;
}> = ({
  project, theme, calculating, dirty, currentFilePath, reviewMode, canUndo, canRedo,
  onToggleTheme, onSwitchMode, onToggleReviewMode, onUndo, onRedo,
  onNewProject, onOpenProject, onSaveProject, onSelectScenario, onAddScenario,
  onRenameScenario, onDuplicateScenario, onDeleteScenario, onReorderScenarios, onSetScenarioRole,
  onOpenCompare, onOpenExcelImport, onOpenDrawingImport, onCalculate, onOpenExport,
}) => {
  const [ctx, setCtx] = useState<{ x: number; y: number; id: string; idx: number } | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState('');
  const [dragIdx, setDragIdx] = useState<number | null>(null);
  const [overIdx, setOverIdx] = useState<number | null>(null);

  useEffect(() => {
    if (!ctx) return;
    const close = () => setCtx(null);
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setCtx(null); };
    window.addEventListener('click', close);
    window.addEventListener('keydown', onKey);
    return () => { window.removeEventListener('click', close); window.removeEventListener('keydown', onKey); };
  }, [ctx]);

  const startRename = (s: Scenario) => { setEditingId(s.id); setEditDraft(s.name); setCtx(null); };
  const commitRename = () => {
    if (editingId && editDraft.trim()) onRenameScenario(editingId, editDraft.trim());
    setEditingId(null);
  };
  const ctxScenario = ctx ? project.scenarios.find((s) => s.id === ctx.id) : null;

  return (
    <div className="top-chrome">
      <header className="top-bar">
        <div className="top-brand">
          <img src={appIcon} alt="EEWH-BERS" style={{ width: 24, height: 24, borderRadius: 6, flexShrink: 0 }} />
          <span className="project-title" title={project.meta.projectName}>{project.meta.projectName}</span>
          <div className="mode-switch" role="group" aria-label="快速切換評估模式（綠建築 EEWH vs 建築能效 BERS）">
            <button
              type="button"
              className={project.assessmentMode === 'eac_only' ? 'active' : ''}
              onClick={() => onSwitchMode('eac_only')}
              title="綠建築評估 EEWH（內含多方案空調工作台＋2012～2026全年代綠建築與技術規則專法）"
            >
              <Leaf size={13} />綠建築 EEWH
            </button>
            <button
              type="button"
              className={project.assessmentMode === 'bers_full' ? 'active' : ''}
              onClick={() => onSwitchMode('bers_full')}
              title="建築能效評估 BERS（內含多方案 BERS 工作台＋2024/2022 BERSe電費單／R-BERSn／RU／ERP 與計算工具）"
            >
              <Zap size={13} />建築能效 BERS
            </button>
          </div>
        </div>

        <div className="top-actions">
          <button type="button" className="btn-ghost" onClick={onUndo} disabled={!canUndo} title="復原（Ctrl+Z）" style={{ padding: '4px 6px' }}><Undo2 size={14} /></button>
          <button type="button" className="btn-ghost" onClick={onRedo} disabled={!canRedo} title="重做（Ctrl+Y）" style={{ padding: '4px 6px' }}><Redo2 size={14} /></button>
          <button type="button" onClick={onNewProject} title="建立新專案或套用範本"><FilePlus2 size={14} />新案</button>
          <button type="button" onClick={onOpenProject} title="開啟 .eewh.json 專案檔（Ctrl+O）"><FolderOpen size={14} />開啟</button>
          <button
            type="button"
            onClick={(e) => onSaveProject(e.shiftKey)}
            title={currentFilePath ? `儲存專案至 ${currentFilePath}（Ctrl+S；Shift+點擊可另存新檔）` : '儲存專案檔 .eewh.json（Ctrl+S）'}
            style={dirty ? { borderColor: 'var(--color-accent)', fontWeight: 600 } : undefined}
          >
            <Save size={14} />{dirty ? '儲存*' : '儲存'}
          </button>
          <button type="button" onClick={onOpenExcelImport} title="從 Excel 批次匯入空間與設備"><FileSpreadsheet size={14} />Excel</button>
          {onOpenDrawingImport && <button type="button" onClick={onOpenDrawingImport} title="讀取 PDF / DXF 圖說擷取設備規格"><FileSearch size={14} />圖說</button>}
          {onToggleReviewMode && (
            <button
              type="button"
              onClick={onToggleReviewMode}
              title="切換【做案子】與【審查模式（比對申請書＋匯出審查意見表）】"
              style={reviewMode ? { background: 'var(--status-warn-bg)', color: 'var(--status-warn-fg)', borderColor: 'var(--status-warn-fg)', fontWeight: 700 } : undefined}
            >
              <ClipboardCheck size={14} />{reviewMode ? '審查中' : '審查'}
            </button>
          )}
          <button type="button" className="btn-primary" onClick={onCalculate} disabled={calculating} title="重新計算（Ctrl+Enter）"><Calculator size={14} />{calculating ? '計算中…' : '計算'}</button>
          <button type="button" onClick={onOpenExport}><Download size={14} />輸出</button>
          <button type="button" className="btn-ghost" onClick={onToggleTheme} aria-label="切換亮暗主題">{theme === 'light' ? <Moon size={16} /> : <Sun size={16} />}</button>
        </div>
      </header>

      <div className="scenario-strip">
        <nav className="scenario-bar" aria-label="評估方案切換（支援雙擊改名、右鍵選單、拖曳排序）">
          {project.scenarios.map((s, idx) => (
            editingId === s.id ? (
              <input
                key={s.id}
                type="text"
                autoFocus
                className="scenario-rename-input"
                value={editDraft}
                onChange={(e) => setEditDraft(e.target.value)}
                onBlur={commitRename}
                onKeyDown={(e) => { if (e.key === 'Enter') commitRename(); if (e.key === 'Escape') setEditingId(null); }}
              />
            ) : (
              <button
                key={s.id}
                type="button"
                draggable
                className={`scenario-pill ${s.id === project.activeScenarioId ? 'active' : ''} ${dragIdx === idx ? 'dragging' : ''} ${overIdx === idx && dragIdx !== null && dragIdx !== idx ? 'drop-target' : ''}`}
                title="左鍵切換｜雙擊重新命名｜右鍵複製/刪除/排序｜可滑鼠拖曳調整順序"
                onClick={() => onSelectScenario(s.id)}
                onDoubleClick={() => startRename(s)}
                onContextMenu={(e) => {
                  e.preventDefault();
                  setCtx({ x: Math.min(e.clientX, window.innerWidth - 196), y: Math.min(e.clientY, window.innerHeight - 260), id: s.id, idx });
                }}
                onDragStart={(e) => { setDragIdx(idx); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', String(idx)); }}
                onDragOver={(e) => { e.preventDefault(); e.dataTransfer.dropEffect = 'move'; if (overIdx !== idx) setOverIdx(idx); }}
                onDragLeave={() => { if (overIdx === idx) setOverIdx(null); }}
                onDrop={(e) => {
                  e.preventDefault();
                  if (dragIdx !== null && dragIdx !== idx) onReorderScenarios(dragIdx, idx);
                  setDragIdx(null); setOverIdx(null);
                }}
                onDragEnd={() => { setDragIdx(null); setOverIdx(null); }}
              >
                {s.name}{s.result && !s.stale ? (project.assessmentMode === 'eac_only' ? ` (${s.result.eacFinal.toFixed(2)})` : ` (${s.result.grade})`) : ''}
              </button>
            )
          ))}
          <button type="button" className="scenario-pill" onClick={onAddScenario} title="以目前方案為基礎複製新增一個方案"><Plus size={14} />新增方案</button>
          {project.scenarios.length >= 2 && <button type="button" className="scenario-pill" onClick={onOpenCompare}><ArrowLeftRight size={14} />並排比較</button>}
        </nav>
        <span className="scenario-hint">雙擊改名 · 右鍵複製/刪除 · 拖曳排序</span>
      </div>

      {ctx && ctxScenario && (
        <div className="ctx-menu" style={{ left: ctx.x, top: ctx.y }} role="menu" onClick={(e) => e.stopPropagation()}>
          <button type="button" role="menuitem" onClick={() => startRename(ctxScenario)}><Pencil size={13} />重新命名</button>
          <button type="button" role="menuitem" onClick={() => { onDuplicateScenario(ctxScenario.id); setCtx(null); }}><Copy size={13} />複製此方案</button>
          <div className="ctx-divider" />
          <button type="button" role="menuitem" onClick={() => { onSetScenarioRole(ctxScenario.id, 'baseline'); setCtx(null); }}>
            {ctxScenario.role === 'baseline' ? '✓ ' : ''}設為基準方案（改善前）
          </button>
          <button type="button" role="menuitem" onClick={() => { onSetScenarioRole(ctxScenario.id, 'improved'); setCtx(null); }}>
            {ctxScenario.role === 'improved' ? '✓ ' : ''}設為改善方案（送審版）
          </button>
          <button type="button" role="menuitem" onClick={() => { onSetScenarioRole(ctxScenario.id, 'option'); setCtx(null); }}>
            {ctxScenario.role === 'option' ? '✓ ' : ''}設為比較選項
          </button>
          <div className="ctx-divider" />
          <button type="button" role="menuitem" disabled={ctx.idx <= 0} onClick={() => { onReorderScenarios(ctx.idx, ctx.idx - 1); setCtx(null); }}><ArrowLeft size={13} />向左移動</button>
          <button type="button" role="menuitem" disabled={ctx.idx >= project.scenarios.length - 1} onClick={() => { onReorderScenarios(ctx.idx, ctx.idx + 1); setCtx(null); }}><ArrowRight size={13} />向右移動</button>
          <div className="ctx-divider" />
          <button
            type="button"
            role="menuitem"
            className="ctx-danger"
            disabled={project.scenarios.length <= 1}
            title={project.scenarios.length <= 1 ? '至少需保留 1 個方案' : '刪除此方案'}
            onClick={() => { onDeleteScenario(ctxScenario.id); setCtx(null); }}
          >
            <Trash2 size={13} />刪除此方案
          </button>
        </div>
      )}
    </div>
  );
};

export const LeftRail: React.FC<{
  project: Project; activeScenario: Scenario; activeSection: NavSection; collapsed: boolean;
  onSelectSection: (s: NavSection) => void; onToggleCollapse: () => void; onEnableFullBers: () => void;
}> = ({ project, activeScenario, activeSection, collapsed, onSelectSection, onToggleCollapse, onEnableFullBers }) => {
  const diags = activeScenario.result?.diagnostics || [];
  const statusFor = (mod: string) => diags.some((d) => d.module === mod && d.severity === 'error') ? 'error' : (activeScenario.stale || !activeScenario.result || diags.some((d) => d.module === mod && d.severity === 'warning') ? 'warn' : 'ok');
  const iconFor = (st?: string) => st === 'error' ? <AlertCircle size={14} className="status-danger" /> : st === 'warn' ? <AlertTriangle size={14} className="status-warn" /> : st === 'ok' ? <CheckCircle2 size={14} className="status-ok" /> : st === 'disabled' ? <MinusCircle size={14} className="status-muted" /> : null;
  const item = (sec: NavSection, label: string, icon: React.ReactNode, st?: string) => (
    <button key={sec} type="button" className={`rail-item ${activeSection === sec ? 'active' : ''}`} onClick={() => onSelectSection(sec)} title={label}>
      <span className="rail-item-left">{icon}{!collapsed && <span className="rail-item-label">{label}</span>}</span>
      {!collapsed && iconFor(st)}
    </button>
  );
  return (
    <aside className="left-rail" aria-label="專案流程導覽">
      <div style={{ display: 'flex', justifyContent: collapsed ? 'center' : 'space-between', alignItems: 'center', padding: '2px 4px 4px' }}>
        {!collapsed && <span style={{ fontSize: 11.5, fontWeight: 600, color: 'var(--color-muted-foreground)' }}>專案流程大綱</span>}
        <button type="button" className="btn-ghost" onClick={onToggleCollapse} aria-label="收合側欄" style={{ padding: 4 }}>{collapsed ? <PanelLeftOpen size={15} /> : <PanelLeftClose size={15} />}</button>
      </div>
      {!collapsed && <div className="rail-group-label">共用建物層</div>}
      {item('project', '01 專案與法規設定', <Settings2 size={15} />, project.meta.projectName ? 'ok' : 'error')}
      {item('spaces', `02 樓層與空間 (${project.spaces.length})`, <Layers size={15} />, statusFor('spaces'))}
      {!collapsed && <div className="rail-group-label">方案計算模組</div>}
      {item('hvac', '03 空調系統 EAC', <Wind size={15} />, statusFor('hvac'))}
      {project.assessmentMode === 'bers_full' ? (
        <>
          {item('lighting', '04 照明系統 EL', <Lightbulb size={15} />, statusFor('lighting'))}
          {item('envelope', '05 建築外殼 EEV', <Building2 size={15} />, statusFor('envelope'))}
          {item('extras', '06 再生能源與其他', <SunMedium size={15} />, activeScenario.extras.pvAnnualKwh > 0 ? 'ok' : 'disabled')}
        </>
      ) : !collapsed && (
        <div style={{ margin: '6px 4px', padding: 8, borderRadius: 6, background: 'var(--color-muted)', border: '1px dashed var(--color-border-strong)' }}>
          <div style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)', marginBottom: 6 }}>精簡模式（僅算 EAC）</div>
          <button type="button" style={{ width: '100%', justifyContent: 'center', fontSize: 12 }} onClick={onEnableFullBers}>+ 啟用完整 BERS</button>
        </div>
      )}
      {!collapsed && <div className="rail-group-label">總評與交付</div>}
      {item('overview', '07 能效總評與比較', <BarChart3 size={15} />, activeScenario.stale ? 'warn' : 'ok')}
      {item('export', '08 報表預覽與輸出', <FileOutput size={15} />, activeScenario.stale ? 'warn' : 'ok')}
      <div style={{ marginTop: 'auto', borderTop: '1px solid var(--color-border)', paddingTop: 6, display: 'flex', flexDirection: 'column', gap: 8 }}>
        {item('catalog', `跨品牌設備／燈具庫 (${project.catalog.length})`, <BookOpen size={15} />)}
        {!collapsed && (
          <div className="rail-logos" title="國立高雄師範大學 × 國立勤益科技大學 × A.C.E Lab">
            <img src={logoNknu} alt="國立高雄師範大學" style={{ height: 20 }} />
            <span className="rail-logos-sep" />
            <img src={logoNcut} alt="國立勤益科技大學" style={{ height: 22 }} />
            <span className="rail-logos-sep" />
            <img src={logoAceLab} alt="A.C.E Lab" style={{ height: 22 }} />
          </div>
        )}
      </div>
    </aside>
  );
};

export const KpiStrip: React.FC<{ project: Project; scenario: Scenario; onInspectMetric: (p: FormulaProvenance) => void }> = ({ project, scenario, onInspectMetric }) => {
  const res = scenario.result;
  const chip = (metric: string, label: string, val: string, sub?: string, pct?: number, tone: 'ok' | 'warn' | 'danger' = 'ok') => {
    const pv = res?.provenance.find((p) => p.metric === metric);
    const barColor = tone === 'ok' ? 'var(--color-primary)' : tone === 'warn' ? 'var(--status-warn-fg)' : 'var(--status-danger-fg)';
    return (
      <button key={metric} type="button" className="kpi-chip" disabled={!pv} onClick={() => pv && onInspectMetric(pv)} style={{ opacity: scenario.stale ? 0.65 : 1 }} title={pv ? '點擊檢視公式與代入明細' : undefined}>
        <span className="kpi-label"><span>{label}</span>{pv && <Info size={11} />}</span>
        <span className="kpi-value">{val}{sub && <span style={{ fontSize: 11, fontWeight: 500, marginLeft: 5, color: 'var(--color-muted-foreground)' }}>{sub}</span>}</span>
        {pct !== undefined && (
          <div className="kpi-spark"><div className="kpi-spark-fill" style={{ width: `${Math.max(6, Math.min(100, pct))}%`, background: barColor }} /></div>
        )}
      </button>
    );
  };
  return (
    <section className="kpi-strip" aria-label="即時能效核心指標">
      <div className="kpi-items">
        {chip(
          'eacFinal', '空調 EAC', res ? res.eacFinal.toFixed(3) : '—',
          res ? (res.eacPass ? '合格' : '偏高') : undefined,
          res ? Math.max(0, (1.2 - res.eacFinal) / 0.8) * 100 : undefined,
          res ? (res.eacPass ? 'ok' : 'danger') : 'ok',
        )}
        {chip(
          'rs42ByEac', `RS42 (${project.meta.eewhCategory})`, res ? res.rs42ByEac.toFixed(2) : '—',
          res ? `/${res.rs42Max.toFixed(0)}分` : undefined,
          res && res.rs42Max > 0 ? (res.rs42ByEac / res.rs42Max) * 100 : undefined,
          res && res.rs42ByEac > 0 ? 'ok' : 'warn',
        )}
        {project.assessmentMode === 'bers_full' && (
          <>
            {chip(
              'elFinal', '照明 EL', res ? res.elFinal.toFixed(3) : '—',
              res ? `${res.averageLpd.toFixed(1)} W/m²` : undefined,
              res ? Math.max(0, (1.2 - res.elFinal) / 0.8) * 100 : undefined,
              res ? (res.elFinal <= 0.8 ? 'ok' : res.elFinal <= 1.0 ? 'warn' : 'danger') : 'ok',
            )}
            {chip(
              'eevFinal', '外殼 EEV', res ? res.eevFinal.toFixed(3) : '—',
              res?.eevModeUsed === 'direct_input' ? '直入' : '自算',
              res ? (res.eevFinal / 0.8) * 100 : undefined,
              'ok',
            )}
            {chip(
              'euiStar', 'EUI*', res ? res.euiStar.toFixed(1) : '—', 'kWh/m²·yr',
              res && res.euimax > 0 ? Math.max(0, (1 - res.euiStar / res.euimax) * 100) : undefined,
              res && res.euiStar <= res.euig ? 'ok' : 'warn',
            )}
            {chip(
              'score', 'SCORE', res ? res.score.toFixed(1) : '—', '分',
              res ? res.score : undefined,
              res ? (res.score >= 70 ? 'ok' : res.score >= 50 ? 'warn' : 'danger') : 'ok',
            )}
          </>
        )}
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        {scenario.stale && <span className="badge-warn"><AlertTriangle size={13} />資料已修改，請按「計算」更新</span>}
        {res && project.assessmentMode === 'bers_full' && <span className="grade-badge" style={{ background: gradeColor(res.grade) }}>{res.gradeLabel}</span>}
        {res && project.assessmentMode === 'eac_only' && <span className={res.eacPass ? 'badge-ok' : 'badge-danger'}>{res.eacPass ? `RS42 ${res.rs42ByEac.toFixed(2)}/${res.rs42Max.toFixed(0)} 分` : 'EAC 未達標'}</span>}
      </div>
    </section>
  );
};
