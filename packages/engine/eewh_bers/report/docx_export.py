"""Word exporter facade (delegates to fast direct-OOXML generator)."""
from eewh_bers.report.ooxml import build_docx_bytes, export_docx_file
__all__ = ["build_docx_bytes", "export_docx_file"]
