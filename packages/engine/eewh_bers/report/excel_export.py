"""Excel exporter facade (delegates to fast direct-OOXML generator)."""
from eewh_bers.report.ooxml import build_excel_bytes, export_excel_file
__all__ = ["build_excel_bytes", "export_excel_file"]
