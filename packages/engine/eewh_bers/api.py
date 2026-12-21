"""FastAPI local engine API for EEWH-BERS Studio."""

from __future__ import annotations

import base64
import re
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel

from eewh_bers import ENGINE_VERSION
from eewh_bers.calc.bers import calculate_all_scenarios, compare_scenarios
from eewh_bers.importers.excel_import import import_excel_sheet, inspect_excel_workbook
from eewh_bers.importers.pasc_import import import_pasc_project_folder
from eewh_bers.io.project_store import create_demo_project, load_project_folder, save_project_folder
from eewh_bers.models import Project
from eewh_bers.report.docx_export import build_docx_bytes, export_docx_file
from eewh_bers.report.excel_export import build_excel_bytes, export_excel_file
from eewh_bers.report.pdf_export import build_pdf_bytes, export_pdf_file
from eewh_bers.rulesets.registry import serialize_rulesets_payload


app = FastAPI(title="EEWH-BERS Studio Engine", version=ENGINE_VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", (name or "report").strip())
    return cleaned or "report"


def _unique_path(base_dir: Path, stem: str, suffix: str) -> Path:
    candidate = base_dir / f"{stem}{suffix}"
    idx = 2
    while candidate.exists():
        candidate = base_dir / f"{stem}_{idx}{suffix}"
        idx += 1
    return candidate


def _build_comparisons(project: Project) -> list[dict[str, Any]]:
    comps: list[dict[str, Any]] = []
    if len(project.scenarios) >= 2:
        base = project.scenarios[0]
        for other in project.scenarios[1:]:
            comps.append(compare_scenarios(base, other))
    return comps


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "engineVersion": ENGINE_VERSION, "capabilities": ["eac-hybrid", "bers-2024", "excel-import", "pasc-import", "xlsx-docx-pdf"]}


@app.get("/rulesets")
def get_rulesets() -> dict[str, Any]:
    return serialize_rulesets_payload()


@app.post("/project/demo")
def post_demo_project() -> dict[str, Any]:
    prj = calculate_all_scenarios(create_demo_project())
    return {"project": prj.model_dump(mode="json"), "comparisons": _build_comparisons(prj)}


@app.post("/project/calculate")
def post_calculate(project: Project) -> dict[str, Any]:
    calculated = calculate_all_scenarios(project)
    return {"project": calculated.model_dump(mode="json"), "comparisons": _build_comparisons(calculated)}


class SaveProjectRequest(BaseModel):
    project: Project
    targetDir: str


@app.post("/project/save")
def post_save_project(req: SaveProjectRequest) -> dict[str, Any]:
    try:
        saved_dir = save_project_folder(req.project, req.targetDir)
        return {"savedPath": str(saved_dir)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class LoadProjectRequest(BaseModel):
    folderDir: str


@app.post("/project/load")
def post_load_project(req: LoadProjectRequest) -> dict[str, Any]:
    try:
        prj = load_project_folder(req.folderDir)
        calculated = calculate_all_scenarios(prj)
        return {"project": calculated.model_dump(mode="json"), "comparisons": _build_comparisons(calculated)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class ExcelInspectRequest(BaseModel):
    filename: str = "upload.xlsx"
    contentBase64: str


@app.post("/import/excel/inspect")
def post_inspect_excel(req: ExcelInspectRequest) -> dict[str, Any]:
    try:
        content = base64.b64decode(req.contentBase64)
        return inspect_excel_workbook(content, req.filename)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"無法解析 Excel 檔案：{exc}") from exc


class ExcelApplyRequest(BaseModel):
    project: Project
    scenarioId: str
    contentBase64: str
    sheetName: str
    target: str
    headerRow: int = 1
    columnMap: dict[str, int]
    mode: str = "append"


@app.post("/import/excel/apply")
def post_apply_excel(req: ExcelApplyRequest) -> dict[str, Any]:
    try:
        content = base64.b64decode(req.contentBase64)
        updated, summary = import_excel_sheet(
            req.project,
            scenario_id=req.scenarioId,
            file_bytes=content,
            sheet_name=req.sheetName,
            target=req.target,
            header_row=req.headerRow,
            column_map=req.columnMap,
            mode=req.mode,
        )
        calculated = calculate_all_scenarios(updated)
        return {
            "project": calculated.model_dump(mode="json"),
            "comparisons": _build_comparisons(calculated),
            "summary": summary,
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Excel 匯入失敗：{exc}") from exc


class ImportPascRequest(BaseModel):
    folderDir: str


@app.post("/import/pasc")
def post_import_pasc(req: ImportPascRequest) -> dict[str, Any]:
    try:
        prj, summary = import_pasc_project_folder(req.folderDir)
        calculated = calculate_all_scenarios(prj)
        return {
            "project": calculated.model_dump(mode="json"),
            "comparisons": _build_comparisons(calculated),
            "summary": summary,
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"PASC-TW 專案匯入失敗：{exc}") from exc


class ExportRequest(BaseModel):
    project: Project
    scenarioId: str | None = None
    outputDir: str
    formats: list[str] = ["xlsx", "docx", "pdf"]


@app.post("/export")
def post_export(req: ExportRequest) -> dict[str, Any]:
    out_dir = Path(req.outputDir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = _safe_filename(f"{req.project.meta.projectName}_{req.project.meta.revisionLabel}")
    exported: dict[str, str] = {}
    try:
        if "xlsx" in req.formats:
            p = _unique_path(out_dir, stem, ".xlsx")
            export_excel_file(req.project, p, scenario_id=req.scenarioId)
            exported["xlsx"] = str(p)
        if "docx" in req.formats:
            p = _unique_path(out_dir, stem, ".docx")
            export_docx_file(req.project, p, scenario_id=req.scenarioId)
            exported["docx"] = str(p)
        if "pdf" in req.formats:
            p = _unique_path(out_dir, stem, ".pdf")
            export_pdf_file(req.project, p, scenario_id=req.scenarioId)
            exported["pdf"] = str(p)
        return {"outputDir": str(out_dir), "files": exported}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"報表輸出失敗：{exc}") from exc


class DownloadExportRequest(BaseModel):
    project: Project
    scenarioId: str | None = None


@app.post("/export/download/{fmt}")
def post_export_download(fmt: str, req: DownloadExportRequest) -> Response:
    stem = _safe_filename(f"{req.project.meta.projectName}_{req.project.meta.revisionLabel}")
    if fmt == "xlsx":
        data = build_excel_bytes(req.project, scenario_id=req.scenarioId)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif fmt == "docx":
        data = build_docx_bytes(req.project, scenario_id=req.scenarioId)
        media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif fmt == "pdf":
        data = build_pdf_bytes(req.project, scenario_id=req.scenarioId)
        media = "application/pdf"
    else:
        raise HTTPException(status_code=400, detail=f"不支援的格式：{fmt}")
    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="eewh_bers_report.{fmt}"'},
    )
