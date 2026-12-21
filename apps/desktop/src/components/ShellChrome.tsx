import React from 'react';
import {
  AlertCircle, AlertTriangle, ArrowLeftRight, BarChart3, BookOpen, Building2, Calculator,
  CheckCircle2, Download, FileOutput, FileSpreadsheet, FileUp, Info, Layers, Lightbulb,
  MinusCircle, Moon, PanelLeftClose, PanelLeftOpen, Plus, Settings2, Sun, SunMedium, Wind,
} from 'lucide-react';
import type { FormulaProvenance, NavSection, Project, Scenario } from '../types';

const RULESET_SHORT: Record<string, string> = {
  eewh_2023_bc: 'EEWH 2023', eewh_2026_bc: 'EEWH 2026 BC', eewh_2026_rs: 'EEWH 2026 RS',
  bersn_2024: 'BERSn 2024', eberse_2024: 'E-BERSe 2024',
};

export function gradeColor(grade: string): string {
  return ({ '1+': 'var(--bers-1plus-bg)', '1': 'var(--bers-1-bg)', '2': 'var(--bers-2-bg)', '3': 'var(--bers-3-bg)', '4': 'var(--bers-4-bg)', '5': 'var(--bers-5-bg)', '6': 'var(--bers-6-bg)' } as Record<string, string>)[grade] || 'var(--bers-7-bg)';
}

export const TopBar: React.FC<{
  project: Project; theme: 'light' | 'dark'; calculating: boolean;
  onToggleTheme: () => void; onSelectScenario: (id: string) => void; onAddScenario: () => void;
  onOpenCompare: () => void; onOpenExcelImport: () => void; onImportPasc: () => void;
  onCalculate: () => void; onOpenExport: () => void;
}> = ({ project, theme, calculating, onToggleTheme, onSelectScenario, onAddScenario, onOpenCompare, onOpenExcelImport, onImportPasc, onCalculate, onOpenExport }) => (
  <header className="top-bar">
    <div className="top-brand">
      <span className="brand-chip">EEWH-BERS</span>
      <span className="project-title" title={project.meta.projectName}>{project.meta.projectName}</span>
      <span className="ruleset-pill">{project.assessmentMode === 'eac_only' ? '僅算 EAC' : RULESET_SHORT[project.rulesetId] || project.rulesetId}</span>
    </div>
    <nav className="scenario-bar" aria-label="評估方案切換">
      {project.scenarios.map((s) => (
        <button key={s.id} type="button" className={`scenario-pill ${s.id === project.activeScenarioId ? 'active' : ''}`} onClick={() => onSelectScenario(s.id)}>
          {s.name}{s.result && !s.stale ? ` (${s.result.grade})` : ''}
        </button>
      ))}
      <button type="button" className="scenario-pill" onClick={onAddScenario}><Plus size={14} />方案</button>
      {project.scenarios.length >= 2 && <button type="button" className="scenario-pill" onClick={onOpenCompare}><ArrowLeftRight size={14} />並排比較</button>}
    </nav>
    <div className="top-actions">
      <button type="button" onClick={onOpenExcelImport}><FileSpreadsheet size={15} />匯入 Excel</button>
      <button type="button" onClick={onImportPasc}><FileUp size={15} />PASC</button>
      <button type="button" className="btn-primary" onClick={onCalculate} disabled={calculating} title="重新計算（Ctrl+Enter）"><Calculator size={15} />{calculating ? '計算中…' : '計算'}</button>
      <button type="button" onClick={onOpenExport}><Download size={15} />輸出報表</button>
      <button type="button" className="btn-ghost" onClick={onToggleTheme} aria-label="切換亮暗主題">{theme === 'light' ? <Moon size={16} /> : <Sun size={16} />}</button>
    </div>
  </header>
);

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
      <div style={{ marginTop: 'auto', borderTop: '1px solid var(--color-border)', paddingTop: 6 }}>
        {item('catalog', `跨品牌設備／燈具庫 (${project.catalog.length})`, <BookOpen size={15} />)}
      </div>
    </aside>
  );
};

export const KpiStrip: React.FC<{ project: Project; scenario: Scenario; onInspectMetric: (p: FormulaProvenance) => void }> = ({ project, scenario, onInspectMetric }) => {
  const res = scenario.result;
  const chip = (metric: string, label: string, val: string, sub?: string) => {
    const pv = res?.provenance.find((p) => p.metric === metric);
    return (
      <button key={metric} type="button" className="kpi-chip" disabled={!pv} onClick={() => pv && onInspectMetric(pv)} style={{ opacity: scenario.stale ? 0.65 : 1 }}>
        <span className="kpi-label">{label}{pv && <Info size={11} />}</span>
        <span className="kpi-value">{val}{sub && <span style={{ fontSize: 11, fontWeight: 500, marginLeft: 5, color: 'var(--color-muted-foreground)' }}>{sub}</span>}</span>
      </button>
    );
  };
  return (
    <section className="kpi-strip" aria-label="即時能效核心指標">
      <div className="kpi-items">
        {chip('eacFinal', '空調 EAC', res ? res.eacFinal.toFixed(3) : '—', res ? (res.eacPass ? '合格' : '偏高') : undefined)}
        {chip('rs42ByEac', `RS42 (${project.meta.eewhCategory})`, res ? res.rs42ByEac.toFixed(2) : '—', res ? `/${res.rs42Max.toFixed(0)}分` : undefined)}
        {project.assessmentMode === 'bers_full' && (
          <>
            {chip('elFinal', '照明 EL', res ? res.elFinal.toFixed(3) : '—', res ? `${res.averageLpd.toFixed(1)} W/m²` : undefined)}
            {chip('eevFinal', '外殼 EEV', res ? res.eevFinal.toFixed(3) : '—', res?.eevModeUsed === 'direct_input' ? '直入' : '自算')}
            {chip('euiStar', 'EUI*', res ? res.euiStar.toFixed(1) : '—', 'kWh/m²·yr')}
            {chip('score', 'SCORE', res ? res.score.toFixed(1) : '—', '分')}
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
