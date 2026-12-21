import React from 'react';
import { ClipboardPaste, Copy, Inbox, Plus, Trash2 } from 'lucide-react';

export interface ColumnDef<T> {
  key: keyof T | string;
  label: string;
  type: 'text' | 'number' | 'select' | 'checkbox' | 'computed';
  width?: number;
  step?: string;
  min?: number;
  max?: number;
  placeholder?: string;
  options?: { value: string | number; label: string }[];
  render?: (row: T) => React.ReactNode;
  onPatch?: (row: T, value: unknown) => Partial<T>;
  cellTone?: (row: T) => 'warn' | 'danger' | undefined;
}

interface SchemaGridProps<T extends { id: string }> {
  title?: string;
  rows: T[];
  columns: ColumnDef<T>[];
  selectedId?: string;
  addLabel?: string;
  pasteHint?: string;
  extraToolbar?: React.ReactNode;
  onSelectRow?: (row: T) => void;
  onUpdateRow: (id: string, patch: Partial<T>) => void;
  onAddRow?: () => void;
  onDuplicateRow?: (id: string) => void;
  onDeleteRow?: (id: string) => void;
  onPasteRows?: (colsList: string[][]) => void;
  rowAction?: (row: T) => React.ReactNode;
}

export function SchemaGrid<T extends { id: string }>({
  title, rows, columns, selectedId, addLabel, pasteHint, extraToolbar,
  onSelectRow, onUpdateRow, onAddRow, onDuplicateRow, onDeleteRow, onPasteRows, rowAction,
}: SchemaGridProps<T>) {
  const handlePaste = (e: React.ClipboardEvent<HTMLDivElement>) => {
    if (!onPasteRows) return;
    const txt = e.clipboardData.getData('text/plain');
    if (!txt.includes('\t') && !txt.includes('\n')) return;
    e.preventDefault();
    const parsed = txt.split(/\r?\n/).map((l) => l.trim()).filter(Boolean).map((l) => l.split('\t'));
    if (parsed.length) onPasteRows(parsed);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }} onPaste={handlePaste}>
      {(title || onAddRow || pasteHint || extraToolbar) && (
        <div className="card-header">
          {title ? <h2 className="card-title">{title}</h2> : <span />}
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            {pasteHint && <span className="paste-hint"><ClipboardPaste size={13} /> {pasteHint}</span>}
            {extraToolbar}
            {onAddRow && (
              <button type="button" className="btn-primary" onClick={onAddRow}>
                <Plus size={14} /> {addLabel || '新增'}
              </button>
            )}
          </div>
        </div>
      )}
      <div className="table-wrap">
        <table className="data-grid">
          <thead>
            <tr>
              {columns.map((c) => (
                <th key={String(c.key)} className={c.type === 'number' || c.type === 'computed' ? 'num' : undefined} style={c.width ? { width: c.width } : undefined}>
                  {c.label}
                </th>
              ))}
              {(onDeleteRow || onDuplicateRow || rowAction) && <th style={{ width: rowAction ? 124 : onDuplicateRow ? 74 : 42 }} />}
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr>
                <td colSpan={columns.length + ((onDeleteRow || onDuplicateRow || rowAction) ? 1 : 0)} style={{ padding: 0, borderBottom: 'none' }}>
                  <div className="grid-empty">
                    <Inbox size={26} style={{ opacity: 0.45 }} />
                    <div className="grid-empty-title">目前尚無資料列</div>
                    <div style={{ fontSize: 12 }}>{pasteHint || '可點擊右上角新增，或從 Excel 複製表格後直接按 Ctrl+V 貼上'}</div>
                    {onAddRow && (
                      <button type="button" className="btn-primary" style={{ marginTop: 4 }} onClick={onAddRow}>
                        <Plus size={14} /> {addLabel || '新增第一筆'}
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            ) : rows.map((row) => (
              <tr key={row.id} className={selectedId === row.id ? 'selected' : ''} onClick={() => onSelectRow?.(row)}>
                {columns.map((c) => {
                  const val = (row as Record<string, unknown>)[String(c.key)];
                  const tone = c.cellTone?.(row);
                  const toneCls = tone === 'danger' ? 'cell-danger' : tone === 'warn' ? 'cell-warn' : '';
                  const patch = (v: unknown) => onUpdateRow(row.id, c.onPatch ? c.onPatch(row, v) : ({ [c.key]: v } as Partial<T>));
                  if (c.type === 'computed') return <td key={String(c.key)} className={`num ${toneCls}`}>{c.render ? c.render(row) : String(val ?? '')}</td>;
                  if (c.type === 'checkbox') {
                    return (
                      <td key={String(c.key)} className={toneCls} style={{ textAlign: 'center' }}>
                        <input type="checkbox" checked={Boolean(val)} onChange={(e) => patch(e.target.checked)} />
                      </td>
                    );
                  }
                  if (c.type === 'select') {
                    return (
                      <td key={String(c.key)} className={toneCls}>
                        <select value={String(val ?? '')} onChange={(e) => patch(typeof val === 'number' ? Number(e.target.value) : e.target.value)}>
                          {c.options?.map((o) => <option key={String(o.value)} value={String(o.value)}>{o.label}</option>)}
                        </select>
                      </td>
                    );
                  }
                  if (c.type === 'number') {
                    return (
                      <td key={String(c.key)} className={`num ${toneCls}`}>
                        <input
                          type="number"
                          className="num"
                          step={c.step || 'any'}
                          min={c.min}
                          max={c.max}
                          placeholder={c.placeholder}
                          value={val === null || val === undefined ? '' : Number(val)}
                          onChange={(e) => {
                            const raw = e.target.value;
                            if (c.placeholder && raw === '') return patch(null);
                            const n = parseFloat(raw);
                            patch(Number.isNaN(n) ? 0 : (c.min !== undefined ? Math.max(c.min, n) : n));
                          }}
                        />
                      </td>
                    );
                  }
                  return (
                    <td key={String(c.key)} className={toneCls}>
                      <input type="text" placeholder={c.placeholder} value={String(val ?? '')} onChange={(e) => patch(e.target.value)} />
                    </td>
                  );
                })}
                {(onDeleteRow || onDuplicateRow || rowAction) && (
                  <td>
                    <div style={{ display: 'inline-flex', gap: 4, alignItems: 'center' }}>
                      {onDuplicateRow && (
                        <button type="button" className="btn-ghost" style={{ padding: '4px 6px' }} title="複製此列" aria-label="複製此列" onClick={(e) => { e.stopPropagation(); onDuplicateRow(row.id); }}>
                          <Copy size={13} />
                        </button>
                      )}
                      {rowAction ? rowAction(row) : onDeleteRow ? (
                        <button type="button" className="btn-danger" aria-label="刪除列" onClick={(e) => { e.stopPropagation(); onDeleteRow(row.id); }}>
                          <Trash2 size={14} />
                        </button>
                      ) : null}
                    </div>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
