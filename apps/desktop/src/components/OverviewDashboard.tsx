import React from 'react';
import { ArrowRight, BarChart3, Info, TrendingDown } from 'lucide-react';
import type { FormulaProvenance, Project, Scenario, ScenarioComparison } from '../types';
import { gradeColor } from './ShellChrome';

const SCALE = [
  ['7', 20, 'var(--bers-7-bg)'], ['6', 20, 'var(--bers-6-bg)'], ['5', 10, 'var(--bers-5-bg)'],
  ['4', 10, 'var(--bers-4-bg)'], ['3', 10, 'var(--bers-3-bg)'], ['2', 10, 'var(--bers-2-bg)'],
  ['1', 10, 'var(--bers-1-bg)'], ['1+', 10, 'var(--bers-1plus-bg)'],
] as const;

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
        <div style={{ position: 'relative', paddingTop: 24 }}>
          <div className="mono" style={{ position: 'absolute', left: `${Math.max(2, Math.min(98, res.score))}%`, top: 0, transform: 'translateX(-50%)', fontSize: 12, fontWeight: 700 }}>▼ {res.score.toFixed(1)}</div>
          <div style={{ display: 'flex', height: 26, borderRadius: 6, overflow: 'hidden', border: '1px solid var(--color-border)' }}>
            {SCALE.map(([g, w, c]) => <div key={g} style={{ width: `${w}%`, background: c, color: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 11.5, fontWeight: 700 }}>{g}</div>)}
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 8, fontSize: 12.5, color: 'var(--color-muted-foreground)', flexWrap: 'wrap', gap: 8 }}>
            <span>{res.pointsToNextGrade != null ? `距離升級至第 ${res.nextGrade} 級尚差 ${res.pointsToNextGrade.toFixed(1)} 分` : '已達最高 1+ 級（近零碳建築）！'}</span>
            <span className="mono">EUI* {res.euiStar.toFixed(2)} ｜ CEI* {res.ceiStar.toFixed(2)} ｜ TEUI {res.teui.toFixed(2)}</span>
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">綠建築空調系統得分（EEWH 2023 RS42 / GF Ren2 & 2026 RS3）</h3>
          <span className={res.eacPass ? 'badge-ok' : 'badge-warn'}>類別：{project.meta.eewhCategory}</span>
        </div>
        <div className="form-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(185px, 1fr))' }}>
          <div style={{ padding: 10, borderRadius: 6, background: 'var(--color-muted)' }}>
            <div style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>2023 RS42（依總 EAC）</div>
            <div className="mono" style={{ fontSize: 20, fontWeight: 700, color: 'var(--color-primary)' }}>{res.rs42ByEac.toFixed(3)} <span style={{ fontSize: 12 }}>/ {res.rs42Max.toFixed(1)} 分</span></div>
            <div style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)' }}>分系統加權：{res.rs42Weighted.toFixed(3)} 分{res.gfRen2 != null ? ` ｜ Ren2=${res.gfRen2.toFixed(4)}` : ''}</div>
          </div>
          <div style={{ padding: 10, borderRadius: 6, background: 'var(--color-muted)' }}>
            <div style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>2026 EEWH 能效得分 RS3</div>
            <div className="mono" style={{ fontSize: 20, fontWeight: 700 }}>{res.rs3Bers2026.toFixed(2)} <span style={{ fontSize: 12 }}>/ {res.rs3Max.toFixed(0)} 分</span></div>
            <div style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)' }}>由 BERS SCORE {res.score.toFixed(1)} 分換算</div>
          </div>
          <div style={{ padding: 10, borderRadius: 6, background: 'var(--color-muted)' }}>
            <div style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>冰機服務面積比 Acs</div>
            <div className="mono" style={{ fontSize: 20, fontWeight: 700 }}>{res.acsM2PerUsrt != null ? `${res.acsM2PerUsrt.toFixed(2)}` : '—'} <span style={{ fontSize: 12 }}>m²/RT</span></div>
            <div style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)' }}>總裝機 {res.totalChillerUsrt.toFixed(1)} USRT</div>
          </div>
          <div style={{ padding: 10, borderRadius: 6, background: 'var(--color-muted)' }}>
            <div style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>主機容量合理性 HSC</div>
            <div className="mono" style={{ fontSize: 20, fontWeight: 700, color: res.hscPass === false ? 'var(--status-warn-fg)' : undefined }}>{res.hscRatio != null ? res.hscRatio.toFixed(3) : '—'} <span style={{ fontSize: 12 }}>≤ {res.hscLimit.toFixed(2)}</span></div>
            <div style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)' }}>{res.hscPass == null ? '未填設計負荷' : (res.hscPass ? '檢核合格' : '偏高，建議檢核')}</div>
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
              <div style={{ fontSize: 13, fontWeight: 500 }}>{b.label}</div>
              <div style={{ position: 'relative', height: 17, background: 'var(--color-muted)', borderRadius: 4, overflow: 'hidden' }}>
                <div style={{ width: `${Math.min(100, (b.value / b.max) * 100)}%`, height: '100%', background: good ? 'var(--color-primary)' : 'var(--status-warn-fg)' }} />
                <div style={{ position: 'absolute', left: `${Math.min(100, (b.target / b.max) * 100)}%`, top: 0, bottom: 0, width: 2.5, background: 'var(--color-foreground)' }} />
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
