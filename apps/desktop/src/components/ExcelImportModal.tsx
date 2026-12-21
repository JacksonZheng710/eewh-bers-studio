import React, { useState } from 'react';
import { FileSpreadsheet, Upload, X } from 'lucide-react';
import { applyExcelImport, fileToBase64, inspectExcelFile } from '../api';
import type { ExcelInspectResponse, Project, ScenarioComparison } from '../types';

const TARGET_FIELDS: Record<string, [string, string][]> = {
  spaces: [['floor', '樓層'], ['name', '空間名稱'], ['areaM2', '面積(m²)'], ['count', '間數'], ['designCoolingLoadKw', '冷負荷(kW)']],
  chillers: [['tag', '編號'], ['brandModel', '廠牌型號'], ['chillerType', '型式'], ['capacityUsrt', '冷凍噸(USRT)'], ['cop', 'COP'], ['inputPowerKw', '功率(kW)'], ['units', '台數']],
  fans: [['tag', '編號'], ['airflowCmm', '風量(CMM)'], ['staticPressurePa', '靜壓(Pa)'], ['motorPowerKw', 'PFi(kW)'], ['baselinePowerKw', 'PFci(kW)'], ['units', '台數']],
  pumps: [['tag', '編號'], ['flowLpm', '流量(LPM)'], ['headM', '揚程(m)'], ['motorPowerKw', 'PPi(kW)'], ['baselinePowerKw', 'PPci(kW)'], ['units', '台數']],
  vrf: [['tag', '編號'], ['brandModel', '廠牌型號'], ['outdoorCapacityKw', '外機(kW)'], ['cspf', 'CSPF'], ['servedAreaM2', '面積(m²)']],
  individual: [['tag', '編號'], ['brandModel', '廠牌型號'], ['capacityKw', '能力(kW)'], ['cspf', 'CSPF'], ['inputPowerKw', '功率(kW)'], ['efficiencyTier', '能效(1-5)'], ['units', '台數'], ['servedAreaM2', '面積(m²)']],
  lighting: [['spaceName', '空間名稱'], ['fixtureModel', '燈具型號'], ['wattsPerUnit', '單盞瓦數(W)'], ['quantity', '數量'], ['controlFactor', '控制係數']],
};

export const ExcelImportModal: React.FC<{
  project: Project; scenarioId: string; onClose: () => void;
  onImported: (p: Project, comps: ScenarioComparison[], msg: string) => void;
}> = ({ project, scenarioId, onClose, onImported }) => {
  const [b64, setB64] = useState('');
  const [info, setInfo] = useState<ExcelInspectResponse | null>(null);
  const [idx, setIdx] = useState(0);
  const [target, setTarget] = useState('spaces');
  const [colMap, setColMap] = useState<Record<string, number>>({});
  const [mode, setMode] = useState<'append' | 'replace'>('append');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sheet = info?.sheets[idx] || null;

  const onFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null); setBusy(true);
    try {
      const encoded = await fileToBase64(file);
      const res = await inspectExcelFile(file.name, encoded);
      setB64(encoded); setInfo(res); setIdx(0);
      if (res.sheets[0]) { setTarget(res.sheets[0].suggestedTarget); setColMap(res.sheets[0].suggestedMapping); }
    } catch (err) { setError(err instanceof Error ? err.message : String(err)); }
    finally { setBusy(false); }
  };

  const apply = async () => {
    if (!sheet || !b64) return;
    setBusy(true); setError(null);
    try {
      const res = await applyExcelImport({ project, scenarioId, contentBase64: b64, sheetName: sheet.sheetName, target, headerRow: sheet.headerRow, columnMap: colMap, mode });
      onImported(res.project, res.comparisons, `已從「${sheet.sheetName}」匯入 ${res.summary.importedCount} 筆（略過 ${res.summary.skippedCount} 列）。`);
      onClose();
    } catch (err) { setError(err instanceof Error ? err.message : String(err)); }
    finally { setBusy(false); }
  };

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="直接匯入 Excel">
      <div className="modal-card">
        <div className="modal-header">
          <h3 className="card-title"><FileSpreadsheet size={18} />直接匯入 Excel（.xlsx）精靈</h3>
          <button type="button" className="btn-ghost" onClick={onClose} aria-label="關閉"><X size={16} /></button>
        </div>
        <div className="modal-body">
          <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, cursor: 'pointer', padding: '6px 12px', border: '1px solid var(--color-primary)', borderRadius: 6, color: 'var(--color-primary)', fontWeight: 600 }}>
              <Upload size={15} />選擇 .xlsx 檔案
              <input type="file" accept=".xlsx,.xlsm" style={{ display: 'none' }} onChange={onFile} />
            </label>
            {info && <span style={{ fontSize: 12.5, color: 'var(--color-muted-foreground)' }}>{info.filename}（{info.sheets.length} 張表）</span>}
          </div>
          {error && <div className="badge-danger" role="alert">{error}</div>}
          {sheet && (
            <>
              <div className="form-grid">
                <div className="field">
                  <label>1. 工作表</label>
                  <select value={idx} onChange={(e) => { const n = Number(e.target.value); setIdx(n); const s = info?.sheets[n]; if (s) { setTarget(s.suggestedTarget); setColMap(s.suggestedMapping); } }}>
                    {info?.sheets.map((s, i) => <option key={s.sheetName} value={i}>{s.sheetName}（約 {s.rowCount} 列）</option>)}
                  </select>
                </div>
                <div className="field">
                  <label>2. 目標模組</label>
                  <select value={target} onChange={(e) => { setTarget(e.target.value); setColMap({}); }}>
                    <option value="spaces">02 空間面積</option><option value="chillers">03 2.1 冰水主機</option><option value="fans">03 2.2 送風機</option>
                    <option value="pumps">03 2.3 水泵</option><option value="vrf">03 VRF</option><option value="individual">03 個別／箱型</option><option value="lighting">04 照明燈具</option>
                  </select>
                </div>
                <div className="field">
                  <label>3. 寫入方式</label>
                  <select value={mode} onChange={(e) => setMode(e.target.value as 'append' | 'replace')}>
                    <option value="append">附加至現有清單</option><option value="replace">取代該表資料</option>
                  </select>
                </div>
              </div>
              <div className="card" style={{ background: 'var(--color-muted)' }}>
                <div className="form-grid">
                  {(TARGET_FIELDS[target] || []).map(([k, lbl]) => (
                    <div className="field" key={k}>
                      <label>{lbl}</label>
                      <select value={colMap[k] ?? -1} onChange={(e) => { const v = Number(e.target.value); setColMap((p) => { const nx = { ...p }; if (v < 0) delete nx[k]; else nx[k] = v; return nx; }); }}>
                        <option value={-1}>— 不對應 —</option>
                        {sheet.headers.map((h, i) => <option key={i} value={i}>欄 {i + 1}：{h}</option>)}
                      </select>
                    </div>
                  ))}
                </div>
              </div>
              <div className="table-wrap" style={{ maxHeight: 190 }}>
                <table className="data-grid">
                  <thead><tr>{sheet.headers.map((h, i) => <th key={i}>{h}</th>)}</tr></thead>
                  <tbody>{sheet.previewRows.map((r, ri) => <tr key={ri}>{sheet.headers.map((_, ci) => <td key={ci}>{r[ci] || ''}</td>)}</tr>)}</tbody>
                </table>
              </div>
            </>
          )}
        </div>
        <div className="modal-footer">
          <button type="button" onClick={onClose}>取消</button>
          <button type="button" className="btn-primary" disabled={!sheet || busy} onClick={apply}>{busy ? '處理中…' : '確認匯入並重算'}</button>
        </div>
      </div>
    </div>
  );
};
