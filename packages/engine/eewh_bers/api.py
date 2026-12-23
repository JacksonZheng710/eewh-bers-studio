"""FastAPI local engine API for EEWH-BERS Studio."""

from __future__ import annotations

import base64
from datetime import datetime
from pathlib import Path
import re
import tempfile
import traceback
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel

from eewh_bers import ENGINE_VERSION
from eewh_bers.calc.bers import calculate_all_scenarios, compare_scenarios
from eewh_bers.feedback_client import load_feedback_config, save_feedback_config, submit_feedback
from eewh_bers.importers.excel_import import import_excel_sheet, inspect_excel_workbook
from eewh_bers.importers.pasc_import import import_pasc_project_folder
from eewh_bers.io.drawing_import import inspect_drawing_bytes
from eewh_bers.io.project_store import create_demo_project, load_project_folder, save_project_folder
from eewh_bers.models import AuditClaim, Project
from eewh_bers.report.ooxml import build_docx_bytes, build_excel_bytes, export_docx_file, export_excel_file
from eewh_bers.report.pdf_export import build_pdf_bytes, export_pdf_file
from eewh_bers.review import export_review_opinion_xlsx, run_review_audit
from eewh_bers.rulesets.registry import serialize_rulesets_payload
from eewh_bers.suite_api import router as suite_router

CRASH_LOG_PATH = Path(tempfile.gettempdir()) / "eewh_bers_studio_crash.log"


def _log_crash(context: str, exc: Exception) -> None:
    try:
        stamp = datetime.now().isoformat(timespec="seconds")
        with CRASH_LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(f"\n[{stamp}] {context}: {exc}\n{traceback.format_exc()}\n")
    except Exception:
        pass

app = FastAPI(title="EEWH-BERS Studio Engine", version=ENGINE_VERSION)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(suite_router)

_MIME = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}
_BUILDERS = {"xlsx": build_excel_bytes, "docx": build_docx_bytes, "pdf": build_pdf_bytes}
_EXPORTERS = {"xlsx": export_excel_file, "docx": export_docx_file, "pdf": export_pdf_file}


def _safe(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "_", (name or "report").strip()) or "report"


def _unique(base_dir: Path, stem: str, ext: str) -> Path:
    p, i = base_dir / f"{stem}.{ext}", 2
    while p.exists():
        p, i = base_dir / f"{stem}_{i}.{ext}", i + 1
    return p


def _pack(project: Project, **extra: Any) -> dict[str, Any]:
    calc = calculate_all_scenarios(project)
    comps = [compare_scenarios(calc.scenarios[0], s) for s in calc.scenarios[1:]] if len(calc.scenarios) >= 2 else []
    return {"project": calc.model_dump(mode="json"), "comparisons": comps, **extra}


class FolderReq(BaseModel):
    folderDir: str


class SaveReq(BaseModel):
    project: Project
    targetDir: str


class ExcelInspectReq(BaseModel):
    filename: str = "upload.xlsx"
    contentBase64: str


class ExcelApplyReq(BaseModel):
    project: Project
    scenarioId: str
    contentBase64: str
    sheetName: str
    target: str
    headerRow: int = 1
    columnMap: dict[str, int]
    mode: str = "append"


class ExportReq(BaseModel):
    project: Project
    scenarioId: str | None = None
    outputDir: str
    formats: list[str] = ["xlsx", "docx", "pdf"]
    excelProfile: str = "ebers_official"
    docxProfile: str = "ebers_application_official"
    customExcelTemplatePath: str | None = None
    customDocxTemplatePath: str | None = None
    bundleItems: list[dict[str, str]] | None = None


class DownloadReq(BaseModel):
    project: Project
    scenarioId: str | None = None
    templateProfile: str | None = None
    customTemplatePath: str | None = None


class ReviewReq(BaseModel):
    project: Project
    scenarioId: str | None = None
    claim: AuditClaim = AuditClaim()


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "engineVersion": ENGINE_VERSION, "capabilities": ["eac-hybrid", "bers-2024", "excel-import", "pasc-import", "xlsx-docx-pdf"]}


@app.get("/rulesets")
def get_rulesets() -> dict[str, Any]:
    return serialize_rulesets_payload()


@app.post("/project/demo")
def post_demo() -> dict[str, Any]:
    return _pack(create_demo_project())


@app.post("/project/calculate")
def post_calculate(project: Project) -> dict[str, Any]:
    return _pack(project)


@app.post("/project/save")
def post_save(req: SaveReq) -> dict[str, str]:
    try:
        return {"savedPath": str(save_project_folder(req.project, req.targetDir))}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/project/load")
def post_load(req: FolderReq) -> dict[str, Any]:
    try:
        return _pack(load_project_folder(req.folderDir))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/import/excel/inspect")
def post_inspect_excel(req: ExcelInspectReq) -> dict[str, Any]:
    try:
        return inspect_excel_workbook(base64.b64decode(req.contentBase64), req.filename)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"無法解析 Excel：{exc}") from exc


@app.post("/import/excel/apply")
def post_apply_excel(req: ExcelApplyReq) -> dict[str, Any]:
    try:
        updated, summary = import_excel_sheet(req.project, scenario_id=req.scenarioId, file_bytes=base64.b64decode(req.contentBase64), sheet_name=req.sheetName, target=req.target, header_row=req.headerRow, column_map=req.columnMap, mode=req.mode)
        return _pack(updated, summary=summary)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Excel 匯入失敗：{exc}") from exc


@app.post("/import/pasc")
def post_import_pasc(req: FolderReq) -> dict[str, Any]:
    try:
        prj, summary = import_pasc_project_folder(req.folderDir)
        return _pack(prj, summary=summary)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"PASC-TW 匯入失敗：{exc}") from exc


@app.post("/export")
def post_export(req: ExportReq) -> dict[str, Any]:
    out_dir = Path(req.outputDir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = _safe(f"{req.project.meta.projectName}_{req.project.meta.revisionLabel}")
    calc = calculate_all_scenarios(req.project)
    files: dict[str, str] = {}
    if req.bundleItems:
        for item in req.bundleItems:
            key = item.get("id", "report")
            fmt = item.get("format", "docx")
            prof = item.get("profile", "studio_standard")
            suffix = _safe(item.get("suffix", prof))
            item_stem = f"{stem}_{suffix}" if suffix else stem
            if fmt == "xlsx":
                files[key] = str(export_excel_file(calc, _unique(out_dir, item_stem, "xlsx"), req.scenarioId, template_profile=prof, custom_template_path=req.customExcelTemplatePath))
            elif fmt == "docx":
                files[key] = str(export_docx_file(calc, _unique(out_dir, item_stem, "docx"), req.scenarioId, template_profile=prof, custom_template_path=req.customDocxTemplatePath))
            elif fmt == "pdf":
                files[key] = str(export_pdf_file(calc, _unique(out_dir, item_stem, "pdf"), req.scenarioId))
        return {"outputDir": str(out_dir), "files": files}
    for fmt in req.formats:
        if fmt == "xlsx":
            files[fmt] = str(export_excel_file(calc, _unique(out_dir, stem, "xlsx"), req.scenarioId, template_profile=req.excelProfile, custom_template_path=req.customExcelTemplatePath))
        elif fmt == "docx":
            files[fmt] = str(export_docx_file(calc, _unique(out_dir, stem, "docx"), req.scenarioId, template_profile=req.docxProfile, custom_template_path=req.customDocxTemplatePath))
        elif fmt == "pdf":
            files[fmt] = str(export_pdf_file(calc, _unique(out_dir, stem, "pdf"), req.scenarioId))
    return {"outputDir": str(out_dir), "files": files}


@app.post("/export/download/{fmt}")
def post_export_download(fmt: str, req: DownloadReq) -> Response:
    if fmt not in _BUILDERS:
        raise HTTPException(status_code=400, detail=f"不支援的格式：{fmt}")
    try:
        if fmt == "xlsx":
            prof = req.templateProfile or ("eewh_2023_official" if req.project.assessmentMode == "eac_only" else "ebers_official")
            raw = build_excel_bytes(req.project, req.scenarioId, template_profile=prof, custom_template_path=req.customTemplatePath)
        elif fmt == "docx":
            prof = req.templateProfile or ("hvac_appendix_official" if req.project.assessmentMode == "eac_only" else "ebers_application_official")
            raw = build_docx_bytes(req.project, req.scenarioId, template_profile=prof, custom_template_path=req.customTemplatePath)
        else:
            raw = build_pdf_bytes(req.project, req.scenarioId)
        return Response(content=raw, media_type=_MIME[fmt], headers={"Content-Disposition": f'attachment; filename="eewh_bers_report.{fmt}"'})
    except Exception as exc:
        _log_crash(f"export_download_{fmt}", exc)
        raise HTTPException(status_code=500, detail=f"匯出 {fmt.upper()} 失敗：{exc}（詳細紀錄已寫入 {CRASH_LOG_PATH}）") from exc


@app.post("/import/drawing/inspect")
def post_inspect_drawing(req: ExcelInspectReq) -> dict[str, Any]:
    try:
        return inspect_drawing_bytes(base64.b64decode(req.contentBase64), req.filename)
    except Exception as exc:
        _log_crash("inspect_drawing", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/review/audit")
def post_review_audit(req: ReviewReq) -> dict[str, Any]:
    try:
        return run_review_audit(req.project, req.scenarioId, req.claim)
    except Exception as exc:
        _log_crash("review_audit", exc)
        raise HTTPException(status_code=400, detail=f"審查比對失敗：{exc}") from exc


@app.post("/review/export-xlsx")
def post_review_export_xlsx(req: ReviewReq) -> Response:
    try:
        raw = export_review_opinion_xlsx(req.project, req.scenarioId, req.claim)
        return Response(content=raw, media_type=_MIME["xlsx"], headers={"Content-Disposition": 'attachment; filename="review_opinion.xlsx"'})
    except Exception as exc:
        _log_crash("review_export_xlsx", exc)
        raise HTTPException(status_code=500, detail=f"匯出審查意見表失敗：{exc}") from exc


@app.get("/diagnostics/crash-log")
def get_crash_log() -> dict[str, Any]:
    text = CRASH_LOG_PATH.read_text(encoding="utf-8", errors="ignore")[-8000:] if CRASH_LOG_PATH.exists() else ""
    return {"path": str(CRASH_LOG_PATH), "content": text, "engineVersion": ENGINE_VERSION}


class FeedbackConfigReq(BaseModel):
    reportUrl: str = ""
    token: str = ""
    statsEnabled: bool = False


class FeedbackSubmitReq(BaseModel):
    kind: str = "report"
    category: str = "問題回報"
    description: str = ""
    contact: str = ""
    includeCrashLog: bool = True
    event: str = ""


@app.get("/feedback/config")
def get_feedback_config() -> dict[str, Any]:
    return load_feedback_config()


@app.post("/feedback/config")
def post_feedback_config(req: FeedbackConfigReq) -> dict[str, Any]:
    try:
        return save_feedback_config(req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/feedback/submit")
def post_feedback_submit(req: FeedbackSubmitReq) -> dict[str, Any]:
    tail = ""
    if req.includeCrashLog and CRASH_LOG_PATH.exists():
        tail = CRASH_LOG_PATH.read_text(encoding="utf-8", errors="ignore")[-4000:]
    return submit_feedback(
        kind=req.kind,
        category=req.category,
        description=req.description,
        contact=req.contact,
        crash_tail=tail,
        event=req.event,
    )
