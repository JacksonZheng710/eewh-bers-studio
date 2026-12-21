import React, { useState } from 'react';
import { FileSpreadsheet, Upload, X } from 'lucide-react';
import { applyExcelImport, fileToBase64, inspectExcelFile } from '../api';
import type { ExcelInspectResponse, Project, ScenarioComparison } from '../types';

interface ExcelImportModalProps {
  project: Project;
  scenarioId: string;
  onClose: () => void;
  onImported: (project: Project, comparisons: ScenarioComparison[], msg: string) => void;
}

const TARGET_FIELDS: Record<string, { key: string; label: string }[]> = {
  spaces: [
    { key: 'floor', label: '樓層' },
    { key: 'name', label: '空間名稱' },
    { key: 'areaM2', label: '面積 (m²)' },
    { key: 'count', label: '間數' },
    { key: 'designCoolingLoadKw', label: '設計冷負荷 (kW)' },
  ],
  chillers: [
    { key: 'tag', label: '主機編號' },
    { key: 'brandModel', label: '廠牌型號' },
    { key: 'chillerType', label: '主機型式' },
    { key: 'capacityUsrt', label: '冷凍噸 (USRT)' },
    { key: 'cop', label: 'COP' },
    { key: 'inputPowerKw', label: '輸入功率 (kW)' },
    { key: 'units', label: '台數' },
  ],
  fans: [
    { key: 'tag', label: '風機編號' },
    { key: 'airflowCmm', label: '風量 (CMM)' },
    { key: 'staticPressurePa', label: '靜壓 (Pa)' },
    { key: 'motorPowerKw', label: '設計功率 PFi (kW)' },
    { key: 'baselinePowerKw', label: '基準功率 PFci (kW)' },
    { key: 'units', label: '台數' },
  ],
  pumps: [
    { key: 'tag', label: '水泵編號' },
    { key: 'flowLpm', label: '流量 (LPM)' },
    { key: 'headM', label: '揚程 (m)' },
    { key: 'motorPowerKw', label: '設計功率 PPi (kW)' },
    { key: 'baselinePowerKw', label: '基準功率 PPci (kW)' },
    { key: 'units', label: '台數' },
  ],
  vrf: [
    { key: 'tag', label: '系統編號' },
    { key: 'brandModel', label: '廠牌型號' },
    { key: 'outdoorCapacityKw', label: '外機能力 (kW)' },
    { key: 'cspf', label: 'CSPF' },
    { key: 'servedAreaM2', label: '服務面積 (m²)' },
  ],
  individual: [
    { key: 'tag', label: '編號' },
    { key: 'brandModel', label: '廠牌型號' },
    { key: 'capacityKw', label: '能力 (kW)' },
    { key: 'cspf', label: 'CSPF' },
    { key: 'inputPowerKw', label: '用電功率 (kW)' },
    { key: 'efficiencyTier', label: '能效等級 (1-5)' },
    { key: 'units', label: '數量' },
    { key: 'servedAreaM2', label: '服務面積 (m²)' },
  ],
  lighting: [
    { key: 'spaceName', label: '空間名稱' },
    { key: 'fixtureModel', label: '燈具型號規格' },
    { key: 'wattsPerUnit', label: '單盞瓦數 (W)' },
    { key: 'quantity', label: '數量 (盞)' },
    { key: 'controlFactor', label: '控制係數 (0.5-1.0)' },
  ],
};

export const ExcelImportModal: React.FC<ExcelImportModalProps> = ({
  project,
  scenarioId,
  onClose,
  onImported,
}) => {
  const [contentBase64, setContentBase64] = useState<string>('');
  const [inspection, setInspection] = useState<ExcelInspectResponse | null>(null);
  const [sheetIdx, setSheetIdx] = useState(0);
  const [target, setTarget] = useState('spaces');
  const [columnMap, setColumnMap] = useState<Record<string, number>>({});
  const [mode, setMode] = useState<'append' | 'replace'>('append');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const selectedSheet = inspection?.sheets[sheetIdx] || null;

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    setBusy(true);
    try {
      const b64 = await fileToBase64(file);
      const res = await inspectExcelFile(file.name, b64);
      setContentBase64(b64);
      setInspection(res);
      setSheetIdx(0);
      if (res.sheets[0]) {
        setTarget(res.sheets[0].suggestedTarget);
        setColumnMap(res.sheets[0].suggestedMapping);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleSwitchSheet = (idx: number) => {
    setSheetIdx(idx);
    const s = inspection?.sheets[idx];
    if (s) {
      setTarget(s.suggestedTarget);
      setColumnMap(s.suggestedMapping);
    }
  };

  const handleApply = async () => {
    if (!selectedSheet || !contentBase64) return;
    setBusy(true);
    setError(null);
    try {
      const res = await applyExcelImport({
        project,
        scenarioId,
        contentBase64,
        sheetName: selectedSheet.sheetName,
        target,
        headerRow: selectedSheet.headerRow,
        columnMap,
        mode,
      });
      onImported(
        res.project,
        res.comparisons,
        `已從「${selectedSheet.sheetName}」成功匯入 ${res.summary.importedCount} 筆資料（略過 ${res.summary.skippedCount} 列小計／空列）。`,
      );
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const fields = TARGET_FIELDS[target] || [];

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="直接匯入 Excel 精靈">
      <div className="modal-card">
        <div className="modal-header">
          <h3 className="card-title">
            <FileSpreadsheet size={18} aria-hidden="true" />
            直接匯入 Excel（.xlsx）精靈
          </h3>
          <button type="button" className="btn-ghost" onClick={onClose} aria-label="關閉">
            <X size={16} />
          </button>
        </div>

        <div className="modal-body">
          <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, cursor: 'pointer', padding: '6px 12px', border: '1px solid var(--color-primary)', borderRadius: 6, color: 'var(--color-primary)', fontWeight: 600 }}>
              <Upload size={15} aria-hidden="true" />
              選擇 .xlsx 檔案
              <input type="file" accept=".xlsx,.xlsm" style={{ display: 'none' }} onChange={handleFileChange} />
            </label>
            {inspection && (
              <span style={{ fontSize: 12.5, color: 'var(--color-muted-foreground)' }}>
                已讀取：{inspection.filename}（共 {inspection.sheets.length} 張工作表）
              </span>
            )}
          </div>

          {error && <div className="badge-danger" role="alert" style={{ padding: '6px 10px', borderRadius: 6 }}>{error}</div>}

          {selectedSheet && (
            <>
              <div className="form-grid">
                <div className="field">
                  <label>1. 選擇工作表</label>
                  <select value={sheetIdx} onChange={(e) => handleSwitchSheet(Number(e.target.value))}>
                    {inspection?.sheets.map((s, idx) => (
                      <option key={s.sheetName} value={idx}>
                        {s.sheetName}（約 {s.rowCount} 列）
                      </option>
                    ))}
                  </select>
                </div>
                <div className="field">
                  <label>2. 匯入目標模組</label>
                  <select value={target} onChange={(e) => { setTarget(e.target.value); setColumnMap({}); }}>
                    <option value="spaces">02 樓層與空間面積</option>
                    <option value="chillers">03 空調 2.1 冰水主機</option>
                    <option value="fans">03 空調 2.2 送風機</option>
                    <option value="pumps">03 空調 2.3 水泵</option>
                    <option value="vrf">03 空調 VRF 多聯式</option>
                    <option value="individual">03 空調 個別／箱型</option>
                    <option value="lighting">04 照明燈具清單</option>
                  </select>
                </div>
                <div className="field">
                  <label>3. 寫入方式</label>
                  <select value={mode} onChange={(e) => setMode(e.target.value as 'append' | 'replace')}>
                    <option value="append">附加至目前清單（保留舊資料）</option>
                    <option value="replace">取代目前方案之該表資料</option>
                  </select>
                </div>
              </div>

              <div className="card" style={{ background: 'var(--color-muted)' }}>
                <div style={{ fontWeight: 600, marginBottom: 8, fontSize: 12.5 }}>欄位自動對應（可手動微調）</div>
                <div className="form-grid">
                  {fields.map((f) => (
                    <div className="field" key={f.key}>
                      <label>{f.label}</label>
                      <select
                        value={columnMap[f.key] ?? -1}
                        onChange={(e) => {
                          const v = Number(e.target.value);
                          setColumnMap((prev) => {
                            const next = { ...prev };
                            if (v < 0) delete next[f.key];
                            else next[f.key] = v;
                            return next;
                          });
                        }}
                      >
                        <option value={-1}>— 不對應 —</option>
                        {selectedSheet.headers.map((h, i) => (
                          <option key={i} value={i}>
                            欄 {i + 1}：{h}
                          </option>
                        ))}
                      </select>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <div style={{ fontWeight: 600, fontSize: 12.5, marginBottom: 6 }}>資料前幾列預覽</div>
                <div className="table-wrap" style={{ maxHeight: 200 }}>
                  <table className="data-grid">
                    <thead>
                      <tr>
                        {selectedSheet.headers.map((h, i) => (
                          <th key={i}>{h}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {selectedSheet.previewRows.map((row, ri) => (
                        <tr key={ri}>
                          {selectedSheet.headers.map((_, ci) => (
                            <td key={ci}>{row[ci] || ''}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>

        <div className="modal-footer">
          <button type="button" onClick={onClose}>取消</button>
          <button type="button" className="btn-primary" disabled={!selectedSheet || busy} onClick={handleApply}>
            {busy ? '處理中…' : '確認匯入並重算'}
          </button>
        </div>
      </div>
    </div>
  );
};
