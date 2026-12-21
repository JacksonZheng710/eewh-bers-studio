"""Cross-platform PyInstaller build script for EEWH-BERS Studio standalone engine.

Builds `eewh-bers-engine` (macOS/Linux) or `eewh-bers-engine.exe` (Windows)
into `apps/desktop/engine-dist/` so Electron installers require zero local Python.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


def main() -> None:
    engine_dir = Path(__file__).resolve().parent
    repo_root = engine_dir.parent.parent
    out_dir = repo_root / "apps" / "desktop" / "engine-dist"
    work_dir = engine_dir / "build" / "pyinstaller"

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    import os

    entry = engine_dir / "eewh_bers" / "__main__.py"
    masters_src = engine_dir / "eewh_bers" / "report" / "masters"
    data_sep = ";" if os.name == "nt" else ":"
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--name",
        "eewh-bers-engine",
        "--distpath",
        str(out_dir),
        "--workpath",
        str(work_dir),
        "--specpath",
        str(work_dir),
        "--add-data",
        f"{masters_src}{data_sep}eewh_bers/report/masters",
        "--hidden-import",
        "eewh_bers.api",
        "--hidden-import",
        "uvicorn.logging",
        "--hidden-import",
        "uvicorn.loops.auto",
        "--hidden-import",
        "uvicorn.protocols.http.auto",
        "--hidden-import",
        "uvicorn.lifespan.on",
        str(entry),
    ]
    print("Running:", " ".join(cmd))
    subprocess.run(cmd, cwd=str(engine_dir), check=True)
    print(f"Standalone engine built at: {out_dir}")


if __name__ == "__main__":
    main()
