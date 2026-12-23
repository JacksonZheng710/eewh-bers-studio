"""Comprehensive regression suite for the integrated 47-method EEWH-BERS Suite + EAC legal upgrades."""

from __future__ import annotations

import base64
import io
import re
import unittest
import zipfile
from pathlib import Path

from docx import Document
from fastapi.testclient import TestClient

from eewh_bers.api import app
from eewh_bers.calc.bers import calculate_all_scenarios
from eewh_bers.models import (
    BuildingMeta,
    ChillerUnit,
    FanUnit,
    HvacConfig,
    Project,
    PumpUnit,
    SavingTechSelection,
    Scenario,
    SpaceItem,
)
from eewh_bers.suite import methods as M
from eewh_bers.suite.gui import docs, official
from eewh_bers.suite.version import AI_URL, REPORT_URL


def _fill_sample(m) -> dict:
    """Populate minimal valid values for any registered method so compute & export run end-to-end."""
    v = M.defaults(m.fields)
    for f in m.fields:
        if f.kind == "header":
            continue
        if f.kind == "float" and not v.get(f.key):
            if f.key in ("af", "afu", "ac_area", "c_area", "area"):
                v[f.key] = 2000.0
            elif f.key in ("eev",):
                v[f.key] = 0.35
            elif f.key in ("eac",):
                v[f.key] = 0.65
            elif f.key in ("el",):
                v[f.key] = 0.60
            elif not f.optional:
                v[f.key] = 10.0
        elif f.kind == "int" and not v.get(f.key):
            v[f.key] = 1
    return v


class SuiteIntegrationTests(unittest.TestCase):
    def test_zero_qt_and_zero_hardcoded_apps_script(self) -> None:
        """Verify vendored suite has ZERO PySide6/PyQt imports, keeps lab AI_URL + cert, and clears Apps Script."""
        suite_root = Path(__file__).resolve().parents[1] / "eewh_bers" / "suite"
        for py in suite_root.rglob("*.py"):
            txt = py.read_text(encoding="utf-8")
            self.assertIsNone(
                re.search(r"\b(import|from)\s+(PySide6|PyQt)", txt),
                f"Forbidden Qt import in {py}",
            )
            self.assertNotIn("script.google.com", txt, f"Hardcoded Apps Script URL found in {py}")
        self.assertEqual(REPORT_URL, "")
        self.assertEqual(AI_URL, "https://140.128.84.103")
        self.assertTrue((suite_root / "data" / "ai_root.crt").is_file())

    def test_all_30_official_templates_present_and_valid_ooxml(self) -> None:
        tdir = official.template_dir()
        docx_files = sorted(tdir.glob("*.docx"))
        self.assertGreaterEqual(len(docx_files), 30)
        for p in docx_files:
            with zipfile.ZipFile(p) as zf:
                self.assertIn("word/document.xml", zf.namelist(), f"Invalid docx: {p.name}")

    def test_suite_api_all_47_methods_and_exports(self) -> None:
        client = TestClient(app)
        resp = client.get("/suite/methods")
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertEqual(len(payload["methods"]), 47)
        self.assertGreaterEqual(len(payload["editionTabs"]), 9)
        self.assertGreaterEqual(len(payload["typoNotes"]), 18)

        # Verify sources endpoint works on every single one of the 47 methods
        for m in payload["methods"]:
            sr = client.get("/suite/sources", params={"mid": m["mid"]})
            self.assertEqual(sr.status_code, 200, m["mid"])

        # Verify compute + Word export + Excel export + review Excel export on key editions
        key_targets = [
            "2024 BERS 建築能效評估手冊|非住宅|BERSn 新建建築能效評估",
            "2024 BERS 建築能效評估手冊|既有建築|E-BERSe 既有建築能效專家評估系統",
            "2024 BERS 建築能效評估手冊|既有建築|BERSe 既有建築能效評估（電費單）",
            "2024 BERS 建築能效評估手冊|住宅|R-BERSn 新建住宅能效評估",
            "2026 EEWH 綠建築評估手冊|BC 基本型|建築能效指標（RS3）",
            "2019 EEWH 綠建築評估手冊|RN 舊建築改善類|減碳效益評估法",
        ]
        m_map = {m.mid: m for m in M.REGISTRY}
        exported = 0
        for mid in key_targets:
            m = m_map.get(mid)
            if not m:
                # Fallback fuzzy match by prefix
                m = next((x for x in M.REGISTRY if mid.split("|")[0][:6] in x.edition and mid.split("|")[2][:6] in x.name), None)
            if not m:
                continue
            vals = _fill_sample(m)
            cr = client.post("/suite/compute", json={"mid": m.mid, "values": vals})
            self.assertEqual(cr.status_code, 200, m.mid)
            cj = cr.json()
            if cj.get("ok") and cj.get("templateKey"):
                dr = client.post(
                    "/suite/export-docx",
                    json={"mid": m.mid, "values": vals, "projectInfo": {"案名": "自動化測試案", "申請人": "測試單位"}},
                )
                self.assertEqual(dr.status_code, 200, (m.mid, dr.text))
                self.assertGreater(len(dr.content), 15000)
                with zipfile.ZipFile(io.BytesIO(dr.content)) as zf:
                    xml = zf.read("word/document.xml").decode("utf-8")
                    self.assertNotIn("除數不可為零", xml)
                    self.assertIn("標楷體", xml)
                exported += 1
        self.assertGreaterEqual(exported, 2)

        # Verify Excel book + review Excel + assessment Word parse
        any_m = M.REGISTRY[0]
        xr = client.post("/suite/export-xlsx", json={"mid": any_m.mid, "values": _fill_sample(any_m), "projectInfo": {"案名": "測試"}})
        self.assertEqual(xr.status_code, 200)
        self.assertGreater(len(xr.content), 5000)

        rr = client.post(
            "/suite/export-review-xlsx",
            json={"mid": any_m.mid, "values": _fill_sample(any_m), "declared": {"SCORE": "85"}, "projectInfo": {"案名": "測試"}},
        )
        self.assertEqual(rr.status_code, 200)
        self.assertGreater(len(rr.content), 4000)

        # Create a minimal Word document simulating an applicant's E-BERSe report and parse via /suite/assessment/parse
        doc = Document()
        doc.add_paragraph("既有建築能效專家評估系統 E-BERSe 2024 年版評定書")
        doc.add_paragraph("案名：測試行政大樓")
        doc.add_paragraph("EEV = 0.20，EAC = 0.65，EL = 0.58，SCORE = 82.5，能效等級：第1級")
        buf = io.BytesIO()
        doc.save(buf)
        ar = client.post(
            "/suite/assessment/parse",
            json={"filename": "applicant_report.docx", "contentBase64": base64.b64encode(buf.getvalue()).decode("ascii")},
        )
        self.assertEqual(ar.status_code, 200, ar.text)
        aj = ar.json()
        self.assertTrue(aj["hasText"])

    def test_eac_legal_upgrades_backup_bw_sa11_motor_eff_and_rmax040(self) -> None:
        """Verify backup chillers, BW penalty (TOR>=0.5), SA11 correction, Table 7 FMe, R<=0.40 (2024) vs 0.30 (2019/2023), and exist heatRej/opStatus."""
        scn = Scenario(
            name="LegalUpgrades",
            hvac=HvacConfig(
                bwTorRatio=0.65,
                bwHorRatio=0.10,
                bwFloors=2,
                chillers=[
                    ChillerUnit(
                        tag="CH-1", chillerType="水冷離心", capacityUsrt=100.0, cop=6.0,
                        inputPowerKw=58.6, towerPowerKw=3.7, units=3, backupUnits=1,
                        heatRejFactor=0.9, servedAreaM2=2500.0,
                    ),
                ],
                fans=[
                    FanUnit(
                        tag="AHU-1", systemType="AHU", fanSubType="ahu",
                        airflowCmm=100.0, coolingCapacityKw=60.0, useSa11Correction=True,
                        motorPowerKw=7.5, motorPoles=4, autoMotorEff=True,
                        pdItems=["PD_RET"], heatRecoveryEff=70.0, units=1,
                    ),
                ],
                pumps=[
                    PumpUnit(tag="CHP-1", pumpRole="chilled", flowLpm=800.0, headM=22.0, motorPowerKw=7.5, units=1),
                ],
                savingTechs=[
                    SavingTechSelection(code="A1", enabled=True, areaRatio=1.0, systemKind="ahu", opStatusFactor=1.0),
                    SavingTechSelection(code="A2_3", enabled=True, areaRatio=1.0, systemKind="ahu", opStatusFactor=1.0),
                    SavingTechSelection(code="A8_A", enabled=True, areaRatio=1.0, systemKind="ahu", opStatusFactor=1.0),
                    SavingTechSelection(code="A10_CX", enabled=True, areaRatio=1.0, systemKind="ahu", opStatusFactor=1.0),
                    SavingTechSelection(code="A11_ICE", enabled=True, areaRatio=0.25, systemKind="ahu", opStatusFactor=1.0),  # +0.10 -> raw total 0.41
                ],
            ),
        )
        # 2024 BERS allows R <= 0.40
        prj24 = Project(
            assessmentMode="eac_only", rulesetId="bersn_2024",
            meta=BuildingMeta(projectName="Upgrade2024", city="台北市"),
            spaces=[SpaceItem(floor="1F", name="Main", areaM2=2500.0, zoneCode="B2_OFFICE")],
            scenarios=[scn], activeScenarioId=scn.id,
        )
        r24 = calculate_all_scenarios(prj24).scenarios[0].result
        assert r24 is not None
        self.assertAlmostEqual(r24.eacRmCredit, 0.40, places=3)
        # Running pump capacity uses 2 running chillers (200 RT, NOT 300 RT!) -> 200*3.516*0.0379*0.698 = 18.603 kW -> ratio 7.5/18.603 = 0.403
        self.assertAlmostEqual(r24.eacPumpRatio or 0.0, 0.403, delta=0.005)
        # SA11: 60kW -> 60000/(1.2*1.005*11) = 4522.84 L/s > 100 CMM (1666.67 L/s); hr_pd(70%) = 550*0.7-125 = 260 Pa; PD_RET = 125 -> total PD = 385 Pa
        # Table 7 7.5kW 4P FMe = 0.917 -> PWi = 4522.84*(0.0021 + 385/650000) = 12.1769 -> PFci = 13.279 -> ratio = 7.5/13.279 = 0.565
        self.assertAlmostEqual(r24.eacFanRatio or 0.0, 0.565, delta=0.006)
        # BW = 1 + (0.65-0.5)/1.5 + 0.10/2 = 1.15 -> provenance must show 1.150×
        self.assertTrue(any("1.150×" in p.substituted for p in r24.provenance))

        # EEWH 2023 original caps R at 0.30
        prj23 = prj24.model_copy(deep=True)
        prj23.rulesetId = "eewh_2023_bc"
        r23 = calculate_all_scenarios(prj23).scenarios[0].result
        assert r23 is not None
        self.assertAlmostEqual(r23.eacRmCredit, 0.30, places=3)

    def test_independent_feedback_client_privacy_and_validation(self) -> None:
        client = TestClient(app)
        r = client.get("/feedback/config")
        self.assertEqual(r.status_code, 200)
        cfg = r.json()
        self.assertEqual(cfg["reportUrl"], "")
        self.assertFalse(cfg["statsEnabled"])
        # Reject non-HTTPS URLs
        bad = client.post("/feedback/config", json={"reportUrl": "http://evil.example/exec", "token": "", "statsEnabled": False})
        self.assertEqual(bad.status_code, 400)
        # Unconfigured submit returns clean not_configured without network call
        sub = client.post("/feedback/submit", json={"description": "test", "includeCrashLog": False})
        self.assertEqual(sub.status_code, 200)
        self.assertFalse(sub.json()["ok"])
        self.assertEqual(sub.json()["reason"], "not_configured")

    def test_suite_state_persists_in_project_json_roundtrip(self) -> None:
        from eewh_bers.models import SuiteProjectState
        p = Project(
            suiteState=SuiteProjectState(
                activeEdition="2024 BERS 建築能效評估手冊",
                activeMid="2024 BERS 建築能效評估手冊|既有建築|BERSe 既有建築能效評估（電費單）",
                valuesByMid={"m1": {"af": 3500.0}},
                declaredByMid={"m1": {"SCORE": "82"}},
                projectInfo={"申請人": "測試機關"},
            )
        )
        restored = Project.model_validate_json(p.model_dump_json())
        self.assertEqual(restored.suiteState.activeEdition, "2024 BERS 建築能效評估手冊")
        self.assertEqual(restored.suiteState.valuesByMid["m1"]["af"], 3500.0)
        self.assertEqual(restored.suiteState.declaredByMid["m1"]["SCORE"], "82")
        self.assertEqual(restored.suiteState.projectInfo["申請人"], "測試機關")


if __name__ == "__main__":
    unittest.main()
