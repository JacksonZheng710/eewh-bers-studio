"""Unit & anonymized golden regression tests for EEWH-BERS Studio engine."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
import json
import tempfile
import unittest

import openpyxl
from fastapi.testclient import TestClient

from eewh_bers.api import app
from eewh_bers.calc.bers import calculate_all_scenarios, compare_scenarios
from eewh_bers.importers.excel_import import import_excel_sheet, inspect_excel_workbook
from eewh_bers.importers.pasc_import import import_pasc_project_folder
from eewh_bers.io.project_store import create_demo_project, load_project_folder, save_project_folder
from eewh_bers.report.docx_export import build_docx_bytes
from eewh_bers.report.excel_export import build_excel_bytes
from eewh_bers.report.pdf_export import build_pdf_bytes


class EngineRegressionTests(unittest.TestCase):
    def test_demo_baseline_vs_improved_progression(self) -> None:
        prj = calculate_all_scenarios(create_demo_project())
        base, imp = prj.scenarios[0], prj.scenarios[1]
        assert base.result is not None and imp.result is not None

        # Improved scenario must outperform baseline in EAC, EL, SCORE, and EUI*
        self.assertLess(imp.result.eacFinal, base.result.eacFinal)
        self.assertTrue(imp.result.eacPass)
        self.assertLess(imp.result.elFinal, base.result.elFinal)
        self.assertGreater(imp.result.score, base.result.score)
        self.assertLess(imp.result.euiStar, base.result.euiStar)
        self.assertGreaterEqual(len(imp.result.provenance), 5)

        diff = compare_scenarios(base, imp)
        self.assertTrue(diff["ready"])
        self.assertGreater(diff["energySavingPct"], 10.0)
        self.assertGreater(diff["annualKwhSaved"], 0)

    def test_dual_track_envelope_preserves_both_modes(self) -> None:
        prj = create_demo_project()
        scn = prj.scenarios[1]
        scn.envelope.mode = "direct_input"
        prj_a = calculate_all_scenarios(prj)
        assert prj_a.scenarios[1].result is not None
        self.assertAlmostEqual(prj_a.scenarios[1].result.eevFinal, 0.35, places=3)

        prj.scenarios[1].envelope.mode = "simplified_calc"
        prj_b = calculate_all_scenarios(prj)
        assert prj_b.scenarios[1].result is not None
        self.assertEqual(prj_b.scenarios[1].result.eevModeUsed, "simplified_calc")
        self.assertGreater(prj_b.scenarios[1].result.eevFinal, 0.20)
        # Direct input value stays intact
        self.assertAlmostEqual(prj_b.scenarios[1].envelope.direct.eevValue, 0.35, places=3)

    def test_excel_inspect_and_import_spaces_and_chillers(self) -> None:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "2.1 空調主機"
        ws.append(["編號", "廠牌型號", "主機型式", "冷凍噸USRT", "COP", "台數"])
        ws.append(["CH-A", "TestChiller 120RT", "水冷離心", 120, 6.2, 2])
        ws.append(["小計", "", "", 240, "", 2])
        buf = BytesIO()
        wb.save(buf)
        raw = buf.getvalue()

        info = inspect_excel_workbook(raw, "sample.xlsx")
        self.assertEqual(len(info["sheets"]), 1)
        sheet = info["sheets"][0]
        self.assertEqual(sheet["suggestedTarget"], "chillers")

        prj = create_demo_project()
        updated, summary = import_excel_sheet(
            prj,
            scenario_id=prj.scenarios[1].id,
            file_bytes=raw,
            sheet_name="2.1 空調主機",
            target="chillers",
            header_row=sheet["headerRow"],
            column_map=sheet["suggestedMapping"],
            mode="replace",
        )
        self.assertEqual(summary["importedCount"], 1)
        self.assertEqual(summary["skippedCount"], 1)  # skipped 小計 row
        self.assertEqual(len(updated.scenarios[1].hvac.chillers), 1)
        self.assertAlmostEqual(updated.scenarios[1].hvac.chillers[0].cop, 6.2)

    def test_pasc_project_import(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "spaces").mkdir()
            (root / "project.json").write_text(
                json.dumps(
                    {
                        "name": "匿名 PASC 示範案",
                        "city": "台北市",
                        "address": "台北市信義區測試路1號",
                        "companyName": "測試顧問",
                        "spaces": [{"id": "s1", "file": "spaces/s1.json"}],
                        "machineGroups": [
                            {"id": "g1", "name": "VRF-A", "machine": {"outdoorModel": "U-10TEST", "outdoorCapacityKw": 28.0, "indoorTotalCapacityKw": 30.0}}
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            (root / "spaces" / "s1.json").write_text(
                json.dumps(
                    {
                        "name": "1F 辦公大廳",
                        "floor": "1F",
                        "count": 1,
                        "floorAreaM2": 180.0,
                        "spaceType": "辦公室",
                        "lighting": {"wattsPerM2": 8.5},
                        "results": {"coolingDesignPeakW": 21500.0},
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            prj, summary = import_pasc_project_folder(root)
            self.assertEqual(summary["spacesImported"], 1)
            self.assertEqual(summary["lightingImported"], 1)
            self.assertEqual(summary["vrfImported"], 1)
            self.assertEqual(prj.meta.ur, 1.0)
            self.assertAlmostEqual(prj.spaces[0].designCoolingLoadKw or 0.0, 21.5)

    def test_project_save_load_and_all_report_exports(self) -> None:
        prj = calculate_all_scenarios(create_demo_project())
        with tempfile.TemporaryDirectory() as tmp:
            saved = save_project_folder(prj, Path(tmp) / "demo_prj")
            loaded = load_project_folder(saved)
            self.assertEqual(loaded.meta.projectName, prj.meta.projectName)
            self.assertEqual(len(loaded.scenarios), 2)

        xlsx = build_excel_bytes(prj)
        wb = openpyxl.load_workbook(BytesIO(xlsx), data_only=False)
        self.assertIn("EAC評估總表", wb.sheetnames)
        self.assertIn("建築能效BERS計算表", wb.sheetnames)
        # Verify live formulas preserved in BERS sheet (SI* at B13, SCORE at B15)!
        ws_bers = wb["建築能效BERS計算表"]
        self.assertTrue(str(ws_bers["B13"].value).startswith("="))
        self.assertTrue(str(ws_bers["B15"].value).startswith("="))
        wb.close()

        docx_bytes = build_docx_bytes(prj)
        self.assertTrue(docx_bytes.startswith(b"PK"))
        self.assertGreater(len(docx_bytes), 2000)

        pdf_bytes = build_pdf_bytes(prj)
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))

    def test_fastapi_endpoints(self) -> None:
        client = TestClient(app)
        r = client.get("/health")
        self.assertEqual(r.status_code, 200)
        r2 = client.get("/rulesets")
        self.assertEqual(r2.status_code, 200)
        self.assertGreaterEqual(len(r2.json()["zones"]), 5)
        r3 = client.post("/project/demo")
        self.assertEqual(r3.status_code, 200)
        demo_prj = r3.json()["project"]
        r4 = client.post("/export/download/xlsx", json={"project": demo_prj})
        self.assertEqual(r4.status_code, 200)
        self.assertGreater(len(r4.content), 5000)

    def test_golden_eberse_sampling_and_rm_above_025(self) -> None:
        """Anonymized golden regression locking Rm>0.25 & E-BERSe sampled lighting LPDi."""
        from eewh_bers.models import (
            BuildingMeta, ChillerUnit, EnvelopeConfig, EnvelopeDirectInput, FanUnit,
            HvacConfig, IndividualAcUnit, LightingEntry, Project, PumpUnit,
            SavingTechSelection, Scenario, SpaceItem,
        )
        scn = Scenario(
            name="AnonGolden",
            hvac=HvacConfig(
                centralServedAreaM2=1987.1, inacFactor=1.2,
                chillers=[ChillerUnit(tag="CH-1", chillerType="水冷螺旋", capacityUsrt=79.9, cop=5.15, copciOverride=5.0, htFactor=1.1, inputPowerKw=54.6, towerPowerKw=5.595)],
                fans=[FanUnit(tag="F-ALL", systemType="AHU", motorPowerKw=16.253, baselinePowerKw=38.5)],
                pumps=[PumpUnit(tag="P-ALL", pumpRole="chilled", motorPowerKw=13.055, baselinePowerKw=11.91)],
                individualUnits=[IndividualAcUnit(tag="IND-1", capacityKw=40.0, cspf=5.8, efficiencyTier=1, servedAreaM2=432.1033)],
                savingTechs=[SavingTechSelection(code="T01", enabled=True, areaRatio=1.0, customAlpha=0.28)],
            ),
            lighting=[LightingEntry(spaceName="ZoneA", fixtureModel="LED", wattsPerUnit=17827.0, quantity=1, controlFactor=1.0, sampledAreaM2=2097.3, lpdBaseOverride=15.0)],
            envelope=EnvelopeConfig(mode="direct_input", direct=EnvelopeDirectInput(eevValue=0.20)),
        )
        prj = Project(
            rulesetId="eberse_2024",
            meta=BuildingMeta(projectName="AnonEberseGolden", city="南投縣", ur=0.70, beta1=0.474, cfe=0.90, es=0.05),
            spaces=[SpaceItem(floor="1F", name="Office", areaM2=2378.9033, zoneCode="B2_OFFICE")],
            scenarios=[scn], activeScenarioId=scn.id,
        )
        res = calculate_all_scenarios(prj).scenarios[0].result
        assert res is not None
        self.assertAlmostEqual(res.eacRmCredit, 0.28, places=3)
        self.assertAlmostEqual(res.eacFinal, 0.543, delta=0.005)
        self.assertAlmostEqual(res.elFinal, 0.567, delta=0.002)
        self.assertAlmostEqual(res.score, 83.3, delta=0.3)
        self.assertEqual(res.grade, "1")
        self.assertAlmostEqual(res.euiStar, 36.95, delta=0.1)


if __name__ == "__main__":
    unittest.main()
