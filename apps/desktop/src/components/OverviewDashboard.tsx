import React from 'react';
import { ArrowRight, BarChart3, Info, TrendingDown } from 'lucide-react';
import type { FormulaProvenance, Project, Scenario, ScenarioComparison } from '../types';
import { gradeColor } from './ShellChrome';

const SCALE = [
  ['7', 20, 'var(--bers-7-bg)'], ['6', 20, 'var(--bers-6-bg)'], ['5', 10, 'var(--bers-5-bg)'],
  ['4', 10, 'var(--bers-4-bg)'], ['3', 10, 'var(--bers-3-bg)'], ['2', 10, 'var(--bers-2-bg)'],
  ['1', 10, 'var(--bers-1-bg)'], ['1+', 10, 'var(--bers-1plus-bg)'],
] as const;

const RingGauge: React.FC<{ value: number; max: number; color?: string }> = ({ value, max, color = 'var(--color-primary)' }) => {
  const r = 19;
  const circ = 2 * Math.PI * r;
  const pct = max > 0 ? Math.max(0, Math.min(1, value / max)) : 0;
  return (
    <svg width="46" height="46" viewBox="0 0 46 46" style={{ flexShrink: 0 }} aria-hidden="true">
      <circle cx="23" cy="23" r={r} fill="none" stroke="var(--color-border)" strokeWidth="2.5" />
      <circle
        cx="23" cy="23" r={r} fill="none" stroke={color} strokeWidth="2.5"
        strokeDasharray={circ} strokeDashoffset={circ * (1 - pct)}
        transform="rotate(-90 23 23)" style={{ transition: 'stroke-dashoffset 260ms ease' }}
      />
      <text x="23" y="26" textAnchor="middle" fontSize="10" fontWeight="700" fill="var(--color-foreground)" fontFamily="var(--font-mono)">
        {Math.round(pct * 100)}%
      </text>
    </svg>
  );
};

export const OverviewDashboard: React.FC<{
  project: Project; scenario: Scenario; comparisons: ScenarioComparison[]; onInspectMetric: (p: FormulaProvenance) => void;
}> = ({ project, scenario, comparisons, onInspectMetric }) => {
  const res = scenario.result;
  if (!res) return <div className="card">目前方案尚未計算，請點擊上方「計算」按鈕。</div>;

  const bullets: { label: string; value: number; target: number; max: number; note: string; metric?: string }[] = [
    { label: '總空調效率 EAC', value: res.eacFinal, target: 0.80, max: 1.4, note: res.eacPass ? '達標 (≤0.80)' : '高於 0.80', metric: 'eacFinal' },
    ...(res.eacChillerRatio != null ? [{ label: '├ 主機效率比', value: res.eacChillerRatio, target: 1.0, max: 1.4, note: 'COPci / (COPi·HTi)' }] : []),
    ...(res.eacFanRatio != null ? [{ label: '├ 風機效率比', value: res.eacFanRatio, target: 1.0, max: 1.4, note: 'ΣPFi / ΣPFci' }] : []),
    ...(res.eacPumpRatio != null ? [{ label: '└ 水泵效率比', value: res.eacPumpRatio, target: 1.0, max: 1.4, note: 'ΣPPi / ΣPPci' }] : []),
    { label: '照明效率 EL', value: res.elFinal, target: 0.80, max: 1.4, note: `LPD ${res.averageLpd.toFixed(1)}/${res.baselineLpd.toFixed(1)} W/m²`, metric: 'elFinal' },
    { label: '建築外殼 EEV', value: res.eevFinal, target: 0.30, max: 1.0, note: res.eevModeUsed === 'direct_input' ? '外部直入' : '簡易自算', metric: 'eevFinal' },
  ];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      <div className="card">
        <div className="card-header">
          <h3 className="card-title"><BarChart3 size={17} />建築能效分級尺規（{scenario.name}）</h3>
          <span className="grade-badge" style={{ background: gradeColor(res.grade) }}>{res.gradeLabel} · {res.score.toFixed(1)} 分</span>
        </div>
        <div style={{ position: 'relative', paddingTop: 26 }}>
          <div className="ruler-pointer mono" style={{ left: `${Math.max(4, Math.min(96, res.score))}%` }}>{res.score.toFixed(1)} 分</div>
          <div style={{ display: 'flex', height: 24, borderRadius: 3, overflow: 'hidden', border: '1px solid var(--color-border-strong)' }}>
            {SCALE.map(([g, w, c]) => (
              <div key={g} style={{ width: `${w}%`, background: c, color: '#FAF9F5', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 11, fontWeight: 700, borderRight: g !== '1+' ? '1px solid rgba(255,255,255,0.22)' : 'none', opacity: res.grade === g ? 1 : 0.78 }}>
                {g}
              </div>
            ))}
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 10, fontSize: 12.5, alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
            <span className={res.pointsToNextGrade == null ? 'badge-ok' : 'badge-warn'}>
              {res.pointsToNextGrade != null ? `距離升級至第 ${res.nextGrade} 級尚差 ${res.pointsToNextGrade.toFixed(1)} 分` : '已達最高 1+ 級（近零碳建築）'}
            </span>
            <span className="mono" style={{ color: 'var(--color-muted-foreground)' }}>EUI* {res.euiStar.toFixed(2)} ｜ CEI* {res.ceiStar.toFixed(2)} ｜ TEUI {res.teui.toFixed(2)}</span>
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">綠建築空調系統得分（EEWH RS42 / GF Ren2 & 2026 RS3）</h3>
          <span className={res.eacPass ? 'badge-ok' : 'badge-warn'}>類別：{project.meta.eewhCategory} ｜ {project.rulesetId}</span>
        </div>
        <div className="stat-grid">
          <div className="stat-card">
            <div>
              <div style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)' }}>RS42 系統得分（依總 EAC）</div>
              <div className="mono" style={{ fontSize: 21, fontWeight: 700, color: 'var(--color-primary)' }}>{res.rs42ByEac.toFixed(3)} <span style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>/ {res.rs42Max.toFixed(1)}</span></div>
              <div style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)' }}>分系統加權 {res.rs42Weighted.toFixed(3)}{res.gfRen2 != null ? ` ｜ Ren2=${res.gfRen2.toFixed(4)}` : ''}</div>
            </div>
            <RingGauge value={res.rs42ByEac} max={res.rs42Max} />
          </div>
          <div className="stat-card tone-info">
            <div>
              <div style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)' }}>2026 EEWH 能效得分 RS3</div>
              <div className="mono" style={{ fontSize: 21, fontWeight: 700 }}>{res.rs3Bers2026.toFixed(2)} <span style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>/ {res.rs3Max.toFixed(0)}</span></div>
              <div style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)' }}>由 SCORE {res.score.toFixed(1)} 分換算</div>
            </div>
            <RingGauge value={res.rs3Bers2026} max={res.rs3Max} color="var(--status-info-fg)" />
          </div>
          <div className="stat-card tone-muted">
            <div>
              <div style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)' }}>冰機服務面積比 Acs</div>
              <div className="mono" style={{ fontSize: 21, fontWeight: 700 }}>{res.acsM2PerUsrt != null ? `${res.acsM2PerUsrt.toFixed(2)}` : '—'} <span style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>m²/RT</span></div>
              <div style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)' }}>總裝機 {res.totalChillerUsrt.toFixed(1)} USRT</div>
            </div>
          </div>
          <div className={`stat-card ${res.hscPass === false ? 'tone-warn' : ''}`}>
            <div>
              <div style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)' }}>主機容量合理性 HSC</div>
              <div className="mono" style={{ fontSize: 21, fontWeight: 700, color: res.hscPass === false ? 'var(--status-warn-fg)' : undefined }}>{res.hscRatio != null ? res.hscRatio.toFixed(3) : '—'} <span style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>≤ {res.hscLimit.toFixed(2)}</span></div>
              <div style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)' }}>{res.hscPass == null ? '未填設計負荷' : (res.hscPass ? '檢核合格' : '偏高，建議檢核')}</div>
            </div>
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-header"><h3 className="card-title">分項診斷子彈圖（對照基準線）</h3></div>
        {bullets.map((b) => {
          const good = b.metric === 'eevFinal' ? b.value >= b.target : b.value <= b.target;
          const pv = b.metric ? res.provenance.find((p) => p.metric === b.metric) : undefined;
          return (
            <div key={b.label} style={{ display: 'grid', gridTemplateColumns: '155px 1fr 215px', alignItems: 'center', gap: 10 }}>
              <div style={{ fontSize: 12.5, fontWeight: 500 }}>{b.label}</div>
              <div style={{ position: 'relative', height: 14, background: 'var(--color-rail)', border: '1px solid var(--color-border)', borderRadius: 2, overflow: 'hidden' }}>
                <div style={{ width: `${Math.min(100, (b.value / b.max) * 100)}%`, height: '100%', background: good ? 'var(--color-primary)' : 'var(--status-warn-fg)' }} />
                <div style={{ position: 'absolute', left: `${Math.min(100, (b.target / b.max) * 100)}%`, top: 0, bottom: 0, width: 2, background: 'var(--color-foreground)' }} />
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12 }}>
                <span className="mono" style={{ fontWeight: 700 }}>{b.value.toFixed(3)}</span>
                <span style={{ color: 'var(--color-muted-foreground)' }}>{b.note}</span>
                {pv && <button type="button" className="btn-ghost" style={{ padding: 2 }} onClick={() => onInspectMetric(pv)} aria-label="檢視公式"><Info size={13} /></button>}
              </div>
            </div>
          );
        })}
      </div>

      {project.scenarios.length >= 2 && (
        <div className="card">
          <h3 className="card-title"><TrendingDown size={17} />多方案並排比較</h3>
          <div className="table-wrap">
            <table className="data-grid">
              <thead><tr><th>方案名稱</th><th className="num">EAC</th><th className="num">EL</th><th className="num">EEV</th><th className="num">SI*</th><th className="num">SCORE</th><th className="num">EUI*</th><th className="num">CEI*</th><th>等級</th></tr></thead>
              <tbody>
                {project.scenarios.map((s) => (
                  <tr key={s.id} className={s.id === scenario.id ? 'selected' : ''}>
                    <td style={{ fontWeight: 600 }}>{s.name}</td>
                    <td className="num">{s.result?.eacFinal.toFixed(3) ?? '—'}</td><td className="num">{s.result?.elFinal.toFixed(3) ?? '—'}</td>
                    <td className="num">{s.result?.eevFinal.toFixed(3) ?? '—'}</td><td className="num">{s.result?.siStar.toFixed(4) ?? '—'}</td>
                    <td className="num" style={{ fontWeight: 700 }}>{s.result?.score.toFixed(1) ?? '—'}</td><td className="num">{s.result?.euiStar.toFixed(2) ?? '—'}</td>
                    <td className="num">{s.result?.ceiStar.toFixed(2) ?? '—'}</td>
                    <td>{s.result ? <span className="grade-badge" style={{ background: gradeColor(s.result.grade), fontSize: 12, padding: '2px 8px' }}>{s.result.grade} 級</span> : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {comparisons.filter((c) => c.ready).map((c, i) => (
            <div key={i} className="badge-ok" style={{ padding: '8px 12px', borderRadius: 6, justifyContent: 'space-between', flexWrap: 'wrap' }}>
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>{c.baseName} ({c.baseGrade}級) <ArrowRight size={14} /> {c.targetName} ({c.targetGrade}級)</span>
              <span className="mono">節能率 {c.energySavingPct?.toFixed(1)}% ｜ 年節電 {c.annualKwhSaved?.toLocaleString()} kWh ｜ 年減碳 {c.annualCo2SavedKg?.toLocaleString()} kgCO2e</span>
            </div>
          ))}
        </div>
      )}

      <div className="card">
        <h3 className="card-title">公式追溯與法規依據（點擊列檢視詳情）</h3>
        <div className="table-wrap">
          <table className="data-grid">
            <thead><tr><th>指標</th><th className="num">計算值</th><th>代入過程</th><th>依據</th></tr></thead>
            <tbody>
              {res.provenance.map((p) => (
                <tr key={p.metric} style={{ cursor: 'pointer' }} onClick={() => onInspectMetric(p)}>
                  <td style={{ fontWeight: 600 }}>{p.label}</td><td className="num" style={{ fontWeight: 700 }}>{p.value} {p.unit}</td>
                  <td className="mono" style={{ fontSize: 12 }}>{p.substituted}</td><td style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>{p.citation}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
