import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle, AlertTriangle, ArrowDownToLine, BookOpen, Calculator, CheckCircle2, ChevronDown, ChevronRight,
  ClipboardCheck, Columns3, Copy, Download, ExternalLink, FileSearch, FileSpreadsheet, FileText, FolderInput,
  FolderOpen, Plus, RefreshCw, Search, Settings2, Sparkles, Trash2, X,
} from 'lucide-react';
import {
  checkSuiteExportBlanks, compareSuiteSchemes, computeSuiteMethod, downloadSuiteDocx, downloadSuiteReviewXlsx,
  downloadSuiteXlsx, fetchSuiteMethods, fetchSuiteSources, fileToBase64, getManualPdfUrl, parseSuiteAssessment,
  parseSuiteDrawing, reuseSuiteInputs, saveManualConfig,
} from '../api';
import type {
  Project, ScenarioCalculationResult, SuiteAssessmentParseResult, SuiteComputeResult, SuiteExportCheckResult,
  SuiteFieldSpec, SuiteMethodSpec, SuiteMethodsPayload, SuiteProjectState, SuiteSchemeCompareResult,
  SuiteSchemeItem, SuiteSourceRow, SuiteSourcesPayload,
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
  activeScenarioResult?: ScenarioCalculationResult | null;
  onChangeSuiteState: (updater: (prev: SuiteProjectState) => SuiteProjectState) => void;
  onNotify: (msg: string) => void;
}> = ({ project, selectedEdition, activeScenarioResult, onChangeSuiteState, onNotify }) => {
  const [payload, setPayload] = useState<SuiteMethodsPayload | null>(null);
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [edition, setEdition] = useState<string>('');
  const [btype, setBtype] = useState<string>('');
  const [activeMid, setActiveMid] = useState<string>(project.suiteState?.activeMid || '');
  const [prevMid, setPrevMid] = useState<string | null>(null);
  const [collapsedGroups, setCollapsedGroups] = useState<Record<string, boolean>>({});
  const [result, setResult] = useState<SuiteComputeResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [toolOut, setToolOut] = useState<{ eev?: number; eac?: number; el?: number }>({});
  const [highlightedFieldKey, setHighlightedFieldKey] = useState<string | null>(null);

  const valuesByMid = project.suiteState?.valuesByMid || {};
  const declaredByMid = project.suiteState?.declaredByMid || {};
  const schemesByMid = project.suiteState?.schemesByMid || {};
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

  const setSchemesByMid = (fn: (prev: Record<string, SuiteSchemeItem[]>) => Record<string, SuiteSchemeItem[]>) =>
    onChangeSuiteState((st) => ({ ...st, schemesByMid: fn(st.schemesByMid || {}) }));

  // Modals
  const [showProjModal, setShowProjModal] = useState(false);
  const [showSourcesModal, setShowSourcesModal] = useState(false);
  const [sourcesData, setSourcesData] = useState<SuiteSourcesPayload | null>(null);
  const [sourcesTab, setSourcesTab] = useState<'method' | 'all' | 'typos'>('method');
  const [sourceSearch, setSourceSearch] = useState('');
  const [manualRootInput, setManualRootInput] = useState('');
  const [pdfPreview, setPdfPreview] = useState<{ manualKey: string; manualName: string; pageNum: number } | null>(null);
  const [showSchemeModal, setShowSchemeModal] = useState(false);
  const [schemeCmp, setSchemeCmp] = useState<SuiteSchemeCompareResult | null>(null);
  const [newSchemeName, setNewSchemeName] = useState('');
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
  const [blankCheckModal, setBlankCheckModal] = useState<(SuiteExportCheckResult & { requestedTemplateKey: string | null }) | null>(null);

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
        .then((r) => {
          if (!alive) return;
          setResult(r);
          // Capture calculation tool outputs (EEV / EAC / EL) for one-click sync to main methods
          if (r.ok && activeMethod.edition.startsWith('計算工具') && r.outputs) {
            const nextTools: { eev?: number; eac?: number; el?: number } = {};
            for (const k of ['eev', 'eac', 'el'] as const) {
              const v = r.outputs[k] ?? r.outputs[k.toUpperCase()];
              if (typeof v === 'number' && Number.isFinite(v)) nextTools[k] = v;
            }
            if (Object.keys(nextTools).length > 0) setToolOut((prev) => ({ ...prev, ...nextTools }));
          }
        })
        .catch(() => { /* ignore transient */ });
    }, 180);
    return () => { alive = false; window.clearTimeout(t); };
  }, [activeMethod, curValues, curDeclared]);

  const curSchemes: SuiteSchemeItem[] = useMemo(
    () => (activeMethod ? schemesByMid[activeMethod.mid] || [] : []),
    [activeMethod, schemesByMid],
  );

  const focusField = (fieldKey?: string | null) => {
    if (!fieldKey || !activeMethod) return;
    // Expand the group containing this field first
    let grpHeaderKey: string | null = null;
    let gi = -1;
    for (const f of activeMethod.fields) {
      if (f.kind === 'header') {
        gi += 1;
        grpHeaderKey = f.key;
      } else if (f.key === fieldKey) {
        const gKey = `${activeMethod.mid}:${grpHeaderKey || Math.max(0, gi)}`;
        setCollapsedGroups((p) => ({ ...p, [gKey]: false }));
        break;
      }
    }
    setHighlightedFieldKey(fieldKey);
    window.setTimeout(() => {
      const el = document.getElementById(`suite-field-${fieldKey}`);
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        const input = el.querySelector<HTMLElement>('input, select, textarea');
        input?.focus();
      }
    }, 80);
    window.setTimeout(() => setHighlightedFieldKey((cur) => (cur === fieldKey ? null : cur)), 2400);
  };

  const handleSyncFromWorkbench = () => {
    if (!activeMethod) return;
    const sourcesVals: Partial<Record<'eev' | 'eac' | 'el', number>> = {};
    if (activeScenarioResult) {
      if (Number.isFinite(activeScenarioResult.eevFinal)) sourcesVals.eev = activeScenarioResult.eevFinal;
      if (Number.isFinite(activeScenarioResult.eacFinal)) sourcesVals.eac = activeScenarioResult.eacFinal;
      if (Number.isFinite(activeScenarioResult.elFinal)) sourcesVals.el = activeScenarioResult.elFinal;
    }
    // Calculation tool outputs override studio values if user computed them in 計算工具
    if (toolOut.eev !== undefined) sourcesVals.eev = toolOut.eev;
    if (toolOut.eac !== undefined) sourcesVals.eac = toolOut.eac;
    if (toolOut.el !== undefined) sourcesVals.el = toolOut.el;

    if (!Object.keys(sourcesVals).length) {
      onNotify('尚無可帶入的 EEV／EAC／EL 數值，請先在「多方案工作台」或「計算工具」完成計算。');
      return;
    }
    const fieldMap = new Map(activeMethod.fields.map((f) => [f.key, f]));
    const updates: Record<string, unknown> = {};
    const appliedLabels: string[] = [];
    for (const k of ['eev', 'eac', 'el'] as const) {
      const val = sourcesVals[k];
      if (val === undefined) continue;
      for (const prefix of ['', 'p1_']) {
        const targetKey = `${prefix}${k}`;
        if (fieldMap.has(targetKey)) {
          const rounded = Math.round(val * 1000) / 1000;
          updates[targetKey] = rounded;
          const modeKey = `${targetKey}_mode`;
          const modeField = fieldMap.get(modeKey);
          if (modeField && modeField.options?.includes('直接輸入')) {
            updates[modeKey] = '直接輸入';
          }
          appliedLabels.push(`${k.toUpperCase()}=${rounded.toFixed(3)}`);
          break;
        }
      }
    }
    if (!appliedLabels.length) {
      onNotify('目前評估方法沒有可對應的 EEV／EAC／EL 直接輸入欄位。');
      return;
    }
    setValuesByMid((prev) => ({
      ...prev,
      [activeMethod.mid]: { ...activeMethod.defaults, ...(prev[activeMethod.mid] || {}), ...updates },
    }));
    onNotify(`已一鍵帶入：${appliedLabels.join('、')}！`);
  };

  const refreshSchemeCompare = async (schemesList: SuiteSchemeItem[]) => {
    if (!activeMethod) return;
    try {
      const cmp = await compareSuiteSchemes(activeMethod.mid, curValues, schemesList);
      setSchemeCmp(cmp);
    } catch (e) {
      onNotify(e instanceof Error ? e.message : String(e));
    }
  };

  const handleOpenSchemeCompare = async () => {
    if (!activeMethod) return;
    setShowSchemeModal(true);
    setNewSchemeName(`方案 ${curSchemes.length + 1}`);
    await refreshSchemeCompare(curSchemes);
  };

  const handleSaveCurrentAsScheme = async () => {
    if (!activeMethod) return;
    const name = newSchemeName.trim() || `方案 ${curSchemes.length + 1}`;
    const nextList: SuiteSchemeItem[] = [...curSchemes, { name, values: JSON.parse(JSON.stringify(curValues)) }];
    setSchemesByMid((p) => ({ ...p, [activeMethod.mid]: nextList }));
    setNewSchemeName(`方案 ${nextList.length + 1}`);
    await refreshSchemeCompare(nextList);
    onNotify(`已將目前輸入存為方案「${name}」（隨 Ctrl+S 永久保存於專案檔）。`);
  };

  const handleApplyScheme = (idx: number) => {
    if (!activeMethod || !curSchemes[idx]) return;
    const chosen = curSchemes[idx];
    setValuesByMid((p) => ({
      ...p,
      [activeMethod.mid]: { ...activeMethod.defaults, ...JSON.parse(JSON.stringify(chosen.values)) },
    }));
    setShowSchemeModal(false);
    onNotify(`已套用方案「${chosen.name}」至目前輸入！`);
  };

  const handleDeleteScheme = async (idx: number) => {
    if (!activeMethod || !curSchemes[idx]) return;
    const name = curSchemes[idx].name;
    const nextList = curSchemes.filter((_, i) => i !== idx);
    setSchemesByMid((p) => ({ ...p, [activeMethod.mid]: nextList }));
    await refreshSchemeCompare(nextList);
    onNotify(`已刪除方案「${name}」。`);
  };

  const handleRenameScheme = async (idx: number) => {
    if (!activeMethod || !curSchemes[idx]) return;
    const nextName = window.prompt('請輸入新的方案名稱：', curSchemes[idx].name);
    if (!nextName || !nextName.trim()) return;
    const nextList = curSchemes.map((s, i) => (i === idx ? { ...s, name: nextName.trim() } : s));
    setSchemesByMid((p) => ({ ...p, [activeMethod.mid]: nextList }));
    await refreshSchemeCompare(nextList);
  };

  const handleOpenManualPdf = (row: SuiteSourceRow) => {
    if (!row.pageNum) return;
    if (!row.pdfAvailable) {
      const mInfo = sourcesData?.manuals.find((x) => x.key === row.manualKey);
      onNotify(`本機尚未找到手冊「${row.manual}」（預期檔名：${mInfo?.relPath || row.manualKey}）。請先在上方設定本機手冊資料夾！`);
      return;
    }
    setPdfPreview({ manualKey: row.manualKey, manualName: row.manual, pageNum: row.pageNum });
  };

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
      setManualRootInput(s.manualRoot || '');
      setShowSourcesModal(true);
    } catch (e) {
      onNotify(e instanceof Error ? e.message : String(e));
    }
  };

  const handlePickManualFolder = async () => {
    let chosen = manualRootInput.trim();
    if (window.eewhDesktop?.selectFolder) {
      const dir = await window.eewhDesktop.selectFolder('選擇存放官方綠建築／建築能效手冊 PDF 之資料夾');
      if (!dir) return;
      chosen = dir;
      setManualRootInput(dir);
    }
    try {
      await saveManualConfig(chosen);
      if (activeMethod) {
        const refreshed = await fetchSuiteSources(activeMethod.mid);
        setSourcesData(refreshed);
        setManualRootInput(refreshed.manualRoot || '');
        onNotify(`已更新手冊資料夾：偵測到 ${refreshed.availableManualCount} / ${refreshed.totalManualCount} 本官方手冊 PDF。`);
      }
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
        const chk = await checkSuiteExportBlanks(activeMethod.mid, curValues, projInfo, templateKey, curDeclared, showReviewPanel);
        if (chk.missing.length > 0 || chk.untouchedFields.length > 0 || chk.undeclaredCount > 0) {
          setBlankCheckModal({ ...chk, requestedTemplateKey: templateKey || chk.templateKey });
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
            <button type="button" onClick={handleSyncFromWorkbench} title="一鍵把多方案工作台（含 VRF 管損／表 2-4.8）或計算工具算出的 EEV／EAC／EL 帶入本表單" style={{ fontSize: 12 }}>
              <ArrowDownToLine size={13} />從工作台帶入
            </button>
            <button type="button" onClick={handleOpenSchemeCompare} title="將目前輸入存成多個方案，並排比較結果與輸入差異（可一鍵切換）" style={{ fontSize: 12 }}>
              <Columns3 size={13} />方案比較{curSchemes.length > 0 ? ` (${curSchemes.length})` : ''}
            </button>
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
                        const isHi = highlightedFieldKey === f.key;
                        const hiStyle: React.CSSProperties | undefined = isHi
                          ? { outline: '2px solid var(--status-danger-fg)', borderRadius: 6, padding: 4, background: 'var(--status-danger-bg)' }
                          : undefined;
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
                            <div key={f.key} id={`suite-field-${f.key}`} style={{ display: 'flex', flexDirection: 'column', gap: 6, ...(hiStyle || {}) }}>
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
                            <label key={f.key} id={`suite-field-${f.key}`} style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12.5, fontWeight: 500, cursor: 'pointer', ...(hiStyle || {}) }} title={f.tip || undefined}>
                              <input type="checkbox" checked={Boolean(val)} onChange={(e) => updateVal(f.key, e.target.checked)} />
                              <span>{stripTags(f.label)}</span>
                            </label>
                          );
                        }
                        if (f.kind === 'choice') {
                          return (
                            <div key={f.key} id={`suite-field-${f.key}`} className="field" style={hiStyle} title={f.tip || undefined}>
                              <label>{stripTags(f.label)}{f.unit ? ` (${f.unit})` : ''}</label>
                              <select value={String(val ?? f.options?.[0] ?? '')} onChange={(e) => updateVal(f.key, e.target.value)}>
                                {(f.options || []).map((opt) => <option key={opt} value={opt}>{opt}</option>)}
                              </select>
                            </div>
                          );
                        }
                        if (f.kind === 'text') {
                          return (
                            <div key={f.key} id={`suite-field-${f.key}`} className="field" style={{ ...(f.multiline ? { gridColumn: '1 / -1' } : {}), ...(hiStyle || {}) }} title={f.tip || undefined}>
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
                          <div key={f.key} id={`suite-field-${f.key}`} className="field" style={hiStyle} title={f.tip || undefined}>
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
              <div
                role="button"
                tabIndex={0}
                onClick={() => focusField(result.errorFieldKey)}
                title={result.errorFieldKey ? '點擊立即捲動並聚焦至該輸入欄位' : undefined}
                style={{
                  padding: 10, borderRadius: 6, background: 'var(--status-danger-bg)', color: 'var(--status-danger-fg)',
                  fontSize: 12.5, display: 'flex', gap: 6, alignItems: 'center', justifyContent: 'space-between',
                  cursor: result.errorFieldKey ? 'pointer' : 'default',
                }}
              >
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}><AlertCircle size={15} />{result.error}</span>
                {result.errorFieldKey && <span style={{ fontSize: 11.5, textDecoration: 'underline', whiteSpace: 'nowrap' }}>點此前往欄位 →</span>}
              </div>
            )}

            {result && result.missingItems.length > 0 && (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, alignItems: 'center', fontSize: 11.5 }}>
                <span style={{ color: 'var(--color-muted-foreground)', fontWeight: 600 }}>待補欄位：</span>
                {result.missingItems.slice(0, 6).map((mi, idx) => (
                  <button
                    key={`${mi.key}-${idx}`}
                    type="button"
                    style={{ fontSize: 11, padding: '2px 7px', borderRadius: 999, background: mi.definite ? 'var(--status-danger-bg)' : 'var(--status-warn-bg)', color: mi.definite ? 'var(--status-danger-fg)' : 'var(--status-warn-fg)', border: 'none' }}
                    onClick={() => focusField(mi.key)}
                  >
                    {stripTags(mi.label)} →
                  </button>
                ))}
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

      {/* Modal: Pre-Export Blank + Untouched Default + Review Check */}
      {blankCheckModal && (
        <div className="modal-backdrop" onClick={() => setBlankCheckModal(null)}>
          <div className="modal-card" style={{ maxWidth: 620, maxHeight: '85vh', overflowY: 'auto' }} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
              <h3 style={{ margin: 0 }}>匯出前完整檢核（{blankCheckModal.templateName}）</h3>
              <button type="button" className="btn-ghost" onClick={() => setBlankCheckModal(null)}><X size={16} /></button>
            </div>
            {blankCheckModal.undeclaredCount > 0 && (
              <div style={{ padding: 8, borderRadius: 6, background: 'var(--status-warn-bg)', color: 'var(--status-warn-fg)', fontSize: 12, marginBottom: 10 }}>
                <strong>審查模式提醒：</strong>尚有 {blankCheckModal.undeclaredCount} 項摘要結果未填入申請書主張值。
              </div>
            )}
            {blankCheckModal.untouchedFields.length > 0 && (
              <div style={{ padding: 8, borderRadius: 6, background: 'var(--surface-elevated)', border: '1px solid var(--color-border)', fontSize: 12, marginBottom: 10 }}>
                <div style={{ fontWeight: 700, marginBottom: 6 }}>尚有 {blankCheckModal.untouchedFields.length} 個數值欄位仍為預設 0（點選可立即跳回檢查）：</div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5 }}>
                  {blankCheckModal.untouchedFields.slice(0, 12).map((u) => (
                    <button key={u.key} type="button" style={{ fontSize: 11.5, padding: '2px 8px' }} onClick={() => { setBlankCheckModal(null); focusField(u.key); }}>
                      {stripTags(u.label)} →
                    </button>
                  ))}
                </div>
              </div>
            )}
            {blankCheckModal.missing.length > 0 && (
              <>
                <p style={{ fontSize: 12.5, color: 'var(--color-muted-foreground)', margin: '0 0 10px' }}>
                  以下官方評定書專案欄位目前為空白，可直接在此快速補填，或略過照常匯出：
                </p>
                <div className="form-grid">
                  {blankCheckModal.missing.map((m) => (
                    <div key={m.key} className="field">
                      <label>{m.label}</label>
                      <input type="text" placeholder={m.hint} value={projInfo[m.key] || ''} onChange={(e) => setProjInfo((p) => ({ ...p, [m.key]: e.target.value }))} />
                    </div>
                  ))}
                </div>
              </>
            )}
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 14 }}>
              <button type="button" onClick={() => setBlankCheckModal(null)}>返回檢查</button>
              <button type="button" className="btn-primary" onClick={() => { const tk = blankCheckModal.requestedTemplateKey; setBlankCheckModal(null); handleExportDocx(tk, true); }}>確認並匯出 Word</button>
            </div>
          </div>
        </div>
      )}

      {/* Modal: 47-Method Named Scheme Snapshot & Side-by-Side Diff Compare */}
      {showSchemeModal && (
        <div className="modal-backdrop" onClick={() => setShowSchemeModal(false)}>
          <div className="modal-card" style={{ maxWidth: 960, width: '94vw', maxHeight: '86vh', overflowY: 'auto' }} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
              <h3 style={{ margin: 0 }}>方案比較 — {activeMethod.name}</h3>
              <button type="button" className="btn-ghost" onClick={() => setShowSchemeModal(false)}><X size={16} /></button>
            </div>
            <p style={{ fontSize: 12, color: 'var(--color-muted-foreground)', margin: '0 0 10px' }}>
              把目前輸入存成命名方案（例如「原設計」「換一級主機」），改完輸入再存一個即可並排比較。所有方案皆隨 <code>Ctrl+S</code> 保存於專案檔，有差異的計算結果會自動標紅。
            </p>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 12, flexWrap: 'wrap' }}>
              <input
                type="text"
                placeholder="輸入新方案名稱…"
                value={newSchemeName}
                onChange={(e) => setNewSchemeName(e.target.value)}
                style={{ minWidth: 200, fontSize: 12.5 }}
              />
              <button type="button" className="btn-primary" style={{ fontSize: 12 }} onClick={handleSaveCurrentAsScheme}>
                <Plus size={13} />目前輸入存成方案
              </button>
            </div>
            {schemeCmp && (
              <div className="table-wrap" style={{ maxHeight: '58vh', overflow: 'auto' }}>
                <table className="data-grid" style={{ fontSize: 12 }}>
                  <thead>
                    <tr>
                      <th style={{ minWidth: 160 }}>比較項目</th>
                      {schemeCmp.columns.map((col, ci) => (
                        <th key={ci} style={{ minWidth: 140, textAlign: 'center' }}>
                          <div>{col}</div>
                          {ci > 0 && (
                            <div style={{ display: 'flex', justifyContent: 'center', gap: 4, marginTop: 4 }}>
                              <button type="button" style={{ fontSize: 10.5, padding: '1px 6px' }} onClick={() => handleApplyScheme(ci - 1)}>套用</button>
                              <button type="button" style={{ fontSize: 10.5, padding: '1px 6px' }} onClick={() => handleRenameScheme(ci - 1)}>改名</button>
                              <button type="button" style={{ fontSize: 10.5, padding: '1px 6px', color: 'var(--status-danger-fg)' }} onClick={() => handleDeleteScheme(ci - 1)}>刪除</button>
                            </div>
                          )}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {schemeCmp.summaryRows.map((row, ri) => (
                      <tr key={`s-${ri}`}>
                        <td style={{ fontWeight: 600 }}>{stripTags(row.label)}</td>
                        {row.values.map((v, ci) => (
                          <td key={ci} style={{ textAlign: 'center', fontWeight: row.changed ? 700 : 400, color: row.changed ? 'var(--status-danger-fg)' : undefined }}>
                            {stripTags(v) || '—'}
                          </td>
                        ))}
                      </tr>
                    ))}
                    {schemeCmp.errors.some(Boolean) && (
                      <tr>
                        <td style={{ fontWeight: 600 }}>計算狀態</td>
                        {schemeCmp.errors.map((err, ci) => (
                          <td key={ci} style={{ textAlign: 'center', color: err ? 'var(--status-danger-fg)' : 'var(--status-ok-fg)' }}>
                            {err ? `資料不足：${err}` : '完成'}
                          </td>
                        ))}
                      </tr>
                    )}
                    {schemeCmp.diffRows.length > 0 && (
                      <>
                        <tr>
                          <td colSpan={schemeCmp.columns.length + 1} style={{ background: 'var(--surface-elevated)', fontWeight: 700, textAlign: 'center' }}>
                            ── 不同的輸入欄位（{schemeCmp.diffRows.length}{schemeCmp.extraDiffCount > 0 ? `+${schemeCmp.extraDiffCount}` : ''} 項）──
                          </td>
                        </tr>
                        {schemeCmp.diffRows.map((d, di) => (
                          <tr key={`d-${di}`}>
                            <td>{stripTags(d.label)}</td>
                            {d.values.map((v, ci) => (
                              <td key={ci} style={{ textAlign: 'center', whiteSpace: 'pre-line', fontSize: 11.5 }}>{v}</td>
                            ))}
                          </tr>
                        ))}
                      </>
                    )}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Modal: Sources (3 Tabs: Method / All Manuals + Search / 18 Typos) & Local Manual PDF Page Jump */}
      {showSourcesModal && sourcesData && (
        <div className="modal-backdrop" onClick={() => setShowSourcesModal(false)}>
          <div className="modal-card" style={{ maxWidth: 960, width: '94vw', maxHeight: '88vh', overflowY: 'auto' }} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
              <h3 style={{ margin: 0 }}>官方手冊條文出處、PDF 跳頁與勘誤表</h3>
              <button type="button" className="btn-ghost" onClick={() => setShowSourcesModal(false)}><X size={16} /></button>
            </div>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', padding: '7px 10px', borderRadius: 8, background: 'var(--surface-elevated)', border: '1px solid var(--color-border)', marginBottom: 10, fontSize: 12 }}>
              <FolderOpen size={14} />
              <span>本機手冊 PDF 資料夾（已偵測 <strong>{sourcesData.availableManualCount} / {sourcesData.totalManualCount}</strong> 本）：</span>
              <input
                type="text"
                placeholder="輸入或選擇存放官方手冊 PDF 的資料夾路徑（設定後點頁碼即可內嵌跳頁預覽）"
                value={manualRootInput}
                onChange={(e) => setManualRootInput(e.target.value)}
                style={{ flex: 1, minWidth: 220, fontSize: 12 }}
              />
              <button type="button" style={{ fontSize: 12 }} onClick={handlePickManualFolder}>
                {window.eewhDesktop?.selectFolder ? '選擇資料夾' : '套用路徑'}
              </button>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginBottom: 10 }}>
              <div className="subtabs" style={{ margin: 0 }}>
                <button type="button" className={`subtab-btn ${sourcesTab === 'method' ? 'active' : ''}`} onClick={() => setSourcesTab('method')}>本方法條文 ({sourcesData.rows.length})</button>
                <button type="button" className={`subtab-btn ${sourcesTab === 'all' ? 'active' : ''}`} onClick={() => setSourcesTab('all')}>全部手冊 ({sourcesData.allRows.length})</button>
                <button type="button" className={`subtab-btn ${sourcesTab === 'typos' ? 'active' : ''}`} onClick={() => setSourcesTab('typos')}>官方格式勘誤 ({sourcesData.typoNotes.length})</button>
              </div>
              {sourcesTab !== 'typos' && (
                <div style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                  <Search size={13} />
                  <input
                    type="text"
                    placeholder="搜尋條文、係數、表名或公式…"
                    value={sourceSearch}
                    onChange={(e) => setSourceSearch(e.target.value)}
                    style={{ width: 220, fontSize: 12 }}
                  />
                </div>
              )}
            </div>
            {sourcesTab !== 'typos' ? (
              <table className="data-grid" style={{ fontSize: 12 }}>
                <thead><tr><th>手冊</th><th>項目</th><th>公式／係數</th><th>條文出處</th><th>PDF 頁碼</th></tr></thead>
                <tbody>
                  {(sourcesTab === 'method' ? sourcesData.rows : sourcesData.allRows)
                    .filter((r) => {
                      const q = sourceSearch.trim().toLowerCase();
                      if (!q) return true;
                      return `${r.manual} ${r.item} ${r.value} ${r.reference} ${r.note}`.toLowerCase().includes(q);
                    })
                    .map((r, i) => (
                      <tr key={i}>
                        <td>{r.manual}</td>
                        <td>{r.item}</td>
                        <td className="mono">{r.value}</td>
                        <td style={{ whiteSpace: 'nowrap' }}>{r.reference}</td>
                        <td className="mono" style={{ whiteSpace: 'nowrap' }}>
                          {r.pageNum ? (
                            <button
                              type="button"
                              className="btn-ghost"
                              style={{ padding: '1px 6px', fontSize: 12, color: r.pdfAvailable ? 'var(--color-primary)' : 'var(--color-muted-foreground)', textDecoration: 'underline' }}
                              title={r.pdfAvailable ? `點擊開啟手冊並跳至第 ${r.pageNum} 頁` : '請先在上方設定本機官方手冊 PDF 資料夾'}
                              onClick={() => handleOpenManualPdf(r)}
                            >
                              {r.page}
                            </button>
                          ) : (r.page || '—')}
                        </td>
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

      {/* Modal: Built-In Official Manual PDF Page Viewer (#page=N) */}
      {pdfPreview && (
        <div className="modal-backdrop" style={{ zIndex: 60 }} onClick={() => setPdfPreview(null)}>
          <div className="modal-card" style={{ width: 'min(1080px, 95vw)', height: '90vh', display: 'flex', flexDirection: 'column', gap: 8 }} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
              <div style={{ fontWeight: 700, fontSize: 14 }}>
                {pdfPreview.manualName} — 第 {pdfPreview.pageNum} 頁（PDF 頁數）
              </div>
              <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                <button type="button" style={{ fontSize: 12 }} onClick={() => setPdfPreview((p) => p ? { ...p, pageNum: Math.max(1, p.pageNum - 1) } : null)}>◀ 上一頁</button>
                <input
                  type="number"
                  min={1}
                  value={pdfPreview.pageNum}
                  onChange={(e) => setPdfPreview((p) => p ? { ...p, pageNum: Math.max(1, parseInt(e.target.value, 10) || 1) } : null)}
                  style={{ width: 64, fontSize: 12, textAlign: 'center' }}
                />
                <button type="button" style={{ fontSize: 12 }} onClick={() => setPdfPreview((p) => p ? { ...p, pageNum: p.pageNum + 1 } : null)}>下一頁 ▶</button>
                <a
                  href={getManualPdfUrl(pdfPreview.manualKey, pdfPreview.pageNum)}
                  target="_blank"
                  rel="noreferrer"
                  style={{ fontSize: 12, display: 'inline-flex', alignItems: 'center', gap: 4, padding: '4px 8px', border: '1px solid var(--color-border)', borderRadius: 6, textDecoration: 'none', color: 'inherit' }}
                >
                  <ExternalLink size={12} />新分頁開啟
                </a>
                <button type="button" className="btn-ghost" onClick={() => setPdfPreview(null)}><X size={16} /></button>
              </div>
            </div>
            <iframe
              key={`${pdfPreview.manualKey}-${pdfPreview.pageNum}`}
              title={pdfPreview.manualName}
              src={getManualPdfUrl(pdfPreview.manualKey, pdfPreview.pageNum)}
              style={{ flex: 1, width: '100%', border: '1px solid var(--color-border)', borderRadius: 6, background: '#fff' }}
            />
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
