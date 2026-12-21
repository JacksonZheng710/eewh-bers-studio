import React, { useEffect, useState } from 'react';
import { AlertCircle, AlertTriangle, CheckCircle2, Download, ExternalLink, FileSpreadsheet, FileText, FolderOpen, ImagePlus, Trash2, X } from 'lucide-react';
import { downloadReportBlob, exportReportsToFolder, type ExportBundleItem } from '../api';
import type { EvidenceImage, Project, Scenario } from '../types';
import { compressImageFile } from '../utils/imageCompress';

interface FormCatalogItem extends ExportBundleItem {
  category: 'eewh' | 'bers' | 'general';
  label: string;
  desc: string;
  badge: string;
}

const FORM_CATALOG: FormCatalogItem[] = [
  {
    id: 'eewh_xlsx',
    category: 'eewh',
    format: 'xlsx',
    profile: 'eewh_2023_official',
    suffix: '官方EEWH原版母版',
    label: '綠建築官方原版 Excel（EEWH-2023 14表 / 2019 13表）',
    desc: '原檔原地填入，完整保留官方框線、簽證欄與全部跨表活公式',
    badge: '原版母版',
  },
  {
    id: 'eewh_bc_docx',
    category: 'eewh',
    format: 'docx',
    profile: 'eewh_bc_application_official',
    suffix: '官方綠建築BC評定申請書',
    label: '綠建築官方原版評定申請書（2023 / 2019 基本型 BC）',
    desc: '完整 35 張官方表（封面、A-1~E-1、九大指標總表、EAC 面積加權表、日常節能表、切結書）',
    badge: '原版母版',
  },
  {
    id: 'eewh_hvac_plan_docx',
    category: 'eewh',
    format: 'docx',
    profile: 'eewh_hvac_plan_official',
    suffix: '綠建築空調系統節能計算書',
    label: '綠建築《空調系統節能計算書（空調計畫書）》',
    desc: '技師送審專用空調計算書原版母版（基本資料、技師簽證圖記欄、22項節能計算式、表2-4.8）',
    badge: '原版母版',
  },
  {
    id: 'bers_xlsx',
    category: 'bers',
    format: 'xlsx',
    profile: 'ebers_official',
    suffix: '官方EBERSe3表',
    label: '建築能效官方 E-BERSe 3 工作表 Excel',
    desc: '綠建築計算表（EAC/RS42/EL）、建築能效計算表（SI*/SCORE/EUI*/RS3）、熱負荷樓面積與 VRF 管損表',
    badge: '官方格式',
  },
  {
    id: 'bers_app_docx',
    category: 'bers',
    format: 'docx',
    profile: 'ebers_application_official',
    suffix: 'TABC建築能效評定申請書',
    label: '建築能效 TABC E-BERSe 官方原版評定申請書',
    desc: '台灣建築中心原版 21 欄 A-1、B-1、C-1、D-1（1+~7級自動 ■ 勾選）、E-1 與 F-1 切結／授權書',
    badge: '原版母版',
  },
  {
    id: 'hvac_appendix_docx',
    category: 'general',
    format: 'docx',
    profile: 'hvac_appendix_official',
    suffix: '附錄中央空調設備計算書',
    label: '附錄、中央空調系統設備明細計算書（1~5 章純黑白）',
    desc: '自動列出所有主機、風機、水泵、VRF 管損表與完整公式代入過程（標楷體純黑白）',
    badge: '設備明細',
  },
  {
    id: 'summary_pdf',
    category: 'general',
    format: 'pdf',
    profile: 'studio_standard',
    suffix: '定稿摘要報告',
    label: '離線定稿摘要報告（PDF 含 D-1 分級表）',
    desc: '內嵌標楷體離線定稿 PDF，方便直接寄送業主或初審討論',
    badge: 'PDF',
  },
];

function defaultSelection(mode: Project['assessmentMode']): Record<string, boolean> {
  if (mode === 'eac_only') {
    return {
      eewh_xlsx: true,
      eewh_bc_docx: true,
      eewh_hvac_plan_docx: true,
      bers_xlsx: false,
      bers_app_docx: false,
      hvac_appendix_docx: false,
      summary_pdf: true,
    };
  }
  return {
    eewh_xlsx: true,
    eewh_bc_docx: false,
    eewh_hvac_plan_docx: false,
    bers_xlsx: true,
    bers_app_docx: true,
    hvac_appendix_docx: true,
    summary_pdf: true,
  };
}

export const ExportView: React.FC<{
  project: Project;
  scenario: Scenario;
  onUpdateMeta: (p: Partial<Project['meta']>) => void;
  onUpdateAppendixPhotos: (photos: EvidenceImage[]) => void;
  onJumpToModule: (m: string) => void;
}> = ({ project, scenario, onUpdateMeta, onUpdateAppendixPhotos, onJumpToModule }) => {
  const [selected, setSelected] = useState<Record<string, boolean>>(() => defaultSelection(project.assessmentMode));
  useEffect(() => {
    setSelected(defaultSelection(project.assessmentMode));
  }, [project.assessmentMode]);

  const [customDocxPath, setCustomDocxPath] = useState('');
  const [customXlsxPath, setCustomXlsxPath] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [lastOutputDir, setLastOutputDir] = useState<string | null>(null);
  const [showMissingModal, setShowMissingModal] = useState(false);
  const [files, setFiles] = useState<Record<string, string>>({});
  const appendixPhotos = project.appendixPhotos || [];

  const blankFieldDefs: { key: keyof Project['meta']; label: string; placeholder: string }[] = [
    { key: 'applicationNo', label: '申請編號', placeholder: '如 114-BERS-001' },
    { key: 'applicant', label: '申請單位（業主）', placeholder: '如 ○○市政府／○○建設' },
    { key: 'assessor', label: '設計／簽證技師事務所', placeholder: '如 ○○冷凍空調技師事務所' },
    { key: 'address', label: '建築物地址', placeholder: '完整縣市街道地址' },
    { key: 'buildingSummary', label: '建築物概要（樓層構造）', placeholder: '如 地下1層、地上5層，RC造' },
    { key: 'landLotNo', label: '地號', placeholder: '如 ○○段○○小段123地號' },
    { key: 'doorplateNo', label: '建築物門牌', placeholder: '選填' },
    { key: 'buildingPermitNo', label: '建照／使照字號', placeholder: '如 (113)建字第00123號' },
  ];
  const missingFields = blankFieldDefs.filter((f) => !String(project.meta[f.key] || '').trim());

  const handleAddPhotos = async (fileList: FileList | null) => {
    if (!fileList || !fileList.length) return;
    const added: EvidenceImage[] = [];
    for (const f of Array.from(fileList)) {
      if (f.type.startsWith('image/')) added.push(await compressImageFile(f));
    }
    if (added.length) {
      onUpdateAppendixPhotos([...appendixPhotos, ...added]);
      setMsg(`已新增 ${added.length} 張附錄照片（匯出 Word 時自動排成 2 張／頁）。`);
    }
  };
  const errors = (scenario.result?.diagnostics || []).filter((d) => d.severity === 'error');
  const blocked = scenario.stale || !scenario.result || errors.length > 0;

  const pickedItems = FORM_CATALOG.filter((item) => selected[item.id]);

  const dlOne = async (item: FormCatalogItem) => {
    setBusy(true); setMsg(null);
    const cpath = item.format === 'xlsx' ? (customXlsxPath.trim() || null) : item.format === 'docx' ? (customDocxPath.trim() || null) : null;
    try {
      await downloadReportBlob(project, scenario.id, item.format, item.profile, cpath, item.suffix);
      setMsg(`已下載：${item.label}`);
    } catch (e) {
      setMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const runBatchExport = async () => {
    if (!pickedItems.length) return;
    setShowMissingModal(false);
    setBusy(true); setMsg(null);
    try {
      if (window.eewhDesktop?.selectFolder) {
        const dir = await window.eewhDesktop.selectFolder('選擇報表輸出資料夾');
        if (!dir) return;
        const r = await exportReportsToFolder(project, scenario.id, dir, ['xlsx', 'docx', 'pdf'], {
          customExcelTemplatePath: customXlsxPath.trim() || null,
          customDocxTemplatePath: customDocxPath.trim() || null,
          bundleItems: pickedItems.map(({ id, format, profile, suffix }) => ({ id, format, profile, suffix })),
        });
        setFiles(r.files);
        setLastOutputDir(r.outputDir);
        setMsg(`已一次輸出 ${pickedItems.length} 份表單至 ${r.outputDir}`);
      } else {
        for (const item of pickedItems) {
          const cpath = item.format === 'xlsx' ? (customXlsxPath.trim() || null) : item.format === 'docx' ? (customDocxPath.trim() || null) : null;
          await downloadReportBlob(project, scenario.id, item.format, item.profile, cpath, item.suffix);
        }
        setMsg(`已逐一下載 ${pickedItems.length} 份勾選表單。`);
      }
    } catch (e) {
      setMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const batch = () => {
    if (!pickedItems.length) return;
    if (missingFields.length > 0) {
      setShowMissingModal(true);
      return;
    }
    runBatchExport();
  };

  const applyPreset = (preset: 'eewh' | 'bers' | 'all' | 'none') => {
    if (preset === 'eewh') setSelected(defaultSelection('eac_only'));
    else if (preset === 'bers') setSelected(defaultSelection('bers_full'));
    else if (preset === 'all') setSelected(Object.fromEntries(FORM_CATALOG.map((x) => [x.id, true])));
    else setSelected(Object.fromEntries(FORM_CATALOG.map((x) => [x.id, false])));
  };

  return (
    <div style={{ display: 'grid', gridTemplateColumns: '1.15fr 0.85fr', gap: 14, alignItems: 'start' }}>
      <div className="card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <h3 className="card-title" style={{ margin: 0 }}>自由勾選今天要匯出的官方表單（{scenario.name}）</h3>
          <div style={{ display: 'flex', gap: 4 }}>
            <button type="button" style={{ fontSize: 11.5, padding: '3px 8px' }} onClick={() => applyPreset('eewh')}>綠建築套組</button>
            <button type="button" style={{ fontSize: 11.5, padding: '3px 8px' }} onClick={() => applyPreset('bers')}>建築能效套組</button>
            <button type="button" style={{ fontSize: 11.5, padding: '3px 8px' }} onClick={() => applyPreset('all')}>全選</button>
            <button type="button" style={{ fontSize: 11.5, padding: '3px 8px' }} onClick={() => applyPreset('none')}>清空</button>
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 10 }}>
          {FORM_CATALOG.map((item) => (
            <div
              key={item.id}
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 10,
                padding: '8px 10px',
                borderRadius: 8,
                border: `1px solid ${selected[item.id] ? 'var(--color-accent)' : 'var(--color-border)'}`,
                background: selected[item.id] ? 'var(--surface-elevated)' : 'transparent',
              }}
            >
              <label style={{ display: 'flex', alignItems: 'flex-start', gap: 8, cursor: 'pointer', flex: 1 }}>
                <input
                  type="checkbox"
                  checked={!!selected[item.id]}
                  onChange={(e) => setSelected((prev) => ({ ...prev, [item.id]: e.target.checked }))}
                  style={{ marginTop: 3 }}
                />
                <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13, fontWeight: 600 }}>
                    <span>{item.label}</span>
                    <span className="pill" style={{ fontSize: 10.5, padding: '1px 6px' }}>{item.badge}</span>
                  </div>
                  <span style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)' }}>{item.desc}</span>
                </div>
              </label>
              <button
                type="button"
                disabled={blocked || busy}
                onClick={() => dlOne(item)}
                title={`單獨下載 ${item.label}`}
                style={{ fontSize: 11.5, padding: '4px 9px', display: 'inline-flex', alignItems: 'center', gap: 4, flexShrink: 0 }}
              >
                {item.format === 'xlsx' ? <FileSpreadsheet size={13} /> : item.format === 'docx' ? <FileText size={13} /> : <FolderOpen size={13} />}
                .{item.format}
              </button>
            </div>
          ))}
        </div>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 12, alignItems: 'center' }}>
          <button type="button" className="btn-primary" disabled={blocked || busy || pickedItems.length === 0} onClick={batch}>
            <Download size={15} />
            {busy ? '產生中…' : `一鍵輸出勾選表單（${pickedItems.length} 份）`}
          </button>
          {missingFields.length > 0 && (
            <button type="button" onClick={() => setShowMissingModal(true)} style={{ color: 'var(--status-warn-fg)', borderColor: 'var(--status-warn-fg)' }}>
              <AlertTriangle size={14} />尚有 {missingFields.length} 欄待補填
            </button>
          )}
          {lastOutputDir && window.eewhDesktop?.openFolderInExplorer && (
            <button type="button" onClick={() => window.eewhDesktop?.openFolderInExplorer?.(lastOutputDir)}>
              <ExternalLink size={14} />開啟輸出資料夾
            </button>
          )}
        </div>
        {msg && <div className="badge-ok" style={{ borderRadius: 6, padding: '6px 10px', marginTop: 8 }}>{msg}</div>}
        {Object.entries(files).map(([k, p]) => <div key={k} className="mono" style={{ fontSize: 11.5, marginTop: 4 }}>{k}: {p}</div>)}
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div className="card">
          <h3 className="card-title">送審封面與簽證資訊</h3>
          <div className="form-grid">
            {([['projectName', '案件名稱'], ['applicationNo', '申請編號'], ['applicant', '申請單位'], ['assessor', '評估人員／技師事務所'], ['landLotNo', '地號'], ['buildingPermitNo', '建照／使照字號'], ['revisionLabel', '版次標記']] as const).map(([k, lbl]) => (
              <div className="field" key={k}><label>{lbl}</label><input type="text" value={String(project.meta[k] || '')} onChange={(e) => onUpdateMeta({ [k]: e.target.value })} /></div>
            ))}
            <div className="field"><label>自訂空白 Excel 母版路徑（選填）</label><input type="text" placeholder="留空使用內建官方原版母版" value={customXlsxPath} onChange={(e) => setCustomXlsxPath(e.target.value)} /></div>
            <div className="field"><label>自訂空白 Word 母版路徑（選填）</label><input type="text" placeholder="留空使用內建官方原版母版" value={customDocxPath} onChange={(e) => setCustomDocxPath(e.target.value)} /></div>
          </div>
        </div>

        <div className="card">
          <h3 className="card-title">送審就緒檢查</h3>
          {blocked ? (
            <div style={{ padding: 10, borderRadius: 6, background: 'var(--status-danger-bg)', color: 'var(--status-danger-fg)', display: 'flex', flexDirection: 'column', gap: 6 }}>
              <strong style={{ display: 'flex', alignItems: 'center', gap: 6 }}><AlertCircle size={15} />尚有阻塞項目</strong>
              {scenario.stale && <div>• 請先按上方「計算」更新結果。</div>}
              {errors.map((e) => <div key={e.id} style={{ display: 'flex', justifyContent: 'space-between' }}><span>• {e.message}</span><button type="button" style={{ fontSize: 11.5, padding: '2px 7px' }} onClick={() => onJumpToModule(e.module)}>前往</button></div>)}
            </div>
          ) : (
            <div className="badge-ok" style={{ padding: 10, borderRadius: 6 }}><CheckCircle2 size={16} />全部檢核通過，結果指紋最新，可自由勾選輸出！</div>
          )}
        </div>

        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
            <h3 className="card-title" style={{ margin: 0 }}>附錄照片區（銘牌／現場照片，2 張/頁）</h3>
            <label style={{ fontSize: 12, padding: '4px 9px', border: '1px solid var(--color-border)', borderRadius: 6, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
              <ImagePlus size={13} />上傳照片
              <input type="file" accept="image/*" multiple style={{ display: 'none' }} onChange={(e) => { handleAddPhotos(e.target.files); e.target.value = ''; }} />
            </label>
          </div>
          {appendixPhotos.length === 0 ? (
            <div style={{ fontSize: 12, color: 'var(--color-muted-foreground)', marginTop: 8 }}>
              選填：可上傳冰水主機／VRF 銘牌、現場查驗照片或空調分區平面圖，匯出官方 Word 時會自動附掛於文末（每頁 2 張含框線與圖說）。
            </div>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(145px, 1fr))', gap: 8, marginTop: 10 }}>
              {appendixPhotos.map((ph, idx) => (
                <div key={ph.id} style={{ border: '1px solid var(--color-border)', borderRadius: 6, padding: 6, display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <img src={ph.dataUrl} alt={ph.caption || ph.name} style={{ width: '100%', height: 86, objectFit: 'contain', background: '#fff', borderRadius: 4 }} />
                  <input
                    type="text"
                    value={ph.caption}
                    placeholder={`照片 ${idx + 1} 圖說`}
                    onChange={(e) => onUpdateAppendixPhotos(appendixPhotos.map((x) => x.id === ph.id ? { ...x, caption: e.target.value } : x))}
                    style={{ fontSize: 11, padding: '2px 4px' }}
                  />
                  <button type="button" className="btn-danger" style={{ fontSize: 11, padding: '2px 6px' }} onClick={() => onUpdateAppendixPhotos(appendixPhotos.filter((x) => x.id !== ph.id))}>
                    <Trash2 size={11} />移除
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {showMissingModal && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={() => setShowMissingModal(false)}>
          <div className="modal-card" style={{ width: 'min(620px, 95vw)' }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3 className="card-title"><AlertTriangle size={16} className="status-warn" /> 匯出前待填欄位快填（共 {missingFields.length} 項空白）</h3>
              <button type="button" className="btn-ghost" onClick={() => setShowMissingModal(false)}><X size={15} /></button>
            </div>
            <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div style={{ fontSize: 12.5, color: 'var(--color-muted-foreground)' }}>
                下列評定申請書常用欄位目前為空，可直接在此補齊並存入專案（或先略過直接匯出草稿）：
              </div>
              <div className="form-grid">
                {missingFields.map((f) => (
                  <div className="field" key={String(f.key)}>
                    <label>{f.label}</label>
                    <input
                      type="text"
                      placeholder={f.placeholder}
                      value={String(project.meta[f.key] || '')}
                      onChange={(e) => onUpdateMeta({ [f.key]: e.target.value })}
                    />
                  </div>
                ))}
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 6 }}>
                <button type="button" onClick={() => setShowMissingModal(false)}>返回修改</button>
                <button type="button" className="btn-primary" onClick={runBatchExport}>
                  <Download size={14} /> 確認並立即匯出（{pickedItems.length} 份）
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
