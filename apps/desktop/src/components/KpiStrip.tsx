import React from 'react';
import { AlertTriangle, Info } from 'lucide-react';
import type { FormulaProvenance, Project, Scenario } from '../types';

interface KpiStripProps {
  project: Project;
  scenario: Scenario;
  onInspectMetric: (prov: FormulaProvenance) => void;
}

export function gradeColor(grade: string): string {
  switch (grade) {
    case '1+': return 'var(--bers-1plus-bg)';
    case '1': return 'var(--bers-1-bg)';
    case '2': return 'var(--bers-2-bg)';
    case '3': return 'var(--bers-3-bg)';
    case '4': return 'var(--bers-4-bg)';
    case '5': return 'var(--bers-5-bg)';
    case '6': return 'var(--bers-6-bg)';
    default: return 'var(--bers-7-bg)';
  }
}

export const KpiStrip: React.FC<KpiStripProps> = ({ project, scenario, onInspectMetric }) => {
  const res = scenario.result;
  const findProv = (metric: string) => res?.provenance.find((p) => p.metric === metric);

  const chip = (metric: string, label: string, display: string, sub?: string) => {
    const prov = findProv(metric);
    return (
      <button
        type="button"
        className="kpi-chip"
        disabled={!prov}
        onClick={() => prov && onInspectMetric(prov)}
        title={prov ? '點擊檢視公式計算過程與法規依據' : undefined}
        style={{ opacity: scenario.stale ? 0.65 : 1 }}
      >
        <span className="kpi-label">
          {label}
          {prov && <Info size={11} aria-hidden="true" />}
        </span>
        <span className="kpi-value">
          {display}
          {sub && <span style={{ fontSize: 11, fontWeight: 500, marginLeft: 5, color: 'var(--color-muted-foreground)' }}>{sub}</span>}
        </span>
      </button>
    );
  };

  return (
    <section className="kpi-strip" aria-label="即時能效核心指標">
      <div className="kpi-items">
        {chip(
          'eacFinal',
          '空調 EAC',
          res ? res.eacFinal.toFixed(3) : '—',
          res ? (res.eacPass ? '合格' : '>0.80') : undefined,
        )}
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
        {scenario.stale && (
          <span className="kpi-stale-badge">
            <AlertTriangle size={13} aria-hidden="true" />
            資料已修改，請按「計算」更新
          </span>
        )}
        {res && project.assessmentMode === 'bers_full' && (
          <span className="grade-badge" style={{ background: gradeColor(res.grade) }}>
            {res.gradeLabel}
          </span>
        )}
        {res && project.assessmentMode === 'eac_only' && (
          <span className={res.eacPass ? 'badge-ok' : 'badge-danger'} style={{ fontSize: 13, padding: '4px 10px' }}>
            {res.eacPass ? 'EAC 合格（≤ 0.80）' : 'EAC 未達標（> 0.80）'}
          </span>
        )}
      </div>
    </section>
  );
};
