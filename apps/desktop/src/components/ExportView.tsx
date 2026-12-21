import React, { useEffect, useState } from 'react';
import { AlertCircle, CheckCircle2, Download, FileSpreadsheet, FileText, FolderOpen } from 'lucide-react';
import { downloadReportBlob, exportReportsToFolder } from '../api';
import type { Project, Scenario } from '../types';

export const ExportView: React.FC<{
  project: Project; scenario: Scenario; onUpdateMeta: (p: Partial<Project['meta']>) => void; onJumpToModule: (m: string) => void;
}> = ({ project, scenario, onUpdateMeta, onJumpToModule }) => {
  const [fmts, setFmts] = useState({ xlsx: true, docx: true, pdf: true });
  const [excelProfile, setExcelProfile] = useState<'eewh_2023_official' | 'ebers_official' | 'studio_standard'>(
    project.assessmentMode === 'eac_only' ? 'eewh_2023_official' : 'ebers_official',
  );
  const [docxProfile, setDocxProfile] = useState<'ebers_application_official' | 'hvac_appendix_official' | 'studio_standard'>(
    project.assessmentMode === 'eac_only' ? 'hvac_appendix_official' : 'ebers_application_official',
  );
  useEffect(() => {
    setExcelProfile(project.assessmentMode === 'eac_only' ? 'eewh_2023_official' : 'ebers_official');
    setDocxProfile(project.assessmentMode === 'eac_only' ? 'hvac_appendix_official' : 'ebers_application_official');
  }, [project.assessmentMode]);
  const [customDocxPath, setCustomDocxPath] = useState('');
  const [customXlsxPath, setCustomXlsxPath] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [files, setFiles] = useState<Record<string, string>>({});
  const errors = (scenario.result?.diagnostics || []).filter((d) => d.severity === 'error');
  const blocked = scenario.stale || !scenario.result || errors.length > 0;

  const dl = async (f: 'xlsx' | 'docx' | 'pdf') => {
    setBusy(true); setMsg(null);
    const prof = f === 'xlsx' ? excelProfile : f === 'docx' ? docxProfile : undefined;
    const cpath = f === 'xlsx' ? (customXlsxPath.trim() || null) : f === 'docx' ? (customDocxPath.trim() || null) : null;
    try { await downloadReportBlob(project, scenario.id, f, prof, cpath); setMsg(`已下載 ${f.toUpperCase()} 報表。`); }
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
        const r = await exportReportsToFolder(project, scenario.id, dir, picked, {
          excelProfile, docxProfile,
          customExcelTemplatePath: customXlsxPath.trim() || null,
          customDocxTemplatePath: customDocxPath.trim() || null,
        });
        setFiles(r.files); setMsg(`已輸出至 ${r.outputDir}`);
      } else {
        for (const f of picked) await dl(f);
        setMsg(`已下載 ${picked.map((x) => x.toUpperCase()).join(' / ')}。`);
      }
    } catch (e) { setMsg(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  };

  return (
    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14, alignItems: 'start' }}>
      <div className="card">
        <h3 className="card-title">送審封面與官方模板選擇（{scenario.name}）</h3>
        <div className="form-grid">
          {([['projectName', '案件名稱'], ['applicationNo', '申請編號'], ['applicant', '申請單位'], ['assessor', '評估人員／技師'], ['revisionLabel', '版次標記']] as const).map(([k, lbl]) => (
            <div className="field" key={k}><label>{lbl}</label><input type="text" value={project.meta[k]} onChange={(e) => onUpdateMeta({ [k]: e.target.value })} /></div>
          ))}
          <div className="field">
            <label>Excel 報表模板格式</label>
            <select value={excelProfile} onChange={(e) => setExcelProfile(e.target.value as typeof excelProfile)}>
              <option value="eewh_2023_official">官方 EEWH-BCRSGF 2023v3.13（14 工作表全活公式）</option>
              <option value="ebers_official">官方 E-BERSe 建築能效計算表（3 工作表全活公式）</option>
              <option value="studio_standard">精簡標準版（8 工作表整合版）</option>
            </select>
          </div>
          <div className="field">
            <label>Word 報表模板格式</label>
            <select value={docxProfile} onChange={(e) => setDocxProfile(e.target.value as typeof docxProfile)}>
              <option value="ebers_application_official">台灣建築中心 E-BERSe 評定申請書（封面/目錄/A-1~G-1）</option>
              <option value="hvac_appendix_official">附錄、中央空調系統節能計算書（1~5 章完整表）</option>
              <option value="studio_standard">精簡摘要計算書</option>
            </select>
          </div>
          <div className="field"><label>自訂空白 Excel 母版路徑（選填原地注入）</label><input type="text" placeholder="留空使用內建官方模板" value={customXlsxPath} onChange={(e) => setCustomXlsxPath(e.target.value)} /></div>
          <div className="field"><label>自訂空白 Word 母版路徑（選填原地注入）</label><input type="text" placeholder="留空使用內建官方模板" value={customDocxPath} onChange={(e) => setCustomDocxPath(e.target.value)} /></div>
        </div>
        {([['xlsx', 'Excel 官方對齊計算書（.xlsx 含動態公式）'], ['docx', 'Word 官方評定書／附錄計算書（.docx）'], ['pdf', '離線定稿摘要報告（.pdf 含 D-1 分級表）']] as const).map(([k, lbl]) => (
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
        <h3 className="card-title">送審就緒檢查與官方模板結構預覽</h3>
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
          {excelProfile === 'eewh_2023_official' ? (
            <>
              <li><strong>官方 EEWH 14 工作表</strong>：版本說明｜EAC評估表有簽證表版｜個別空調EAC</li>
              <li><strong>設備與功率比</strong>：2.1主機｜2.2風機｜2.3水泵｜2.4.01 P｜2.4.02 PR｜3.節能計算表｜表2-4.8</li>
              <li><strong>四大系統得分</strong>：系統得分(BC版)｜透天住宅(RS)｜非透天集合住宅(RS)｜系統得分(GF版)</li>
            </>
          ) : excelProfile === 'ebers_official' ? (
            <>
              <li><strong>官方 E-BERSe 3 工作表</strong>：綠建築計算表（EAC/RS42/EL）｜建築能效計算表（SI*/SCORE/EUI*/RS3）｜熱負荷 樓面積</li>
            </>
          ) : (
            <li><strong>精簡標準 8 工作表</strong>：EAC總表｜2.1~2.3｜VRF與表2-4.8｜空間照明｜BERS｜RS42｜公式來源</li>
          )}
          <li><strong>Word 模板</strong>：{docxProfile === 'ebers_application_official' ? '台灣建築中心 E-BERSe 評定書（封面 / 目錄 / A-1 申請書 / B-1 總表 / C-1 評估表 / D-1 分級表 / E-1~G-1）' : docxProfile === 'hvac_appendix_official' ? '附錄、中央空調系統節能計算書（1.設備規格表 / 2.系統節能計算表 / 3.表2-4.8 / 4.簽證表 / 5.能效明細）' : '精簡摘要計算書'}</li>
        </ul>
      </div>
    </div>
  );
};
