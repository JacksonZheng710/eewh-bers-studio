import React, { useState } from 'react';
import { AlertCircle, AlertTriangle, CheckCircle2, ClipboardCheck, Download, FolderInput, Plus, Trash2 } from 'lucide-react';
import { downloadReviewOpinionXlsx, fileToBase64, parseSuiteAssessment, runReviewAudit } from '../api';
import type { AuditClaim, Project, ReviewAuditResult, Scenario } from '../types';

export const ReviewModePanel: React.FC<{
  project: Project;
  scenario: Scenario;
  onNotify: (msg: string) => void;
}> = ({ project, scenario, onNotify }) => {
  const res = scenario.result;
  const [claim, setClaim] = useState<AuditClaim>({
    claimedEac: res?.eacFinal ?? null,
    claimedRs42: res?.rs42ByEac ?? null,
    claimedEl: project.assessmentMode === 'bers_full' ? (res?.elFinal ?? null) : null,
    claimedScore: project.assessmentMode === 'bers_full' ? (res?.score ?? null) : null,
    claimedGrade: project.assessmentMode === 'bers_full' ? (res?.grade || '') : '',
    claimedHsc: res?.hscRatio ?? null,
    reviewerName: '',
    reviewRound: '初審',
    customFindings: [],
  });
  const [newNote, setNewNote] = useState('');
  const [audit, setAudit] = useState<ReviewAuditResult | null>(null);
  const [busy, setBusy] = useState(false);

  const numOrNull = (v: string) => {
    const t = v.trim();
    if (!t) return null;
    const n = parseFloat(t);
    return Number.isNaN(n) ? null : n;
  };

  const handleRunAudit = async () => {
    setBusy(true);
    try {
      const r = await runReviewAudit(project, scenario.id, claim);
      setAudit(r);
      onNotify(`審查比對完成：${r.verdict}`);
    } catch (e) {
      onNotify(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const handleExport = async () => {
    setBusy(true);
    try {
      await downloadReviewOpinionXlsx(project, scenario.id, claim);
      onNotify('已匯出官方純黑白標楷體《審查意見表 (.xlsx)》。');
    } catch (e) {
      onNotify(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const handleImportApplicantDoc = async (file: File | null) => {
    if (!file) return;
    setBusy(true);
    try {
      const b64 = await fileToBase64(file);
      const parsed = await parseSuiteAssessment(file.name, b64);
      const next = { ...claim };
      let hits = 0;
      for (const it of parsed.items) {
        if (it.kind !== 'declared') continue;
        const k = it.key.toLowerCase();
        const n = parseFloat(it.value.replace(/,/g, ''));
        if (k.includes('eac') && !Number.isNaN(n)) { next.claimedEac = n; hits++; }
        else if (k.includes('rs42') && !Number.isNaN(n)) { next.claimedRs42 = n; hits++; }
        else if (k === 'el' && !Number.isNaN(n)) { next.claimedEl = n; hits++; }
        else if (k.includes('score') && !Number.isNaN(n)) { next.claimedScore = n; hits++; }
        else if (k.includes('grade')) { next.claimedGrade = it.value.replace(/[第級\s]/g, ''); hits++; }
        else if (k.includes('hsc') && !Number.isNaN(n)) { next.claimedHsc = n; hits++; }
      }
      setClaim(next);
      onNotify(`已解析申請者評定書「${file.name}」，自動帶入 ${hits} 項宣告值（共擷取 ${parsed.items.length} 筆原文項目）！`);
    } catch (e) {
      onNotify(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <div className="card">
        <div className="card-header">
          <h2 className="card-title"><ClipboardCheck size={17} /> 審查模式 — 申請書數值比對與缺件稽核（{scenario.name}）</h2>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            <label style={{ fontSize: 12.5, padding: '5px 10px', border: '1px solid var(--color-border)', borderRadius: 6, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 5, background: 'var(--color-surface)' }} title="直接匯入申請者提供的評定書 PDF / Word 電子檔，自動抓出宣告數值">
              <FolderInput size={14} /> 匯入評定書 (PDF/Word)
              <input type="file" accept=".pdf,.docx" style={{ display: 'none' }} onChange={(e) => { handleImportApplicantDoc(e.target.files?.[0] || null); e.target.value = ''; }} />
            </label>
            <button type="button" className="btn-primary" disabled={busy} onClick={handleRunAudit}>
              {busy ? '比對中…' : '執行自動複算比對'}
            </button>
            <button type="button" disabled={busy} onClick={handleExport}>
              <Download size={14} /> 匯出審查意見表 (.xlsx)
            </button>
          </div>
        </div>

        <p style={{ fontSize: 12.5, color: 'var(--color-muted-foreground)', margin: '0 0 10px' }}>
          輸入送審單位「申請書上填報的數值」，系統會自動與本機複算結果比對誤差、掃描申請書缺漏欄位與表 2-4.8 佐證缺件，並一鍵產出審查意見表。
        </p>

        <div className="form-grid">
          <div className="field"><label>審查階段</label><select value={claim.reviewRound || '初審'} onChange={(e) => setClaim({ ...claim, reviewRound: e.target.value })}><option value="初審">初審</option><option value="第一次複審">第一次複審</option><option value="第二次複審">第二次複審</option><option value="定稿核對">定稿核對</option></select></div>
          <div className="field"><label>審查委員／助理姓名</label><input type="text" placeholder="選填，寫入審查意見表表頭" value={claim.reviewerName || ''} onChange={(e) => setClaim({ ...claim, reviewerName: e.target.value })} /></div>
          <div className="field"><label>申請書主張 EAC（系統：{res?.eacFinal?.toFixed(3) ?? '-'}）</label><input type="number" step="0.001" value={claim.claimedEac ?? ''} onChange={(e) => setClaim({ ...claim, claimedEac: numOrNull(e.target.value) })} /></div>
          <div className="field"><label>申請書主張 RS42（系統：{res?.rs42ByEac?.toFixed(3) ?? '-'}）</label><input type="number" step="0.01" value={claim.claimedRs42 ?? ''} onChange={(e) => setClaim({ ...claim, claimedRs42: numOrNull(e.target.value) })} /></div>
          {project.assessmentMode === 'bers_full' && (
            <>
              <div className="field"><label>申請書主張 EL（系統：{res?.elFinal?.toFixed(3) ?? '-'}）</label><input type="number" step="0.001" value={claim.claimedEl ?? ''} onChange={(e) => setClaim({ ...claim, claimedEl: numOrNull(e.target.value) })} /></div>
              <div className="field"><label>申請書主張 SCORE（系統：{res?.score?.toFixed(1) ?? '-'}）</label><input type="number" step="0.1" value={claim.claimedScore ?? ''} onChange={(e) => setClaim({ ...claim, claimedScore: numOrNull(e.target.value) })} /></div>
              <div className="field"><label>申請書主張等級（系統：{res?.grade ?? '-'}）</label><select value={claim.claimedGrade || ''} onChange={(e) => setClaim({ ...claim, claimedGrade: e.target.value })}><option value="">（不比對）</option>{['1+', '1', '2', '3', '4', '5', '6', '7'].map((g) => <option key={g} value={g}>第 {g} 級</option>)}</select></div>
            </>
          )}
          <div className="field"><label>申請書主張 HSC（系統：{res?.hscRatio ?? '-'}）</label><input type="number" step="0.01" value={claim.claimedHsc ?? ''} onChange={(e) => setClaim({ ...claim, claimedHsc: numOrNull(e.target.value) })} /></div>
        </div>

        <div style={{ marginTop: 12, display: 'flex', flexDirection: 'column', gap: 6 }}>
          <label style={{ fontSize: 12.5, fontWeight: 600 }}>補充審查意見（將一併匯入審查意見表）</label>
          <div style={{ display: 'flex', gap: 8 }}>
            <input
              type="text"
              placeholder="例如：請補附 CH-1 冰水主機 CNS 12575 實測報告與壓降計算書"
              value={newNote}
              onChange={(e) => setNewNote(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && newNote.trim()) {
                  setClaim({ ...claim, customFindings: [...(claim.customFindings || []), newNote.trim()] });
                  setNewNote('');
                }
              }}
              style={{ flex: 1 }}
            />
            <button
              type="button"
              onClick={() => {
                if (!newNote.trim()) return;
                setClaim({ ...claim, customFindings: [...(claim.customFindings || []), newNote.trim()] });
                setNewNote('');
              }}
            >
              <Plus size={14} /> 新增意見
            </button>
          </div>
          {(claim.customFindings || []).map((n, idx) => (
            <div key={idx} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '5px 10px', borderRadius: 6, background: 'var(--surface-elevated)', fontSize: 12.5 }}>
              <span>• {n}</span>
              <button type="button" className="btn-danger" style={{ padding: '2px 6px' }} onClick={() => setClaim({ ...claim, customFindings: (claim.customFindings || []).filter((_, i) => i !== idx) })}><Trash2 size={12} /></button>
            </div>
          ))}
        </div>
      </div>

      {audit && (
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">審查比對結果：{audit.verdict}</h3>
            <div style={{ display: 'flex', gap: 8, fontSize: 12.5 }}>
              <span className="status-danger" style={{ fontWeight: 700 }}>不符 {audit.errorCount}</span>
              <span className="status-warn" style={{ fontWeight: 700 }}>缺件／提醒 {audit.warningCount}</span>
              <span style={{ color: 'var(--color-primary)', fontWeight: 700 }}>一致 {audit.okCount}</span>
            </div>
          </div>
          <div className="table-wrap">
            <table className="data-grid">
              <thead>
                <tr>
                  <th style={{ width: 46 }}>項次</th>
                  <th style={{ width: 84 }}>類別</th>
                  <th style={{ width: 86 }}>判定</th>
                  <th style={{ width: 170 }}>審查項目</th>
                  <th style={{ width: 96 }}>申請書值</th>
                  <th style={{ width: 96 }}>系統複算</th>
                  <th>審查意見說明</th>
                </tr>
              </thead>
              <tbody>
                {audit.findings.map((f) => (
                  <tr key={f.index}>
                    <td className="num">{f.index}</td>
                    <td>{f.category}</td>
                    <td>
                      {f.severity === 'error' ? <span className="status-danger" style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontWeight: 600 }}><AlertCircle size={13} />不符</span>
                        : f.severity === 'warning' ? <span className="status-warn" style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontWeight: 600 }}><AlertTriangle size={13} />提醒</span>
                          : <span style={{ color: 'var(--color-primary)', display: 'inline-flex', alignItems: 'center', gap: 4, fontWeight: 600 }}><CheckCircle2 size={13} />一致</span>}
                    </td>
                    <td style={{ fontWeight: 600 }}>{f.item}</td>
                    <td className="mono">{f.claimed}</td>
                    <td className="mono">{f.calculated}</td>
                    <td style={{ fontSize: 12 }}>{f.comment}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
