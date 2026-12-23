import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle, AlertTriangle, BookOpen, Calculator, CheckCircle2, ChevronDown, ChevronRight,
  ClipboardCheck, Copy, Download, FileSearch, FileSpreadsheet, FileText, FolderInput, Plus,
  RefreshCw, Settings2, Sparkles, Trash2, X,
} from 'lucide-react';
import {
  checkSuiteExportBlanks, computeSuiteMethod, downloadSuiteDocx, downloadSuiteReviewXlsx,
  downloadSuiteXlsx, fetchSuiteMethods, fetchSuiteSources, fileToBase64, parseSuiteAssessment,
  parseSuiteDrawing, reuseSuiteInputs,
} from '../api';
import type {
  Project, SuiteAssessmentParseResult, SuiteComputeResult, SuiteFieldSpec,
  SuiteMethodSpec, SuiteMethodsPayload, SuiteProjectState, SuiteSourcesPayload,
} from '../types';

const AI_CFG_KEY = 'eewh_suite_ai_cfg_v1';

function isFieldVisible(f: SuiteFieldSpec, values: Record<string, unknown>): boolean {
  if (!f.show || !f.show.length) return true;
  return f.show.every(([k, allowed]) => allowed.includes(values[k]));
}

function stripTags(s: string): string {
  return String(s || '').replace(/<[^>]+>/g, '');
}

function makeDefaultRow(cols: SuiteFieldSpec[], rowLabel?: string): Record<string, unknown> {
  const row: Record<string, unknown> = {};
  for (const c of cols) {
    if (c.kind === 'choice' && c.options?.length) row[c.key] = (c.default as string) || c.options[0];
    else if (c.kind === 'bool') row[c.key] = Boolean(c.default);
    else if (c.kind === 'text') row[c.key] = rowLabel && (c.key === 'no' || c.key === 'label' || c.key === 'period') ? rowLabel : String(c.default ?? '');
    else row[c.key] = c.optional ? null : (c.default ?? 0);
  }
  return row;
}

export const SuiteWorkbench: React.FC<{
  project: Project;
  selectedEdition?: string;
  onChangeSuiteState: (updater: (prev: SuiteProjectState) => SuiteProjectState) => void;
  onNotify: (msg: string) => void;
}> = ({ project, selectedEdition, onChangeSuiteState, onNotify }) => {
  const [payload, setPayload] = useState<SuiteMethodsPayload | null>(null);
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [edition, setEdition] = useState<string>('');
  const [btype, setBtype] = useState<string>('');
  const [activeMid, setActiveMid] = useState<string>(project.suiteState?.activeMid || '');
  const [prevMid, setPrevMid] = useState<string | null>(null);
  const [collapsedGroups, setCollapsedGroups] = useState<Record<string, boolean>>({});
  const [result, setResult] = useState<SuiteComputeResult | null>(null);
  const [busy, setBusy] = useState(false);

  const valuesByMid = project.suiteState?.valuesByMid || {};
  const declaredByMid = project.suiteState?.declaredByMid || {};
  const projInfo: Record<string, string> = useMemo(() => ({
    案名: project.meta.projectName || '',
    地址: project.meta.address || '',
    起造人: project.meta.applicant || '',
    申請人: project.meta.applicant || '',
    '設計／申請單位': project.meta.assessor || '',
    所屬行政區: project.meta.city || '',
    地號: project.meta.landLotNo || '',
    建築物門牌: project.meta.doorplateNo || '',
    建築物概要: project.meta.buildingSummary || '',
    建築執照字號: project.meta.buildingPermitNo || '',
    使用執照字號: project.meta.usagePermitNo || '',
    申請標號: project.meta.applicationNo || '',
    ...(project.suiteState?.projectInfo || {}),
  }), [project.meta, project.suiteState?.projectInfo]);

  const setValuesByMid = (fn: (prev: Record<string, Record<string, unknown>>) => Record<string, Record<string, unknown>>) =>
    onChangeSuiteState((st) => ({ ...st, valuesByMid: fn(st.valuesByMid || {}) }));

  const setDeclaredByMid = (fn: (prev: Record<string, Record<string, string>>) => Record<string, Record<string, string>>) =>
    onChangeSuiteState((st) => ({ ...st, declaredByMid: fn(st.declaredByMid || {}) }));

  const setProjInfo = (fn: (prev: Record<string, string>) => Record<string, string>) =>
    onChangeSuiteState((st) => ({ ...st, projectInfo: fn(st.projectInfo || {}) }));

  // Modals
  const [showProjModal, setShowProjModal] = useState(false);
  const [showSourcesModal, setShowSourcesModal] = useState(false);
  const [sourcesData, setSourcesData] = useState<SuiteSourcesPayload | null>(null);
  const [sourcesTab, setSourcesTab] = useState<'method' | 'typos'>('method');
  const [showReviewPanel, setShowReviewPanel] = useState(false);
  const [assessResult, setAssessResult] = useState<SuiteAssessmentParseResult | null>(null);
  const [showAiModal, setShowAiModal] = useState(false);
  const [aiCfg, setAiCfg] = useState<{ enabled: boolean; url: string; key: string; model: string }>(() => {
    try {
      const raw = localStorage.getItem(AI_CFG_KEY);
      if (raw) return JSON.parse(raw);
    } catch { /* ignore */ }
    return { enabled: false, url: 'https://140.128.84.103', key: '', model: '' };
  });
  const [blankCheckModal, setBlankCheckModal] = useState<{ templateKey: string | null; templateName: string; missing: { key: string; label: string; hint: string }[] } | null>(null);

  useEffect(() => {
    fetchSuiteMethods()
      .then((data) => {
        setPayload(data);
        if (data.aiDefaultUrl) {
          setAiCfg((prev) => prev.url ? prev : { ...prev, url: data.aiDefaultUrl });
        }
        const matchedTab = selectedEdition
          ? data.editionTabs.find((t) => t.edition === selectedEdition || t.short === selectedEdition)
          : null;
        const firstTab = matchedTab || data.editionTabs[1] || data.editionTabs[0];
        if (firstTab) {
          setEdition(firstTab.edition);
          const savedMid = project.suiteState?.activeMid;
          const savedM = savedMid ? data.methods.find((m) => m.mid === savedMid && m.edition === firstTab.edition) : null;
          if (savedM) {
            setBtype(savedM.btype);
            setActiveMid(savedM.mid);
          } else {
            const firstBt = firstTab.btypes[0] || '';
            setBtype(firstBt);
            const firstM = data.methods.find((m) => m.edition === firstTab.edition && m.btype === firstBt) || data.methods[0];
            if (firstM) setActiveMid(firstM.mid);
          }
        }
      })
      .catch((e) => setLoadErr(e instanceof Error ? e.message : String(e)));
  }, []);

  // Sync whenever parent switches edition from the unified EEWH / BERS sub-bar
  useEffect(() => {
    if (!payload || !selectedEdition) return;
    const matchedTab = payload.editionTabs.find((t) => t.edition === selectedEdition || t.short === selectedEdition);
    if (!matchedTab || matchedTab.edition === edition) return;
    setEdition(matchedTab.edition);
    const firstBt = matchedTab.btypes[0] || '';
    setBtype(firstBt);
    const firstM = payload.methods.find((m) => m.edition === matchedTab.edition && m.btype === firstBt);
    if (firstM) {
      setPrevMid(activeMid || null);
      setActiveMid(firstM.mid);
      setResult(null);
    }
  }, [payload, selectedEdition]);

  const activeMethod: SuiteMethodSpec | null = useMemo(
    () => payload?.methods.find((m) => m.mid === activeMid) || null,
    [payload, activeMid],
  );

  const curValues: Record<string, unknown> = useMemo(() => {
    if (!activeMethod) return {};
    return { ...activeMethod.defaults, ...(valuesByMid[activeMethod.mid] || {}) };
  }, [activeMethod, valuesByMid]);

  const curDeclared: Record<string, string> = useMemo(
    () => (activeMethod ? declaredByMid[activeMethod.mid] || {} : {}),
    [activeMethod, declaredByMid],
  );

  const selectMethod = (nextMid: string) => {
    if (nextMid === activeMid) return;
    setPrevMid(activeMid || null);
    setActiveMid(nextMid);
    setResult(null);
    onChangeSuiteState((st) => ({ ...st, activeMid: nextMid }));
  };

  // Auto-recompute debounced whenever method / values / declared change
  useEffect(() => {
    if (!activeMethod) return;
    let alive = true;
    const t = window.setTimeout(() => {
      computeSuiteMethod(activeMethod.mid, curValues, curDeclared)
        .then((r) => { if (alive) setResult(r); })
        .catch(() => { /* ignore transient */ });
    }, 180);
    return () => { alive = false; window.clearTimeout(t); };
  }, [activeMethod, curValues, curDeclared]);

  const updateVal = (key: string, val: unknown) => {
    if (!activeMethod) return;
    setValuesByMid((prev) => ({
      ...prev,
      [activeMethod.mid]: { ...activeMethod.defaults, ...(prev[activeMethod.mid] || {}), [key]: val },
    }));
  };

  const handleReuseFromPrev = async () => {
    if (!activeMethod || !prevMid) return;
    const srcVals = valuesByMid[prevMid];
    if (!srcVals) { onNotify('上一個方法尚未修改過數值。'); return; }
    try {
      const r = await reuseSuiteInputs(prevMid, srcVals, activeMethod.mid);
      if (!r.reusedCount) { onNotify('兩個方法之間沒有可直接沿用的相容欄位。'); return; }
      setValuesByMid((prev) => ({
        ...prev,
        [activeMethod.mid]: { ...activeMethod.defaults, ...(prev[activeMethod.mid] || {}), ...r.values },
      }));
      onNotify(`已從前一個評估方法自動沿用 ${r.reusedCount} 項相容輸入！`);
    } catch (e) {
      onNotify(e instanceof Error ? e.message : String(e));
    }
  };

  const handleOpenSources = async () => {
    if (!activeMethod) return;
    try {
      const s = await fetchSuiteSources(activeMethod.mid);
      setSourcesData(s);
      setShowSourcesModal(true);
    } catch (e) {
      onNotify(e instanceof Error ? e.message : String(e));
    }
  };

  const handleImportAssessment = async (file: File | null) => {
    if (!file || !payload) return;
    setBusy(true);
    try {
      const b64 = await fileToBase64(file);
      const parsed = await parseSuiteAssessment(file.name, b64);
      setAssessResult(parsed);
      setShowReviewPanel(true);

      // Fill project info from parsed items
      const nextProj: Record<string, string> = {};
      const nextDeclared: Record<string, string> = {};
      const nextFields: Record<string, unknown> = {};
      for (const it of parsed.items) {
        if (it.kind === 'project' && it.value) nextProj[it.key] = it.value;
        else if (it.kind === 'declared' && it.value) nextDeclared[it.label] = it.value;
        else if (it.kind === 'field' && it.value) {
          const n = parseFloat(it.value.replace(/,/g, ''));
          nextFields[it.key] = Number.isNaN(n) ? it.value : n;
        }
      }
      if (Object.keys(nextProj).length) setProjInfo((p) => ({ ...p, ...nextProj }));

      const targetMid = parsed.detectedMid && payload.methods.some((m) => m.mid === parsed.detectedMid)
        ? parsed.detectedMid
        : activeMid;
      if (targetMid && targetMid !== activeMid) {
        const tm = payload.methods.find((m) => m.mid === targetMid);
        if (tm) {
          setEdition(tm.edition);
          setBtype(tm.btype);
          selectMethod(tm.mid);
        }
      }
      if (targetMid) {
        if (Object.keys(nextDeclared).length) {
          setDeclaredByMid((p) => ({ ...p, [targetMid]: { ...(p[targetMid] || {}), ...nextDeclared } }));
        }
        if (Object.keys(nextFields).length) {
          const tm = payload.methods.find((m) => m.mid === targetMid);
          setValuesByMid((p) => ({ ...p, [targetMid]: { ...(tm?.defaults || {}), ...(p[targetMid] || {}), ...nextFields } }));
        }
      }
      onNotify(`已解析申請者評定書「${file.name}」（共 ${parsed.items.length} 筆欄位、${parsed.tableCount} 張設備表）！`);
    } catch (e) {
      onNotify(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const handleImportDrawing = async (file: File | null) => {
    if (!file || !activeMethod) return;
    setBusy(true);
    try {
      const b64 = await fileToBase64(file);
      const res = await parseSuiteDrawing({
        filename: file.name,
        contentBase64: b64,
        aiEnabled: aiCfg.enabled,
        aiUrl: aiCfg.url,
        aiKey: aiCfg.key,
        aiModel: aiCfg.model,
      });
      let applied = 0;
      const updates: Record<string, unknown> = {};
      for (const tb of res.tables || []) {
        const matchingField = activeMethod.fields.find(
          (f) => f.kind === 'table' && (f.key === tb.category || f.key.endsWith(tb.category)),
        );
        if (matchingField && tb.rows?.length) {
          const existing = (curValues[matchingField.key] as Record<string, unknown>[]) || [];
          updates[matchingField.key] = [...existing, ...tb.rows];
          applied += tb.rows.length;
        }
      }
      if (applied > 0) {
        setValuesByMid((prev) => ({
          ...prev,
          [activeMethod.mid]: { ...activeMethod.defaults, ...(prev[activeMethod.mid] || {}), ...updates },
        }));
      }
      onNotify(
        applied > 0
          ? `已從「${file.name}」擷取並帶入 ${applied} 列設備資料！`
          : `已掃描「${file.name}」：${res.notes?.[0] || '未找到可直接對應目前方法之設備表（可開啟 AI 視覺補讀或改用文字層 DXF/Excel）。'}`,
      );
    } catch (e) {
      onNotify(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const handleExportDocx = async (templateKey?: string | null, skipCheck = false) => {
    if (!activeMethod) return;
    setBusy(true);
    try {
      if (!skipCheck) {
        const chk = await checkSuiteExportBlanks(activeMethod.mid, curValues, projInfo, templateKey);
        if (chk.missing.length > 0) {
          setBlankCheckModal({ templateKey: templateKey || chk.templateKey, templateName: chk.templateName, missing: chk.missing });
          setBusy(false);
          return;
        }
      }
      await downloadSuiteDocx(activeMethod.mid, curValues, projInfo, templateKey, templateKey || result?.templateKey || '評定書');
      onNotify(`已匯出官方原版 Word（中英標楷體／Times New Roman 自動分字型）：${templateKey || result?.templateName || '評定書'}！`);
    } catch (e) {
      onNotify(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const handleExportXlsx = async () => {
    if (!activeMethod) return;
    setBusy(true);
    try {
      await downloadSuiteXlsx(activeMethod.mid, curValues, projInfo);
      onNotify('已匯出與官方評定書同版面之 Excel 計算表（.xlsx）！');
    } catch (e) {
      onNotify(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const handleExportReview = async () => {
    if (!activeMethod) return;
    setBusy(true);
    try {
      await downloadSuiteReviewXlsx(activeMethod.mid, curValues, curDeclared, projInfo);
      onNotify('已匯出審查意見表（.xlsx）！');
    } catch (e) {
      onNotify(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  if (loadErr) return <div className="card" style={{ padding: 24 }}><p className="status-danger">無法載入全年代法規套組：{loadErr}</p></div>;
  if (!payload || !activeMethod) return <div className="card" style={{ padding: 24 }}>正在載入 9 大年代 47 種評估方法…</div>;

  const currentTab = payload.editionTabs.find((t) => t.edition === edition) || payload.editionTabs[0];
  const methodsInBtype = payload.methods.filter((m) => m.edition === edition && m.btype === btype);

  // Group fields into cards separated by `header` fields
  const groups: { header: SuiteFieldSpec | null; fields: SuiteFieldSpec[] }[] = [];
  for (const f of activeMethod.fields) {
    if (f.kind === 'header') {
      groups.push({ header: f, fields: [] });
    } else {
      if (!groups.length) groups.push({ header: null, fields: [] });
      groups[groups.length - 1].fields.push(f);
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12, flex: 1, minHeight: 0 }}>
      {/* Method toolbar bar (edition tabs shown only when standalone, otherwise controlled by unified parent bar) */}
      <div className="card" style={{ padding: '10px 14px', display: 'flex', flexDirection: 'column', gap: 10 }}>
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between' }}>
          {!selectedEdition ? (
            <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
              {payload.editionTabs.map((t) => (
                <button
                  key={t.edition}
                  type="button"
                  className={`subtab-btn ${edition === t.edition ? 'active' : ''}`}
                  style={{ padding: '5px 10px', fontSize: 12.5 }}
                  onClick={() => {
                    setEdition(t.edition);
                    const bt = t.btypes[0] || '';
                    setBtype(bt);
                    const m = payload.methods.find((x) => x.edition === t.edition && x.btype === bt);
                    if (m) selectMethod(m.mid);
                  }}
                >
                  {t.short}
                </button>
              ))}
            </div>
          ) : (
            <div style={{ fontSize: 13.5, fontWeight: 700, color: 'var(--color-primary)' }}>
              {edition}
            </div>
          )}
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
            {prevMid && (
              <button type="button" onClick={handleReuseFromPrev} title="自動沿用上一個方法已填寫的相容輸入" style={{ fontSize: 12 }}>
                <RefreshCw size={13} />帶入前法輸入
              </button>
            )}
            <label style={{ fontSize: 12, padding: '4px 9px', border: '1px solid var(--color-border)', borderRadius: 6, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 4, background: 'var(--color-surface)' }} title="讀取申請者評定書 PDF / Word，自動偵測評估方法與宣告數值進入審查比對">
              <FolderInput size={13} />讀評定書(審查)
              <input type="file" accept=".pdf,.docx" style={{ display: 'none' }} onChange={(e) => { handleImportAssessment(e.target.files?.[0] || null); e.target.value = ''; }} />
            </label>
            <label style={{ fontSize: 12, padding: '4px 9px', border: '1px solid var(--color-border)', borderRadius: 6, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 4, background: 'var(--color-surface)' }} title="讀取空調／照明圖說（PDF / DXF / DWG / Excel）自動擷取設備表">
              <FileSearch size={13} />讀圖說設備表
              <input type="file" accept=".pdf,.dxf,.dwg,.xlsx,.xlsm,.xls" style={{ display: 'none' }} onChange={(e) => { handleImportDrawing(e.target.files?.[0] || null); e.target.value = ''; }} />
            </label>
            <button type="button" onClick={() => setShowAiModal(true)} title="設定 AI 視覺補讀伺服器（預設校內伺服器 140.128.84.103，附自簽根憑證）" style={{ fontSize: 12, borderColor: aiCfg.enabled ? 'var(--color-primary)' : undefined }}>
              <Sparkles size={13} />AI 補讀{aiCfg.enabled ? '已開' : ''}
            </button>
            <button type="button" onClick={handleOpenSources} style={{ fontSize: 12 }} title="檢視官方手冊公式、係數、頁碼出處與 18 處官方格式勘誤">
              <BookOpen size={13} />條文出處／勘誤
            </button>
            <button type="button" onClick={() => setShowProjModal(true)} style={{ fontSize: 12 }} title="填寫評定書申請人、設計人、建築概要等欄位">
              <Settings2 size={13} />評定書資料
            </button>
            <button type="button" onClick={() => setShowReviewPanel((v) => !v)} className={showReviewPanel ? 'btn-primary' : ''} style={{ fontSize: 12 }}>
              <ClipboardCheck size={13} />審查比對
            </button>
          </div>
        </div>

        {/* Building type + method selector */}
        <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap', borderTop: '1px solid var(--color-border)', paddingTop: 8 }}>
          <div style={{ display: 'flex', gap: 4, alignItems: 'center', flexWrap: 'wrap' }}>
            <span style={{ fontSize: 12, color: 'var(--color-muted-foreground)', fontWeight: 600 }}>類別：</span>
            {(currentTab?.btypes || []).map((bt) => (
              <button
                key={bt}
                type="button"
                onClick={() => {
                  setBtype(bt);
                  const m = payload.methods.find((x) => x.edition === edition && x.btype === bt);
                  if (m) selectMethod(m.mid);
                }}
                style={{
                  fontSize: 12, padding: '3px 9px', borderRadius: 6,
                  background: btype === bt ? 'var(--color-primary)' : 'var(--surface-elevated)',
                  color: btype === bt ? '#fff' : 'var(--color-foreground)',
                  border: '1px solid var(--color-border)',
                }}
              >
                {bt}
              </button>
            ))}
          </div>
          <div style={{ display: 'flex', gap: 6, alignItems: 'center', flex: 1, minWidth: 260 }}>
            <span style={{ fontSize: 12, color: 'var(--color-muted-foreground)', fontWeight: 600 }}>評估方法：</span>
            <select
              value={activeMethod.mid}
              onChange={(e) => selectMethod(e.target.value)}
              style={{ flex: 1, maxWidth: 460, fontSize: 13, fontWeight: 600 }}
            >
              {methodsInBtype.map((m) => <option key={m.mid} value={m.mid}>{m.name}</option>)}
            </select>
          </div>
        </div>
        {activeMethod.desc && (
          <div style={{ fontSize: 12, color: 'var(--color-muted-foreground)' }}>{activeMethod.desc}</div>
        )}
      </div>

      {/* Main split: Left dynamic form | Right live report + export */}
      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(440px, 1.35fr) minmax(360px, 1fr)', gap: 14, alignItems: 'start' }}>
        {/* Left: Dynamic form cards */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          {groups.map((grp, gi) => {
            if (grp.header && !isFieldVisible(grp.header, curValues)) return null;
            const visibleFields = grp.fields.filter((f) => isFieldVisible(f, curValues));
            if (!visibleFields.length) return null;
            const gKey = `${activeMethod.mid}:${grp.header?.key || gi}`;
            const isFolded = collapsedGroups[gKey] ?? Boolean(grp.header?.fold);
            const hasTable = visibleFields.some((f) => f.kind === 'table');

            return (
              <div key={gKey} className="card" style={{ padding: '12px 14px' }}>
                {grp.header && (
                  <div
                    onClick={() => setCollapsedGroups((p) => ({ ...p, [gKey]: !isFolded }))}
                    style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', cursor: 'pointer', marginBottom: isFolded ? 0 : 8 }}
                    title={grp.header.tip || undefined}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700, fontSize: 13.5, color: 'var(--color-primary)' }}>
                      {isFolded ? <ChevronRight size={15} /> : <ChevronDown size={15} />}
                      <span>{stripTags(grp.header.label)}</span>
                      {grp.header.fold && <span style={{ fontSize: 11, fontWeight: 500, color: 'var(--color-muted-foreground)' }}>（選填）</span>}
                    </div>
                  </div>
                )}
                {!isFolded && (
                  <>
                    {grp.header?.guide && (
                      <div style={{ fontSize: 12, color: 'var(--color-muted-foreground)', marginBottom: 8, padding: '6px 8px', borderRadius: 6, background: 'var(--surface-elevated)' }}>
                        {grp.header.guide}
                      </div>
                    )}
                    <div className={hasTable ? '' : 'form-grid'} style={hasTable ? { display: 'flex', flexDirection: 'column', gap: 10 } : undefined}>
                      {visibleFields.map((f) => {
                        const val = curValues[f.key];
                        if (f.kind === 'table') {
                          const cols = f.columns || [];
                          const fixedLabels = f.rowLabels || [];
                          let rows = Array.isArray(val) ? (val as Record<string, unknown>[]) : [];
                          if (fixedLabels.length > 0 && rows.length < fixedLabels.length) {
                            rows = fixedLabels.map((lbl, idx) => rows[idx] || makeDefaultRow(cols, lbl));
                          }
                          const setRows = (next: Record<string, unknown>[]) => updateVal(f.key, next);
                          const updateCell = (ri: number, ck: string, cv: unknown) => {
                            const next = rows.map((r, i) => (i === ri ? { ...r, [ck]: cv } : r));
                            setRows(next);
                          };
                          return (
                            <div key={f.key} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                <label style={{ fontSize: 12.5, fontWeight: 600 }} title={f.tip || undefined}>{stripTags(f.label)} ({rows.length} 列)</label>
                                {!fixedLabels.length && (
                                  <button type="button" style={{ fontSize: 11.5, padding: '3px 8px' }} onClick={() => setRows([...rows, makeDefaultRow(cols)])}>
                                    <Plus size={12} />新增列
                                  </button>
                                )}
                              </div>
                              <div className="table-wrap" style={{ maxHeight: 340, overflow: 'auto' }}>
                                <table className="data-grid">
                                  <thead>
                                    <tr>
                                      {fixedLabels.length > 0 && <th style={{ width: 64 }}>時段</th>}
                                      {cols.map((c) => (
                                        <th key={c.key} className={c.kind === 'float' || c.kind === 'int' ? 'num' : undefined} title={c.tip || undefined}>
                                          {stripTags(c.label)}{c.unit ? `(${c.unit})` : ''}
                                        </th>
                                      ))}
                                      {!fixedLabels.length && <th style={{ width: 62 }}>操作</th>}
                                    </tr>
                                  </thead>
                                  <tbody>
                                    {rows.length === 0 ? (
                                      <tr><td colSpan={cols.length + 1} style={{ textAlign: 'center', fontSize: 12, color: 'var(--color-muted-foreground)', padding: 12 }}>尚無資料，點右上方「新增列」建立</td></tr>
                                    ) : rows.map((r, ri) => (
                                      <tr key={ri}>
                                        {fixedLabels.length > 0 && <td className="mono" style={{ fontSize: 11.5 }}>{fixedLabels[ri] || ri + 1}</td>}
                                        {cols.map((c) => {
                                          const cv = r[c.key];
                                          if (c.kind === 'choice') {
                                            return (
                                              <td key={c.key}>
                                                <select value={String(cv ?? c.options?.[0] ?? '')} onChange={(e) => updateCell(ri, c.key, e.target.value)} style={{ fontSize: 12, maxWidth: 180 }}>
                                                  {(c.options || []).map((opt) => <option key={opt} value={opt}>{opt}</option>)}
                                                </select>
                                              </td>
                                            );
                                          }
                                          if (c.kind === 'bool') {
                                            return (
                                              <td key={c.key} style={{ textAlign: 'center' }}>
                                                <input type="checkbox" checked={Boolean(cv)} onChange={(e) => updateCell(ri, c.key, e.target.checked)} />
                                              </td>
                                            );
                                          }
                                          if (c.kind === 'text') {
                                            return (
                                              <td key={c.key}>
                                                <input type="text" value={String(cv ?? '')} placeholder={c.hint || ''} onChange={(e) => updateCell(ri, c.key, e.target.value)} style={{ fontSize: 12, minWidth: 80 }} />
                                              </td>
                                            );
                                          }
                                          return (
                                            <td key={c.key} className="num">
                                              <input
                                                type="number"
                                                step={c.kind === 'int' ? '1' : 'any'}
                                                className="num"
                                                style={{ width: 78, fontSize: 12 }}
                                                value={cv === null || cv === undefined ? '' : String(cv)}
                                                onWheel={(e) => (e.target as HTMLInputElement).blur()}
                                                onChange={(e) => {
                                                  const s = e.target.value;
                                                  if (s === '') updateCell(ri, c.key, c.optional ? null : 0);
                                                  else {
                                                    const n = c.kind === 'int' ? parseInt(s, 10) : parseFloat(s);
                                                    updateCell(ri, c.key, Number.isNaN(n) ? 0 : n);
                                                  }
                                                }}
                                              />
                                            </td>
                                          );
                                        })}
                                        {!fixedLabels.length && (
                                          <td style={{ whiteSpace: 'nowrap', textAlign: 'center' }}>
                                            <button type="button" className="btn-ghost" style={{ padding: 2 }} title="複製列" onClick={() => { const next = [...rows]; next.splice(ri + 1, 0, { ...r }); setRows(next); }}><Copy size={12} /></button>
                                            <button type="button" className="btn-ghost" style={{ padding: 2, color: 'var(--status-danger-fg)' }} title="刪除列" onClick={() => setRows(rows.filter((_, idx) => idx !== ri))}><Trash2 size={12} /></button>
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
                        if (f.kind === 'bool') {
                          return (
                            <label key={f.key} style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12.5, fontWeight: 500, cursor: 'pointer' }} title={f.tip || undefined}>
                              <input type="checkbox" checked={Boolean(val)} onChange={(e) => updateVal(f.key, e.target.checked)} />
                              <span>{stripTags(f.label)}</span>
                            </label>
                          );
                        }
                        if (f.kind === 'choice') {
                          return (
                            <div key={f.key} className="field" title={f.tip || undefined}>
                              <label>{stripTags(f.label)}{f.unit ? ` (${f.unit})` : ''}</label>
                              <select value={String(val ?? f.options?.[0] ?? '')} onChange={(e) => updateVal(f.key, e.target.value)}>
                                {(f.options || []).map((opt) => <option key={opt} value={opt}>{opt}</option>)}
                              </select>
                            </div>
                          );
                        }
                        if (f.kind === 'text') {
                          return (
                            <div key={f.key} className="field" style={f.multiline ? { gridColumn: '1 / -1' } : undefined} title={f.tip || undefined}>
                              <label>{stripTags(f.label)}</label>
                              {f.multiline ? (
                                <textarea rows={2} value={String(val ?? '')} placeholder={f.hint || ''} onChange={(e) => updateVal(f.key, e.target.value)} style={{ width: '100%', padding: 6, borderRadius: 6, border: '1px solid var(--color-border)' }} />
                              ) : (
                                <input type="text" value={String(val ?? '')} placeholder={f.hint || ''} onChange={(e) => updateVal(f.key, e.target.value)} />
                              )}
                            </div>
                          );
                        }
                        return (
                          <div key={f.key} className="field" title={f.tip || undefined}>
                            <label>{stripTags(f.label)}{f.unit ? ` (${f.unit})` : ''}</label>
                            <input
                              type="number"
                              step={f.kind === 'int' ? '1' : 'any'}
                              className="num"
                              placeholder={f.optional ? '選填' : ''}
                              value={val === null || val === undefined ? '' : String(val)}
                              onWheel={(e) => (e.target as HTMLInputElement).blur()}
                              onChange={(e) => {
                                const s = e.target.value;
                                if (s === '') updateVal(f.key, f.optional ? null : 0);
                                else {
                                  const n = f.kind === 'int' ? parseInt(s, 10) : parseFloat(s);
                                  updateVal(f.key, Number.isNaN(n) ? 0 : n);
                                }
                              }}
                            />
                          </div>
                        );
                      })}
                    </div>
                  </>
                )}
              </div>
            );
          })}
        </div>

        {/* Right: Sticky live report, review diff & 30 official Word/Excel exports */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10, position: 'sticky', top: 8 }}>
          <div className="card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <h3 style={{ margin: 0, fontSize: 14.5, display: 'flex', alignItems: 'center', gap: 6 }}>
                <Calculator size={16} />即時計算與官方報表輸出
              </h3>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                {result?.templateKey && (
                  <button type="button" className="btn-primary" disabled={busy || !result?.ok} onClick={() => handleExportDocx(result.templateKey)} style={{ fontSize: 12 }}>
                    <FileText size={13} />匯出官方 Word
                  </button>
                )}
                {result?.extraKey && (
                  <button type="button" disabled={busy || !result?.ok} onClick={() => handleExportDocx(result.extraKey)} style={{ fontSize: 12 }}>
                    <Download size={13} />附錄空調計算書
                  </button>
                )}
                <button type="button" disabled={busy || !result?.ok} onClick={handleExportXlsx} style={{ fontSize: 12 }}>
                  <FileSpreadsheet size={13} />官方版面 Excel
                </button>
              </div>
            </div>

            {result?.templateName && (
              <div style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)' }}>
                對應官方範本：<strong>{result.templateName}</strong>（自動套用標楷體／Times New Roman 與上下標）
              </div>
            )}

            {result && !result.ok && (
              <div style={{ padding: 10, borderRadius: 6, background: 'var(--status-danger-bg)', color: 'var(--status-danger-fg)', fontSize: 12.5, display: 'flex', gap: 6, alignItems: 'center' }}>
                <AlertCircle size={15} /><span>{result.error}</span>
              </div>
            )}

            {result?.ok && result.summary && result.summary.length > 0 && (
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(115px, 1fr))', gap: 8 }}>
                {result.summary.map((s, i) => (
                  <div key={i} style={{ padding: '8px 10px', borderRadius: 8, background: 'var(--surface-elevated)', border: '1px solid var(--color-border)' }}>
                    <div style={{ fontSize: 11, color: 'var(--color-muted-foreground)' }}>{stripTags(s.label)}</div>
                    <div style={{ fontSize: 16, fontWeight: 700, color: 'var(--color-primary)', marginTop: 2 }}>{stripTags(s.value)}</div>
                  </div>
                ))}
              </div>
            )}

            {result?.ok && result.checks && result.checks.length > 0 && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                {result.checks.map((c, i) => (
                  <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, padding: '5px 8px', borderRadius: 6, background: c.passed ? 'var(--status-ok-bg)' : 'var(--status-danger-bg)', color: c.passed ? 'var(--status-ok-fg)' : 'var(--status-danger-fg)' }}>
                    {c.passed ? <CheckCircle2 size={14} /> : <AlertCircle size={14} />}
                    <strong>{stripTags(c.item)}</strong>
                    <span>{stripTags(c.detail)}</span>
                  </div>
                ))}
              </div>
            )}

            {result && result.sanityWarnings.length > 0 && (
              <div style={{ padding: 8, borderRadius: 6, background: 'var(--status-warn-bg)', color: 'var(--status-warn-fg)', fontSize: 12, display: 'flex', flexDirection: 'column', gap: 4 }}>
                <strong><AlertTriangle size={13} style={{ verticalAlign: 'middle' }} /> 輸入合理性提醒（{result.sanityWarnings.length}）</strong>
                {result.sanityWarnings.map((w, i) => <div key={i}>• {w}</div>)}
              </div>
            )}

            {/* Review declared-value comparison panel */}
            {showReviewPanel && result?.ok && (
              <div style={{ border: '1px solid var(--color-primary)', borderRadius: 8, padding: 10, background: 'var(--surface-elevated)', display: 'flex', flexDirection: 'column', gap: 8 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <strong style={{ fontSize: 12.5, color: 'var(--color-primary)' }}>審查模式 — 申請書數值比對</strong>
                  <button type="button" style={{ fontSize: 11.5, padding: '3px 8px' }} disabled={busy} onClick={handleExportReview}>
                    <Download size={12} />匯出審查意見表 (.xlsx)
                  </button>
                </div>
                {assessResult && (
                  <div style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)' }}>
                    已讀入申請書：{assessResult.filename}（{assessResult.pageCount} 頁，偵測：{assessResult.methodWhy || '沿用目前方法'}）
                  </div>
                )}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6 }}>
                  {(result.summary || []).map((s) => (
                    <label key={s.label} style={{ fontSize: 11.5, display: 'flex', flexDirection: 'column', gap: 2 }}>
                      <span>申請書「{stripTags(s.label)}」（軟體：{stripTags(s.value)}）</span>
                      <input
                        type="text"
                        placeholder="填申請書宣告值"
                        value={curDeclared[s.label] || ''}
                        onChange={(e) => setDeclaredByMid((p) => ({
                          ...p,
                          [activeMethod.mid]: { ...(p[activeMethod.mid] || {}), [s.label]: e.target.value },
                        }))}
                        style={{ fontSize: 12, padding: '3px 6px' }}
                      />
                    </label>
                  ))}
                </div>
                {result.declaredDiffs && result.declaredDiffs.length > 0 && (
                  <div style={{ fontSize: 12, color: 'var(--status-danger-fg)', background: 'var(--status-danger-bg)', padding: 8, borderRadius: 6 }}>
                    <strong>發現 {result.declaredDiffs.length} 項不符：</strong>
                    {result.declaredDiffs.map((d, i) => <div key={i}>• {stripTags(d.item)}：申請書 {d.declared} ≠ 軟體 {d.calculated}</div>)}
                  </div>
                )}
              </div>
            )}

            {/* Structured calculation detail sections */}
            {result?.ok && result.sections && result.sections.length > 0 && (
              <div style={{ maxHeight: 420, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 8, borderTop: '1px solid var(--color-border)', paddingTop: 8 }}>
                {result.sections.map((sec, si) => (
                  <div key={si}>
                    <div style={{ fontSize: 12, fontWeight: 700, marginBottom: 4 }}>{stripTags(sec.title)}</div>
                    <table className="data-grid" style={{ fontSize: 11.5 }}>
                      {sec.headers && (
                        <thead><tr>{sec.headers.map((h, hi) => <th key={hi}>{stripTags(h)}</th>)}</tr></thead>
                      )}
                      <tbody>
                        {sec.rows.map((r, ri) => (
                          <tr key={ri}>{r.map((cell, ci) => <td key={ci}>{stripTags(cell)}</td>)}</tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ))}
              </div>
            )}

            {result?.ok && result.notes && result.notes.length > 0 && (
              <div style={{ fontSize: 11.5, color: 'var(--color-muted-foreground)', borderTop: '1px solid var(--color-border)', paddingTop: 6 }}>
                {result.notes.map((n, i) => <div key={i}>※ {stripTags(n)}</div>)}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Modal: Project Metadata for Official Word Templates */}
      {showProjModal && (
        <div className="modal-backdrop" onClick={() => setShowProjModal(false)}>
          <div className="modal-card" style={{ maxWidth: 760, maxHeight: '85vh', overflowY: 'auto' }} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
              <h3 style={{ margin: 0 }}>官方評定書／計算書專案資料（30 份官方 Word 共用）</h3>
              <button type="button" className="btn-ghost" onClick={() => setShowProjModal(false)}><X size={16} /></button>
            </div>
            <div className="form-grid">
              {payload.docFields.map((df) => (
                <div key={df.key} className="field">
                  <label>{df.group} — {df.key}</label>
                  <input
                    type="text"
                    placeholder={df.hint}
                    value={projInfo[df.key] || ''}
                    onChange={(e) => setProjInfo((p) => ({ ...p, [df.key]: e.target.value }))}
                  />
                </div>
              ))}
            </div>
            <div style={{ marginTop: 12, textAlign: 'right' }}>
              <button type="button" className="btn-primary" onClick={() => setShowProjModal(false)}>儲存並關閉</button>
            </div>
          </div>
        </div>
      )}

      {/* Modal: Pre-Export Blank Field Check */}
      {blankCheckModal && (
        <div className="modal-backdrop" onClick={() => setBlankCheckModal(null)}>
          <div className="modal-card" style={{ maxWidth: 560 }} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
              <h3 style={{ margin: 0 }}>匯出前空白欄位提醒（{blankCheckModal.templateName}）</h3>
              <button type="button" className="btn-ghost" onClick={() => setBlankCheckModal(null)}><X size={16} /></button>
            </div>
            <p style={{ fontSize: 12.5, color: 'var(--color-muted-foreground)', margin: '0 0 10px' }}>
              以下官方評定書欄位目前為空白，可直接在此快速補填，或略過照常匯出（空白欄位在 Word 中會以醒目標記顯示）：
            </p>
            <div className="form-grid">
              {blankCheckModal.missing.map((m) => (
                <div key={m.key} className="field">
                  <label>{m.label}</label>
                  <input type="text" placeholder={m.hint} value={projInfo[m.key] || ''} onChange={(e) => setProjInfo((p) => ({ ...p, [m.key]: e.target.value }))} />
                </div>
              ))}
            </div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 14 }}>
              <button type="button" onClick={() => setBlankCheckModal(null)}>取消</button>
              <button type="button" className="btn-primary" onClick={() => { const tk = blankCheckModal.templateKey; setBlankCheckModal(null); handleExportDocx(tk, true); }}>確認並匯出 Word</button>
            </div>
          </div>
        </div>
      )}

      {/* Modal: Sources & 18 Official Template Typo Corrections */}
      {showSourcesModal && sourcesData && (
        <div className="modal-backdrop" onClick={() => setShowSourcesModal(false)}>
          <div className="modal-card" style={{ maxWidth: 880, maxHeight: '85vh', overflowY: 'auto' }} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
              <h3 style={{ margin: 0 }}>官方手冊條文出處與勘誤表</h3>
              <button type="button" className="btn-ghost" onClick={() => setShowSourcesModal(false)}><X size={16} /></button>
            </div>
            <div className="subtabs" style={{ marginBottom: 10 }}>
              <button type="button" className={`subtab-btn ${sourcesTab === 'method' ? 'active' : ''}`} onClick={() => setSourcesTab('method')}>本方法條文與頁碼 ({sourcesData.rows.length})</button>
              <button type="button" className={`subtab-btn ${sourcesTab === 'typos' ? 'active' : ''}`} onClick={() => setSourcesTab('typos')}>官方格式勘誤更正 ({sourcesData.typoNotes.length})</button>
            </div>
            {sourcesTab === 'method' ? (
              <table className="data-grid" style={{ fontSize: 12 }}>
                <thead><tr><th>手冊</th><th>項目</th><th>公式／係數</th><th>條文出處</th><th>頁碼</th></tr></thead>
                <tbody>
                  {sourcesData.rows.map((r, i) => (
                    <tr key={i}>
                      <td>{r.manual}</td><td>{r.item}</td><td className="mono">{r.value}</td><td>{r.reference}</td><td className="mono">{r.page}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <table className="data-grid" style={{ fontSize: 12 }}>
                <thead><tr><th>官方格式／手冊</th><th>官方原印</th><th>本軟體修正為</th><th>依據</th></tr></thead>
                <tbody>
                  {sourcesData.typoNotes.map((t, i) => (
                    <tr key={i}>
                      <td>{t.source}</td><td style={{ color: 'var(--status-danger-fg)' }}>{t.original}</td><td style={{ color: 'var(--status-ok-fg)', fontWeight: 600 }}>{t.fixed}</td><td>{t.basis}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      )}

      {/* Modal: AI Visual Table Reader Settings (defaults to lab server 140.128.84.103 + pinned ai_root.crt) */}
      {showAiModal && (
        <div className="modal-backdrop" onClick={() => setShowAiModal(false)}>
          <div className="modal-card" style={{ maxWidth: 520 }} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
              <h3 style={{ margin: 0 }}>AI 視覺設備表補讀設定</h3>
              <button type="button" className="btn-ghost" onClick={() => setShowAiModal(false)}><X size={16} /></button>
            </div>
            <p style={{ fontSize: 12, color: 'var(--color-muted-foreground)', margin: '0 0 10px' }}>
              規則／離線 OCR 讀不到的複雜 PDF 設備表時才啟用。預設指向校內 AI 伺服器（<code>https://140.128.84.103</code>，自動使用內建 <code>ai_root.crt</code> 憑證驗證），亦可改填任意 OpenAI 相容 API 或本機 Ollama。
            </p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 600, fontSize: 13 }}>
                <input type="checkbox" checked={aiCfg.enabled} onChange={(e) => setAiCfg({ ...aiCfg, enabled: e.target.checked })} />
                啟用 AI 視覺補讀（僅送出設備表裁切圖，且所有回傳數值須於原表找得到才採用）
              </label>
              <div className="field"><label>AI 伺服器網址</label><input type="text" value={aiCfg.url} onChange={(e) => setAiCfg({ ...aiCfg, url: e.target.value })} /></div>
              <div className="field"><label>API 金鑰（僅存於本機瀏覽器）</label><input type="password" placeholder="請填入實驗室或自訂 API Key" value={aiCfg.key} onChange={(e) => setAiCfg({ ...aiCfg, key: e.target.value })} /></div>
              <div className="field"><label>模型名稱（留空自動偵測）</label><input type="text" placeholder="留空由伺服器自動選擇" value={aiCfg.model} onChange={(e) => setAiCfg({ ...aiCfg, model: e.target.value })} /></div>
            </div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 14 }}>
              <button type="button" onClick={() => setShowAiModal(false)}>取消</button>
              <button type="button" className="btn-primary" onClick={() => {
                try { localStorage.setItem(AI_CFG_KEY, JSON.stringify(aiCfg)); } catch { /* ignore */ }
                setShowAiModal(false);
                onNotify(aiCfg.enabled ? `已儲存並啟用 AI 視覺補讀（${aiCfg.url}）。` : '已關閉 AI 視覺補讀（維持 100% 離線模式）。');
              }}>儲存設定</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
