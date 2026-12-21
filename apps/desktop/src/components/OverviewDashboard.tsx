import React from 'react';
import { ArrowRight, BarChart3, Info, TrendingDown } from 'lucide-react';
import type { FormulaProvenance, Project, Scenario, ScenarioComparison } from '../types';
import { gradeColor } from './KpiStrip';

interface OverviewDashboardProps {
  project: Project;
  scenario: Scenario;
  comparisons: ScenarioComparison[];
  onInspectMetric: (prov: FormulaProvenance) => void;
}

const SCALE_SEGMENTS = [
  { grade: '7', from: 0, to: 20, color: 'var(--bers-7-bg)' },
  { grade: '6', from: 20, to: 40, color: 'var(--bers-6-bg)' },
  { grade: '5', from: 40, to: 50, color: 'var(--bers-5-bg)' },
  { grade: '4', from: 50, to: 60, color: 'var(--bers-4-bg)' },
  { grade: '3', from: 60, to: 70, color: 'var(--bers-3-bg)' },
  { grade: '2', from: 70, to: 80, color: 'var(--bers-2-bg)' },
  { grade: '1', from: 80, to: 90, color: 'var(--bers-1-bg)' },
  { grade: '1+', from: 90, to: 100, color: 'var(--bers-1plus-bg)' },
];

export const OverviewDashboard: React.FC<OverviewDashboardProps> = ({
  project,
  scenario,
  comparisons,
  onInspectMetric,
}) => {
  const res = scenario.result;
  if (!res) {
    return (
      <div className="card">
        <p>目前方案尚未計算，請點擊上方「計算」按鈕取得完整評估結果。</p>
      </div>
    );
  }

  const bullets: { label: string; value: number; target: number; max: number; note: string; metric?: string }[] = [
    { label: '總空調效率 EAC', value: res.eacFinal, target: 0.80, max: 1.4, note: res.eacPass ? '達標 (≤ 0.80)' : '高於合格基準 0.80', metric: 'eacFinal' },
    ...(res.eacChillerRatio != null ? [{ label: '├ 冰水主機效率比', value: res.eacChillerRatio, target: 1.0, max: 1.4, note: 'Σ(HCi·COPci) / Σ(HCi·COPi·HTi)' }] : []),
    ...(res.eacFanRatio != null ? [{ label: '├ 送風機效率比', value: res.eacFanRatio, target: 1.0, max: 1.4, note: 'ΣPFi / ΣPFci' }] : []),
    ...(res.eacPumpRatio != null ? [{ label: '└ 水泵效率比', value: res.eacPumpRatio, target: 1.0, max: 1.4, note: 'ΣPPi / ΣPPci' }] : []),
    { label: '照明效率 EL', value: res.elFinal, target: 0.80, max: 1.4, note: `平均 LPD ${res.averageLpd.toFixed(1)} / 基準 ${res.baselineLpd.toFixed(1)} W/m²`, metric: 'elFinal' },
    { label: '建築外殼 EEV', value: res.eevFinal, target: 0.30, max: 1.0, note: res.eevModeUsed === 'direct_input' ? '外部直入值' : '內建簡易自算', metric: 'eevFinal' },
  ];

  const pointerPct = Math.max(2, Math.min(98, res.score));

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      {/* 1. BERS 1+ ~ 7 Rating Scale Gauge */}
      <div className="card">
        <div className="card-header">
          <h3 className="card-title">
            <BarChart3 size={17} aria-hidden="true" />
            建築能效分級尺規（{scenario.name}）
          </h3>
          <span className="grade-badge" style={{ background: gradeColor(res.grade) }}>
            {res.gradeLabel} · SCORE {res.score.toFixed(1)} 分
          </span>
        </div>

        <div style={{ position: 'relative', paddingTop: 26, paddingBottom: 8 }}>
          {/* Marker pointer */}
          <div
            style={{
              position: 'absolute',
              left: `${pointerPct}%`,
              top: 0,
              transform: 'translateX(-50%)',
              fontSize: 12,
              fontWeight: 700,
              color: 'var(--color-foreground)',
              whiteSpace: 'nowrap',
            }}
            className="mono"
          >
            ▼ {res.score.toFixed(1)}
          </div>
          <div style={{ display: 'flex', height: 26, borderRadius: 6, overflow: 'hidden', border: '1px solid var(--color-border)' }}>
            {SCALE_SEGMENTS.map((seg) => (
              <div
                key={seg.grade}
                style={{
                  width: `${seg.to - seg.from}%`,
                  background: seg.color,
                  color: '#FFFFFF',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: 11.5,
                  fontWeight: 700,
                }}
                title={`${seg.grade} 級：${seg.from}~${seg.to} 分`}
              >
                {seg.grade}
              </div>
            ))}
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 8, fontSize: 12.5, color: 'var(--color-muted-foreground)', flexWrap: 'wrap', gap: 8 }}>
            <span>
              {res.pointsToNextGrade != null
                ? `距離升級至第 ${res.nextGrade} 級尚差 ${res.pointsToNextGrade.toFixed(1)} 分`
                : '已達台灣建築能效最高 1+ 級（近零碳建築）門檻！'}
            </span>
            <span className="mono">
              EUI* = {res.euiStar.toFixed(2)} kWh/(m²·yr) ｜ CEI* = {res.ceiStar.toFixed(2)} kgCO2e/(m²·yr) ｜ TEUI = {res.teui.toFixed(2)}
            </span>
          </div>
        </div>
      </div>

      {/* 2. Sub-System Diagnostic Bullet Chart Grid */}
      <div className="card">
        <div className="card-header">
          <h3 className="card-title">分項能效診斷子彈圖（對照法定基準線）</h3>
          <span style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>黑線＝建議／法定門檻；越短代表節能效益越佳（EEV 除外）</span>
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          {bullets.map((b) => {
            const barPct = Math.min(100, (b.value / b.max) * 100);
            const targetPct = Math.min(100, (b.target / b.max) * 100);
            const isGood = b.metric === 'eevFinal' ? b.value >= b.target : b.value <= b.target;
            const prov = b.metric ? res.provenance.find((p) => p.metric === b.metric) : undefined;
            return (
              <div key={b.label} style={{ display: 'grid', gridTemplateColumns: '170px 1fr 220px', alignItems: 'center', gap: 12 }}>
                <div style={{ fontWeight: 500, fontSize: 13 }}>{b.label}</div>
                <div style={{ position: 'relative', height: 18, background: 'var(--color-muted)', borderRadius: 4, overflow: 'hidden' }}>
                  <div
                    style={{
                      width: `${barPct}%`,
                      height: '100%',
                      background: isGood ? 'var(--color-primary)' : 'var(--status-warn-fg)',
                      borderRadius: 4,
                    }}
                  />
                  <div
                    style={{
                      position: 'absolute',
                      left: `${targetPct}%`,
                      top: 0,
                      bottom: 0,
                      width: 2.5,
                      background: 'var(--color-foreground)',
                    }}
                    title={`基準門檻 ${b.target}`}
                  />
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12.5 }}>
                  <span className="mono" style={{ fontWeight: 700 }}>{b.value.toFixed(3)}</span>
                  <span style={{ color: 'var(--color-muted-foreground)', fontSize: 11.5 }}>{b.note}</span>
                  {prov && (
                    <button type="button" className="btn-ghost" style={{ padding: 2 }} onClick={() => onInspectMetric(prov)} title="檢視公式">
                      <Info size={13} />
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* 3. Multi-Scenario Side-by-Side Diff View */}
      {project.scenarios.length >= 2 && (
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">
              <TrendingDown size={17} aria-hidden="true" />
              多方案並排比較（改善前 vs 改善後／設計方案）
            </h3>
          </div>
          <div className="table-wrap">
            <table className="data-grid">
              <thead>
                <tr>
                  <th>方案名稱</th>
                  <th className="num">空調 EAC</th>
                  <th className="num">照明 EL</th>
                  <th className="num">外殼 EEV</th>
                  <th className="num">SI*</th>
                  <th className="num">SCORE</th>
                  <th className="num">EUI*</th>
                  <th className="num">CEI*</th>
                  <th>能效等級</th>
                </tr>
              </thead>
              <tbody>
                {project.scenarios.map((s) => (
                  <tr key={s.id} className={s.id === scenario.id ? 'selected' : ''}>
                    <td style={{ fontWeight: 600 }}>{s.name}</td>
                    <td className="num">{s.result ? s.result.eacFinal.toFixed(3) : '—'}</td>
                    <td className="num">{s.result ? s.result.elFinal.toFixed(3) : '—'}</td>
                    <td className="num">{s.result ? s.result.eevFinal.toFixed(3) : '—'}</td>
                    <td className="num">{s.result ? s.result.siStar.toFixed(4) : '—'}</td>
                    <td className="num" style={{ fontWeight: 700 }}>{s.result ? s.result.score.toFixed(1) : '—'}</td>
                    <td className="num">{s.result ? s.result.euiStar.toFixed(2) : '—'}</td>
                    <td className="num">{s.result ? s.result.ceiStar.toFixed(2) : '—'}</td>
                    <td>
                      {s.result ? (
                        <span className="grade-badge" style={{ background: gradeColor(s.result.grade), fontSize: 12, padding: '2px 8px' }}>
                          {s.result.grade} 級
                        </span>
                      ) : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {comparisons.filter((c) => c.ready).map((c, idx) => (
            <div
              key={idx}
              style={{
                marginTop: 10,
                padding: '10px 12px',
                borderRadius: 6,
                background: 'var(--status-ok-bg)',
                color: 'var(--status-ok-fg)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                flexWrap: 'wrap',
                gap: 10,
                fontWeight: 600,
              }}
            >
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                {c.baseName} ({c.baseGrade} 級) <ArrowRight size={15} /> {c.targetName} ({c.targetGrade} 級)
              </span>
              <span className="mono">
                節能率 {c.energySavingPct?.toFixed(1)}% ｜ 年節電 {c.annualKwhSaved?.toLocaleString()} kWh ｜ 年減碳 {c.annualCo2SavedKg?.toLocaleString()} kgCO2e
              </span>
            </div>
          ))}
        </div>
      )}

      {/* 4. Clickable Formula Provenance List */}
      <div className="card">
        <div className="card-header">
          <h3 className="card-title">公式追溯與法規依據（點擊任一列可檢視詳情）</h3>
        </div>
        <div className="table-wrap">
          <table className="data-grid">
            <thead>
              <tr>
                <th>指標</th>
                <th className="num">計算值</th>
                <th>代入過程</th>
                <th>法規依據</th>
              </tr>
            </thead>
            <tbody>
              {res.provenance.map((p) => (
                <tr key={p.metric} style={{ cursor: 'pointer' }} onClick={() => onInspectMetric(p)}>
                  <td style={{ fontWeight: 600 }}>{p.label}</td>
                  <td className="num" style={{ fontWeight: 700 }}>{p.value} {p.unit}</td>
                  <td className="mono" style={{ fontSize: 12 }}>{p.substituted}</td>
                  <td style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>{p.citation}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
