"""Review / Audit Mode engine & official Review Opinion Excel exporter (審查模式與審查意見表).

Compares applicant-submitted values against recalculated EEWH/BERS results, flags missing
metadata and missing Table 2-4.8 evidence, and exports a clean B&W 標楷體 Review Opinion `.xlsx`.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from eewh_bers.calc.bers import calculate_all_scenarios
from eewh_bers.models import AuditClaim, Project, ReviewFinding
from eewh_bers.report.ooxml import _package_xlsx, _resolve_scenario


def run_review_audit(project: Project, scenario_id: str | None, claim: AuditClaim) -> dict[str, Any]:
    """Run automated review checks comparing applicant claims vs calculated engine values."""
    calc_prj = calculate_all_scenarios(project)
    prj, scn = _resolve_scenario(calc_prj, scenario_id)
    res = scn.result
    assert res is not None
    m = prj.meta

    findings: list[ReviewFinding] = []
    seq = 1

    def add(cat: str, sev: str, item: str, claimed: str, calculated: str, delta: str, comment: str) -> None:
        nonlocal seq
        findings.append(
            ReviewFinding(
                index=seq,
                category=cat,
                severity=sev,  # type: ignore[arg-type]
                item=item,
                claimed=claimed,
                calculated=calculated,
                delta=delta,
                comment=comment,
            )
        )
        seq += 1

    # 1. Numeric cross-checks (Applicant Claim vs Engine Recalculation)
    if claim.claimedEac is not None:
        diff = round(res.eacFinal - claim.claimedEac, 4)
        if abs(diff) > 0.005:
            add("數值核算", "error", "空調系統節能效率 EAC", f"{claim.claimedEac:.3f}", f"{res.eacFinal:.3f}", f"{diff:+.3f}",
                "申請書 EAC 與本系統複算結果差異超過 0.005，請檢核 2.1 主機 COPi/COPci、2.2 風機、2.3 水泵與表 2-4.8 優惠係數。")
        else:
            add("數值核算", "ok", "空調系統節能效率 EAC", f"{claim.claimedEac:.3f}", f"{res.eacFinal:.3f}", f"{diff:+.3f}", "複算數值一致，符合容許誤差（≤ 0.005）。")

    if claim.claimedRs42 is not None:
        diff = round(res.rs42ByEac - claim.claimedRs42, 3)
        if abs(diff) > 0.05:
            add("數值核算", "error", f"綠建築空調系統得分 RS42（{m.eewhCategory}）", f"{claim.claimedRs42:.3f}", f"{res.rs42ByEac:.3f}", f"{diff:+.3f}",
                "申請書 RS42 得分與複算不符（請確認是否誤用未限縮 ≤16 分之舊表公式或面積加權方式）。")
        else:
            add("數值核算", "ok", f"綠建築空調系統得分 RS42（{m.eewhCategory}）", f"{claim.claimedRs42:.3f}", f"{res.rs42ByEac:.3f}", f"{diff:+.3f}", "複算數值一致。")

    if prj.assessmentMode == "bers_full":
        if claim.claimedEl is not None:
            diff = round(res.elFinal - claim.claimedEl, 4)
            if abs(diff) > 0.005:
                add("數值核算", "error", "照明系統節能效率 EL", f"{claim.claimedEl:.3f}", f"{res.elFinal:.3f}", f"{diff:+.3f}",
                    "申請書 EL 與複算差異超過 0.005，請檢核燈具瓦數、數量、取樣面積與法定下限 0.40。")
            else:
                add("數值核算", "ok", "照明系統節能效率 EL", f"{claim.claimedEl:.3f}", f"{res.elFinal:.3f}", f"{diff:+.3f}", "複算數值一致。")

        if claim.claimedScore is not None:
            diff = round(res.score - claim.claimedScore, 2)
            if abs(diff) > 0.25:
                add("數值核算", "error", "建築能效得分 SCORE", f"{claim.claimedScore:.1f}", f"{res.score:.1f}", f"{diff:+.1f}",
                    "申請書建築能效得分與複算差異超過 0.25 分，請檢核權重 a/b/c、EEV 與再生能源係數 γ。")
            else:
                add("數值核算", "ok", "建築能效得分 SCORE", f"{claim.claimedScore:.1f}", f"{res.score:.1f}", f"{diff:+.1f}", "複算數值一致。")

        if claim.claimedGrade:
            if claim.claimedGrade.strip() != res.grade:
                add("數值核算", "error", "建築能效等級", f"第 {claim.claimedGrade.strip()} 級", res.gradeLabel, "等級不符",
                    f"申請書主張第 {claim.claimedGrade.strip()} 級，但系統複算為 {res.gradeLabel}（{res.score:.1f} 分），請修正評定申請書封面、A-1、C-1 與 D-1 勾選框。")
            else:
                add("數值核算", "ok", "建築能效等級", f"第 {claim.claimedGrade.strip()} 級", res.gradeLabel, "一致", "能效分級判定一致。")

    if claim.claimedHsc is not None and res.hscRatio is not None:
        diff = round(res.hscRatio - claim.claimedHsc, 3)
        if abs(diff) > 0.03:
            add("數值核算", "warning", "主機容量合理性 HSC", f"{claim.claimedHsc:.2f}", f"{res.hscRatio:.2f}", f"{diff:+.2f}",
                "申請書 HSC 與複算存在差異，請檢核冷房負荷計算書尖峰負荷與安裝總冷凍噸。")

    # 2. Statutory compliance & engine diagnostics
    if not res.eacPass:
        add("法規門檻", "error", "EAC 合格基準檢核", f"{res.eacFinal:.3f}", "≤ 0.80 / 0.90", "未達標",
            "空調系統節能效率 EAC 超出法定基準上限，請提升主機效率、降低風機／水泵耗電或檢討表 2-4.8 節能設計。")
    if res.hscPass is False:
        add("法規門檻", "warning", "主機容量合理性 HSC 上限", f"{res.hscRatio}", f"≤ {res.hscLimit:.2f}", "偏高",
            f"HSC ({res.hscRatio}) 超過該類建築上限 {res.hscLimit:.2f}，請檢附合理性說明或調降主機選用容量。")

    for diag in res.diagnostics:
        sev = "error" if diag.severity == "error" else "warning"
        add("引擎檢核", sev, f"系統診斷 ({diag.module})", "-", "-", diag.severity.upper(), diag.message)

    # 3. Missing mandatory submission metadata
    meta_checks = [
        ("案件名稱", m.projectName),
        ("申請編號", m.applicationNo),
        ("申請單位（業主）", m.applicant),
        ("設計／簽證技師事務所", m.assessor),
        ("建築物地址", m.address),
        ("建築物概要（樓層構造）", m.buildingSummary),
        ("地號", getattr(m, "landLotNo", "")),
        ("建照／使照字號", getattr(m, "buildingPermitNo", "") or getattr(m, "usagePermitNo", "")),
    ]
    missing_fields = [lbl for lbl, val in meta_checks if not str(val or "").strip()]
    if missing_fields:
        add("缺件檢核", "warning", "申請書基本資料空白欄位", f"缺 {len(missing_fields)} 項", "應填齊", "-",
            f"下列申請書基本欄位尚未填寫，請於定稿前補齊：{'、'.join(missing_fields)}。")

    # 4. Table 2-4.8 evidence completeness
    enabled_techs = [t for t in scn.hvac.savingTechs if t.enabled]
    missing_tech_docs = [t.code for t in enabled_techs if not (t.evidenceImages or (t.controlSpecNote and t.controlSpecNote.strip()))]
    if missing_tech_docs:
        add("佐證圖說", "warning", "表 2-4.8 節能技術控制規範與簡圖", f"缺 {len(missing_tech_docs)} 項佐證", f"已採用 {len(enabled_techs)} 項", "-",
            f"已勾選節能技術 {', '.join(missing_tech_docs)}，但尚未附上控制規範說明或系統簡圖，請於「空調節能技術優惠計算申請表」補齊佐證圖說。")

    # 5. Custom reviewer notes
    for note in claim.customFindings:
        clean = note.strip()
        if clean:
            add("委員意見", "warning", "審查委員補充意見", "-", "-", "-", clean)

    err_cnt = sum(1 for f in findings if f.severity == "error")
    warn_cnt = sum(1 for f in findings if f.severity == "warning")
    ok_cnt = sum(1 for f in findings if f.severity == "ok")
    verdict = "需補正（有數值不符或法規未達標）" if err_cnt > 0 else ("有條件通過（請補齊缺件／佐證）" if warn_cnt > 0 else "複算完全一致，符合送審條件")

    return {
        "verdict": verdict,
        "errorCount": err_cnt,
        "warningCount": warn_cnt,
        "okCount": ok_cnt,
        "missingFields": missing_fields,
        "calculated": {
            "eacFinal": res.eacFinal,
            "rs42ByEac": res.rs42ByEac,
            "elFinal": res.elFinal,
            "score": res.score,
            "grade": res.grade,
            "gradeLabel": res.gradeLabel,
            "hscRatio": res.hscRatio,
        },
        "findings": [f.model_dump(mode="json") for f in findings],
    }


def export_review_opinion_xlsx(project: Project, scenario_id: str | None, claim: AuditClaim) -> bytes:
    """Export official-style pure B&W 標楷體 Review Opinion Excel (.xlsx)."""
    audit = run_review_audit(project, scenario_id, claim)
    prj, scn = _resolve_scenario(calculate_all_scenarios(project), scenario_id)
    m = prj.meta
    today = date.today()
    roc_date = f"中華民國 {today.year - 1911} 年 {today.month} 月 {today.day} 日"

    rows: list[tuple[int, int, list[Any]]] = [
        (1, 5, [f"綠建築／建築能效評定審查意見表（{claim.reviewRound or '初審'}）"]),
        (2, 4, ["案件名稱", m.projectName, "", "申請編號", m.applicationNo or "-", "審查日期", roc_date]),
        (3, 4, ["申請單位", m.applicant or "-", "", "設計／簽證單位", m.assessor or "-", "審查人員", claim.reviewerName or "-"]),
        (4, 2, ["綜合審查結論", audit["verdict"], "", "重大不符", f"{audit['errorCount']} 項", "提醒／缺件", f"{audit['warningCount']} 項"]),
        (6, 1, ["項次", "類別", "嚴重度", "審查項目", "申請書數值", "系統複算值", "審查意見說明（設計單位回覆欄於右側）", "設計單位回覆"]),
    ]
    r = 7
    for f in audit["findings"]:
        sev_lbl = {"error": "✕ 不符／退件", "warning": "▲ 補正／缺件", "ok": "✓ 一致"}.get(f["severity"], f["severity"])
        rows.append((r, 4, [f["index"], f["category"], sev_lbl, f["item"], f["claimed"], f["calculated"], f["comment"], ""]))
        r += 1
    if not audit["findings"]:
        rows.append((r, 4, [1, "總評", "✓ 一致", "全案檢核", "-", "-", "未發現任何數值誤差或缺件項目。", ""]))

    return _package_xlsx([("審查意見表", rows, ["A1:H1"])], official_bw=True)
