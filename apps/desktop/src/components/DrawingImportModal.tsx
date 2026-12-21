import React, { useState } from 'react';
import { Check, FileSearch, Upload, X } from 'lucide-react';
import { fileToBase64, inspectDrawingFile } from '../api';
import type { DrawingCandidate, DrawingInspectResponse } from '../types';

export const DrawingImportModal: React.FC<{
  onClose: () => void;
  onApplyCandidates: (picked: DrawingCandidate[]) => void;
}> = ({ onClose, onApplyCandidates }) => {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [resp, setResp] = useState<DrawingInspectResponse | null>(null);
  const [checked, setChecked] = useState<Record<string, boolean>>({});

  const onFile = async (file: File | undefined) => {
    if (!file) return;
    setBusy(true);
    setErr(null);
    try {
      const b64 = await fileToBase64(file);
      const r = await inspectDrawingFile(file.name, b64);
      setResp(r);
      setChecked(Object.fromEntries(r.candidates.map((c) => [c.id, true])));
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const pickedList = resp ? resp.candidates.filter((c) => checked[c.id]) : [];

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={onClose}>
      <div className="modal-card" style={{ width: 'min(860px, 95vw)', maxHeight: '88vh', display: 'flex', flexDirection: 'column' }} onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h3 className="card-title"><FileSearch size={16} /> 讀取圖說（PDF / DXF 本機離線擷取設備規格）</h3>
          <button type="button" className="btn-ghost" onClick={onClose}><X size={16} /></button>
        </div>
        <div className="modal-body" style={{ overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div style={{ fontSize: 12.5, color: 'var(--color-muted-foreground)' }}>
            100% 本機離線解析（絕不外傳任何業主圖說）。支援文字型空調／照明設備表 <strong>PDF</strong> 與 AutoCAD <strong>DXF</strong>，擷取後可逐筆對照原文確認再填入目前方案。
          </div>

          <label style={{ border: '1.5px dashed var(--color-border)', borderRadius: 8, padding: 16, textAlign: 'center', cursor: 'pointer', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 6 }}>
            <Upload size={22} />
            <strong>{busy ? '正在解析圖說文字…' : '點此選擇 PDF 或 DXF 圖說檔'}</strong>
            <span style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)' }}>若為 .dwg 檔，請先於 AutoCAD「另存為 DXF」或「列印為 PDF」</span>
            <input type="file" accept=".pdf,.dxf" style={{ display: 'none' }} onChange={(e) => { onFile(e.target.files?.[0]); e.target.value = ''; }} />
          </label>

          {err && <div className="status-danger" style={{ padding: 10, borderRadius: 6, background: 'var(--status-danger-bg)' }}>{err}</div>}

          {resp && (
            <>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12.5 }}>
                <span>檔案：<strong>{resp.filename}</strong>（共掃描 {resp.totalTextLines} 行文字，辨識出 <strong>{resp.candidates.length}</strong> 筆設備候選）</span>
                <div style={{ display: 'flex', gap: 6 }}>
                  <button type="button" style={{ fontSize: 11.5, padding: '2px 8px' }} onClick={() => setChecked(Object.fromEntries(resp.candidates.map((c) => [c.id, true])))}>全選</button>
                  <button type="button" style={{ fontSize: 11.5, padding: '2px 8px' }} onClick={() => setChecked({})}>清空</button>
                </div>
              </div>

              {resp.candidates.length === 0 ? (
                <div style={{ padding: 16, textAlign: 'center', color: 'var(--color-muted-foreground)', fontSize: 12.5 }}>
                  未偵測到標準設備規格字串（可能為掃描圖片型 PDF，建議改用「匯入 Excel」或手動貼上）。
                </div>
              ) : (
                <div className="table-wrap" style={{ maxHeight: 340, overflowY: 'auto' }}>
                  <table className="data-grid">
                    <thead>
                      <tr>
                        <th style={{ width: 42 }}>匯入</th>
                        <th style={{ width: 78 }}>頁碼/圖層</th>
                        <th style={{ width: 100 }}>目標表格</th>
                        <th style={{ width: 220 }}>解析數值預覽</th>
                        <th>圖說原文對照</th>
                      </tr>
                    </thead>
                    <tbody>
                      {resp.candidates.map((c) => (
                        <tr key={c.id}>
                          <td style={{ textAlign: 'center' }}><input type="checkbox" checked={!!checked[c.id]} onChange={(e) => setChecked((p) => ({ ...p, [c.id]: e.target.checked }))} /></td>
                          <td className="mono" style={{ fontSize: 11.5 }}>{c.location}</td>
                          <td><span className="pill" style={{ fontSize: 11 }}>{c.targetLabel}</span></td>
                          <td className="mono" style={{ fontSize: 11 }}>{Object.entries(c.fields).filter(([, v]) => v !== '' && v !== null).map(([k, v]) => `${k}=${v}`).join(' · ')}</td>
                          <td style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)' }}>{c.rawText}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                <button type="button" onClick={onClose}>取消</button>
                <button
                  type="button"
                  className="btn-primary"
                  disabled={pickedList.length === 0}
                  onClick={() => { onApplyCandidates(pickedList); onClose(); }}
                >
                  <Check size={14} /> 確認填入目前方案（{pickedList.length} 筆）
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
