"""Schema-driven FastAPI router exposing the vendored 47-method / 30-template EEWH-BERS Suite."""

from __future__ import annotations

import base64
import copy
import io
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from eewh_bers.io.project_store import create_demo_project
from eewh_bers.suite import ai_read, assessment, drawing, methods as M, paths as suite_paths, sources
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


def _manual_cfg_path() -> Path:
    base = Path(os.environ.get("APPDATA") or Path.home()) / ".eewh_bers_studio"
    base.mkdir(parents=True, exist_ok=True)
    return base / "manual_config.json"


def _load_manual_root() -> str:
    env_dir = (os.environ.get("EEWH_MANUAL_ROOT") or "").strip()
    if env_dir and Path(env_dir).is_dir():
        return env_dir
    cfg = _manual_cfg_path()
    if cfg.exists():
        try:
            data = json.loads(cfg.read_text(encoding="utf-8"))
            saved = str(data.get("manualRoot") or "").strip()
            if saved and Path(saved).is_dir():
                return saved
        except Exception:  # noqa: BLE001
            pass
    default_root = suite_paths.manual_root()
    if default_root and default_root.is_dir():
        return str(default_root)
    return ""


def _save_manual_root(folder: str) -> str:
    cleaned = (folder or "").strip()
    if cleaned and not Path(cleaned).is_dir():
        raise HTTPException(400, f"手冊資料夾不存在：{cleaned}")
    cfg = _manual_cfg_path()
    cfg.write_text(json.dumps({"manualRoot": cleaned}, ensure_ascii=False, indent=2), encoding="utf-8")
    return cleaned


def _resolve_manual_pdf(manual_key: str, root_str: str | None = None) -> Path | None:
    if manual_key not in sources.MANUALS:
        return None
    root_s = _load_manual_root() if root_str is None else root_str
    if not root_s:
        return None
    root = Path(root_s)
    if not root.is_dir():
        return None
    rel = sources.MANUALS[manual_key][1]
    cand1 = root / rel
    if cand1.is_file():
        return cand1
    # Also allow selecting the "手冊" subfolder directly OR a flat folder containing the PDFs
    rel_no_prefix = rel[3:] if rel.startswith("手冊/") else rel
    cand2 = root / rel_no_prefix
    if cand2.is_file():
        return cand2
    fname = Path(rel).name
    cand3 = root / fname
    if cand3.is_file():
        return cand3
    for hit in root.rglob(fname):
        if hit.is_file():
            return hit
    return None


def _is_field_visible(f: F, vals: dict[str, Any]) -> bool:
    if not f.show:
        return True
    return all(vals.get(k) in allowed for k, allowed in f.show)


def _guess_error_field_key(m: Method, vals: dict[str, Any], err_msg: str, miss: list[dict[str, Any]]) -> str | None:
    for item in miss:
        if item.get("definite") and item.get("key"):
            return str(item["key"])
    low = (err_msg or "").lower()
    for f in m.fields:
        if f.kind == "header" or not _is_field_visible(f, vals):
            continue
        if f.key.lower() in low or (f.label and f.label.split("（")[0].strip() in (err_msg or "")):
            return f.key
    if miss and miss[0].get("key"):
        return str(miss[0]["key"])
    for f in m.fields:
        if f.kind in ("float", "int") and not f.optional and _is_field_visible(f, vals) and not vals.get(f.key):
            return f.key
    return None


def _untouched_fields(m: Method, vals: dict[str, Any]) -> list[dict[str, str]]:
    base = M.defaults(m.fields)
    out: list[dict[str, str]] = []
    for f in m.fields:
        if f.kind in ("header", "bool", "choice") or f.optional or not _is_field_visible(f, vals):
            continue
        v = vals.get(f.key)
        b = base.get(f.key)
        if f.kind in ("float", "int") and v == b and (v is None or v == 0):
            out.append({"key": f.key, "label": f.label})
    return out


def _fmt_diff_cell(x: Any) -> str:
    if x is None or x == "":
        return "空白"
    if isinstance(x, bool):
        return "是" if x else "否"
    if isinstance(x, float):
        return f"{x:.4f}".rstrip("0").rstrip(".") or "0"
    return str(x)


def _fmt_field_diff(f: F, x: Any, first: Any = None) -> str:
    if f.kind == "table":
        if first is None or x == first:
            return f"{len(x or [])} 列"
        names = {c.key: c.label.split("（")[0].split(" ")[0] for c in (f.options or [])}
        a, b = list(first or []), list(x or [])
        out: list[str] = []
        for i in range(max(len(a), len(b))):
            ra = a[i] if i < len(a) else None
            rb = b[i] if i < len(b) else None
            if ra == rb:
                continue
            tag = (rb or ra or {}).get("no") or (rb or ra or {}).get("room") or (rb or ra or {}).get("label") or f"第{i + 1}列"
            if ra is None or rb is None:
                out.append(f"{tag} {'新增' if ra is None else '刪除'}")
                continue
            for k, lab in names.items():
                if ra.get(k) != rb.get(k):
                    out.append(f"{tag} {lab} {_fmt_diff_cell(ra.get(k))}→{_fmt_diff_cell(rb.get(k))}")
        more = f"…等 {len(out)} 處" if len(out) > 3 else ""
        return "\n".join(out[:3]) + more
    if x is None:
        return "（預設）"
    return _fmt_diff_cell(x)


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
    reviewMode: bool = False


class SuiteSchemeItem(BaseModel):
    name: str
    values: dict[str, Any] = Field(default_factory=dict)


class SuiteSchemeCompareRequest(BaseModel):
    mid: str
    currentValues: dict[str, Any] = Field(default_factory=dict)
    schemes: list[SuiteSchemeItem] = Field(default_factory=list)


class SuiteManualConfigRequest(BaseModel):
    manualRoot: str = ""


class SuiteLegacyImportRequest(BaseModel):
    payload: dict[str, Any]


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
    untouched = _untouched_fields(m, vals)
    try:
        rep = m.compute(vals)
    except ValueError as exc:
        err_str = str(exc)
        return {
            "ok": False,
            "error": err_str,
            "errorFieldKey": _guess_error_field_key(m, vals, err_str, miss),
            "sanityWarnings": sanity_warnings,
            "missingItems": miss,
            "untouchedFields": untouched,
        }
    except Exception as exc:  # noqa: BLE001
        err_str = f"計算錯誤：{exc}"
        return {
            "ok": False,
            "error": err_str,
            "errorFieldKey": _guess_error_field_key(m, vals, err_str, miss),
            "sanityWarnings": sanity_warnings,
            "missingItems": miss,
            "untouchedFields": untouched,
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
        "untouchedFields": untouched,
        "declaredDiffs": diffs,
        "templateKey": tkey,
        "templateName": _template_display(tkey),
        "extraKey": ekey,
        "extraName": _template_display(ekey),
    }


@router.post("/schemes/compare")
def compare_suite_schemes(req: SuiteSchemeCompareRequest) -> dict[str, Any]:
    m = M.find(req.mid)
    if m is None:
        raise HTTPException(404, f"找不到評估方法：{req.mid}")
    cols: list[tuple[str, dict[str, Any]]] = [("目前輸入", _coerce_values(m, req.currentValues))]
    for s in req.schemes:
        cols.append((s.name or "未命名方案", _coerce_values(m, s.values)))

    results: list[tuple[Any, str]] = []
    for _, v in cols:
        try:
            rep = m.compute(copy.deepcopy(v))
            results.append((rep, ""))
        except Exception as exc:  # noqa: BLE001
            results.append((None, str(exc) or exc.__class__.__name__))

    labels: list[str] = []
    for rep, _ in results:
        for k, _ in (rep.summary if rep else []):
            ks = str(k)
            if ks not in labels:
                labels.append(ks)

    summary_rows: list[dict[str, Any]] = []
    for label in labels:
        row_vals = [str(dict(rep.summary).get(label, "")) if rep else "" for rep, _ in results]
        non_empty = {v for v in row_vals if v}
        summary_rows.append({"label": label, "values": row_vals, "changed": len(non_empty) > 1})

    errors = [err for _, err in results]

    diff_rows: list[dict[str, Any]] = []
    for f in m.fields:
        if f.kind == "header":
            continue
        raw_vals = [v.get(f.key) for _, v in cols]
        if any(x != raw_vals[0] for x in raw_vals[1:]):
            diff_rows.append({
                "key": f.key,
                "label": f.label,
                "values": [_fmt_field_diff(f, x, raw_vals[0] if i else None) for i, x in enumerate(raw_vals)],
            })

    return {
        "mid": m.mid,
        "methodName": m.name,
        "columns": [n for n, _ in cols],
        "summaryRows": summary_rows,
        "errors": errors,
        "diffRows": diff_rows[:25],
        "extraDiffCount": max(0, len(diff_rows) - 25),
    }


@router.post("/reuse")
def reuse_suite_inputs(req: SuiteReuseRequest) -> dict[str, Any]:
    src = M.find(req.srcMid)
    dst = M.find(req.dstMid)
    if src is None or dst is None:
        raise HTTPException(404, "來源或目標評估方法不存在")
    reused = _reusable_values(src, req.srcValues, dst)
    return {"reusedCount": len(reused), "values": reused}


def _serialize_source_groups(group_keys: list[str], manual_root: str) -> list[dict[str, Any]]:
    avail_cache: dict[str, bool] = {}
    out: list[dict[str, Any]] = []
    for g in group_keys:
        G = sources.GROUPS[g]
        mkey = G["manual"]
        man_name = sources.MANUALS[mkey][0]
        if mkey not in avail_cache:
            avail_cache[mkey] = _resolve_manual_pdf(mkey, manual_root) is not None
        for item, val, ref, page, note, _ in G["items"]:
            out.append({
                "group": G["title"],
                "manualKey": mkey,
                "manual": man_name,
                "item": item,
                "value": val,
                "reference": ref,
                "page": "" if page is None else f"p.{page}",
                "pageNum": int(page) if isinstance(page, int) else None,
                "pdfAvailable": avail_cache[mkey],
                "note": note,
            })
    return out


@router.get("/sources")
def get_suite_sources(mid: str) -> dict[str, Any]:
    m = M.find(mid)
    if m is None:
        raise HTTPException(404, f"找不到評估方法：{mid}")
    mroot = _load_manual_root()
    method_keys = sources.groups_for(m.edition, m.btype, m.name)
    all_keys = list(sources.GROUPS.keys())
    manuals_meta = [
        {
            "key": k,
            "name": name,
            "relPath": rel,
            "available": _resolve_manual_pdf(k, mroot) is not None,
        }
        for k, (name, rel) in sources.MANUALS.items()
    ]
    return {
        "mid": m.mid,
        "manualRoot": mroot,
        "availableManualCount": sum(1 for x in manuals_meta if x["available"]),
        "totalManualCount": len(manuals_meta),
        "manuals": manuals_meta,
        "rows": _serialize_source_groups(method_keys, mroot),
        "allRows": _serialize_source_groups(all_keys, mroot),
        "typoNotes": [
            {"source": s, "original": o, "fixed": fx, "basis": b}
            for s, o, fx, b in sources.TYPO_NOTES
        ],
    }


@router.get("/manuals/config")
def get_manual_config() -> dict[str, Any]:
    mroot = _load_manual_root()
    manuals_meta = [
        {
            "key": k,
            "name": name,
            "relPath": rel,
            "available": _resolve_manual_pdf(k, mroot) is not None,
        }
        for k, (name, rel) in sources.MANUALS.items()
    ]
    return {
        "manualRoot": mroot,
        "availableManualCount": sum(1 for x in manuals_meta if x["available"]),
        "totalManualCount": len(manuals_meta),
        "manuals": manuals_meta,
    }


@router.post("/manuals/config")
def save_manual_config(req: SuiteManualConfigRequest) -> dict[str, Any]:
    saved = _save_manual_root(req.manualRoot)
    return get_manual_config() if saved == _load_manual_root() else {
        "manualRoot": saved,
        "availableManualCount": 0,
        "totalManualCount": len(sources.MANUALS),
        "manuals": [],
    }


@router.get("/manuals/pdf")
def serve_manual_pdf(key: str) -> FileResponse:
    if key not in sources.MANUALS:
        raise HTTPException(404, f"未知的手冊代號：{key}")
    fp = _resolve_manual_pdf(key)
    if fp is None or not fp.is_file():
        raise HTTPException(404, f"找不到手冊 PDF（{sources.MANUALS[key][0]}），請先設定本機手冊資料夾。")
    return FileResponse(
        path=str(fp),
        media_type="application/pdf",
        headers={"Content-Disposition": f"inline; filename=\"{key}.pdf\""},
    )


@router.post("/import-legacy-project")
def import_legacy_suite_project(req: SuiteLegacyImportRequest) -> dict[str, Any]:
    data = req.payload or {}
    methods_raw = data.get("methods")
    if not isinstance(methods_raw, dict):
        raise HTTPException(400, "非有效的舊版日常節能綠建築軟體專案檔（缺少 methods 欄位）。")

    clean_values: dict[str, dict[str, Any]] = {}
    for mid, v in methods_raw.items():
        if isinstance(v, dict) and M.find(str(mid)) is not None:
            clean_values[str(mid)] = v

    raw_schemes = data.get("schemes") if isinstance(data.get("schemes"), dict) else {}
    clean_schemes: dict[str, list[dict[str, Any]]] = {}
    total_schemes = 0
    for mid, lst in raw_schemes.items():
        if isinstance(lst, list) and M.find(str(mid)) is not None:
            valid = [
                {"name": str(s.get("name") or "未命名方案"), "values": s["values"]}
                for s in lst
                if isinstance(s, dict) and isinstance(s.get("values"), dict)
            ]
            if valid:
                clean_schemes[str(mid)] = valid
                total_schemes += len(valid)

    raw_declared = data.get("declared") if isinstance(data.get("declared"), dict) else {}
    clean_declared: dict[str, dict[str, str]] = {}
    for mid, d in raw_declared.items():
        if isinstance(d, dict):
            entries = {str(k): str(v) for k, v in d.items() if v not in (None, "")}
            if entries:
                clean_declared[str(mid)] = entries

    raw_info = data.get("project") if isinstance(data.get("project"), dict) else {}
    clean_info = {str(k): str(v) for k, v in raw_info.items() if v not in (None, "")}

    active_mid = str(data.get("current") or "")
    m_active = M.find(active_mid) if active_mid else None
    if m_active is None and clean_values:
        first_mid = next(iter(clean_values.keys()))
        m_active = M.find(first_mid)
        active_mid = first_mid if m_active else ""

    active_edition = m_active.edition if m_active else None
    is_eewh_ed = bool(active_edition and ("EEWH" in active_edition or "技術規則" in active_edition) and "BERS" not in active_edition)

    prj = create_demo_project()
    prj.assessmentMode = "eac_only" if is_eewh_ed else "bers_full"
    if clean_info.get("案名"):
        prj.meta.projectName = clean_info["案名"]
    if clean_info.get("地址"):
        prj.meta.address = clean_info["地址"]
    if clean_info.get("申請人") or clean_info.get("起造人"):
        prj.meta.applicant = clean_info.get("申請人") or clean_info.get("起造人") or prj.meta.applicant
    if clean_info.get("設計／申請單位") or clean_info.get("建築師／技師"):
        prj.meta.assessor = clean_info.get("設計／申請單位") or clean_info.get("建築師／技師") or prj.meta.assessor
    if clean_info.get("所屬行政區"):
        prj.meta.city = clean_info["所屬行政區"]
    if clean_info.get("建築物概要"):
        prj.meta.buildingSummary = clean_info["建築物概要"]
    if clean_info.get("建築執照字號"):
        prj.meta.buildingPermitNo = clean_info["建築執照字號"]
    if clean_info.get("使用執照字號"):
        prj.meta.usagePermitNo = clean_info["使用執照字號"]
    if clean_info.get("地號"):
        prj.meta.landLotNo = clean_info["地號"]
    if clean_info.get("建築物門牌"):
        prj.meta.doorplateNo = clean_info["建築物門牌"]

    prj.suiteState.activeEdition = active_edition
    prj.suiteState.activeMid = active_mid
    prj.suiteState.valuesByMid = clean_values
    prj.suiteState.declaredByMid = clean_declared
    prj.suiteState.schemesByMid = clean_schemes
    prj.suiteState.projectInfo = clean_info

    return {
        "project": prj.model_dump(mode="json"),
        "importedMethods": len(clean_values),
        "importedSchemes": total_schemes,
        "importedDeclared": len(clean_declared),
        "activeEdition": active_edition,
        "activeMid": active_mid,
        "summary": f"已無痛轉入舊版專案「{prj.meta.projectName}」（含 {len(clean_values)} 套方法、{total_schemes} 組方案、{len(clean_declared)} 份審查主張值）。",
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
    untouched = _untouched_fields(m, vals)
    sanity_warnings = sanity_check(vals, m.fields)
    miss_inputs = [{"key": k, "label": lab, "definite": bool(d)} for k, lab, d in missing_data(vals, m.fields)]
    undeclared_count = 0
    if req.reviewMode:
        dec = req.declared or {}
        undeclared_count = sum(1 for k, _ in rep.summary if not str(dec.get(str(k)) or "").strip())
    return {
        "templateKey": tkey,
        "templateName": _template_display(tkey),
        "missing": missing,
        "untouchedFields": untouched,
        "missingInputs": miss_inputs,
        "sanityWarnings": sanity_warnings,
        "undeclaredCount": undeclared_count,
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
