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
        # Verify live formulas preserved in BERS sheet (SI* at B13, SCORE at B16)!
        ws_bers = wb["建築能效BERS計算表"]
        self.assertTrue(str(ws_bers["B13"].value).startswith("="))
        self.assertTrue(str(ws_bers["B16"].value).startswith("="))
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

    def test_golden_el_floor_and_multizone_elevator_pv_gamma(self) -> None:
        """Anonymized golden regressions for EL>=0.40 floor & multi-zone + EF + renewable factor gamma."""
        from eewh_bers.models import (
            BuildingMeta, ChillerUnit, EnvelopeConfig, EnvelopeDirectInput, ExtrasConfig,
            HvacConfig, LightingEntry, Project, Scenario, SpaceItem,
        )
        # Case A: EL statutory floor = 0.40 even when raw W/baseW < 0.30
        scn_a = Scenario(
            name="ElFloor",
            hvac=HvacConfig(centralServedAreaM2=1526.4, chillers=[ChillerUnit(tag="C1", chillerType="水冷變頻螺旋", capacityUsrt=149.8, cop=6.0, copciOverride=5.0, htFactor=1.1, inputPowerKw=87.9)]),
            lighting=[LightingEntry(spaceName="Z1", fixtureModel="LED", wattsPerUnit=4200.0, quantity=1, sampledAreaM2=1000.0, lpdBaseOverride=15.0)],
            envelope=EnvelopeConfig(mode="direct_input", direct=EnvelopeDirectInput(eevValue=0.20)),
        )
        prj_a = Project(rulesetId="eberse_2024", meta=BuildingMeta(projectName="AnonElFloor", ur=0.80, es=0.06), spaces=[SpaceItem(floor="1F", name="Off", areaM2=3018.4, zoneCode="B2_OFFICE")], scenarios=[scn_a], activeScenarioId=scn_a.id)
        ra = calculate_all_scenarios(prj_a).scenarios[0].result
        assert ra is not None
        self.assertAlmostEqual(ra.elFinal, 0.400, places=3)

        # Case B: Multi-zone EUI override + elevator EF=0.05 + renewable factor gamma=0.029 -> SCORE 92.9 (1+)
        scn_b = Scenario(
            name="MultiZonePV",
            hvac=HvacConfig(centralServedAreaM2=5207.0, chillers=[ChillerUnit(tag="C1", chillerType="水冷離心", capacityUsrt=322.1, cop=round(5.6 / 0.568, 4), copciOverride=5.6, htFactor=1.0, inputPowerKw=200.0, towerPowerKw=0.0)]),
            lighting=[LightingEntry(spaceName="All", fixtureModel="LED", wattsPerUnit=round(0.453 * 15.0 * 9568.22, 1), quantity=1, sampledAreaM2=9568.22, lpdBaseOverride=15.0)],
            envelope=EnvelopeConfig(mode="direct_input", direct=EnvelopeDirectInput(eevValue=0.50)),
            extras=ExtrasConfig(renewableBonusFactor=0.029),
        )
        prj_b = Project(
            rulesetId="eberse_2024",
            meta=BuildingMeta(projectName="AnonMultiZonePV", ur=1.0, beta1=0.494, cfe=0.90, es=0.05, elevatorEf=0.05),
            spaces=[
                SpaceItem(floor="1F", name="Z1", areaM2=2836.61, zoneCode="D2_LIBRARY", aeuiOverride=46.3, leuiOverride=27.7, eeuiOverride=18.5),
                SpaceItem(floor="2F", name="Z2", areaM2=6418.17, zoneCode="D3_SCHOOL", aeuiOverride=45.2, leuiOverride=39.0, eeuiOverride=26.0),
                SpaceItem(floor="3F", name="Z3", areaM2=313.44, zoneCode="D3_SCHOOL", aeuiOverride=23.0, leuiOverride=22.0, eeuiOverride=9.0),
            ],
            scenarios=[scn_b], activeScenarioId=scn_b.id,
        )
        rb = calculate_all_scenarios(prj_b).scenarios[0].result
        assert rb is not None
        self.assertAlmostEqual(rb.siStar, 0.498, delta=0.002)
        self.assertAlmostEqual(rb.score, 92.9, delta=0.1)
        self.assertEqual(rb.grade, "1+")
        self.assertAlmostEqual(rb.euiStar, 64.18, delta=0.05)
        # 2026 EEWH-BC RS3 = 0.68 * (92.9 - 50) = 29.17
        self.assertAlmostEqual(rb.rs3Bers2026, 29.17, delta=0.1)

    def test_golden_eewh_2023_rs42_all_categories_and_hybrid_jensen(self) -> None:
        """Anonymized golden regressions for EEWH-2023 BC/RS/GF RS42/Ren2 & hybrid cap behavior."""
        from eewh_bers.models import (
            BuildingMeta, ChillerUnit, FanUnit, HvacConfig, IndividualAcUnit,
            Project, PumpUnit, SavingTechSelection, Scenario, SpaceItem,
        )
        # Golden 1: Central plant EAC=0.57 -> BC 12.259, RS_DETACHED 5.0, RS_APARTMENT 4.0, GF Ren2 0.7181 (central x18 = 12.926)
        scn = Scenario(
            name="Eewh2023Central",
            hvac=HvacConfig(
                centralServedAreaM2=5207.0,
                chillers=[ChillerUnit(tag="C1", chillerType="水冷離心", capacityUsrt=322.1, cop=round(1484.3279 / 322.1, 4), copciOverride=round(1265.52 / 322.1, 4), htFactor=1.0, inputPowerKw=822.0, towerPowerKw=11.0)],
                fans=[FanUnit(tag="F1", systemType="AHU", motorPowerKw=99.0, baselinePowerKw=round(99.0 / 0.621, 3))],
                pumps=[PumpUnit(tag="P1", pumpRole="chilled", motorPowerKw=68.0, baselinePowerKw=round(68.0 / 1.254, 3))],
                savingTechs=[SavingTechSelection(code="T01", enabled=True, areaRatio=1.0, customAlpha=0.29)],
            ),
        )
        for cat, expected_rs42, expected_max in [
            ("BC", 12.259, 16.0),
            ("RS_DETACHED", 5.0, 5.0),
            ("RS_APARTMENT", 4.0, 4.0),
            ("GF", 12.926, 18.0),
        ]:
            prj = Project(
                assessmentMode="eac_only",
                rulesetId="eewh_2023_bc",
                meta=BuildingMeta(projectName="AnonEewh2023", eewhCategory=cat, designCoolingLoadKw=1000.0),
                spaces=[SpaceItem(floor="1F", name="Main", areaM2=5207.0, zoneCode="D3_SCHOOL")],
                scenarios=[scn.model_copy(deep=True)],
                activeScenarioId=scn.id,
            )
            r = calculate_all_scenarios(prj).scenarios[0].result
            assert r is not None
            self.assertAlmostEqual(r.eacFinal, 0.57, places=2)
            self.assertAlmostEqual(r.rs42ByEac, expected_rs42, places=3)
            self.assertAlmostEqual(r.rs42Max, expected_max, places=1)
            self.assertAlmostEqual(r.acsM2PerUsrt or 0.0, 16.17, delta=0.1)
            self.assertAlmostEqual(r.hscRatio or 0.0, 1.133, delta=0.01)
            self.assertTrue(r.hscPass)
            if cat == "GF":
                self.assertAlmostEqual(r.gfRen2 or 0.0, 0.7181, places=4)
                self.assertTrue(r.gfIsCentralDominant)

        # Golden 2: Hybrid central (EAC1~0.557) + individual (EAC2~0.479, saturates cap 16.0)
        scn_hyb = Scenario(
            name="EewhHybrid",
            hvac=HvacConfig(
                centralServedAreaM2=1987.1, inacFactor=1.2,
                chillers=[ChillerUnit(tag="C1", chillerType="水冷螺旋", capacityUsrt=79.9, cop=5.15, copciOverride=5.0, htFactor=1.1, inputPowerKw=54.6, towerPowerKw=5.595)],
                fans=[FanUnit(tag="F1", systemType="AHU", motorPowerKw=16.253, baselinePowerKw=38.5)],
                pumps=[PumpUnit(tag="P1", pumpRole="chilled", motorPowerKw=13.055, baselinePowerKw=11.91)],
                individualUnits=[IndividualAcUnit(tag="A1", capacityKw=40.0, cspf=5.8, efficiencyTier=1, servedAreaM2=432.1033)],
                savingTechs=[SavingTechSelection(code="T01", enabled=True, areaRatio=1.0, customAlpha=0.28)],
            ),
        )
        # 2a. 3-decimal BERS precision: strict Jensen concavity holds (13.496 < 13.698)
        prj_h3 = Project(
            assessmentMode="eac_only", rulesetId="eberse_2024",
            meta=BuildingMeta(projectName="AnonEewhHybrid3dp", eewhCategory="BC"),
            spaces=[SpaceItem(floor="1F", name="Main", areaM2=2419.2, zoneCode="B2_OFFICE")],
            scenarios=[scn_hyb], activeScenarioId=scn_hyb.id,
        )
        rh3 = calculate_all_scenarios(prj_h3).scenarios[0].result
        assert rh3 is not None
        self.assertAlmostEqual(rh3.rs42Individual or 0.0, 16.0, places=3)
        self.assertLess(rh3.rs42Weighted, rh3.rs42ByEac)

        # 2b. 2-decimal EEWH-2023 official rounding: 0.5457 -> 0.55 flips weighted (13.365) > by-EAC (13.325)
        prj_h2 = prj_h3.model_copy(deep=True)
        prj_h2.rulesetId = "eewh_2023_bc"
        rh2 = calculate_all_scenarios(prj_h2).scenarios[0].result
        assert rh2 is not None
        self.assertAlmostEqual(rh2.eacFinal, 0.55, places=2)
        self.assertAlmostEqual(rh2.rs42ByEac, 13.325, places=3)
        self.assertAlmostEqual(rh2.rs42Weighted, 13.365, places=3)

    def test_official_word_templates_and_custom_master_injection(self) -> None:
        """Verify TABC E-BERSe A-1..G-1 docx, HVAC Appendix docx, and custom blank master injection."""
        from docx import Document

        prj = calculate_all_scenarios(create_demo_project())
        res = prj.scenarios[1].result
        assert res is not None

        # 1. TABC E-BERSe Application Word (A-1 ~ G-1)
        app_bytes = build_docx_bytes(prj, prj.scenarios[1].id, template_profile="ebers_application_official")
        doc = Document(BytesIO(app_bytes))
        full_text = "\n".join([p.text for p in doc.paragraphs] + [c.text for t in doc.tables for r in t.rows for c in r.cells])
        for marker in ("A-1", "B-1", "C-1", "D-1", "E-1", "F-1", "G-1", "財團法人台灣建築中心", "■", f"{res.grade}級"):
            self.assertIn(marker, full_text)
        self.assertNotIn("{{", full_text)

        # 2. Official HVAC Appendix Word (Chapters 1 ~ 5)
        hvac_bytes = build_docx_bytes(prj, prj.scenarios[1].id, template_profile="hvac_appendix_official")
        doc2 = Document(BytesIO(hvac_bytes))
        full_text2 = "\n".join([p.text for p in doc2.paragraphs] + [c.text for t in doc2.tables for r in t.rows for c in r.cells])
        for marker in ("1. 空調設備規格表", "2. 中央空調與個別空調系統節能計算表", "3. 表 2-4.8", "4. 空調節能技術優惠計算申請表", "RS42"):
            self.assertIn(marker, full_text2)

        # 3. Custom blank master template in-place injection (.docx & .xlsx)
        with tempfile.TemporaryDirectory() as tmp:
            tpl_docx = Path(tmp) / "blank.docx"
            d = Document()
            d.add_paragraph("案件：{{projectName}}｜等級：{{gradeLabel}}｜EAC={{eacFinal}}｜RS42={{rs42ByEac}}")
            d.save(tpl_docx)
            out_docx = build_docx_bytes(prj, prj.scenarios[1].id, custom_template_path=str(tpl_docx))
            d_out = Document(BytesIO(out_docx))
            txt = d_out.paragraphs[0].text
            self.assertIn(prj.meta.projectName, txt)
            self.assertIn(res.gradeLabel, txt)
            self.assertNotIn("{{", txt)

            tpl_xlsx = Path(tmp) / "blank.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws["A1"] = "{{projectName}}"
            ws["B1"] = "{{score}}"
            wb.save(tpl_xlsx)
            out_xlsx = build_excel_bytes(prj, prj.scenarios[1].id, custom_template_path=str(tpl_xlsx))
            wb_out = openpyxl.load_workbook(BytesIO(out_xlsx))
            self.assertEqual(wb_out.active["A1"].value, prj.meta.projectName)
            self.assertEqual(wb_out.active["B1"].value, f"{res.score:.1f}")
            wb_out.close()

    def test_official_style_fidelity_bw_and_biaukai(self) -> None:
        """Verify official Word & Excel templates use 標楷體/Times New Roman & zero studio green fills."""
        import zipfile

        prj = calculate_all_scenarios(create_demo_project())
        scn_id = prj.scenarios[1].id

        # 1. Programmatic official HVAC appendix Word: pure B&W (0 <w:shd>), 標楷體 + Times New Roman, 20mm margins
        raw_app = build_docx_bytes(prj, scn_id, template_profile="hvac_appendix_official")
        with zipfile.ZipFile(BytesIO(raw_app)) as zf:
            xml = zf.read("word/document.xml").decode("utf-8")
        self.assertNotIn("<w:shd", xml)
        self.assertNotIn("047857", xml)
        self.assertIn('w:eastAsia="標楷體"', xml)
        self.assertIn('w:ascii="Times New Roman"', xml)
        self.assertIn('w:top="1134"', xml)

        # 2. True In-Place TABC Application Word: preserves official 標楷體 and zero studio green
        raw_tabc = build_docx_bytes(prj, scn_id, template_profile="ebers_application_official")
        with zipfile.ZipFile(BytesIO(raw_tabc)) as zf:
            xml_tabc = zf.read("word/document.xml").decode("utf-8")
        self.assertNotIn("047857", xml_tabc)
        self.assertIn("標楷體", xml_tabc)

        # 3. Programmatic E-BERSe 3-sheet Excel: 0 solid colored fills, 標楷體, pure black borders
        raw_eb = build_excel_bytes(prj, scn_id, template_profile="ebers_official")
        with zipfile.ZipFile(BytesIO(raw_eb)) as zf:
            styles = zf.read("xl/styles.xml").decode("utf-8")
        self.assertNotIn("047857", styles)
        self.assertNotIn('patternType="solid"', styles)
        self.assertIn('val="標楷體"', styles)
        self.assertIn('rgb="FF000000"', styles)

    def test_official_masters_zero_pii_and_valid(self) -> None:
        """Strictly verify all bundled official blank masters contain ZERO client PII, ZERO photos, and valid OOXML."""
        import zipfile
        from docx import Document
        import openpyxl
        from eewh_bers.report.official_templates import MASTERS_DIR

        banned = [
            "田尾", "彰化", "騏鋐", "陳緯中", "嶺東路", "04-2382", "23825123", "23825161",
            "wesley.chen", "007714", "台體", "長啓", "體育運動大學", "嘉義", "鹿谷",
            "科博館", "陳匯中", "1108田尾", "公所路201號",
            "川騰", "百齡段", "喬水", "009153", "B14854", "友座", "碧湖段",
        ]
        expected = [
            "eewh_2023_v313_master.xlsx",
            "eewh_2019_v3_master.xlsx",
            "tabc_eberse_2024_master.docx",
            "eewh_bc_2023_master.docx",
            "eewh_bc_2019_master.docx",
            "eewh_hvac_plan_master.docx",
        ]
        for fname in expected:
            p = MASTERS_DIR / fname
            self.assertTrue(p.exists(), f"Missing official master: {fname}")
            self.assertLess(p.stat().st_size, 300 * 1024, f"Master too large (check media): {fname}")
            with zipfile.ZipFile(p, "r") as zf:
                media = [n for n in zf.namelist() if "/media/" in n]
                self.assertEqual(media, [], f"Embedded media found in {fname}: {media}")
                for member in zf.namelist():
                    if member.endswith((".xml", ".rels")):
                        txt = zf.read(member).decode("utf-8", errors="ignore")
                        for term in banned:
                            self.assertNotIn(term, txt, f"PII '{term}' leaked in {fname}::{member}")
            if fname.endswith(".xlsx"):
                wb = openpyxl.load_workbook(p, data_only=False)
                self.assertGreaterEqual(len(wb.sheetnames), 13)
                wb.close()
            else:
                doc = Document(str(p))
                self.assertGreaterEqual(len(doc.tables), 4)

    def test_inplace_official_master_filling_eewh_and_tabc(self) -> None:
        """Verify True In-Place Official Master Filling for EEWH 2023 (14-sheet), EEWH 2019 (13-sheet), and TABC Word (38 tables)."""
        from docx import Document
        import openpyxl

        # 1. EEWH 2023 v3.13 (14 sheets) + live formulas preserved
        prj = calculate_all_scenarios(create_demo_project())
        scn = prj.scenarios[1]
        res = scn.result
        assert res is not None
        raw_2023 = build_excel_bytes(prj, scn.id, template_profile="eewh_2023_official")
        wb23 = openpyxl.load_workbook(BytesIO(raw_2023), data_only=False)
        self.assertEqual(len(wb23.sheetnames), 14)
        self.assertTrue(str(wb23["EAC評估表有簽證表版"]["N33"].value).startswith("="))
        self.assertTrue(str(wb23["EAC評估表有簽證表版"]["N37"].value).startswith("="))
        self.assertIn("MIN(16", str(wb23["系統得分(BC版)"]["G4"].value))
        self.assertTrue(str(wb23["2.4.01 P空調系統資料"]["H3"].value).startswith("="))
        self.assertGreater(float(wb23["EAC評估表有簽證表版"]["O3"].value), 0)
        wb23.close()

        # 2. EEWH 2019 V3 (13 sheets) + live formulas preserved
        prj19 = prj.model_copy(deep=True)
        prj19.rulesetId = "eewh_2019_bc"
        prj19 = calculate_all_scenarios(prj19)
        raw_2019 = build_excel_bytes(prj19, prj19.scenarios[1].id, template_profile="eewh_2023_official")
        wb19 = openpyxl.load_workbook(BytesIO(raw_2019), data_only=False)
        self.assertEqual(len(wb19.sheetnames), 13)
        self.assertTrue(str(wb19["EAC評估表有簽證表版"]["N33"].value).startswith("="))
        self.assertTrue(str(wb19["2.1 空調設備表主機"]["S4"].value).startswith("="))
        wb19.close()

        # 3. TABC E-BERSe 2024 Word (14 official tables: Cover, A-1 21-col, B-1, C-1, D-1, E-1, F-1 legal forms)
        raw_docx = build_docx_bytes(prj, scn.id, template_profile="ebers_application_official")
        doc = Document(BytesIO(raw_docx))
        self.assertEqual(len(doc.tables), 14)
        self.assertEqual(len(doc.tables[1].columns), 21)
        self.assertEqual(doc.tables[1].rows[10].cells[2].text.strip(), prj.meta.projectName)
        self.assertEqual(doc.tables[4].rows[9].cells[1].text.strip(), f"{res.eacFinal:.3f}")
        self.assertEqual(doc.tables[4].rows[18].cells[6].text.strip(), f"{res.score:.2f}")
        # Verify D-1 has exactly ONE ■ matching res.grade
        d1_marks = [doc.tables[7].rows[r].cells[0].text.strip() for r in range(1, 9)]
        self.assertEqual(d1_marks.count("■"), 1)
        # Verify zero unreplaced {{...}} placeholders anywhere in tables
        all_tbl_txt = "\n".join(c.text for t in doc.tables for row in t.rows for c in row.cells)
        self.assertNotIn("{{", all_tbl_txt)

        # 4. EEWH-BC 2023 & 2019 Official Word (35 tables, 九大指標 + EAC加權表 + D-1)
        for p_obj in (prj, prj19):
            s_obj = p_obj.scenarios[1]
            r_obj = s_obj.result
            assert r_obj is not None
            bc_bytes = build_docx_bytes(p_obj, s_obj.id, template_profile="eewh_bc_application_official")
            doc_bc = Document(BytesIO(bc_bytes))
            self.assertEqual(len(doc_bc.tables), 35)
            self.assertEqual(doc_bc.tables[6].rows[5].cells[4].text.strip(), f"{r_obj.eacFinal:.3f}")
            self.assertEqual(doc_bc.tables[8].rows[4].cells[4].text.strip(), f"{r_obj.eacFinal:.3f}")
            bc_txt = "\n".join(c.text for t in doc_bc.tables for row in t.rows for c in row.cells)
            self.assertNotIn("{{", bc_txt)

        # 5. EEWH 空調系統節能計算書 (空調計畫書原版母版)
        plan_bytes = build_docx_bytes(prj, scn.id, template_profile="eewh_hvac_plan_official")
        doc_plan = Document(BytesIO(plan_bytes))
        self.assertGreaterEqual(len(doc_plan.tables), 7)
        self.assertEqual(doc_plan.tables[0].rows[1].cells[1].text.strip(), prj.meta.projectName)
        self.assertIn(f"{res.eacFinal:.3f}", doc_plan.tables[2].rows[21].cells[1].text)
        plan_txt = "\n".join(c.text for t in doc_plan.tables for row in t.rows for c in row.cells)
        self.assertNotIn("{{", plan_txt)

    def test_saving_tech_evidence_images_and_appendix_photos_in_docx(self) -> None:
        """Verify Table 2-4.8 evidence images, control specs, and appendix photos embed cleanly into Word."""
        import base64
        import zipfile
        from docx import Document
        from eewh_bers.models import EvidenceImage

        # Tiny valid 1x1 PNG
        png_1x1 = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII="
        )
        data_url = "data:image/png;base64," + base64.b64encode(png_1x1).decode("ascii")

        prj = calculate_all_scenarios(create_demo_project())
        scn = prj.scenarios[1]
        scn.hvac.savingTechs[0].enabled = True
        scn.hvac.savingTechs[0].controlSpecNote = "測試控制規範：變頻 PID 壓差控制。"
        scn.hvac.savingTechs[0].evidenceImages = [EvidenceImage(name="vav.png", caption="VAV 系統簡圖", dataUrl=data_url)]
        prj.appendixPhotos = [EvidenceImage(name="chiller_plate.png", caption="冰水主機銘牌照片", dataUrl=data_url)]

        raw = build_docx_bytes(prj, scn.id, template_profile="eewh_hvac_plan_official")
        with zipfile.ZipFile(BytesIO(raw)) as zf:
            media = [n for n in zf.namelist() if n.startswith("word/media/")]
        self.assertGreaterEqual(len(media), 1)
        doc = Document(BytesIO(raw))
        full_txt = "\n".join([p.text for p in doc.paragraphs] + [c.text for t in doc.tables for r in t.rows for c in r.cells])
        self.assertIn("測試控制規範：變頻 PID 壓差控制。", full_txt)
        self.assertIn("VAV 系統簡圖", full_txt)
        self.assertIn("冰水主機銘牌照片", full_txt)

    def test_review_mode_drawing_reader_and_hsc_chapter6(self) -> None:
        """Verify Review Mode audit + Excel export, offline DXF drawing reader, and HSC Chapter 6 tables."""
        import openpyxl
        from docx import Document
        from eewh_bers.io.drawing_import import inspect_drawing_bytes
        from eewh_bers.models import AuditClaim, HourlyLoadConfig, HourlyLoadRow
        from eewh_bers.review import export_review_opinion_xlsx, run_review_audit

        prj = calculate_all_scenarios(create_demo_project())
        scn = prj.scenarios[1]
        res = scn.result
        assert res is not None

        # 1. Review Mode audit catches intentional mismatch & exports valid B&W Excel
        claim = AuditClaim(claimedEac=round(res.eacFinal - 0.15, 3), claimedGrade="7", reviewerName="測試委員", customFindings=["請補附水泵曲線圖"])
        audit = run_review_audit(prj, scn.id, claim)
        self.assertGreaterEqual(audit["errorCount"], 2)
        xl_bytes = export_review_opinion_xlsx(prj, scn.id, claim)
        wb = openpyxl.load_workbook(BytesIO(xl_bytes))
        self.assertIn("審查意見表", wb.sheetnames)
        wb.close()

        # 2. Offline DXF parser extracts Chiller, AHU, VRF, Pump, Lighting cleanly
        sample_dxf = "\n".join([
            "0", "SECTION", "2", "ENTITIES",
            "0", "TEXT", "8", "HVAC", "1", "CH-1 水冷離心冰水主機 120 USRT COP=6.1 70 kW 2台",
            "0", "TEXT", "8", "HVAC", "1", "AHU-1 空調箱 240 CMM 420 Pa 3.7 kW 1台",
            "0", "TEXT", "8", "HVAC", "1", "OU-1 VRF 45 kW CSPF=5.8 320 m2",
            "0", "TEXT", "8", "LIGHT", "1", "LED平板燈 22 W 40盞",
            "0", "ENDSEC", "0", "EOF",
        ]).encode("utf-8")
        drw = inspect_drawing_bytes(sample_dxf, "sample_hvac.dxf")
        targets = {c["target"] for c in drw["candidates"]}
        self.assertTrue({"chillers", "fans", "vrf", "lighting"}.issubset(targets))

        # 3. HSC Chapter 6 tables in HVAC Plan Word
        scn.hvac.hourlyLoad = HourlyLoadConfig(
            enabled=True,
            peakHourLabel="7月 14:00",
            peakLoadKw=310.5,
            hourlyRows=[HourlyLoadRow(hourLabel="7月 14:00", sensibleKw=245.0, latentKw=65.5, totalKw=310.5)],
            notes="經逐時負荷計算，尖峰負荷 310.5 kW。",
        )
        raw_plan = build_docx_bytes(prj, scn.id, template_profile="eewh_hvac_plan_official")
        doc = Document(BytesIO(raw_plan))
        txt = "\n".join([p.text for p in doc.paragraphs] + [c.text for t in doc.tables for r in t.rows for c in r.cells])
        self.assertIn("查核表 1", txt)
        self.assertIn("7月 14:00", txt)
        self.assertIn("310.50", txt)

    def test_golden_eewh_2019_v3_bc_rs_gf_exact(self) -> None:
        """Anonymized golden regression locking EEWH-2019 (3rd ed., 2nd printing) V3 BC/RS/GF exact values."""
        from eewh_bers.models import (
            BuildingMeta, ChillerUnit, FanUnit, HvacConfig, IndividualAcUnit,
            Project, PumpUnit, SavingTechSelection, Scenario, SpaceItem,
        )
        # Reproduces official 2019 V3 hybrid case: central=3295 (EAC1=0.69), individual=2500 (EAC2=0.75) -> EAC=0.72
        # Individual breakdown: 1~4 tier with weighted credit -> 0.7375 on 2000m2 + tier 5 (0.80) on 500m2 -> 0.75
        scn = Scenario(
            name="Eewh2019V3",
            hvac=HvacConfig(
                centralServedAreaM2=3295.0,
                chillers=[ChillerUnit(tag="C1", chillerType="水冷離心", capacityUsrt=2600.0, cop=round(15978.0 / 2600.0, 5), copciOverride=round(15140.0 / 2600.0, 5), htFactor=1.012, inputPowerKw=1496.0, towerPowerKw=88.0)],
                fans=[FanUnit(tag="F1", systemType="AHU", motorPowerKw=176.53, baselinePowerKw=round(176.53 / 0.698, 3))],
                pumps=[PumpUnit(tag="P1", pumpRole="chilled", motorPowerKw=340.0, baselinePowerKw=round(340.0 / 0.878, 3))],
                individualUnits=[
                    IndividualAcUnit(tag="A1", capacityKw=10.0, cspf=5.5, efficiencyTier=1, servedAreaM2=500.0),
                    IndividualAcUnit(tag="A2", capacityKw=10.0, cspf=5.0, efficiencyTier=2, servedAreaM2=500.0),
                    IndividualAcUnit(tag="A3", capacityKw=10.0, cspf=4.5, efficiencyTier=3, servedAreaM2=500.0),
                    IndividualAcUnit(tag="A4", capacityKw=10.0, cspf=4.0, efficiencyTier=4, servedAreaM2=500.0),
                    IndividualAcUnit(tag="A5", capacityKw=10.0, cspf=3.5, efficiencyTier=5, servedAreaM2=500.0),
                ],
                savingTechs=[SavingTechSelection(code="T01", enabled=True, areaRatio=1.0, customAlpha=0.22)],
            ),
        )
        for cat, exp_rs42, exp_max in [("BC", 4.264, 16.0), ("RS_DETACHED", 2.500, 6.0), ("GF", 8.417, 18.0)]:
            prj = Project(
                assessmentMode="eac_only", rulesetId="eewh_2019_bc",
                meta=BuildingMeta(projectName="AnonEewh2019V3", eewhCategory=cat),
                spaces=[SpaceItem(floor="1F", name="Main", areaM2=5795.0, zoneCode="B2_OFFICE")],
                scenarios=[scn.model_copy(deep=True)], activeScenarioId=scn.id,
            )
            r = calculate_all_scenarios(prj).scenarios[0].result
            assert r is not None
            self.assertAlmostEqual(r.eacCentral or 0.0, 0.69, places=2)
            self.assertAlmostEqual(r.eacIndividual or 0.0, 0.75, places=2)
            self.assertAlmostEqual(r.eacFinal, 0.72, places=2)
            self.assertAlmostEqual(r.rs42ByEac, exp_rs42, places=3)
            self.assertAlmostEqual(r.rs42Max, exp_max, places=1)
            if cat == "GF":
                self.assertAlmostEqual(r.gfRen2 or 0.0, 0.4676, places=4)

    def test_golden_vrf_pipe_loss_table_exact(self) -> None:
        """Anonymized golden regression locking VRF 管損表 (Leq = Lh + Lv + 0.5*(bends+branches) & catalog override)."""
        from eewh_bers.models import BuildingMeta, HvacConfig, Project, Scenario, SpaceItem, VrfSystem

        scn = Scenario(
            name="VrfPipeLossGolden",
            hvac=HvacConfig(
                vrfSystems=[
                    VrfSystem(tag="OU-1", outdoorCapacityKw=22.4, indoorTotalCapacityKw=24.9, cspf=6.09, cspfBaseOverride=4.62, horizontalPipeM=21.02, verticalPipeM=3.0, bendCount=5, branchCount=3, pipeLossOverride=0.975, servedAreaM2=200.0),
                    VrfSystem(tag="OU-2", outdoorCapacityKw=22.4, indoorTotalCapacityKw=24.9, cspf=6.09, cspfBaseOverride=4.62, horizontalPipeM=61.35, verticalPipeM=3.0, bendCount=4, branchCount=3, pipeLossOverride=0.935, servedAreaM2=200.0),
                    VrfSystem(tag="OU-3", outdoorCapacityKw=54.4, indoorTotalCapacityKw=54.8, cspf=6.09, cspfBaseOverride=4.62, horizontalPipeM=53.8, verticalPipeM=1.5, bendCount=12, branchCount=10, pipeLossOverride=0.940, servedAreaM2=500.0),
                    VrfSystem(tag="OU-4", outdoorCapacityKw=44.8, indoorTotalCapacityKw=48.2, cspf=6.09, cspfBaseOverride=4.62, horizontalPipeM=48.4, verticalPipeM=1.5, bendCount=5, branchCount=7, pipeLossOverride=0.949, servedAreaM2=400.0),
                ]
            ),
        )
        prj = Project(
            assessmentMode="eac_only", rulesetId="eberse_2024",
            meta=BuildingMeta(projectName="AnonVrfPipeLoss"),
            spaces=[SpaceItem(floor="1F", name="Hall", areaM2=1300.0, zoneCode="D1_GYM")],
            scenarios=[scn], activeScenarioId=scn.id,
        )
        calc = calculate_all_scenarios(prj)
        res = calc.scenarios[0].result
        assert res is not None
        prov_map = {p.metric: p.substituted for p in res.provenance}
        self.assertIn("L相當=28.02m", prov_map["vrf_OU-1"])
        self.assertIn("實際CSPF=5.938", prov_map["vrf_OU-1"])
        self.assertIn("L相當=67.85m", prov_map["vrf_OU-2"])
        self.assertIn("實際CSPF=5.694", prov_map["vrf_OU-2"])
        self.assertIn("L相當=66.3m", prov_map["vrf_OU-3"])
        self.assertIn("實際CSPF=5.725", prov_map["vrf_OU-3"])
        self.assertIn("L相當=55.9m", prov_map["vrf_OU-4"])
        self.assertIn("實際CSPF=5.779", prov_map["vrf_OU-4"])

    def test_reviewer_8_regulatory_upgrades(self) -> None:
        """Verify all 8 reviewer regulatory fixes: PFci/PPci backend lock, PD table, 2019/2023 Table 2-4.8, α3~α5 90%/80%, BEMS 60%, <=50RT EAC=1-EE, per-chiller area."""
        from eewh_bers.models import (
            BuildingMeta, ChillerUnit, FanUnit, HvacConfig, Project, PumpUnit,
            SavingTechSelection, Scenario, SpaceItem,
        )

        # 1 & 2. PFci (eq. 2-4.13b & 2-4.14 + PD) & PPci (eq. 2-4.13a) strictly backend-computed (ignores user baselinePowerKw)
        scn = Scenario(
            name="StandardPFciPPci",
            hvac=HvacConfig(
                chillers=[ChillerUnit(tag="CH-1", chillerType="水冷離心", capacityUsrt=100.0, cop=6.0, inputPowerKw=58.6, towerPowerKw=3.7, servedAreaM2=1500.0)],
                fans=[
                    FanUnit(tag="AHU-1", systemType="AHU", fanSubType="ahu", airflowCmm=180.0, motorPowerKw=6.0, fmeEfficiency=0.865, pdItems=["PD_RET", "PD_MERV9"], baselinePowerKw=999.0),
                    FanUnit(tag="FCU-1", systemType="FCU", fanSubType="fcu_concealed", airflowCmm=60.0, motorPowerKw=0.6, fmeEfficiency=1.0, baselinePowerKw=999.0),
                ],
                pumps=[
                    PumpUnit(tag="CHP-1", pumpRole="chilled", flowLpm=500.0, headM=20.0, motorPowerKw=5.0, baselinePowerKw=999.0),
                    PumpUnit(tag="CWP-1", pumpRole="condenser", flowLpm=600.0, headM=18.0, motorPowerKw=4.5, baselinePowerKw=999.0),
                ],
                savingTechs=[
                    # 3 & 5. α3 (0.03 AHU) + α4 (0.03 AHU) + α5_DAY_FCU (0.03 North) -> 3 items => 80% discount
                    SavingTechSelection(code="A3_NO_BYPASS", enabled=True, areaRatio=1.0, systemKind="ahu"),
                    SavingTechSelection(code="A4", enabled=True, areaRatio=1.0, systemKind="ahu"),
                    SavingTechSelection(code="A5_DAY_FCU", enabled=True, areaRatio=1.0, systemKind="fcu"),
                    # 6. BEMS A-class (0.10) heat-source-only => 60% = 0.06
                    SavingTechSelection(code="A8_A", enabled=True, areaRatio=1.0, bemsHeatSourceOnly=True),
                ],
            ),
        )
        prj_2023 = Project(
            assessmentMode="eac_only", rulesetId="eewh_2023_bc",
            meta=BuildingMeta(projectName="Test2023", city="台北市"),
            spaces=[SpaceItem(floor="1F", name="Main", areaM2=1500.0, zoneCode="B2_OFFICE")],
            scenarios=[scn], activeScenarioId=scn.id,
        )
        res23 = calculate_all_scenarios(prj_2023).scenarios[0].result
        assert res23 is not None
        # Expected Rm (2023): (0.03 + 0.03 + 0.03) * 0.80 + 0.10 * 0.60 = 0.072 + 0.06 = 0.132
        self.assertAlmostEqual(res23.eacRmCredit, 0.132, places=3)
        # Expected PFci: AHU SAi=3000 L/s, PD=250Pa -> PWi=3000*0.0021 + 250*3000/650000 = 7.4538, PFci=7.4538/0.865=8.617; FCU SAi=1000 -> 0.841; total=9.458 -> ratio=6.6/9.458=0.698
        self.assertAlmostEqual(res23.eacFanRatio or 0.0, 0.698, delta=0.005)
        # Expected PPci: 100RT=351.6kW -> SWci=13.3256 -> PPci_c=9.301; SWhi=15.0133 -> PPci_h=5.585; sum=14.886 -> ratio=9.5/14.886=0.638
        self.assertAlmostEqual(res23.eacPumpRatio or 0.0, 0.638, delta=0.005)
        # 8. Per-chiller servedAreaM2 -> Acs = 1500 / 100 = 15.0
        self.assertAlmostEqual(res23.acsM2PerUsrt or 0.0, 15.0, places=2)
        # 6. B/A BEMS Cx reminder diagnostic present
        self.assertTrue(any("Cx" in d.message for d in res23.diagnostics))

        # 3. Same project switched to EEWH 2019 (Table 2-4.10): A3=0.05, A4=0.04, A5_DAY_FCU=0.03 -> (0.12)*0.80 + 0.06 = 0.156
        prj_2019 = prj_2023.model_copy(deep=True)
        prj_2019.rulesetId = "eewh_2019_bc"
        res19 = calculate_all_scenarios(prj_2019).scenarios[0].result
        assert res19 is not None
        self.assertAlmostEqual(res19.eacRmCredit, 0.156, places=3)

        # 7. <= 50 USRT central system uses eq. (2-4.15): EAC = 1.0 - EE
        scn_small = Scenario(
            name="Small40RT",
            hvac=HvacConfig(
                smallCentralMode="auto",
                smallCentralEe=0.25,
                chillers=[ChillerUnit(tag="CH-S", chillerType="水冷螺旋", capacityUsrt=40.0, cop=5.2, inputPowerKw=27.0, servedAreaM2=600.0)],
            ),
        )
        prj_small = Project(
            assessmentMode="eac_only", rulesetId="eewh_2023_bc",
            meta=BuildingMeta(projectName="Small50RT"),
            spaces=[SpaceItem(floor="1F", name="Main", areaM2=600.0, zoneCode="B2_OFFICE")],
            scenarios=[scn_small], activeScenarioId=scn_small.id,
        )
        res_sm = calculate_all_scenarios(prj_small).scenarios[0].result
        assert res_sm is not None
        self.assertAlmostEqual(res_sm.eacCentral or 0.0, 0.75, places=2)
        self.assertTrue(any("2-4.15" in d.message for d in res_sm.diagnostics))


if __name__ == "__main__":
    unittest.main()
