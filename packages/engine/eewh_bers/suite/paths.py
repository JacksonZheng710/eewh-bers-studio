"""Qt-free cross-platform resource paths for the vendored EEWH 47-method suite."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

SUITE_DIR = Path(__file__).resolve().parent


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass) / "eewh_bers" / "suite"
        return Path(sys.executable).resolve().parent
    return SUITE_DIR


def template_dir() -> Path:
    for cand in (SUITE_DIR / "templates" / "official", app_dir() / "templates" / "official"):
        if cand.is_dir():
            return cand
    return SUITE_DIR / "templates" / "official"


def manual_root() -> Path:
    return SUITE_DIR / "manuals"


def writable_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "EEWH_BERS_Studio"
    base.mkdir(parents=True, exist_ok=True)
    return base


def documents_dir() -> Path:
    home_docs = Path.home() / "Documents"
    return home_docs if home_docs.is_dir() else Path.home()
