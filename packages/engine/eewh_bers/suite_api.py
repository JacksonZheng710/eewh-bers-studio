"""Schema-driven FastAPI router exposing the vendored 47-method / 30-template EEWH-BERS Suite."""

from __future__ import annotations

import base64
import io
import re
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from eewh_bers.suite import ai_read, assessment, drawing, methods as M, sources
from eewh_bers.suite.gui import docs, review_sheet, xlsx_book
from eewh_bers.suite.methods.core import F, Method
from eewh_bers.suite.methods.sanity import check as sanity_check, compare as declared_compare, missing as missing_data
from eewh_bers.suite.version import AI_URL, VERSION as SUITE_VERSION

router = APIRouter(prefix="/suite", tags=["suite"])

EDITION_TABS = [
    ("2026 綠建築", "2026 EEWH 綠建築評估手冊"),
    ("2024 BERS", "2024 BERS 建築能效評估手冊"),
    ("2023 綠建築", "2023 EEWH 綠建築評估手冊"),
    ("2022 BERS／EB", "2022 BERS／EEWH-EB"),
    ("2019 綠建築", "2019 EEWH 綠建築評估手冊"),
    ("2015 綠建築", "2015 EEWH 綠建築評估手冊"),
    ("2012 綠建築", "2012 EEWH 綠建築評估手冊"),
    ("技術規則", "建築技術規則 綠建築專章（節能）"),
    ("計算工具", "計算工具（EEV／EAC／EL）"),
]


def _serialize_field(f: F) -> dict[str, Any]:
    out: dict[str, Any] = {
        "key": f.key,
        "label": f.label,
        "kind": f.kind,
        "default": f.default,
        "unit": f.unit,
        "tip": f.tip,
        "decimals": f.decimals,
        "optional": f.optional,
        "rows": f.rows,
        "show": [[k, list(vals)] for k, vals in (f.show or ())],
        "guide": f.guide,
        "fold": f.fold,
        "hint": f.hint,
        "multiline": f.multiline,
        "rowLabels": list(f.row_labels or ()),
    }
    if f.kind == "table" and f.options:
        out["columns"] = [_serialize_field(c) for c in f.options]
    elif f.kind == "choice" and f.options is not None:
        out["options"] = list(f.options)
    return out


def _serialize_method(m: Method) -> dict[str, Any]:
    return {
        "mid": m.mid,
        "edition": m.edition,
        "btype": m.btype,
        "name": m.name,
        "desc": m.desc,
        "fields": [_serialize_field(f) for f in m.fields],
        "defaults": M.defaults(m.fields),
    }


def _reusable_values(src: Method, v: dict[str, Any], dst: Method) -> dict[str, Any]:
    base = M.defaults(src.fields)
    sf = {f.key: f for f in src.fields if f.kind != "header"}
    tgt = {f.key: f for f in dst.fields if f.kind != "header"}
    out: dict[str, Any] = {}
    for k, x in (v or {}).items():
        f, g = tgt.get(k), sf.get(k)
        if not f or not g or f.kind != g.kind or x == base.get(k) or x is None:
            continue
        if f.kind == "choice" and str(x) not in [str(o) for o in (f.options or [])]:
            continue
        if f.kind == "table":
            if {c.key for c in (f.options or [])} != {c.key for c in (g.options or [])} or not x:
                continue
            ok = all(
                str(r.get(c.key)) in [str(o) for o in (c.options or [])]
                for r in x if isinstance(r, dict)
                for c in (f.options or []) if c.kind == "choice"
            )
            if not ok:
                continue
        out[k] = x
    return out


def _coerce_values(m: Method, raw: dict[str, Any]) -> dict[str, Any]:
    vals = {**M.defaults(m.fields), **(raw or {})}
    for f in m.fields:
        if f.kind == "header":
            continue
        v = vals.get(f.key)
        if f.kind == "float":
            if v in (None, ""):
                vals[f.key] = None if f.optional else 0.0
            else:
                try:
                    vals[f.key] = float(v)
                except (TypeError, ValueError):
                    vals[f.key] = None if f.optional else 0.0
        elif f.kind == "int":
            try:
                vals[f.key] = int(float(v)) if v not in (None, "") else 0
            except (TypeError, ValueError):
                vals[f.key] = 0
        elif f.kind == "bool":
            vals[f.key] = bool(v)
        elif f.kind == "table" and isinstance(v, list):
            cols = f.options or []
            clean_rows: list[dict[str, Any]] = []
            for row in v:
                if not isinstance(row, dict):
                    continue
                nr = dict(row)
                for c in cols:
                    cv = nr.get(c.key)
                    if c.kind == "float":
                        if cv in (None, ""):
                            nr[c.key] = None if c.optional else (c.default if c.default is not None else 0.0)
                        else:
                            try:
                                nr[c.key] = float(cv)
                            except (TypeError, ValueError):
                                nr[c.key] = None if c.optional else 0.0
                    elif c.kind == "int":
                        try:
                            nr[c.key] = int(float(cv)) if cv not in (None, "") else int(c.default or 0)
                        except (TypeError, ValueError):
                            nr[c.key] = int(c.default or 0)
                    elif c.kind == "bool":
                        nr[c.key] = bool(cv)
                clean_rows.append(nr)
            vals[f.key] = clean_rows
    return vals


def _plain(s: Any) -> str:
    return re.sub(r"</?(?:sub|sup|b|i|br)\s*/?>", "", str(s or ""))


def _template_display(key: str | None) -> str:
    if not key:
        return ""
    if key in docs.TEMPLATES:
        return docs.TEMPLATES[key][0]
    return key


class SuiteComputeRequest(BaseModel):
    mid: str
    values: dict[str, Any] = Field(default_factory=dict)
    declared: dict[str, str] = Field(default_factory=dict)


class SuiteReuseRequest(BaseModel):
    srcMid: str
    srcValues: dict[str, Any] = Field(default_factory=dict)
    dstMid: str


class SuiteExportRequest(BaseModel):
    mid: str
    values: dict[str, Any] = Field(default_factory=dict)
    projectInfo: dict[str, Any] = Field(default_factory=dict)
    declared: dict[str, str] = Field(default_factory=dict)
    templateKey: str | None = None


class SuiteFileRequest(BaseModel):
    filename: str
    contentBase64: str
    aiEnabled: bool = False
    aiUrl: str | None = None
    aiKey: str | None = None
    aiModel: str | None = None


@router.get("/methods")
def list_suite_methods() -> dict[str, Any]:
    ed_order = {label: i for i, (label, _) in enumerate(EDITION_TABS)}
    tabs = []
    for short, full in EDITION_TABS:
        btypes = M.btypes(full)
        if btypes:
            tabs.append({"short": short, "edition": full, "btypes": btypes})
    # Include any editions not in EDITION_TABS
    known_editions = {t["edition"] for t in tabs}
    for ed in M.editions():
        if ed not in known_editions:
            tabs.append({"short": ed[:10], "edition": ed, "btypes": M.btypes(ed)})

    return {
        "suiteVersion": SUITE_VERSION,
        "aiDefaultUrl": AI_URL,
        "editionTabs": tabs,
        "methods": [_serialize_method(m) for m in M.REGISTRY],
        "docFields": [{"group": grp, "key": k, "hint": h} for grp, k, h in docs.DOC_FIELDS],
        "typoNotes": [
            {"source": s, "original": o, "fixed": fx, "basis": b}
            for s, o, fx, b in sources.TYPO_NOTES
        ],
    }


@router.post("/compute")
def compute_suite_method(req: SuiteComputeRequest) -> dict[str, Any]:
    m = M.find(req.mid)
    if m is None:
        raise HTTPException(404, f"找不到評估方法：{req.mid}")
    vals = _coerce_values(m, req.values)
    sanity_warnings = sanity_check(vals, m.fields)
    miss = [{"key": k, "label": lab, "definite": bool(d)} for k, lab, d in missing_data(vals, m.fields)]
    try:
        rep = m.compute(vals)
    except ValueError as exc:
        return {
            "ok": False,
            "error": str(exc),
            "sanityWarnings": sanity_warnings,
            "missingItems": miss,
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "error": f"計算錯誤：{exc}",
            "sanityWarnings": sanity_warnings,
            "missingItems": miss,
        }

    tkey = docs.template_for(m, rep)
    ekey = docs.extra_for(m, rep)
    cmp_items = [(str(k), str(v)) for k, v in rep.summary]
    for _, rows, headers in rep.sections:
        if headers is None:
            for r in rows:
                if len(r) >= 2:
                    cmp_items.append((_plain(r[0]), str(r[1])))
    diffs = [
        {"item": it, "declared": dec, "calculated": calc}
        for it, dec, calc in declared_compare(cmp_items, req.declared or {})
    ]

    return {
        "ok": True,
        "title": rep.title,
        "summary": [{"label": str(k), "value": str(v)} for k, v in rep.summary],
        "sections": [
            {
                "title": str(title),
                "headers": [str(h) for h in headers] if headers else None,
                "rows": [[str(c) for c in r] for r in rows],
            }
            for title, rows, headers in rep.sections
        ],
        "checks": [
            {"item": str(it), "passed": bool(ok), "detail": str(det)}
            for it, ok, det in rep.checks
        ],
        "notes": [str(n) for n in rep.notes],
        "outputs": {str(k): v for k, v in rep.outputs.items() if isinstance(v, (int, float, str, bool)) or v is None},
        "sanityWarnings": sanity_warnings,
        "missingItems": miss,
        "declaredDiffs": diffs,
        "templateKey": tkey,
        "templateName": _template_display(tkey),
        "extraKey": ekey,
        "extraName": _template_display(ekey),
    }


@router.post("/reuse")
def reuse_suite_inputs(req: SuiteReuseRequest) -> dict[str, Any]:
    src = M.find(req.srcMid)
    dst = M.find(req.dstMid)
    if src is None or dst is None:
        raise HTTPException(404, "來源或目標評估方法不存在")
    reused = _reusable_values(src, req.srcValues, dst)
    return {"reusedCount": len(reused), "values": reused}


@router.get("/sources")
def get_suite_sources(mid: str) -> dict[str, Any]:
    m = M.find(mid)
    if m is None:
        raise HTTPException(404, f"找不到評估方法：{mid}")
    rows = sources.rows_for(m.edition, m.btype, m.name)
    return {
        "mid": m.mid,
        "rows": [
            {
                "group": grp,
                "manual": man,
                "item": it,
                "value": val,
                "reference": ref,
                "page": pg,
                "note": note,
            }
            for grp, man, it, val, ref, pg, note in rows
        ],
        "typoNotes": [
            {"source": s, "original": o, "fixed": fx, "basis": b}
            for s, o, fx, b in sources.TYPO_NOTES
        ],
    }


@router.post("/export-check")
def check_suite_export_blanks(req: SuiteExportRequest) -> dict[str, Any]:
    m = M.find(req.mid)
    if m is None:
        raise HTTPException(404, f"找不到評估方法：{req.mid}")
    vals = _coerce_values(m, req.values)
    rep = m.compute(vals)
    tkey = req.templateKey or docs.template_for(m, rep)
    info = req.projectInfo or {}
    core_keys = ["案名", "申請人", "地址", "建築師／技師", "事務所名稱", "所屬行政區", "建築物概要", "評定日期"]
    hints = {k: h for _, k, h in docs.DOC_FIELDS}
    missing = [
        {"key": k, "label": k, "hint": hints.get(k, "")}
        for k in core_keys
        if not str(info.get(k) or "").strip()
    ]
    return {
        "templateKey": tkey,
        "templateName": _template_display(tkey),
        "missing": missing,
    }


@router.post("/export-docx")
def export_suite_docx(req: SuiteExportRequest) -> Response:
    m = M.find(req.mid)
    if m is None:
        raise HTTPException(404, f"找不到評估方法：{req.mid}")
    vals = _coerce_values(m, req.values)
    try:
        rep = m.compute(vals)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(422, f"無法計算以匯出 Word：{exc}") from exc

    buf = io.BytesIO()
    used_key = docs.export_document(buf, m, vals, rep, req.projectInfo or {}, key=req.templateKey)
    if used_key is None:
        raise HTTPException(422, "此評估方法沒有對應的官方 Word 評定書範本，請改匯出 Excel 計算結果表。")
    safe_name = re.sub(r'[\\/:*?"<>|]+', "_", f"{req.projectInfo.get('案名') or 'EEWH'}_{used_key}.docx")
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename=\"eewh_official.docx\"; filename*=UTF-8''{quote(safe_name)}"},
    )


@router.post("/export-xlsx")
def export_suite_xlsx(req: SuiteExportRequest) -> Response:
    m = M.find(req.mid)
    if m is None:
        raise HTTPException(404, f"找不到評估方法：{req.mid}")
    vals = _coerce_values(m, req.values)
    try:
        rep = m.compute(vals)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(422, f"無法計算以匯出 Excel：{exc}") from exc
    buf = io.BytesIO()
    xlsx_book.export_xlsx(buf, [(m, vals, rep)], req.projectInfo or {})
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="eewh_official_book.xlsx"'},
    )


@router.post("/export-review-xlsx")
def export_suite_review_xlsx(req: SuiteExportRequest) -> Response:
    m = M.find(req.mid)
    if m is None:
        raise HTTPException(404, f"找不到評估方法：{req.mid}")
    vals = _coerce_values(m, req.values)
    method_label = f"{m.edition} {m.btype} {m.name}"
    rows: list[tuple[str, str, str]] = []
    compares: list[tuple[str, str, str, str, str]] = []
    for _, lab, definite in missing_data(vals, m.fields):
        rows.append((method_label, "缺少資料" if definite else "待確認", lab))
    for w in sanity_check(vals, m.fields):
        rows.append((method_label, "輸入警示", w))
    try:
        rep = m.compute(vals)
        for it, ok, det in rep.checks:
            if not ok:
                rows.append((method_label, "檢核不合格", f"{it}：{det}"))
        cmp_items = [(str(k), str(v)) for k, v in rep.summary]
        diffs = {it: (dec, calc) for it, dec, calc in declared_compare(cmp_items, req.declared or {})}
        for label, calc in cmp_items:
            raw = str((req.declared or {}).get(label) or "").strip()
            if raw:
                compares.append((method_label, label, raw, str(calc), "不符" if label in diffs else "符合"))
        for it, (dec, calc) in diffs.items():
            rows.append((method_label, "申請書不符", f"{it}：申請書 {dec} vs 軟體 {calc}"))
    except Exception as exc:  # noqa: BLE001
        rows.append((method_label, "無法計算", str(exc)))

    buf = io.BytesIO()
    review_sheet.export_review(buf, rows, compares, req.projectInfo or {})
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="eewh_review_opinion.xlsx"'},
    )


@router.post("/assessment/parse")
def parse_applicant_assessment(req: SuiteFileRequest) -> dict[str, Any]:
    raw = base64.b64decode(req.contentBase64)
    suffix = Path(req.filename).suffix.lower() or ".pdf"
    if suffix not in (".pdf", ".docx"):
        raise HTTPException(400, "僅支援申請者評定書／計算書之 .pdf 或 .docx 電子檔。")
    with tempfile.TemporaryDirectory(prefix="eewh_assess_") as td:
        fp = Path(td) / f"upload{suffix}"
        fp.write_bytes(raw)
        try:
            doc = assessment.read(str(fp))
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(422, f"解析評定書失敗：{exc}") from exc

    return {
        "filename": req.filename,
        "pageCount": len(doc.pages),
        "hasText": doc.has_text,
        "detectedMid": doc.mid,
        "methodWhy": doc.method_why,
        "items": [
            {
                "kind": it.kind,
                "key": it.key,
                "label": it.label,
                "value": it.value,
                "page": it.page,
                "context": it.context,
            }
            for it in doc.items
        ],
        "tableCount": len(doc.tables),
        "tables": [
            {
                "category": getattr(tb, "category", ""),
                "title": getattr(tb, "title", ""),
                "page": getattr(tb, "page", 0),
                "rows": getattr(tb, "rows", []),
            }
            for tb in doc.tables
        ],
    }


@router.post("/drawing/parse")
def parse_suite_drawing(req: SuiteFileRequest) -> dict[str, Any]:
    raw = base64.b64decode(req.contentBase64)
    suffix = Path(req.filename).suffix.lower() or ".dxf"
    if suffix not in (".dxf", ".xlsx", ".xlsm", ".xls", ".pdf", ".dwg"):
        raise HTTPException(400, "僅支援 .pdf / .dxf / .dwg / .xlsx 圖說與設備表。")
    with tempfile.TemporaryDirectory(prefix="eewh_draw_") as td:
        fp = Path(td) / f"drawing{suffix}"
        fp.write_bytes(raw)
        notes: list[str] = []
        found = []
        try:
            if suffix == ".dxf":
                found = drawing.read_dxf(str(fp))
            elif suffix in (".xlsx", ".xlsm", ".xls"):
                found = drawing.read_excel(str(fp))
            elif suffix == ".dwg":
                dxf_path = drawing.dwg_to_dxf(str(fp))
                found = drawing.read_dxf(dxf_path)
            elif suffix == ".pdf":
                n_pages = drawing.pdf_page_count(str(fp))
                # Try native text extraction first; fall back to RapidOCR if installed
                try:
                    found = drawing.read_pdf(str(fp))
                except ImportError:
                    notes.append("目前本機未安裝 RapidOCR，改採 PDF 文字層解析。")
                    from eewh_bers.io.drawing_import import inspect_drawing_bytes
                    fallback = inspect_drawing_bytes(raw, req.filename)
                    return {
                        "filename": req.filename,
                        "pageCount": n_pages,
                        "tables": [],
                        "fallbackCandidates": fallback.get("candidates", []),
                        "notes": notes + fallback.get("notes", []),
                    }
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(422, f"讀取圖說失敗：{exc}") from exc

        # Optional AI visual assist for PDFs when explicitly enabled by user
        if req.aiEnabled and req.aiKey and suffix == ".pdf" and not found:
            try:
                url = ai_read.check_url(req.aiUrl or AI_URL)
                ai_read.check_key(req.aiKey)
                img = drawing.render_pdf(str(fp), 0, dpi=200)
                ai_tables = ai_read.read_table(img, [], url=url, key=req.aiKey, model=req.aiModel or "")
                if ai_tables:
                    found.extend(ai_tables)
                    notes.append("已透過 AI 視覺伺服器補讀設備表並通過原表文字核對。")
            except Exception as exc:  # noqa: BLE001
                notes.append(f"AI 視覺補讀未成功：{exc}")

    return {
        "filename": req.filename,
        "tables": [
            {
                "category": getattr(tb, "category", getattr(tb, "cat", "")),
                "title": getattr(tb, "title", ""),
                "page": getattr(tb, "page", 0),
                "rows": getattr(tb, "rows", []),
            }
            for tb in found
        ],
        "notes": notes,
    }
