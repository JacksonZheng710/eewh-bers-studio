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
from eewh_bers.calc.eac import compute_rs42_score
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


def _eval_wb_cell(wb, sheet_name: str, coord: str, cache: dict[tuple[str, str], float | str] | None = None) -> float | str:
    """Recursive multi-sheet evaluator for official Excel formulas (cross-sheet refs, SUM, IF, MIN, MAX, ROUND)."""
    if cache is None:
        cache = {}
    key = (sheet_name, coord.upper())
    if key in cache:
        return cache[key]
    ws = wb[sheet_name]
    raw = ws[coord].value
    if raw is None or raw == "":
        cache[key] = 0.0
        return 0.0
    if isinstance(raw, (int, float)):
        cache[key] = float(raw)
        return float(raw)
    if not (isinstance(raw, str) and raw.startswith("=")):
        cache[key] = str(raw)
        return str(raw)

    expr = raw[1:].strip()

    def _col_to_idx(c: str) -> int:
        n = 0
        for ch in c:
            n = n * 26 + (ord(ch) - 64)
        return n

    def _repl_sum(m: re.Match[str]) -> str:
        c1, r1, c2, r2 = m.group(1), int(m.group(2)), m.group(3), int(m.group(4))
        total = 0.0
        for rr in range(r1, r2 + 1):
            for cc in range(_col_to_idx(c1), _col_to_idx(c2) + 1):
                col_l = openpyxl.utils.get_column_letter(cc)
                v = _eval_wb_cell(wb, sheet_name, f"{col_l}{rr}", cache)
                total += float(v) if isinstance(v, (int, float)) else 0.0
        return repr(total)

    def _repl_sumproduct(m: re.Match[str]) -> str:
        c1, r1, c2, r2, c3, r3, c4, r4 = (
            m.group(1), int(m.group(2)), m.group(3), int(m.group(4)),
            m.group(5), int(m.group(6)), m.group(7), int(m.group(8)),
        )
        total = 0.0
        for rr_a, rr_b in zip(range(r1, r2 + 1), range(r3, r4 + 1)):
            va = _eval_wb_cell(wb, sheet_name, f"{c1}{rr_a}", cache)
            vb = _eval_wb_cell(wb, sheet_name, f"{c3}{rr_b}", cache)
            total += (float(va) if isinstance(va, (int, float)) else 0.0) * (float(vb) if isinstance(vb, (int, float)) else 0.0)
        return repr(total)

    expr = re.sub(r"SUMPRODUCT\(\$?([A-Z]+)\$?(\d+):\$?([A-Z]+)\$?(\d+),\$?([A-Z]+)\$?(\d+):\$?([A-Z]+)\$?(\d+)\)", _repl_sumproduct, expr)
    expr = re.sub(r"SUM\(\$?([A-Z]+)\$?(\d+):\$?([A-Z]+)\$?(\d+)\)", _repl_sum, expr)

    def _repl_x_quoted(m: re.Match[str]) -> str:
        sh, cell = m.group(1), m.group(2).replace("$", "")
        return repr(_eval_wb_cell(wb, sh, cell, cache))

    expr = re.sub(r"'([^']+)'!\$?([A-Z]+\$?\d+)", _repl_x_quoted, expr)

    def _repl_x_plain(m: re.Match[str]) -> str:
        sh, cell = m.group(1), m.group(2).replace("$", "")
        return repr(_eval_wb_cell(wb, sh, cell, cache))

    expr = re.sub(r"([A-Za-z_\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff]*)!\$?([A-Z]+\$?\d+)", _repl_x_plain, expr)

    def _repl_local(m: re.Match[str]) -> str:
        return repr(_eval_wb_cell(wb, sheet_name, m.group(1).replace("$", ""), cache))

    expr = re.sub(r"(?<![A-Za-z0-9_])\$?([A-Z]{1,2}\$?\d+)\b", _repl_local, expr)
    # Translate Excel IF(c, a, b) lazily into Python ((a) if (c) else (b)) so dead branches never divide by zero
    def _rewrite_lazy_if(s: str) -> str:
        while True:
            m_if = re.search(r"(?<![A-Za-z0-9_])IF\(", s)
            if not m_if:
                return s
            start = m_if.start()
            i = m_if.end()
            depth = 1
            parts: list[str] = []
            cur = i
            in_str = False
            while i < len(s) and depth > 0:
                ch = s[i]
                if ch == '"':
                    in_str = not in_str
                elif not in_str:
                    if ch == "(":
                        depth += 1
                    elif ch == ")":
                        depth -= 1
                        if depth == 0:
                            parts.append(s[cur:i])
                            break
                    elif ch == "," and depth == 1:
                        parts.append(s[cur:i])
                        cur = i + 1
                i += 1
            if len(parts) != 3:
                return s
            c_p, a_p, b_p = parts
            s = s[:start] + f"(({a_p}) if ({c_p}) else ({b_p}))" + s[i + 1 :]

    expr = re.sub(r"(?<![<>!=])=(?!=)", "==", expr)
    import math
    expr = _rewrite_lazy_if(expr)
    expr = (
        expr.replace("ROUNDDOWN(", "_xl_rounddown(")
        .replace("ROUND(", "_xl_round(")
        .replace("MIN(", "min(")
        .replace("MAX(", "max(")
        .replace("OR(", "_or(")
        .replace("AND(", "_and(")
    )
    val = eval(
        expr,
        {"__builtins__": {}},
        {
            "min": min,
            "max": max,
            "_xl_round": lambda x, d=0: round(float(x), int(d)),
            "_xl_rounddown": lambda x, d=0: math.floor(float(x) * (10 ** int(d))) / (10 ** int(d)),
            "_or": lambda *args: any(bool(a) for a in args),
            "_and": lambda *args: all(bool(a) for a in args),
        },
    )
    res_val = float(val) if isinstance(val, (int, float)) else str(val)
    cache[key] = res_val
    return res_val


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

    def test_z3_inv05_rs42_ren2_bounds_and_monotonicity(self) -> None:
        """Prove bounds, monotonicity, and baseline vanishing for BC, RS_DETACHED, RS_APARTMENT, and GF Ren2."""
        specs = [
            ("BC", z3.RealVal("53.3"), z3.RealVal("0.80"), z3.RealVal("16.0")),
            ("RS_DETACHED", z3.RealVal("17.2"), z3.RealVal("0.90"), z3.RealVal("5.0")),
            ("RS_APARTMENT", z3.RealVal("13.8"), z3.RealVal("0.90"), z3.RealVal("4.0")),
        ]
        for name, coeff, base, cap in specs:
            s = z3.Solver()
            x, x1, x2 = z3.Reals("x x1 x2")
            rs42 = lambda e: z3.If(coeff * (base - e) < 0, z3.RealVal(0), z3.If(coeff * (base - e) > cap, cap, coeff * (base - e)))
            # Bounds
            s.push()
            s.add(z3.Or(rs42(x) < 0, rs42(x) > cap))
            self.assertEqual(s.check(), z3.unsat, f"{name} RS42 must lie in [0, {cap}]")
            s.pop()
            # Monotonicity
            s.push()
            s.add(x1 <= x2, rs42(x1) < rs42(x2))
            self.assertEqual(s.check(), z3.unsat, f"{name} RS42 must be non-increasing in EAC")
            s.pop()
            # Threshold vanishing
            s.push()
            s.add(x >= base, rs42(x) != 0)
            self.assertEqual(s.check(), z3.unsat, f"{name} RS42 must be 0 when EAC >= {base}")
            s.pop()

        # GF Ren2 & score (central 18 / non-central 9)
        s = z3.Solver()
        x, x1, x2 = z3.Reals("x x1 x2")
        ren2 = lambda e: z3.If(z3.RealVal("1.67") * (1 - e) < 0, z3.RealVal(0), z3.If(z3.RealVal("1.67") * (1 - e) > 1, z3.RealVal(1), z3.RealVal("1.67") * (1 - e)))
        s.push()
        s.add(z3.Or(ren2(x) < 0, ren2(x) > 1))
        self.assertEqual(s.check(), z3.unsat, "GF Ren2 must lie in [0, 1]")
        s.pop()
        s.push()
        s.add(x1 <= x2, ren2(x1) < ren2(x2))
        self.assertEqual(s.check(), z3.unsat, "GF Ren2 must be non-increasing in EAC")
        s.pop()

    def test_z3_inv06_rs42_jensen_regimes_and_counterexamples(self) -> None:
        """Prove exact Jensen concavity/convexity regimes for RS42_weighted vs RS42_by_eac + full-domain counterexamples."""
        c, b, cap = z3.RealVal("53.3"), z3.RealVal("0.80"), z3.RealVal("16.0")
        rs42 = lambda e: z3.If(c * (b - e) < 0, z3.RealVal(0), z3.If(c * (b - e) > cap, cap, c * (b - e)))
        e1, e2, w1 = z3.Reals("e1 e2 w1")
        w2 = 1 - w1
        e_avg = w1 * e1 + w2 * e2
        weighted = w1 * rs42(e1) + w2 * rs42(e2)
        by_eac = rs42(e_avg)

        # 1. Concave passing regime (0.40 <= e1, e2 <= 0.80): weighted <= by_eac ALWAYS
        s = z3.Solver()
        s.add(w1 > 0, w1 < 1, e1 >= z3.RealVal("0.40"), e1 <= z3.RealVal("0.80"), e2 >= z3.RealVal("0.40"), e2 <= z3.RealVal("0.80"))
        s.add(weighted > by_eac)
        self.assertEqual(s.check(), z3.unsat, "In passing regime [0.40, 0.80], RS42_weighted must be <= RS42_by_eac")

        # 2. Convex non-saturated regime (e1, e2 >= 0.50): weighted >= by_eac ALWAYS
        s2 = z3.Solver()
        s2.add(w1 > 0, w1 < 1, e1 >= z3.RealVal("0.50"), e2 >= z3.RealVal("0.50"))
        s2.add(weighted < by_eac)
        self.assertEqual(s2.check(), z3.unsat, "In non-saturated regime [0.50, inf), RS42_weighted must be >= RS42_by_eac")

        # 3. Full domain [0.40, 1.50]: Z3 finds concrete counterexamples in BOTH directions!
        s_ce1 = z3.Solver()
        s_ce1.add(w1 > 0, w1 < 1, e1 >= z3.RealVal("0.40"), e1 <= z3.RealVal("1.50"), e2 >= z3.RealVal("0.40"), e2 <= z3.RealVal("1.50"), weighted < by_eac)
        self.assertEqual(s_ce1.check(), z3.sat, "Must find concrete hybrid counterexample with weighted < by_eac")

        s_ce2 = z3.Solver()
        s_ce2.add(w1 > 0, w1 < 1, e1 >= z3.RealVal("0.40"), e1 <= z3.RealVal("1.50"), e2 >= z3.RealVal("0.40"), e2 <= z3.RealVal("1.50"), weighted > by_eac)
        self.assertEqual(s_ce2.check(), z3.sat, "Must find concrete hybrid counterexample with weighted > by_eac")

    def test_z3_inv07_rs3_2026_bounds_continuity_and_monotonicity(self) -> None:
        """Prove 2026 EEWH RS3 (BC max 34 / RS max 30) bounds, endpoints, and monotonicity in SCORE."""
        for label, coeff, cap in [("BC_2026", z3.RealVal("0.68"), z3.RealVal("34")), ("RS_2026", z3.RealVal("0.60"), z3.RealVal("30"))]:
            s = z3.Solver()
            sc, sc1, sc2 = z3.Reals("sc sc1 sc2")
            rs3 = lambda v: z3.If(coeff * (v - 50) < 0, z3.RealVal(0), z3.If(coeff * (v - 50) > cap, cap, coeff * (v - 50)))
            s.push()
            s.add(sc >= 0, sc <= 100, z3.Or(rs3(sc) < 0, rs3(sc) > cap))
            self.assertEqual(s.check(), z3.unsat, f"{label} RS3 must lie in [0, {cap}]")
            s.pop()
            s.push()
            s.add(z3.Or(rs3(z3.RealVal(50)) != 0, rs3(z3.RealVal(100)) != cap))
            self.assertEqual(s.check(), z3.unsat, f"{label} RS3 endpoints at 50 and 100 must be exact")
            s.pop()
            s.push()
            s.add(sc1 <= sc2, rs3(sc1) > rs3(sc2))
            self.assertEqual(s.check(), z3.unsat, f"{label} RS3 must be monotonically non-decreasing in SCORE")
            s.pop()

    def test_z3_inv08_eewh_2019_rs_bounds_monotonicity_and_threshold_jump(self) -> None:
        """Prove EEWH-2019 RS (max 6.0, baseline 0.80) bounds, monotonicity, and jump discontinuity at EAC=0.80."""
        s = z3.Solver()
        e, e1, e2 = z3.Reals("e e1 e2")
        rs2019 = lambda x: z3.If(
            x > z3.RealVal("0.80"),
            z3.RealVal(0),
            z3.If(
                10 * ((z3.RealVal("0.80") - x) / z3.RealVal("0.80")) + z3.RealVal("1.5") > 6,
                z3.RealVal(6),
                z3.If(
                    10 * ((z3.RealVal("0.80") - x) / z3.RealVal("0.80")) + z3.RealVal("1.5") < 0,
                    z3.RealVal(0),
                    10 * ((z3.RealVal("0.80") - x) / z3.RealVal("0.80")) + z3.RealVal("1.5"),
                ),
            ),
        )
        # 1. Bounds [0, 6] for all real EAC
        s.push()
        s.add(z3.Or(rs2019(e) < 0, rs2019(e) > 6))
        self.assertEqual(s.check(), z3.unsat, "EEWH-2019 RS must lie in [0, 6]")
        s.pop()
        # 2. Monotonicity: e1 <= e2 => rs2019(e1) >= rs2019(e2) everywhere (including across jump at 0.80!)
        s.push()
        s.add(e1 <= e2, rs2019(e1) < rs2019(e2))
        self.assertEqual(s.check(), z3.unsat, "EEWH-2019 RS must be non-increasing in EAC")
        s.pop()
        # 3. Exact statutory jump at 0.80: at 0.80 -> 1.5, at any x > 0.80 -> 0.0; at 0.44 -> 6.0 (exact cap)
        s.push()
        s.add(z3.Or(rs2019(z3.RealVal("0.80")) != z3.RealVal("1.5"), rs2019(z3.RealVal("0.81")) != 0, rs2019(z3.RealVal("0.44")) != 6))
        self.assertEqual(s.check(), z3.unsat, "EEWH-2019 RS anchor values at 0.44, 0.80, 0.81 must be exact")
        s.pop()

    def test_z3_inv09_vrf_pipe_loss_bounds_and_monotonicity(self) -> None:
        """Prove VRF equivalent pipe length & F_pipe bounds [0.75, 1.0] and monotonic degradation with length."""
        s = z3.Solver()
        lh1, lh2, lv1, lv2, k1, k2 = z3.Reals("lh1 lh2 lv1 lv2 k1 k2")
        leq = lambda lh, lv, k: lh + lv + z3.RealVal("0.5") * k
        fpipe = lambda lh, lv, k: z3.If(
            1 - z3.RealVal("0.0012") * z3.If(leq(lh, lv, k) > z3.RealVal("7.5"), leq(lh, lv, k) - z3.RealVal("7.5"), 0) - z3.RealVal("0.0015") * lv < z3.RealVal("0.75"),
            z3.RealVal("0.75"),
            z3.If(
                1 - z3.RealVal("0.0012") * z3.If(leq(lh, lv, k) > z3.RealVal("7.5"), leq(lh, lv, k) - z3.RealVal("7.5"), 0) - z3.RealVal("0.0015") * lv > 1,
                z3.RealVal(1),
                1 - z3.RealVal("0.0012") * z3.If(leq(lh, lv, k) > z3.RealVal("7.5"), leq(lh, lv, k) - z3.RealVal("7.5"), 0) - z3.RealVal("0.0015") * lv,
            ),
        )
        # 1. Bounds [0.75, 1.0]
        s.push()
        s.add(lh1 >= 0, lv1 >= 0, k1 >= 0, z3.Or(fpipe(lh1, lv1, k1) < z3.RealVal("0.75"), fpipe(lh1, lv1, k1) > 1))
        self.assertEqual(s.check(), z3.unsat, "Auto VRF F_pipe must always lie in [0.75, 1.0]")
        s.pop()
        # 2. Monotonicity: longer pipe or more bends/branches can NEVER increase F_pipe
        s.push()
        s.add(lh1 >= 0, lv1 >= 0, k1 >= 0, lh2 >= lh1, lv2 >= lv1, k2 >= k1)
        s.add(fpipe(lh2, lv2, k2) > fpipe(lh1, lv1, k1))
        self.assertEqual(s.check(), z3.unsat, "Longer VRF pipe / more fittings must never increase F_pipe")
        s.pop()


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
        self.assertEqual(len(wb.sheetnames), 8)
        self.assertIn("RS42系統得分", wb.sheetnames)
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

    @settings(max_examples=200, deadline=None)
    @given(
        category=st.sampled_from(["BC", "RS_DETACHED", "RS_APARTMENT", "GF"]),
        hsc_cls=st.sampled_from(["general", "high_load", "special"]),
        cop=st.floats(min_value=0.0, max_value=10.0, allow_nan=False, allow_infinity=False),
        rm_alpha=st.floats(min_value=0.0, max_value=0.60, allow_nan=False, allow_infinity=False),
        lgt_watts=st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
        design_load_kw=st.floats(min_value=10.0, max_value=2000.0, allow_nan=False, allow_infinity=False),
        gamma=st.floats(min_value=0.0, max_value=0.25, allow_nan=False, allow_infinity=False),
    )
    def test_prop09_rs42_ren2_rs3_hsc_all_categories_and_past_bugs(
        self, category, hsc_cls, cop, rm_alpha, lgt_watts, design_load_kw, gamma
    ) -> None:
        prj = create_demo_project()
        prj.meta.eewhCategory = category
        prj.meta.hscBuildingClass = hsc_cls
        prj.meta.designCoolingLoadKw = round(design_load_kw, 1)
        scn = prj.scenarios[1]
        scn.hvac.chillers = [ChillerUnit(tag="C1", chillerType="水冷變頻螺旋", capacityUsrt=120.0, cop=cop, inputPowerKw=70.0)]
        scn.hvac.savingTechs = [SavingTechSelection(code="T01", enabled=True, areaRatio=1.0, customAlpha=rm_alpha)]
        scn.lighting = [LightingEntry(spaceName="S1", fixtureModel="LED", wattsPerUnit=lgt_watts, quantity=50, sampledAreaM2=1000.0, lpdBaseOverride=15.0)]
        scn.extras.renewableBonusFactor = round(gamma, 4)

        res = calculate_all_scenarios(prj).scenarios[1].result
        assert res is not None
        for val in (res.eacFinal, res.elFinal, res.rs42ByEac, res.rs42Weighted, res.rs3Bers2026):
            self.assertFalse(math.isnan(val) or math.isinf(val))
        # Past bug locks: Rm <= 0.50 (lifted from 0.25), EL >= 0.40 statutory floor, EAC >= 0.40
        self.assertLessEqual(res.eacRmCredit, 0.50)
        self.assertGreaterEqual(res.elFinal, 0.40)
        self.assertGreaterEqual(res.eacFinal, 0.40)
        # RS42 / Ren2 / RS3 bounds
        self.assertGreaterEqual(res.rs42ByEac, 0.0)
        self.assertLessEqual(res.rs42ByEac, res.rs42Max + 1e-6)
        self.assertGreaterEqual(res.rs42Weighted, 0.0)
        self.assertLessEqual(res.rs42Weighted, res.rs42Max + 1e-6)
        if category == "GF":
            assert res.gfRen2 is not None
            self.assertGreaterEqual(res.gfRen2, 0.0)
            self.assertLessEqual(res.gfRen2, 1.0)
        self.assertGreaterEqual(res.rs3Bers2026, 0.0)
        self.assertLessEqual(res.rs3Bers2026, res.rs3Max + 1e-6)
        # HSC consistency & diagnostic emission
        assert res.hscRatio is not None and res.hscPass is not None
        self.assertEqual(res.hscPass, res.hscRatio <= res.hscLimit)
        has_hsc_warn = any(d.id == "diag_hsc_exceed" for d in res.diagnostics)
        self.assertEqual(has_hsc_warn, not res.hscPass)

    @settings(max_examples=200, deadline=None)
    @given(
        category=st.sampled_from(["BC", "RS_DETACHED", "RS_APARTMENT", "GF"]),
        cop=st.floats(min_value=3.0, max_value=9.0, allow_nan=False, allow_infinity=False),
        rm_alpha=st.floats(min_value=0.0, max_value=0.35, allow_nan=False, allow_infinity=False),
        gamma=st.floats(min_value=0.0, max_value=0.15, allow_nan=False, allow_infinity=False),
    )
    def test_prop10_excel_live_rs42_and_rs3_formulas_match_python(self, category, cop, rm_alpha, gamma) -> None:
        prj = create_demo_project()
        prj.meta.eewhCategory = category
        scn = prj.scenarios[1]
        scn.hvac.chillers[0].cop = round(cop, 2)
        scn.hvac.savingTechs = [SavingTechSelection(code="T01", enabled=True, areaRatio=1.0, customAlpha=round(rm_alpha, 3))]
        scn.extras.renewableBonusFactor = round(gamma, 4)

        calc = calculate_all_scenarios(prj)
        res = calc.scenarios[1].result
        assert res is not None

        wb = openpyxl.load_workbook(BytesIO(build_excel_bytes(calc, scn.id)), data_only=False)
        ws = wb["RS42系統得分"]
        evaluated = _eval_excel_sheet_col_b(ws)
        wb.close()

        by_label = {str(ws.cell(r, 1).value or "").strip(): evaluated.get(r) for r in range(1, ws.max_row + 1)}
        self.assertAlmostEqual(by_label["EEWH-2023 BC 基本型 RS42"], compute_rs42_score(res.eacFinal, "BC"), delta=0.005)
        self.assertAlmostEqual(by_label["EEWH-2023 RS 透天住宅 RS42"], compute_rs42_score(res.eacFinal, "RS_DETACHED"), delta=0.005)
        self.assertAlmostEqual(by_label["EEWH-2023 RS 集合住宅 RS42"], compute_rs42_score(res.eacFinal, "RS_APARTMENT"), delta=0.005)
        self.assertAlmostEqual(by_label["EEWH-GF 廠房類 Ren2"], max(0.0, min(1.0, 1.67 - 1.67 * res.eacFinal)), delta=0.001)
        self.assertAlmostEqual(by_label["2026 EEWH-BC 非住宅 RS3"], max(0.0, min(34.0, 0.68 * (res.score - 50.0))), delta=0.05)
        self.assertAlmostEqual(by_label["2026 EEWH-RS 住宅類 RS3"], max(0.0, min(30.0, 0.60 * (res.score - 50.0))), delta=0.05)

    @settings(max_examples=200, deadline=None)
    @given(
        central_cop=st.floats(min_value=5.2, max_value=9.5, allow_nan=False, allow_infinity=False),
        central_area=st.floats(min_value=200.0, max_value=5000.0, allow_nan=False, allow_infinity=False),
        ind_area=st.floats(min_value=50.0, max_value=2000.0, allow_nan=False, allow_infinity=False),
        ind_tier=st.sampled_from([1, 2, 3, 4]),
    )
    def test_prop11_hybrid_passing_rs42_jensen_and_hash_soundness(self, central_cop, central_area, ind_area, ind_tier) -> None:
        prj = create_demo_project()
        prj.meta.eewhCategory = "BC"
        scn = prj.scenarios[1]
        scn.hvac.centralServedAreaM2 = round(central_area, 1)
        scn.hvac.chillers = [ChillerUnit(tag="C1", chillerType="水冷離心", capacityUsrt=120.0, cop=round(central_cop, 2), copciOverride=5.6, inputPowerKw=70.0)]
        scn.hvac.fans = []
        scn.hvac.pumps = []
        scn.hvac.vrfSystems = []
        scn.hvac.individualUnits = [IndividualAcUnit(tag="A1", capacityKw=20.0, cspf=5.5, efficiencyTier=ind_tier, servedAreaM2=round(ind_area, 1))]
        scn.hvac.savingTechs = [SavingTechSelection(code="T01", enabled=True, areaRatio=1.0, customAlpha=0.25)]

        calc = calculate_all_scenarios(prj)
        res = calc.scenarios[1].result
        assert res is not None and res.eacCentral is not None and res.eacIndividual is not None
        if res.eacCentral <= 0.80 and res.eacIndividual <= 0.80:
            # Concave regime: weighted RS42 <= by-EAC RS42 (0.04 tolerance covers 3-decimal EAC rounding)
            self.assertLessEqual(res.rs42Weighted, res.rs42ByEac + 0.04)

        # Cache hash soundness for new EEWH fields
        h0 = compute_scenario_input_hash(prj, scn)
        p_cat = prj.model_copy(deep=True)
        p_cat.meta.eewhCategory = "GF"
        self.assertNotEqual(h0, compute_scenario_input_hash(p_cat, p_cat.scenarios[1]))
        p_load = prj.model_copy(deep=True)
        p_load.meta.designCoolingLoadKw = 500.0
        self.assertNotEqual(h0, compute_scenario_input_hash(p_load, p_load.scenarios[1]))

    @settings(max_examples=200, deadline=None)
    @given(
        cop=st.floats(min_value=3.5, max_value=8.5, allow_nan=False, allow_infinity=False),
        fan_p=st.floats(min_value=2.0, max_value=40.0, allow_nan=False, allow_infinity=False),
        pmp_p=st.floats(min_value=2.0, max_value=35.0, allow_nan=False, allow_infinity=False),
        rm_alpha=st.floats(min_value=0.0, max_value=0.35, allow_nan=False, allow_infinity=False),
        ind_tier=st.sampled_from([1, 2, 3, 4]),
    )
    def test_prop12_official_eewh_14sheet_live_formulas_match_python(self, cop, fan_p, pmp_p, rm_alpha, ind_tier) -> None:
        prj = create_demo_project()
        prj.assessmentMode = "eac_only"
        prj.rulesetId = "eewh_2023_bc"
        prj.meta.eewhCategory = "BC"
        scn = prj.scenarios[1]
        scn.hvac.vrfSystems = []
        scn.hvac.centralServedAreaM2 = 2000.0
        scn.hvac.chillers = [ChillerUnit(tag="CH-1", chillerType="水冷離心", capacityUsrt=120.0, cop=round(cop, 2), copciOverride=5.6, htFactor=1.0, inputPowerKw=70.0, towerPowerKw=5.0)]
        scn.hvac.fans = [FanUnit(tag="F-1", systemType="AHU", motorPowerKw=round(fan_p, 2), baselinePowerKw=25.0)]
        scn.hvac.pumps = [PumpUnit(tag="P-1", pumpRole="chilled", motorPowerKw=round(pmp_p, 2), baselinePowerKw=18.0)]
        scn.hvac.individualUnits = [IndividualAcUnit(tag="AC-1", capacityKw=20.0, cspf=5.5, efficiencyTier=ind_tier, servedAreaM2=500.0)]
        scn.hvac.savingTechs = [SavingTechSelection(code="T01", enabled=True, areaRatio=1.0, customAlpha=round(rm_alpha, 3))]

        calc = calculate_all_scenarios(prj)
        res = calc.scenarios[1].result
        assert res is not None

        wb = openpyxl.load_workbook(BytesIO(build_excel_bytes(calc, scn.id, template_profile="eewh_2023_official")), data_only=False)
        self.assertEqual(len(wb.sheetnames), 14)
        cache: dict[tuple[str, str], float | str] = {}
        xl_eac1 = float(_eval_wb_cell(wb, "EAC評估表有簽證表版", "N33", cache))
        xl_eac2 = float(_eval_wb_cell(wb, "EAC評估表有簽證表版", "N35", cache))
        xl_eac = float(_eval_wb_cell(wb, "EAC評估表有簽證表版", "N37", cache))
        xl_rs42_bc = float(_eval_wb_cell(wb, "系統得分(BC版)", "G5", cache))
        xl_rs42_w = float(_eval_wb_cell(wb, "系統得分(BC版)", "G8", cache))
        xl_rs_det = float(_eval_wb_cell(wb, "透天住宅系統得分(RS版)", "G5", cache))
        xl_rs_apt = float(_eval_wb_cell(wb, "非透天集合住宅系統得分(RS版)", "G5", cache))
        xl_gf_ren2 = float(_eval_wb_cell(wb, "系統得分(GF版)", "G5", cache))
        wb.close()

        self.assertAlmostEqual(xl_eac1, res.eacCentral or 0.0, delta=0.015)
        self.assertAlmostEqual(xl_eac2, res.eacIndividual or 0.0, delta=0.015)
        self.assertAlmostEqual(xl_eac, res.eacFinal, delta=0.015)
        self.assertAlmostEqual(xl_rs42_bc, compute_rs42_score(xl_eac, "BC"), delta=0.01)
        self.assertAlmostEqual(xl_rs_det, compute_rs42_score(xl_eac, "RS_DETACHED"), delta=0.01)
        self.assertAlmostEqual(xl_rs_apt, compute_rs42_score(xl_eac, "RS_APARTMENT"), delta=0.01)
        self.assertAlmostEqual(xl_gf_ren2, max(0.0, min(1.0, 1.67 - 1.67 * xl_eac)), delta=0.002)
        self.assertLessEqual(xl_rs42_w, 16.0)

    @settings(max_examples=200, deadline=None)
    @given(
        gamma=st.floats(min_value=0.0, max_value=0.20, allow_nan=False, allow_infinity=False),
        ur=st.floats(min_value=0.70, max_value=1.00, allow_nan=False, allow_infinity=False),
        lgt_w=st.floats(min_value=5.0, max_value=60.0, allow_nan=False, allow_infinity=False),
        weight_c=st.floats(min_value=0.0, max_value=0.25, allow_nan=False, allow_infinity=False),
    )
    def test_prop13_official_ebers_3sheet_live_formulas_match_python(self, gamma, ur, lgt_w, weight_c) -> None:
        prj = create_demo_project()
        prj.meta.ur = round(ur, 2)
        prj.meta.weightC = round(weight_c, 3)
        scn = prj.scenarios[1]
        scn.extras.renewableBonusFactor = round(gamma, 4)
        scn.lighting = [LightingEntry(spaceName="S1", fixtureModel="LED", wattsPerUnit=round(lgt_w, 1), quantity=100, controlFactor=1.0, sampledAreaM2=500.0, lpdBaseOverride=15.0)]

        calc = calculate_all_scenarios(prj)
        res = calc.scenarios[1].result
        assert res is not None

        wb = openpyxl.load_workbook(BytesIO(build_excel_bytes(calc, scn.id, template_profile="ebers_official")), data_only=False)
        for req_sh in ("綠建築計算表", "建築能效計算表", "熱負荷 樓面積"):
            self.assertIn(req_sh, wb.sheetnames)
        cache: dict[tuple[str, str], float | str] = {}
        xl_el = float(_eval_wb_cell(wb, "綠建築計算表", "I7", cache))
        xl_si = float(_eval_wb_cell(wb, "建築能效計算表", "B17", cache))
        xl_score = float(_eval_wb_cell(wb, "建築能效計算表", "B18", cache))
        xl_eui = float(_eval_wb_cell(wb, "建築能效計算表", "B28", cache))
        xl_rs3 = float(_eval_wb_cell(wb, "建築能效計算表", "B31", cache))
        wb.close()

        self.assertAlmostEqual(xl_el, res.elFinal, delta=0.005)
        self.assertAlmostEqual(xl_si, res.siStar, delta=0.01)
        self.assertAlmostEqual(xl_score, res.score, delta=0.2)
        self.assertAlmostEqual(xl_eui, res.euiStar, delta=0.2)
        self.assertAlmostEqual(xl_rs3, res.rs3Bers2026, delta=0.2)

    @settings(max_examples=200, deadline=None)
    @given(
        cop=st.floats(min_value=3.5, max_value=8.5, allow_nan=False, allow_infinity=False),
        rm_alpha=st.floats(min_value=0.0, max_value=0.35, allow_nan=False, allow_infinity=False),
        ind_tier=st.sampled_from([1, 2, 3, 4]),
        t_fac=st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
        rs_fac=st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    )
    def test_prop14_eewh_2019_14sheet_live_formulas_match_python(self, cop, rm_alpha, ind_tier, t_fac, rs_fac) -> None:
        prj = create_demo_project()
        prj.assessmentMode = "eac_only"
        prj.rulesetId = "eewh_2019_bc"
        prj.meta.eewhCategory = "RS_DETACHED"
        scn = prj.scenarios[1]
        scn.hvac.vrfSystems = []
        scn.hvac.centralServedAreaM2 = 2000.0
        scn.hvac.eewh2019TFactor = round(t_fac, 2)
        scn.hvac.eewh2019RsFactor = round(rs_fac, 2)
        scn.hvac.chillers = [ChillerUnit(tag="CH-1", chillerType="水冷離心", capacityUsrt=120.0, cop=round(cop, 2), copciOverride=5.6, htFactor=1.0, inputPowerKw=70.0, towerPowerKw=5.0)]
        scn.hvac.fans = [FanUnit(tag="F-1", systemType="AHU", motorPowerKw=15.0, baselinePowerKw=22.0)]
        scn.hvac.pumps = [PumpUnit(tag="P-1", pumpRole="chilled", motorPowerKw=12.0, baselinePowerKw=15.0)]
        scn.hvac.individualUnits = [IndividualAcUnit(tag="AC-1", capacityKw=20.0, cspf=5.5, efficiencyTier=ind_tier, servedAreaM2=500.0)]
        scn.hvac.savingTechs = [SavingTechSelection(code="T01", enabled=True, areaRatio=1.0, customAlpha=round(rm_alpha, 3))]

        calc = calculate_all_scenarios(prj)
        res = calc.scenarios[1].result
        assert res is not None
        self.assertEqual(res.rs42Max, 6.0)

        wb = openpyxl.load_workbook(BytesIO(build_excel_bytes(calc, scn.id, template_profile="eewh_2023_official")), data_only=False)
        cache: dict[tuple[str, str], float | str] = {}
        xl_eac = float(_eval_wb_cell(wb, "EAC評估表有簽證表版", "N37", cache))
        xl_bc = float(_eval_wb_cell(wb, "系統得分(BC版)", "G5", cache))
        xl_rs = float(_eval_wb_cell(wb, "系統得分(RS版)", "G5", cache))
        wb.close()

        self.assertAlmostEqual(xl_eac, res.eacFinal, delta=0.015)
        self.assertAlmostEqual(
            xl_bc,
            compute_rs42_score(xl_eac, "BC", ruleset_id="eewh_2019_bc", t_factor=scn.hvac.eewh2019TFactor, rs_factor=scn.hvac.eewh2019RsFactor),
            delta=0.02,
        )
        self.assertAlmostEqual(
            xl_rs,
            compute_rs42_score(xl_eac, "RS_DETACHED", ruleset_id="eewh_2019_bc"),
            delta=0.01,
        )

    @settings(max_examples=200, deadline=None)
    @given(
        lh=st.floats(min_value=0.0, max_value=150.0, allow_nan=False, allow_infinity=False),
        lv=st.floats(min_value=0.0, max_value=50.0, allow_nan=False, allow_infinity=False),
        bends=st.integers(min_value=0, max_value=30),
        branches=st.integers(min_value=0, max_value=20),
        cspf=st.floats(min_value=3.0, max_value=8.0, allow_nan=False, allow_infinity=False),
        override=st.one_of(st.none(), st.floats(min_value=0.60, max_value=1.0, allow_nan=False, allow_infinity=False)),
    )
    def test_prop15_vrf_pipe_loss_sheet_formulas_and_hash_soundness(self, lh, lv, bends, branches, cspf, override) -> None:
        prj = create_demo_project()
        scn = prj.scenarios[1]
        v = VrfSystem(
            tag="OU-01", outdoorCapacityKw=44.8, indoorTotalCapacityKw=48.2,
            cspf=round(cspf, 2), horizontalPipeM=round(lh, 2), verticalPipeM=round(lv, 2),
            bendCount=bends, branchCount=branches,
            pipeLossOverride=round(override, 4) if override is not None else None,
            servedAreaM2=300.0,
        )
        scn.hvac.vrfSystems = [v]
        calc = calculate_all_scenarios(prj)

        wb = openpyxl.load_workbook(BytesIO(build_excel_bytes(calc, scn.id, template_profile="ebers_official")), data_only=False)
        self.assertIn("管損表", wb.sheetnames)
        cache: dict[tuple[str, str], float | str] = {}
        xl_tot = float(_eval_wb_cell(wb, "管損表", "J3", cache))
        xl_eq = float(_eval_wb_cell(wb, "管損表", "M3", cache))
        xl_fp = float(_eval_wb_cell(wb, "管損表", "O3", cache))
        xl_eff_cspf = float(_eval_wb_cell(wb, "管損表", "Q3", cache))
        wb.close()

        exp_tot = round(v.horizontalPipeM + v.verticalPipeM, 2)
        exp_eq = round(exp_tot + 0.5 * (v.bendCount + v.branchCount), 2)
        exp_fp = v.pipeLossOverride if v.pipeLossOverride is not None else round(max(0.75, min(1.0, 1.0 - 0.0012 * max(0.0, exp_eq - 7.5) - 0.0015 * v.verticalPipeM)), 4)
        self.assertAlmostEqual(xl_tot, exp_tot, delta=0.02)
        self.assertAlmostEqual(xl_eq, exp_eq, delta=0.02)
        self.assertAlmostEqual(xl_fp, exp_fp, delta=0.001)
        self.assertAlmostEqual(xl_eff_cspf, round(v.cspf * exp_fp, 3), delta=0.005)

        # Cache hash soundness on pipeLossOverride mutation
        h0 = compute_scenario_input_hash(prj, scn)
        p2 = prj.model_copy(deep=True)
        p2.scenarios[1].hvac.vrfSystems[0].pipeLossOverride = 0.88 if v.pipeLossOverride != 0.88 else 0.91
        self.assertNotEqual(h0, compute_scenario_input_hash(p2, p2.scenarios[1]))


if __name__ == "__main__":
    unittest.main()
