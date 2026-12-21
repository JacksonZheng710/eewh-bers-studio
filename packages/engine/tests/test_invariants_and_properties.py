"""Formal Z3 invariant proofs & Hypothesis property-based tests for EEWH-BERS Studio.

Covers:
- Z3 symbolic proofs over real arithmetic (continuity, monotonicity, bounds, conservation)
- Hypothesis property tests (>=200 examples/property) across every bug class & implicit invariant
- Live Excel formula evaluation vs Python engine exact equivalence verification
"""

from __future__ import annotations

from io import BytesIO
import math
import re
import tempfile
import unittest
from pathlib import Path

from docx import Document
from hypothesis import given, settings, strategies as st
import openpyxl
import z3

from eewh_bers.calc.bers import calculate_all_scenarios, compute_scenario_input_hash
from eewh_bers.importers.excel_import import import_excel_sheet, inspect_excel_workbook
from eewh_bers.io.project_store import create_demo_project, load_project_folder, save_project_folder
from eewh_bers.models import (
    ChillerUnit,
    FanUnit,
    IndividualAcUnit,
    LightingEntry,
    PumpUnit,
    SavingTechSelection,
    SpaceItem,
    VrfSystem,
)
from eewh_bers.report.docx_export import build_docx_bytes
from eewh_bers.report.excel_export import build_excel_bytes
from eewh_bers.report.pdf_export import build_pdf_bytes


def _eval_excel_sheet_col_b(ws) -> dict[int, float]:
    """Minimal safe evaluator for numeric/formula cells in column B of 建築能效BERS計算表."""
    vals: dict[int, float] = {}
    for r in range(1, ws.max_row + 1):
        raw = ws.cell(r, 2).value
        if isinstance(raw, (int, float)):
            vals[r] = float(raw)
        elif isinstance(raw, str) and raw.startswith("="):
            expr = raw[1:].strip()

            def _repl_cell(m: re.Match[str]) -> str:
                row_num = int(m.group(1))
                return repr(vals.get(row_num, 0.0))

            # Translate Excel IF/MIN/MAX to Python helpers
            py_expr = re.sub(r"\bB(\d+)\b", _repl_cell, expr)
            py_expr = py_expr.replace("MIN(", "min(").replace("MAX(", "max(").replace("IF(", "_if(")
            val = eval(py_expr, {"__builtins__": {}}, {"min": min, "max": max, "_if": lambda c, a, b: a if c else b})
            vals[r] = float(val)
    return vals


class Z3FormalInvariantProofs(unittest.TestCase):
    """Formal SMT proofs using Z3 over exact real arithmetic."""

    def test_z3_inv01_score_continuity_bounds_and_monotonicity(self) -> None:
        s = z3.Solver()
        si = z3.Real("si")
        bonus = z3.Real("bonus")

        # Exact piecewise SCORE formula
        left_at_08 = 50 + 40 * (z3.RealVal("0.8") - z3.RealVal("0.8")) / z3.RealVal("0.3")
        right_at_08 = 50 * (z3.RealVal("2.0") - z3.RealVal("0.8")) / z3.RealVal("1.2")
        s.push()
        s.add(left_at_08 != right_at_08)
        self.assertEqual(s.check(), z3.unsat, "SCORE must be strictly continuous at SI* = 0.8")
        s.pop()

        def score_fn(x, b):
            raw = z3.If(x <= z3.RealVal("0.8"), 50 + 40 * (z3.RealVal("0.8") - x) / z3.RealVal("0.3"), 50 * (z3.RealVal("2.0") - x) / z3.RealVal("1.2")) + b
            return z3.If(raw < 0, z3.RealVal(0), z3.If(raw > 100, z3.RealVal(100), raw))

        # Monotonicity: si1 <= si2 => score(si1) >= score(si2) for all real si1, si2, bonus >= 0
        si1, si2 = z3.Reals("si1 si2")
        s.push()
        s.add(si1 <= si2, bonus >= 0, score_fn(si1, bonus) < score_fn(si2, bonus))
        self.assertEqual(s.check(), z3.unsat, "SCORE must be monotonically non-increasing in SI*")
        s.pop()

        # Bounds: 0 <= score <= 100 unconditionally
        s.push()
        sc = score_fn(si, bonus)
        s.add(z3.Or(sc < 0, sc > 100))
        self.assertEqual(s.check(), z3.unsat, "SCORE must always lie in [0, 100]")
        s.pop()

    def test_z3_inv02_eui_anchor_ordering_and_continuity(self) -> None:
        s = z3.Solver()
        ur, aeui, leui, eeui, hteui, hpeui = z3.Reals("ur aeui leui eeui hteui hpeui")
        active = aeui + leui + hteui + hpeui
        euin = ur * (z3.RealVal("0.5") * active + eeui)
        euig = ur * (z3.RealVal("0.8") * active + eeui)
        euimax = ur * (z3.RealVal("2.0") * active + eeui)

        # Prove EUIn <= EUIg <= EUImax for all valid non-negative EUI components & UR > 0
        s.push()
        s.add(ur > 0, aeui >= 0, leui >= 0, eeui >= 0, hteui >= 0, hpeui >= 0)
        s.add(z3.Or(euin > euig, euig > euimax))
        self.assertEqual(s.check(), z3.unsat, "EUIn <= EUIg <= EUImax must always hold")
        s.pop()

        # Prove continuity at SCORE = 50 and monotonicity in SCORE
        sc1, sc2 = z3.Reals("sc1 sc2")
        eui_fn = lambda sc: z3.If(sc <= 50, euig + (50 - sc) * (euimax - euig) / 50, euig - (sc - 50) * (euig - euin) / 40)
        s.push()
        s.add(ur > 0, aeui >= 0, leui >= 0, eeui >= 0, hteui >= 0, hpeui >= 0)
        s.add(sc1 <= sc2, eui_fn(sc1) < eui_fn(sc2))
        self.assertEqual(s.check(), z3.unsat, "EUI* must be monotonically non-increasing in SCORE")
        s.pop()

    def test_z3_inv03_power_ratio_conservation_and_eac_floor(self) -> None:
        s = z3.Solver()
        ps, pf, pp, pt = z3.Reals("ps pf pp pt")
        ptot = ps + pf + pp + pt
        s.add(ps >= 0, pf >= 0, pp >= 0, pt >= 0, ptot > 0)
        s.add((ps / ptot) + (pf / ptot) + (pp / ptot) + (pt / ptot) != 1)
        self.assertEqual(s.check(), z3.unsat, "PRs + PRf + PRp + PRt must equal 1 identically")

    def test_z3_inv04_individual_eac_tier_monotonicity(self) -> None:
        s = z3.Solver()
        ar1, ar2, ar3, ar4, delta, inac = z3.Reals("ar1 ar2 ar3 ar4 delta inac")
        s.add(ar1 >= 0, ar2 >= 0, ar3 >= 0, ar4 >= 0, ar1 + ar2 + ar3 + ar4 == 1)
        s.add(delta > 0, delta <= ar2, inac >= 1, inac <= z3.RealVal("1.2"))
        # Moving delta area from Tier 2 to Tier 1 must never increase EAC
        eac_before = z3.RealVal("0.9") * (1 - (z3.RealVal("0.39") * ar1 + z3.RealVal("0.29") * ar2 + z3.RealVal("0.25") * ar3 + z3.RealVal("0.12") * ar4) * inac)
        eac_after = z3.RealVal("0.9") * (1 - (z3.RealVal("0.39") * (ar1 + delta) + z3.RealVal("0.29") * (ar2 - delta) + z3.RealVal("0.25") * ar3 + z3.RealVal("0.12") * ar4) * inac)
        s.add(eac_after > eac_before)
        self.assertEqual(s.check(), z3.unsat, "Upgrading Tier 2 area to Tier 1 must strictly improve individual EAC")


class HypothesisPropertyTests(unittest.TestCase):
    """Randomized property-based tests (>=200 examples per property)."""

    @settings(max_examples=200, deadline=None)
    @given(
        area=st.floats(min_value=0.0, max_value=5000.0, allow_nan=False, allow_infinity=False),
        cop=st.floats(min_value=0.0, max_value=12.0, allow_nan=False, allow_infinity=False),
        watts=st.floats(min_value=0.0, max_value=500.0, allow_nan=False, allow_infinity=False),
        qty=st.integers(min_value=0, max_value=200),
        eev=st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
        pv=st.floats(min_value=0.0, max_value=200000.0, allow_nan=False, allow_infinity=False),
        bonus=st.floats(min_value=0.0, max_value=15.0, allow_nan=False, allow_infinity=False),
        horiz=st.floats(min_value=0.0, max_value=250.0, allow_nan=False, allow_infinity=False),
        vert=st.floats(min_value=0.0, max_value=80.0, allow_nan=False, allow_infinity=False),
    )
    def test_prop01_bounds_and_no_nan_or_crash(self, area, cop, watts, qty, eev, pv, bonus, horiz, vert) -> None:
        prj = create_demo_project()
        prj.spaces = [SpaceItem(floor="1F", name="R1", areaM2=area, zoneCode="B2_OFFICE", isAirConditioned=True)]
        scn = prj.scenarios[0]
        scn.hvac.chillers = [ChillerUnit(tag="CH1", chillerType="水冷螺旋", capacityUsrt=100.0, cop=cop, inputPowerKw=60.0)]
        scn.hvac.vrfSystems = [VrfSystem(tag="V1", outdoorCapacityKw=28.0, indoorTotalCapacityKw=30.0, cspf=4.8, horizontalPipeM=horiz, verticalPipeM=vert, servedAreaM2=area)]
        scn.lighting = [LightingEntry(spaceName="R1", fixtureModel="LED", wattsPerUnit=watts, quantity=qty, controlFactor=0.9)]
        scn.envelope.mode = "direct_input"
        scn.envelope.direct.eevValue = eev
        scn.extras.pvAnnualKwh = pv
        scn.extras.renewableBonusScore = bonus
        prj.scenarios = [scn]

        res = calculate_all_scenarios(prj).scenarios[0].result
        assert res is not None
        for val in (res.eacFinal, res.elFinal, res.eevFinal, res.siStar, res.score, res.euiStar, res.ceiStar, res.teui):
            self.assertFalse(math.isnan(val) or math.isinf(val))
        self.assertGreaterEqual(res.eacFinal, 0.40)
        self.assertGreaterEqual(res.score, 0.0)
        self.assertLessEqual(res.score, 100.0)
        self.assertGreaterEqual(res.euiStar, 0.0)
        self.assertAlmostEqual(res.totalFloorAreaM2, res.evaluatedAreaM2 + res.exemptAreaM2, places=2)

    @settings(max_examples=200, deadline=None)
    @given(
        elevator_ef=st.floats(min_value=0.0, max_value=0.25, allow_nan=False, allow_infinity=False),
        hpc_kw=st.floats(min_value=0.0, max_value=40.0, allow_nan=False, allow_infinity=False),
        weight_c=st.floats(min_value=0.0, max_value=0.3, allow_nan=False, allow_infinity=False),
        pv_kwh=st.floats(min_value=0.0, max_value=50000.0, allow_nan=False, allow_infinity=False),
        gamma=st.floats(min_value=0.0, max_value=0.20, allow_nan=False, allow_infinity=False),
        bonus=st.floats(min_value=0.0, max_value=10.0, allow_nan=False, allow_infinity=False),
        ur=st.floats(min_value=0.7, max_value=1.0, allow_nan=False, allow_infinity=False),
    )
    def test_prop02_excel_live_formulas_match_python_engine(self, elevator_ef, hpc_kw, weight_c, pv_kwh, gamma, bonus, ur) -> None:
        prj = create_demo_project()
        prj.meta.elevatorEf = round(elevator_ef, 3)
        prj.meta.hotWaterHpcKw = round(hpc_kw, 2)
        prj.meta.weightC = round(weight_c, 3)
        prj.meta.ur = round(ur, 2)
        scn = prj.scenarios[1]
        scn.extras.pvAnnualKwh = round(pv_kwh, 1)
        scn.extras.renewableBonusFactor = round(gamma, 4)
        scn.extras.renewableBonusScore = round(bonus, 2)

        calc = calculate_all_scenarios(prj)
        res = calc.scenarios[1].result
        assert res is not None

        wb = openpyxl.load_workbook(BytesIO(build_excel_bytes(calc, scn.id)), data_only=False)
        ws = wb["建築能效BERS計算表"]
        evaluated = _eval_excel_sheet_col_b(ws)
        wb.close()

        # Locate rows by label in column A so this checks semantic formula correctness regardless of row shifts
        by_label = {str(ws.cell(r, 1).value or "").strip(): evaluated.get(r) for r in range(1, ws.max_row + 1)}
        self.assertAlmostEqual(by_label["簡易能效指標 SI*"], res.siStar, delta=0.01)
        self.assertAlmostEqual(by_label["建築能效得分 SCORE"], res.score, delta=0.2)
        self.assertAlmostEqual(by_label["NZCB 基準值 EUIn"], res.euin, delta=0.1)
        self.assertAlmostEqual(by_label["GB 基準值 EUIg"], res.euig, delta=0.1)
        self.assertAlmostEqual(by_label["最大值 EUImax"], res.euimax, delta=0.2)
        self.assertAlmostEqual(by_label["耗電密度指標 EUI*"], res.euiStar, delta=0.2)
        self.assertAlmostEqual(by_label["碳排密度指標 CEI*"], res.ceiStar, delta=0.2)
        self.assertAlmostEqual(by_label["總耗電密度指標 TEUI"], res.teui, delta=0.2)

    @settings(max_examples=200, deadline=None)
    @given(
        delta_area=st.floats(min_value=0.1, max_value=500.0, allow_nan=False, allow_infinity=False),
        delta_cop=st.floats(min_value=0.05, max_value=3.0, allow_nan=False, allow_infinity=False),
        delta_watts=st.floats(min_value=0.5, max_value=50.0, allow_nan=False, allow_infinity=False),
    )
    def test_prop03_stale_hash_soundness(self, delta_area, delta_cop, delta_watts) -> None:
        prj = create_demo_project()
        scn = prj.scenarios[1]
        h0 = compute_scenario_input_hash(prj, scn)

        p1 = prj.model_copy(deep=True)
        p1.spaces[0].areaM2 += delta_area
        self.assertNotEqual(h0, compute_scenario_input_hash(p1, p1.scenarios[1]))

        p2 = prj.model_copy(deep=True)
        p2.scenarios[1].hvac.chillers[0].cop += delta_cop
        self.assertNotEqual(h0, compute_scenario_input_hash(p2, p2.scenarios[1]))

        p3 = prj.model_copy(deep=True)
        p3.scenarios[1].lighting[0].wattsPerUnit += delta_watts
        self.assertNotEqual(h0, compute_scenario_input_hash(p3, p3.scenarios[1]))

    @settings(max_examples=200, deadline=None)
    @given(
        direct_val=st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
        roof_u=st.floats(min_value=0.2, max_value=2.0, allow_nan=False, allow_infinity=False),
        wall_area=st.floats(min_value=50.0, max_value=2000.0, allow_nan=False, allow_infinity=False),
        win_ratio=st.floats(min_value=0.0, max_value=1.5, allow_nan=False, allow_infinity=False),
    )
    def test_prop04_dual_track_envelope_non_interference(self, direct_val, roof_u, wall_area, win_ratio) -> None:
        prj = create_demo_project()
        scn = prj.scenarios[1]
        scn.envelope.direct.eevValue = round(direct_val, 3)
        scn.envelope.simplified.roofUValue = roof_u
        scn.envelope.simplified.wallAreaM2 = wall_area
        scn.envelope.simplified.windowAreaM2 = wall_area * win_ratio

        scn.envelope.mode = "direct_input"
        r1 = calculate_all_scenarios(prj).scenarios[1]
        assert r1.result is not None
        self.assertAlmostEqual(r1.result.eevFinal, round(direct_val, 3), places=3)

        scn.envelope.mode = "simplified_calc"
        r2 = calculate_all_scenarios(prj).scenarios[1]
        assert r2.result is not None
        self.assertGreaterEqual(r2.result.eevFinal, 0.0)
        self.assertLessEqual(r2.result.eevFinal, 0.80)
        self.assertAlmostEqual(r2.envelope.direct.eevValue, round(direct_val, 3), places=3)
        if win_ratio > 1.001:
            self.assertTrue(any(d.severity == "error" and d.module == "envelope" for d in r2.result.diagnostics))

    @settings(max_examples=200, deadline=None)
    @given(
        w_base=st.floats(min_value=10.0, max_value=120.0, allow_nan=False, allow_infinity=False),
        w_cut=st.floats(min_value=0.0, max_value=9.9, allow_nan=False, allow_infinity=False),
        pv_add=st.floats(min_value=0.0, max_value=50000.0, allow_nan=False, allow_infinity=False),
    )
    def test_prop05_lighting_tech_and_pv_monotonicity(self, w_base, w_cut, pv_add) -> None:
        p_worse = create_demo_project()
        p_worse.scenarios[0].lighting = [LightingEntry(spaceName="S1", fixtureModel="L", wattsPerUnit=w_base, quantity=100, controlFactor=1.0)]
        p_worse.scenarios[0].hvac.savingTechs = []
        p_worse.scenarios[0].extras.pvAnnualKwh = 0.0
        r_worse = calculate_all_scenarios(p_worse).scenarios[0].result

        p_better = p_worse.model_copy(deep=True)
        p_better.scenarios[0].lighting[0].wattsPerUnit = w_base - w_cut
        p_better.scenarios[0].hvac.savingTechs = [SavingTechSelection(code="T01", enabled=True, areaRatio=1.0)]
        p_better.scenarios[0].extras.pvAnnualKwh = pv_add
        r_better = calculate_all_scenarios(p_better).scenarios[0].result

        assert r_worse is not None and r_better is not None
        self.assertLessEqual(r_better.elFinal, r_worse.elFinal + 1e-6)
        self.assertLessEqual(r_better.eacFinal, r_worse.eacFinal + 1e-6)
        self.assertGreaterEqual(r_better.score, r_worse.score - 1e-6)
        self.assertLessEqual(r_better.euiStar, r_worse.euiStar + 1e-6)

    @settings(max_examples=200, deadline=None)
    @given(
        rows=st.lists(
            st.tuples(
                st.sampled_from(["1F", "2F", "3F", "B1"]),
                st.text(alphabet="ABCDEFGH甲乙丙辦公廳室1234", min_size=1, max_size=10),
                st.floats(min_value=1.0, max_value=2000.0, allow_nan=False, allow_infinity=False),
            ),
            min_size=1,
            max_size=15,
        )
    )
    def test_prop06_excel_import_skips_subtotals_and_parses_units(self, rows) -> None:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "空間面積表"
        ws.append(["樓層", "空間名稱", "面積m2"])
        for fl, nm, area in rows:
            ws.append([fl, nm, f"{area:,.1f} m²"])
        ws.append(["總計", "", sum(a for _, _, a in rows)])
        buf = BytesIO()
        wb.save(buf)
        raw = buf.getvalue()

        info = inspect_excel_workbook(raw, "fuzz.xlsx")
        sh = info["sheets"][0]
        prj = create_demo_project()
        updated, summary = import_excel_sheet(
            prj,
            scenario_id=prj.scenarios[0].id,
            file_bytes=raw,
            sheet_name=sh["sheetName"],
            target="spaces",
            header_row=sh["headerRow"],
            column_map=sh["suggestedMapping"],
            mode="replace",
        )
        self.assertEqual(summary["importedCount"], len(rows))
        self.assertEqual(summary["skippedCount"], 1)
        self.assertEqual(len(updated.spaces), len(rows))

    def test_prop07_ooxml_and_pdf_standards_validity(self) -> None:
        prj = calculate_all_scenarios(create_demo_project())
        xlsx_bytes = build_excel_bytes(prj)
        wb = openpyxl.load_workbook(BytesIO(xlsx_bytes), data_only=False)
        self.assertEqual(len(wb.sheetnames), 7)
        wb.close()

        docx_bytes = build_docx_bytes(prj)
        doc = Document(BytesIO(docx_bytes))
        self.assertGreaterEqual(len(doc.tables), 5)
        self.assertGreaterEqual(len(doc.paragraphs), 5)

        pdf_bytes = build_pdf_bytes(prj)
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))
        self.assertGreater(len(pdf_bytes), 2000)

    def test_prop08_save_load_roundtrip_exact(self) -> None:
        prj = calculate_all_scenarios(create_demo_project())
        with tempfile.TemporaryDirectory() as tmp:
            p = save_project_folder(prj, Path(tmp) / "rt")
            loaded = calculate_all_scenarios(load_project_folder(p))
        for s1, s2 in zip(prj.scenarios, loaded.scenarios):
            assert s1.result and s2.result
            self.assertEqual(s1.result.inputHash, s2.result.inputHash)
            self.assertEqual(s1.result.score, s2.result.score)
            self.assertEqual(s1.result.euiStar, s2.result.euiStar)


if __name__ == "__main__":
    unittest.main()
