import React, { useState } from 'react';
import { AlertCircle, CheckCircle2, Download, FileSpreadsheet, FileText, FolderOpen } from 'lucide-react';
import { downloadReportBlob, exportReportsToFolder } from '../api';
import type { Project, Scenario } from '../types';

interface ExportViewProps {
  project: Project;
  scenario: Scenario;
  onUpdateMeta: (patch: Partial<Project['meta']>) => void;
  onJumpToModule: (mod: string) => void;
}

export const ExportView: React.FC<ExportViewProps> = ({
  project,
  scenario,
  onUpdateMeta,
  onJumpToModule,
}) => {
  const [wantXlsx, setWantXlsx] = useState(true);
  const [wantDocx, setWantDocx] = useState(project.assessmentMode === 'bers_full');
  const [wantPdf, setWantPdf] = useState(true);
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [exportedFiles, setExportedFiles] = useState<Record<string, string>>({});

  const errors = (scenario.result?.diagnostics || []).filter((d) => d.severity === 'error');
  const blocked = scenario.stale || !scenario.result || errors.length > 0;

  const handleDirectDownload = async (fmt: 'xlsx' | 'docx' | 'pdf') => {
    setBusy(true);
    setStatusMsg(null);
    try {
      await downloadReportBlob(project, scenario.id, fmt);
      setStatusMsg(`已下載 ${fmt.toUpperCase()} 報表檔。`);
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleBatchExport = async () => {
    const formats = [wantXlsx && 'xlsx', wantDocx && 'docx', wantPdf && 'pdf'].filter(Boolean) as string[];
    if (!formats.length) return;
    setBusy(true);
    setStatusMsg(null);
    try {
      if (window.eewhDesktop?.selectFolder) {
        const dir = await window.eewhDesktop.selectFolder('選擇報表輸出資料夾');
        if (!dir) { setBusy(false); return; }
        const res = await exportReportsToFolder(project, scenario.id, dir, formats);
        setExportedFiles(res.files);
        setStatusMsg(`已輸出 ${Object.keys(res.files).length} 份報表至 ${res.outputDir}`);
      } else {
        for (const f of formats) {
          await downloadReportBlob(project, scenario.id, f as 'xlsx' | 'docx' | 'pdf');
        }
        setStatusMsg(`已透過瀏覽器下載 ${formats.map((f) => f.toUpperCase()).join(' / ')} 報表。`);
      }
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14, alignItems: 'start' }}>
      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        <h3 className="card-title">送審封面資料與交付格式</h3>
        <div className="form-grid">
          <div className="field">
            <label>案件名稱</label>
            <input type="text" value={project.meta.projectName} onChange={(e) => onUpdateMeta({ projectName: e.target.value })} />
          </div>
          <div className="field">
            <label>申請編號</label>
            <input type="text" value={project.meta.applicationNo} onChange={(e) => onUpdateMeta({ applicationNo: e.target.value })} />
          </div>
          <div className="field">
            <label>申請單位</label>
            <input type="text" value={project.meta.applicant} onChange={(e) => onUpdateMeta({ applicant: e.target.value })} />
          </div>
          <div className="field">
            <label>技師／評估人員</label>
            <input type="text" value={project.meta.assessor} onChange={(e) => onUpdateMeta({ assessor: e.target.value })} />
          </div>
          <div className="field">
            <label>送審版次標記</label>
            <input type="text" value={project.meta.revisionLabel} onChange={(e) => onUpdateMeta({ revisionLabel: e.target.value })} />
          </div>
        </div>

        <div style={{ borderTop: '1px solid var(--color-border)', paddingTop: 10, display: 'flex', flexDirection: 'column', gap: 8 }}>
          <div style={{ fontWeight: 600, fontSize: 13 }}>勾選本次輸出檔案（目前方案：{scenario.name}）</div>
          <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
            <input type="checkbox" checked={wantXlsx} onChange={(e) => setWantXlsx(e.target.checked)} />
            <span><strong>Excel 官方對齊計算書（.xlsx）</strong> — 保留關鍵合計、效率比與 BERS 公式方便委員核對</span>
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
            <input type="checkbox" checked={wantDocx} onChange={(e) => setWantDocx(e.target.checked)} />
            <span><strong>Word 評定申請書草稿（.docx）</strong> — 自動填妥表格並預留照片／平面圖／簽章佔位區</span>
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
            <input type="checkbox" checked={wantPdf} onChange={(e) => setWantPdf(e.target.checked)} />
            <span><strong>離線定稿摘要報告（.pdf）</strong> — 含能效總評、多方案比較與公式追溯明細</span>
          </label>
        </div>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', paddingTop: 4 }}>
          <button type="button" className="btn-primary" disabled={blocked || busy} onClick={handleBatchExport}>
            <Download size={15} />
            {busy ? '正在產生報表…' : '一鍵輸出勾選報表'}
          </button>
          <button type="button" disabled={blocked || busy} onClick={() => handleDirectDownload('xlsx')}>
            <FileSpreadsheet size={14} /> 單獨下載 .xlsx
          </button>
          <button type="button" disabled={blocked || busy} onClick={() => handleDirectDownload('docx')}>
            <FileText size={14} /> 單獨下載 .docx
          </button>
          <button type="button" disabled={blocked || busy} onClick={() => handleDirectDownload('pdf')}>
            <FolderOpen size={14} /> 單獨下載 .pdf
          </button>
        </div>

        {statusMsg && <div className="badge-ok" style={{ padding: '6px 10px', borderRadius: 6 }}>{statusMsg}</div>}
        {Object.keys(exportedFiles).length > 0 && (
          <div style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>
            {Object.entries(exportedFiles).map(([k, p]) => (
              <div key={k} className="mono">{k.toUpperCase()}: {p}</div>
            ))}
          </div>
        )}
      </div>

      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        <h3 className="card-title">送審就緒檢查與報表結構預覽</h3>
        {blocked ? (
          <div style={{ padding: 10, borderRadius: 6, background: 'var(--status-danger-bg)', color: 'var(--status-danger-fg)', display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div style={{ fontWeight: 700, display: 'flex', alignItems: 'center', gap: 6 }}>
              <AlertCircle size={15} /> 尚有項目須處理才可輸出正式報表
            </div>
            {scenario.stale && <div>• 資料已變更，請先按上方「計算」更新計算結果。</div>}
            {errors.map((e) => (
              <div key={e.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span>• {e.message}</span>
                <button type="button" style={{ fontSize: 11.5, padding: '2px 7px' }} onClick={() => onJumpToModule(e.module)}>前往修正</button>
              </div>
            ))}
          </div>
        ) : (
          <div style={{ padding: 10, borderRadius: 6, background: 'var(--status-ok-bg)', color: 'var(--status-ok-fg)', display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600 }}>
            <CheckCircle2 size={16} /> 全部必填項目與計算指紋皆為最新，可立即輸出報表！
          </div>
        )}

        <div>
          <div style={{ fontWeight: 600, fontSize: 12.5, marginBottom: 6 }}>Excel 工作簿預計包含 7 張官方對應工作表（含動態公式）：</div>
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, color: 'var(--color-muted-foreground)', lineHeight: 1.7 }}>
            <li><strong>EAC評估總表</strong> — 基本資料、分項效率、總空調噸數、最終 EAC 與技師簽證欄</li>
            <li><strong>2.1_空調主機</strong> — 含 <code>=SUM</code>、<code>HCi×COPci</code>、<code>HCi×COPi×HTi</code> 動態公式</li>
            <li><strong>2.2_風機與2.3_水泵</strong> — 含 <code>PFi/PFci</code> 與 <code>PPi/PPci</code> 動態合計公式</li>
            <li><strong>VRF個別與表2-4.8</strong> — VRF、個別空調與表 2-4.8 <code>Rm = MIN(0.25, SUM)</code></li>
            <li><strong>空間分區與照明EL</strong> — 樓層空間面積與燈具 <code>W × 數量 × 控制係數</code></li>
            <li><strong>建築能效BERS計算表</strong> — 完整台灣 <code>SI*</code>、<code>SCORE</code>、<code>EUIn/EUIg/EUImax</code>、<code>EUI*</code>、<code>CEI*</code> 公式與多方案改善對照</li>
            <li><strong>公式來源與檢核</strong> — 完整數學公式、代入數值與法規手冊引用</li>
          </ul>
        </div>
      </div>
    </div>
  );
};
