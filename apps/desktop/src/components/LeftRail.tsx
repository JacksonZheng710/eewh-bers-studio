import React from 'react';
import {
  AlertCircle,
  AlertTriangle,
  BarChart3,
  BookOpen,
  Building2,
  CheckCircle2,
  FileOutput,
  Layers,
  Lightbulb,
  MinusCircle,
  PanelLeftClose,
  PanelLeftOpen,
  Settings2,
  SunMedium,
  Wind,
} from 'lucide-react';
import type { NavSection, Project, Scenario } from '../types';

interface LeftRailProps {
  project: Project;
  activeScenario: Scenario;
  activeSection: NavSection;
  collapsed: boolean;
  onSelectSection: (sec: NavSection) => void;
  onToggleCollapse: () => void;
  onEnableFullBers: () => void;
}

type NodeStatus = 'ok' | 'warn' | 'error' | 'disabled';

function StatusIcon({ status }: { status: NodeStatus }) {
  if (status === 'error') return <AlertCircle size={14} className="status-danger" aria-label="缺漏或錯誤" />;
  if (status === 'warn') return <AlertTriangle size={14} className="status-warn" aria-label="待計算或警示" />;
  if (status === 'ok') return <CheckCircle2 size={14} className="status-ok" aria-label="最新已計算" />;
  return <MinusCircle size={14} className="status-muted" aria-label="選用" />;
}

export const LeftRail: React.FC<LeftRailProps> = ({
  project,
  activeScenario,
  activeSection,
  collapsed,
  onSelectSection,
  onToggleCollapse,
  onEnableFullBers,
}) => {
  const diags = activeScenario.result?.diagnostics || [];
  const statusFor = (mod: string): NodeStatus => {
    if (diags.some((d) => d.module === mod && d.severity === 'error')) return 'error';
    if (activeScenario.stale || !activeScenario.result) return 'warn';
    if (diags.some((d) => d.module === mod && d.severity === 'warning')) return 'warn';
    return 'ok';
  };

  const renderItem = (sec: NavSection, label: string, icon: React.ReactNode, status?: NodeStatus) => (
    <button
      key={sec}
      type="button"
      className={`rail-item ${activeSection === sec ? 'active' : ''}`}
      onClick={() => onSelectSection(sec)}
      title={label}
    >
      <span className="rail-item-left">
        {icon}
        {!collapsed && <span className="rail-item-label">{label}</span>}
      </span>
      {!collapsed && status && <StatusIcon status={status} />}
    </button>
  );

  return (
    <aside className="left-rail" aria-label="專案流程導覽">
      <div style={{ display: 'flex', justifyContent: collapsed ? 'center' : 'space-between', alignItems: 'center', padding: '2px 4px 4px' }}>
        {!collapsed && <span style={{ fontSize: 11.5, fontWeight: 600, color: 'var(--color-muted-foreground)' }}>專案流程大綱</span>}
        <button type="button" className="btn-ghost" onClick={onToggleCollapse} aria-label="收合或展開側欄" style={{ padding: 4 }}>
          {collapsed ? <PanelLeftOpen size={15} /> : <PanelLeftClose size={15} />}
        </button>
      </div>

      {!collapsed && <div className="rail-group-label">共用建物層</div>}
      {renderItem('project', '01 專案與法規設定', <Settings2 size={15} aria-hidden="true" />, project.meta.projectName ? 'ok' : 'error')}
      {renderItem('spaces', `02 樓層與空間 (${project.spaces.length})`, <Layers size={15} aria-hidden="true" />, statusFor('spaces'))}

      {!collapsed && <div className="rail-group-label">方案計算模組</div>}
      {renderItem('hvac', '03 空調系統 EAC', <Wind size={15} aria-hidden="true" />, statusFor('hvac'))}

      {project.assessmentMode === 'bers_full' ? (
        <>
          {renderItem('lighting', '04 照明系統 EL', <Lightbulb size={15} aria-hidden="true" />, statusFor('lighting'))}
          {renderItem('envelope', '05 建築外殼 EEV', <Building2 size={15} aria-hidden="true" />, statusFor('envelope'))}
          {renderItem('extras', '06 再生能源與其他', <SunMedium size={15} aria-hidden="true" />, activeScenario.extras.pvAnnualKwh > 0 ? 'ok' : 'disabled')}
        </>
      ) : (
        !collapsed && (
          <div style={{ margin: '6px 4px', padding: '8px', borderRadius: 6, background: 'var(--color-muted)', border: '1px dashed var(--color-border-strong)' }}>
            <div style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)', marginBottom: 6 }}>
              目前為「僅算綠建築空調 EAC」精簡模式
            </div>
            <button type="button" style={{ width: '100%', justifyContent: 'center', fontSize: 12 }} onClick={onEnableFullBers}>
              + 啟用完整 BERS 模組
            </button>
          </div>
        )
      )}

      {!collapsed && <div className="rail-group-label">總評與交付</div>}
      {renderItem('overview', '07 能效總評與比較', <BarChart3 size={15} aria-hidden="true" />, activeScenario.stale ? 'warn' : 'ok')}
      {renderItem('export', '08 報表預覽與輸出', <FileOutput size={15} aria-hidden="true" />, activeScenario.stale ? 'warn' : 'ok')}

      <div style={{ marginTop: 'auto', borderTop: '1px solid var(--color-border)', paddingTop: 6 }}>
        {renderItem('catalog', `跨品牌設備／燈具庫 (${project.catalog.length})`, <BookOpen size={15} aria-hidden="true" />)}
      </div>
    </aside>
  );
};
