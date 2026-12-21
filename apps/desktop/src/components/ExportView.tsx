import React, { useState } from 'react';
import { AlertCircle, CheckCircle2, Download, FileSpreadsheet, FileText, FolderOpen } from 'lucide-react';
import { downloadReportBlob, exportReportsToFolder } from '../api';
import type { Project, Scenario } from '../types';

export const ExportView: React.FC<{
  project: Project; scenario: Scenario; onUpdateMeta: (p: Partial<Project['meta']>) => void; onJumpToModule: (m: string) => void;
}> = ({ project, scenario, onUpdateMeta, onJumpToModule }) => {
  const [fmts, setFmts] = useState({ xlsx: true, docx: project.assessmentMode === 'bers_full', pdf: true });
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [files, setFiles] = useState<Record<string, string>>({});
  const errors = (scenario.result?.diagnostics || []).filter((d) => d.severity === 'error');
  const blocked = scenario.stale || !scenario.result || errors.length > 0;

  const dl = async (f: 'xlsx' | 'docx' | 'pdf') => {
    setBusy(true); setMsg(null);
    try { await downloadReportBlob(project, scenario.id, f); setMsg(`已下載 ${f.toUpperCase()} 報表。`); }
    catch (e) { setMsg(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  };

  const batch = async () => {
    const picked = (['xlsx', 'docx', 'pdf'] as const).filter((k) => fmts[k]);
    if (!picked.length) return;
    setBusy(true); setMsg(null);
    try {
      if (window.eewhDesktop?.selectFolder) {
        const dir = await window.eewhDesktop.selectFolder('選擇報表輸出資料夾');
        if (!dir) return;
        const r = await exportReportsToFolder(project, scenario.id, dir, picked);
        setFiles(r.files); setMsg(`已輸出至 ${r.outputDir}`);
      } else {
        for (const f of picked) await downloadReportBlob(project, scenario.id, f);
        setMsg(`已下載 ${picked.map((x) => x.toUpperCase()).join(' / ')}。`);
      }
    } catch (e) { setMsg(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  };

  return (
    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14, alignItems: 'start' }}>
      <div className="card">
        <h3 className="card-title">送審封面與交付格式（{scenario.name}）</h3>
        <div className="form-grid">
          {([['projectName', '案件名稱'], ['applicationNo', '申請編號'], ['applicant', '申請單位'], ['assessor', '評估人員'], ['revisionLabel', '版次標記']] as const).map(([k, lbl]) => (
            <div className="field" key={k}><label>{lbl}</label><input type="text" value={project.meta[k]} onChange={(e) => onUpdateMeta({ [k]: e.target.value })} /></div>
          ))}
        </div>
        {([['xlsx', 'Excel 官方對齊計算書（.xlsx 含動態公式）'], ['docx', 'Word 評定申請書草稿（.docx 附照片佔位區）'], ['pdf', '離線定稿摘要報告（.pdf）']] as const).map(([k, lbl]) => (
          <label key={k} style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
            <input type="checkbox" checked={fmts[k]} onChange={(e) => setFmts((p) => ({ ...p, [k]: e.target.checked }))} /><span>{lbl}</span>
          </label>
        ))}
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button type="button" className="btn-primary" disabled={blocked || busy} onClick={batch}><Download size={15} />{busy ? '產生中…' : '一鍵輸出勾選報表'}</button>
          <button type="button" disabled={blocked || busy} onClick={() => dl('xlsx')}><FileSpreadsheet size={14} />.xlsx</button>
          <button type="button" disabled={blocked || busy} onClick={() => dl('docx')}><FileText size={14} />.docx</button>
          <button type="button" disabled={blocked || busy} onClick={() => dl('pdf')}><FolderOpen size={14} />.pdf</button>
        </div>
        {msg && <div className="badge-ok" style={{ borderRadius: 6, padding: '6px 10px' }}>{msg}</div>}
        {Object.entries(files).map(([k, p]) => <div key={k} className="mono" style={{ fontSize: 12 }}>{k.toUpperCase()}: {p}</div>)}
      </div>
      <div className="card">
        <h3 className="card-title">送審就緒檢查與 8 工作表預覽</h3>
        {blocked ? (
          <div style={{ padding: 10, borderRadius: 6, background: 'var(--status-danger-bg)', color: 'var(--status-danger-fg)', display: 'flex', flexDirection: 'column', gap: 6 }}>
            <strong style={{ display: 'flex', alignItems: 'center', gap: 6 }}><AlertCircle size={15} />尚有阻塞項目</strong>
            {scenario.stale && <div>• 請先按上方「計算」更新結果。</div>}
            {errors.map((e) => <div key={e.id} style={{ display: 'flex', justifyContent: 'space-between' }}><span>• {e.message}</span><button type="button" style={{ fontSize: 11.5, padding: '2px 7px' }} onClick={() => onJumpToModule(e.module)}>前往</button></div>)}
          </div>
        ) : (
          <div className="badge-ok" style={{ padding: 10, borderRadius: 6 }}><CheckCircle2 size={16} />全部檢核通過，結果指紋最新，可立即輸出！</div>
        )}
        <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, color: 'var(--color-muted-foreground)', lineHeight: 1.7 }}>
          <li><strong>EAC評估總表</strong>｜<strong>2.1_空調主機</strong>（動態公式）｜<strong>2.2_風機與2.3_水泵</strong></li>
          <li><strong>VRF個別與表2-4.8</strong>（Rm 動態公式）｜<strong>空間分區與照明EL</strong></li>
          <li><strong>建築能效BERS計算表</strong>（完整含 HtEUI/HpEUI/weightC/γ 公式與多方案對照）</li>
          <li><strong>RS42系統得分</strong>（BC / RS透天 / RS集合 / GF Ren2 / 2026 RS3 / Acs / HSC 全動態公式）</li>
          <li><strong>公式來源與檢核</strong>（完整數學式與法規依據）</li>
        </ul>
      </div>
    </div>
  );
};
