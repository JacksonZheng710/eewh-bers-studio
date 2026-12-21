"""Reproducible LOC & performance benchmark harness for EEWH-BERS Studio."""

from __future__ import annotations

import cProfile
import io
import pathlib
import pstats
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "packages" / "engine"))

from eewh_bers.calc.bers import calculate_all_scenarios
from eewh_bers.io.project_store import create_demo_project
from eewh_bers.models import IndividualAcUnit, LightingEntry, SpaceItem
from eewh_bers.report.docx_export import build_docx_bytes
from eewh_bers.report.excel_export import build_excel_bytes
from eewh_bers.report.pdf_export import build_pdf_bytes


def measure_loc() -> tuple[int, dict[str, int], list[tuple[int, str]]]:
    skip = {".git", "node_modules", "dist", "__pycache__", "build", "release", "engine-dist", ".pytest_cache"}
    by_ext: dict[str, int] = {}
    files: list[tuple[int, str]] = []
    for p in ROOT.rglob("*"):
        if not p.is_file() or (set(p.parts) & skip):
            continue
        if p.name == "package-lock.json" or p.parts[-2] == "scripts":
            continue
        if p.suffix in {".py", ".ts", ".tsx", ".css", ".cjs", ".json"}:
            lines = len(p.read_text(encoding="utf-8", errors="ignore").splitlines())
            files.append((lines, str(p.relative_to(ROOT))))
            by_ext[p.suffix] = by_ext.get(p.suffix, 0) + lines
    files.sort(reverse=True)
    return sum(by_ext.values()), by_ext, files


def build_stress_project():
    big = create_demo_project()
    big.spaces = [
        SpaceItem(floor=f"{(i // 25) + 1}F", name=f"Space-{i}", areaM2=85.0, zoneCode="B2_OFFICE")
        for i in range(500)
    ]
    for s in big.scenarios:
        s.lighting = [
            LightingEntry(
                spaceId=big.spaces[i].id,
                spaceName=big.spaces[i].name,
                fixtureModel="LED-32W",
                wattsPerUnit=32.0,
                quantity=12,
                controlFactor=0.9,
            )
            for i in range(500)
        ]
        s.hvac.individualUnits = [
            IndividualAcUnit(
                tag=f"AC-{i}",
                brandModel="ModelX",
                capacityKw=7.1,
                cspf=5.5,
                efficiencyTier=1,
                units=1,
                servedAreaM2=50.0,
            )
            for i in range(100)
        ]
    big.scenarios = [
        big.scenarios[0],
        big.scenarios[1],
        big.scenarios[0].model_copy(update={"id": "scn3", "name": "S3"}),
        big.scenarios[1].model_copy(update={"id": "scn4", "name": "S4"}),
    ]
    return big


def time_fn(fn, runs: int = 3) -> float:
    best = float("inf")
    for _ in range(runs):
        t0 = time.perf_counter()
        fn()
        best = min(best, (time.perf_counter() - t0) * 1000.0)
    return best


def main() -> None:
    total_loc, by_ext, files = measure_loc()
    print(f"=== LOC SUMMARY (total={total_loc}) ===")
    print("By ext:", by_ext)
    for loc, rel in files[:12]:
        print(f"  {loc:4d}  {rel}")

    # Warm-up PDF font once (represents persistent desktop engine process)
    demo = calculate_all_scenarios(create_demo_project())
    build_pdf_bytes(demo)

    big_raw = build_stress_project()
    # Cold calc (freshly mutated / uncached)
    t_calc_cold = time_fn(lambda: calculate_all_scenarios(big_raw), runs=3)
    big_calc = calculate_all_scenarios(big_raw)
    # Warm calc (cached unchanged scenarios)
    t_calc_warm = time_fn(lambda: calculate_all_scenarios(big_calc), runs=5)
    t_xlsx = time_fn(lambda: build_excel_bytes(big_calc), runs=3)
    t_docx = time_fn(lambda: build_docx_bytes(big_calc), runs=3)
    t_pdf = time_fn(lambda: build_pdf_bytes(big_calc), runs=3)

    print("\n=== BENCHMARK (BIG: 500 spaces, 500 lighting, 100 AC, 4 scenarios) ===")
    print(f"calc_cold : {t_calc_cold:7.2f} ms")
    print(f"calc_warm : {t_calc_warm:7.3f} ms")
    print(f"xlsx      : {t_xlsx:7.2f} ms")
    print(f"docx      : {t_docx:7.2f} ms")
    print(f"pdf       : {t_pdf:7.2f} ms")
    print(f"export_sum: {t_xlsx + t_docx + t_pdf:7.2f} ms")

    if "--profile" in sys.argv:
        pr = cProfile.Profile()
        pr.enable()
        build_excel_bytes(big_calc)
        build_docx_bytes(big_calc)
        build_pdf_bytes(big_calc)
        pr.disable()
        buf = io.StringIO()
        pstats.Stats(pr, stream=buf).sort_stats("cumulative").print_stats(15)
        print("\n=== TOP 15 PROFILE HOTSPOTS (TOTAL EXPORT) ===")
        print(buf.getvalue())


if __name__ == "__main__":
    main()
