"""Versioned Taiwan EEWH-2023 & BERS-2024 regulatory rulesets and baseline tables."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ZoneBenchmark:
    code: str
    label: str
    aeui: float
    leui: float
    eeui: float
    lpd_base: float
    exempt: bool = False


@dataclass(frozen=True)
class SavingTechRule:
    code: str
    alphaCode: str
    label: str
    alpha: float
    evidence_hint: str
    alpha_ahu: float | None = None
    alpha_fcu: float | None = None
    alpha_vrf: float | None = None
    ratio_definition: str = ""
    dep_group: str | None = None  # "a3", "a4", "a5" for *1 90%/80% dependency
    is_bems: bool = False
    is_climate_a5: bool = False
    climate_alphas: tuple[float, float, float] | None = None  # (north, central, south)


@dataclass(frozen=True)
class PdAdjustmentItem:
    code: str
    label: str
    pd_pa: float
    note: str = ""


RULESET_VERSIONS: dict[str, dict[str, Any]] = {
    "eewh_2019_bc": {"id": "eewh_2019_bc", "label": "EEWH 綠建築 (2019年版三版二刷 BC/RS/GF)", "eac_min_floor": 0.40, "eac_pass_threshold": 0.80, "reference": "綠建築評估手冊（2019年版第三版第二刷）日常節能指標 EAC / RS42 / Ren2"},
    "eewh_2023_bc": {"id": "eewh_2023_bc", "label": "EEWH 綠建築 (2023年版 BC/RS/GF)", "eac_min_floor": 0.40, "eac_pass_threshold": 0.80, "reference": "綠建築評估手冊（2023年版）日常節能指標 EAC / RS42 / Ren2"},
    "eewh_2026_bc": {"id": "eewh_2026_bc", "label": "EEWH 綠建築基本型 (2026年版 RS3)", "eac_min_floor": 0.40, "eac_pass_threshold": 0.80, "reference": "2026年版綠建築評估手冊－基本型（以建築能效 BERS 換算 RS3）"},
    "eewh_2026_rs": {"id": "eewh_2026_rs", "label": "EEWH 綠建築住宿類 (2026年版 RS3)", "eac_min_floor": 0.40, "eac_pass_threshold": 0.90, "reference": "2026年版綠建築評估手冊－住宿類（以建築能效 BERS 換算 RS3）"},
    "bersn_2024": {"id": "bersn_2024", "label": "新建建築能效評估 BERSn (2024年版)", "eac_min_floor": 0.40, "eac_pass_threshold": 0.80, "reference": "2024年版建築能效評估手冊（BERSn）"},
    "eberse_2024": {"id": "eberse_2024", "label": "既有建築能效專家評估 E-BERSe (2024年版)", "eac_min_floor": 0.40, "eac_pass_threshold": 0.80, "reference": "既有建築能效專家評估系統 E-BERSe（2024年版）"},
}

EEWH_RS42_RULES: dict[str, dict[str, Any]] = {
    "BC": {"code": "BC", "label": "EEWH-BC 基本型（非住宅）", "coeff": 53.3, "baseline": 0.80, "max_score": 16.0, "rs3_coeff": 0.68, "rs3_max": 34.0, "formula": "clamp(53.3 × (0.80 - EAC), 0, 16.0)"},
    "RS_DETACHED": {"code": "RS_DETACHED", "label": "EEWH-RS 住宿類（透天住宅）", "coeff": 17.2, "baseline": 0.90, "max_score": 5.0, "rs3_coeff": 0.60, "rs3_max": 30.0, "formula": "clamp(17.2 × (0.90 - EAC), 0, 5.0)"},
    "RS_APARTMENT": {"code": "RS_APARTMENT", "label": "EEWH-RS 住宿類（集合住宅）", "coeff": 13.8, "baseline": 0.90, "max_score": 4.0, "rs3_coeff": 0.60, "rs3_max": 30.0, "formula": "clamp(13.8 × (0.90 - EAC), 0, 4.0)"},
    "GF": {"code": "GF", "label": "EEWH-GF 廠房類（Ren2）", "coeff": 1.67, "baseline": 1.00, "max_score": 18.0, "max_score_non_central": 9.0, "rs3_coeff": 0.68, "rs3_max": 34.0, "formula": "Ren2 = clamp(1.67 - 1.67 × EAC, 0, 1.0); 得分 = Ren2 × (18 中央型 / 9 非中央型)"},
}

HSC_LIMITS: dict[str, float] = {
    "general": 1.35,
    "high_load": 1.50,
    "special": 2.00,
}

ZONE_BENCHMARKS: dict[str, ZoneBenchmark] = {
    z.code: z
    for z in [
        ZoneBenchmark("B2_OFFICE", "B2 一般辦公大樓", 33.6, 28.2, 18.8, 12.0),
        ZoneBenchmark("D2_LIBRARY", "D2 圖書館／文教設施", 42.5, 29.5, 14.0, 13.0),
        ZoneBenchmark("D3_SCHOOL", "D3 學校教室／教學樓", 24.8, 22.0, 10.5, 12.0),
        ZoneBenchmark("D1_GYM", "D1 室內運動／體育館", 38.0, 26.5, 9.0, 14.0),
        ZoneBenchmark("A1_ASSEMBLY", "A1 集會堂／演藝活動空間", 48.0, 30.0, 12.0, 14.0),
        ZoneBenchmark("B1_RETAIL", "B1 商場／百貨店鋪", 68.0, 48.0, 22.0, 18.0),
        ZoneBenchmark("F1_HOSPITAL", "F1 醫院／診所空間", 72.0, 38.0, 28.0, 14.0),
        ZoneBenchmark("H1_DORM", "H1 宿舍／旅館客房", 31.0, 18.5, 14.5, 10.0),
        ZoneBenchmark("C1_LAB", "C1 實驗室／機房資訊空間", 65.0, 32.0, 35.0, 15.0),
        ZoneBenchmark("EXEMPT_PARKING", "免評估分區（停車空間／機電房／梯廳）", 0.0, 0.0, 0.0, 4.0, True),
    ]
}

# Official PD pressure drop adjustment tables:
# 2023 Edition Table 2-4.7 vs 2019 Edition Table 2-4.9
PD_ADJUSTMENT_2023: list[PdAdjustmentItem] = [
    PdAdjustmentItem("PD_RET", "風管式回風或排風", 125.0, "2023 表 2-4.7"),
    PdAdjustmentItem("PD_MERV9", "初級濾網（MERV 9~12）", 125.0, "2023 表 2-4.7"),
    PdAdjustmentItem("PD_MERV13", "中效濾網（MERV 13~15）", 225.0, "2023 表 2-4.7（125~225 Pa）"),
    PdAdjustmentItem("PD_MERV16", "高效率濾網（MERV 16 以上）", 300.0, "2023 表 2-4.7（2 倍初始潔淨壓降）"),
    PdAdjustmentItem("PD_HEAT1", "第一道熱水／加熱盤管", 80.0, "2023 表 2-4.7"),
    PdAdjustmentItem("PD_COOL2", "第二道冰水／冷卻盤管", 100.0, "2023 表 2-4.7"),
    PdAdjustmentItem("PD_REHEAT", "第二道再熱盤管", 80.0, "2023 表 2-4.7"),
    PdAdjustmentItem("PD_ERV", "全熱交換器／熱回收裝置", 250.0, "2023 表 2-4.7（設計條件實際壓降）"),
    PdAdjustmentItem("PD_EVAP", "串聯蒸發式加濕器／冷卻器", 125.0, "2023 表 2-4.7"),
    PdAdjustmentItem("PD_SOUND", "消音箱（Sound Attenuation）", 35.0, "2023 表 2-4.7"),
]

PD_ADJUSTMENT_2019: list[PdAdjustmentItem] = [
    PdAdjustmentItem("PD_RET", "風管式回風或排風", 125.0, "2019 表 2-4.9"),
    PdAdjustmentItem("PD_MERV9", "初級濾網（MERV 9~12）", 125.0, "2019 表 2-4.9"),
    PdAdjustmentItem("PD_MERV13", "中效濾網（MERV 13~15）", 225.0, "2019 表 2-4.9"),
    PdAdjustmentItem("PD_MERV16", "高效率濾網（MERV 16 以上）", 300.0, "2019 表 2-4.9"),
    PdAdjustmentItem("PD_HEAT1", "第一道熱水盤管", 80.0, "2019 表 2-4.9"),
    PdAdjustmentItem("PD_COOL2", "第二道冰水盤管", 100.0, "2019 表 2-4.9"),
    PdAdjustmentItem("PD_REHEAT", "第二道再熱盤管", 80.0, "2019 表 2-4.9"),
    PdAdjustmentItem("PD_ERV", "熱回收裝置", 250.0, "2019 表 2-4.9"),
    PdAdjustmentItem("PD_SOUND", "消音箱", 35.0, "2019 表 2-4.9"),
]

FAN_SUBTYPE_COEFFS: dict[str, dict[str, Any]] = {
    "ahu": {"code": "ahu", "label": "空調箱系統 (AHU/PAU/MAU)", "coeff": 0.0021, "defaultFme": 0.865, "supportsPd": True, "formula": "PWi = SAi × 0.0021 + Σ(PDi × Fdi / 650000)"},
    "fcu_concealed": {"code": "fcu_concealed", "label": "隱藏式小型送風機 (FCU)", "coeff": 0.000841, "defaultFme": 1.0, "supportsPd": False, "formula": "PWi = SAi × 0.000841"},
    "fcu_exposed": {"code": "fcu_exposed", "label": "露明式小型送風機 (FCU)", "coeff": 0.000663, "defaultFme": 1.0, "supportsPd": False, "formula": "PWi = SAi × 0.000663"},
    "split_concealed": {"code": "split_concealed", "label": "隱藏式分離式室內機", "coeff": 0.000448, "defaultFme": 1.0, "supportsPd": False, "formula": "PWi = SAi × 0.000448"},
    "split_exposed": {"code": "split_exposed", "label": "露明式分離式室內機", "coeff": 0.000194, "defaultFme": 1.0, "supportsPd": False, "formula": "PWi = SAi × 0.000194"},
}

BEMS_C_DEF = "C級BEMS：1.監視、警報、運轉控制、計量(所有空調熱源設備每台電力) 2.設備啟停時程管理 3.空調系統運轉資料紀錄及存檔。"
BEMS_B_DEF = "B級BEMS：具C級功能外，再具1.空調所有設備用電量/能源使用/運轉效率/維護紀錄監視 2.計算製冷量及耗電機制 3.報表(月/季/年報)與圖形比較(kW/RT)。※須做 Cx 報告確認方得計分。"
BEMS_A_DEF = "A級BEMS：具B級功能外，再具最佳化運轉控制(針對內外環境調整狀態以降低尖峰負載與節能)，須含空調所有設備電力與空氣側kW/RT。※須做 Cx 報告確認方得計分。"
GAMMA_126_DEF = "*7 採用率 γ1、γ2、γ6：以該節能技術供應噸位除以總噸位，或以該技術設備耗電除以總此項設備之總耗電計算。"
GAMMA_345_DEF = "*1 採用率 γ3、γ4、γ5(AHU附回風機及排氣控制功能除外)：依系統之外氣佔空調所有總外氣風量之比計算；α3～α5 任兩項同時採用以 90% 計、三項同時採用以 80% 計。"

# EEWH 2023 Edition Table 2-4.8 (official master eewh_2023_v313_master.xlsx)
SAVING_TECH_RULES_2023: list[SavingTechRule] = [
    SavingTechRule("A1", "α1", "空氣側變風量系統（AHU 變風量／FCU、VRF 自動變風量）", 0.10, f"附變頻/VAV控制圖說。{GAMMA_126_DEF}", alpha_ahu=0.10, alpha_fcu=0.04, alpha_vrf=0.05, ratio_definition=GAMMA_126_DEF),
    SavingTechRule("A2_1", "α2", "冰水 VWV：一次定頻／二次變頻冰水系統（含二次以上）", 0.03, f"附二次泵變頻與壓差控制圖說。{GAMMA_126_DEF}", alpha_ahu=0.03, alpha_fcu=0.03, alpha_vrf=None, ratio_definition=GAMMA_126_DEF),
    SavingTechRule("A2_2", "α2", "冰水 VWV：一次變頻／二次變頻冰水系統（含二次以上）", 0.04, f"附一/二次泵變頻控制圖說。{GAMMA_126_DEF}", alpha_ahu=0.04, alpha_fcu=0.04, alpha_vrf=None, ratio_definition=GAMMA_126_DEF),
    SavingTechRule("A2_3", "α2", "冰水 VWV：一次變頻冰水系統", 0.05, f"附一次泵變頻與最小流量旁通控制圖說。{GAMMA_126_DEF}", alpha_ahu=0.05, alpha_fcu=0.05, alpha_vrf=None, ratio_definition=GAMMA_126_DEF),
    SavingTechRule("A3_NO_BYPASS", "α3", "全熱交換器系統（無外氣旁通自動控制）*1", 0.03, f"應具外氣及室內焓質感測控制，排氣孔應在空調區。{GAMMA_345_DEF}", alpha_ahu=0.03, alpha_fcu=0.05, alpha_vrf=0.05, ratio_definition=GAMMA_345_DEF, dep_group="a3"),
    SavingTechRule("A3_BYPASS", "α3", "全熱交換器系統（有外氣旁通自動控制）*1", 0.04, f"應具外氣及室內焓質感測控制與旁通風門。{GAMMA_345_DEF}", alpha_ahu=0.04, alpha_fcu=0.06, alpha_vrf=0.06, ratio_definition=GAMMA_345_DEF, dep_group="a3"),
    SavingTechRule("A4", "α4", "CO2 濃度控制外氣系統 *1", 0.03, f"CO2 感測器應置於人數密集或排氣處以控制外氣。{GAMMA_345_DEF}", alpha_ahu=0.03, alpha_fcu=0.04, alpha_vrf=0.05, ratio_definition=GAMMA_345_DEF, dep_group="a4"),
    SavingTechRule("A5_DAY_FCU", "α5", "外氣冷房系統（日間：FCU/PAH/VRF 外氣處理器）*1", 0.03, f"需設焓值感測控制（北0.03/中0.02/南0.01）。{GAMMA_345_DEF}", alpha_ahu=None, alpha_fcu=0.03, alpha_vrf=0.03, ratio_definition=GAMMA_345_DEF, dep_group="a5", is_climate_a5=True, climate_alphas=(0.03, 0.02, 0.01)),
    SavingTechRule("A5_DAY_AHU", "α5", "外氣冷房系統（日間：AHU 附回風機及排氣控制，不計入相依折減）", 0.04, "需設焓值感測控制（北0.04/中0.03/南0.02）；AHU 附回風機及排氣控制功能除外不計入 α3~α5 相依折減。", alpha_ahu=0.04, alpha_fcu=None, alpha_vrf=None, ratio_definition="AHU 附回風機及排氣控制功能除外，不適用 α3~α5 相依折減。", dep_group=None, is_climate_a5=True, climate_alphas=(0.04, 0.03, 0.02)),
    SavingTechRule("A5_24H_FCU", "α5", "外氣冷房系統（24Hr：FCU/PAH/VRF 外氣處理器）*1", 0.04, f"需設焓值感測控制（北0.04/中0.03/南0.02）。{GAMMA_345_DEF}", alpha_ahu=None, alpha_fcu=0.04, alpha_vrf=0.04, ratio_definition=GAMMA_345_DEF, dep_group="a5", is_climate_a5=True, climate_alphas=(0.04, 0.03, 0.02)),
    SavingTechRule("A5_24H_AHU", "α5", "外氣冷房系統（24Hr：AHU 附回風機及排氣控制，不計入相依折減）", 0.05, "需設焓值感測控制（北0.05/中0.04/南0.03）；AHU 附回風機及排氣控制功能除外不計入 α3~α5 相依折減。", alpha_ahu=0.05, alpha_fcu=None, alpha_vrf=None, ratio_definition="AHU 附回風機及排氣控制功能除外，不適用 α3~α5 相依折減。", dep_group=None, is_climate_a5=True, climate_alphas=(0.05, 0.04, 0.03)),
    SavingTechRule("A6", "α6", "冷卻水 VWV 系統（一次變頻冷卻水系統）", 0.01, f"附冷卻水泵變頻器規格與控制圖說。{GAMMA_126_DEF}", alpha_ahu=0.01, alpha_fcu=0.01, alpha_vrf=0.01, ratio_definition=GAMMA_126_DEF),
    SavingTechRule("A7_1", "α7", "冷卻散熱系統：出水溫度控制", 0.02, "附冷卻水塔風機出水溫度控制圖說。", alpha_ahu=0.02, alpha_fcu=0.02, alpha_vrf=0.02),
    SavingTechRule("A7_2", "α7", "冷卻散熱系統：濕球溫度及水溫變頻控制", 0.03, "附外氣濕球溫度感測與水塔風機變頻控制圖說。", alpha_ahu=0.03, alpha_fcu=0.03, alpha_vrf=0.03),
    SavingTechRule("A7_3", "α7", "冷卻散熱系統：最佳趨近溫度變頻控制", 0.04, "附最佳趨近溫度追蹤與水塔變頻控制說明。", alpha_ahu=0.04, alpha_fcu=0.04, alpha_vrf=0.04),
    SavingTechRule("A8_C", "α8", "BEMS 能源管理系統：C 級 BEMS *4", 0.03, f"{BEMS_C_DEF} 若只控制熱源系統僅以 60% 計。", alpha_ahu=0.03, alpha_fcu=0.03, alpha_vrf=0.03, is_bems=True),
    SavingTechRule("A8_B", "α8", "BEMS 能源管理系統：B 級 BEMS *4", 0.06, f"{BEMS_B_DEF} 若只控制熱源系統僅以 60% 計。", alpha_ahu=0.06, alpha_fcu=0.06, alpha_vrf=0.06, is_bems=True),
    SavingTechRule("A8_A", "α8", "BEMS 能源管理系統：A 級 BEMS *4", 0.10, f"{BEMS_A_DEF} 若只控制熱源系統僅以 60% 計。", alpha_ahu=0.10, alpha_fcu=0.10, alpha_vrf=0.10, is_bems=True),
    SavingTechRule("A9_TAB", "α9", "空調系統測試調整平衡（TAB）*5", 0.04, "附合格 TAB 測試調整平衡報告書。", alpha_ahu=0.04, alpha_fcu=0.04, alpha_vrf=0.04),
    SavingTechRule("A10_CX", "α10", "空調系統效能驗證（Cx）*5", 0.06, "附空調系統功能驗證（Cx）報告書。", alpha_ahu=0.06, alpha_fcu=0.06, alpha_vrf=0.06),
    SavingTechRule("A11_ICE", "α11", "空調儲冰系統優惠係數（0.4 × 融冰使用率）", 0.40, "採用率欄請填「融冰使用率（0~1）」，附儲冰系統容量計算與運轉策略。", alpha_ahu=0.40, alpha_fcu=0.40, alpha_vrf=0.40, ratio_definition="請填入融冰使用率（0~1），係數為 0.4 × 融冰使用率。"),
    SavingTechRule("A12_CUSTOM", "α12", "自薦空調節能技術（須經審查委員會認可）", 0.00, "請於自訂 α 欄位填入經審查認可之優惠係數並附節能模擬報告。", alpha_ahu=0.00, alpha_fcu=0.00, alpha_vrf=0.00),
]

# EEWH 2019 Edition Table 2-4.10 (official master eewh_2019_v3_master.xlsx)
SAVING_TECH_RULES_2019: list[SavingTechRule] = [
    SavingTechRule("A1", "α1", "空氣側變風量系統（AHU 變風量／FCU、VRF 自動變風量）", 0.10, "2019 表 2-4.10：AHU 0.10 / FCU 0.04 / VRF 0.05。附變頻/VAV控制圖說。", alpha_ahu=0.10, alpha_fcu=0.04, alpha_vrf=0.05),
    SavingTechRule("A2_1", "α2", "冰水 VWV：一次定頻／二次變頻冰水系統（含二次以上）", 0.03, "2019 表 2-4.10：AHU/FCU 0.03。", alpha_ahu=0.03, alpha_fcu=0.03, alpha_vrf=None),
    SavingTechRule("A2_2", "α2", "冰水 VWV：一次變頻／二次變頻冰水系統（含二次以上）", 0.04, "2019 表 2-4.10：AHU/FCU 0.04。", alpha_ahu=0.04, alpha_fcu=0.04, alpha_vrf=None),
    SavingTechRule("A2_3", "α2", "冰水 VWV：一次變頻冰水系統", 0.05, "2019 表 2-4.10：AHU/FCU 0.05。", alpha_ahu=0.05, alpha_fcu=0.05, alpha_vrf=None),
    SavingTechRule("A3_NO_BYPASS", "α3", "全熱交換器系統（無外氣旁通自動控制）*1", 0.05, f"2019 表 2-4.10：0.05（各系統）。{GAMMA_345_DEF}", alpha_ahu=0.05, alpha_fcu=0.05, alpha_vrf=0.05, ratio_definition=GAMMA_345_DEF, dep_group="a3"),
    SavingTechRule("A3_BYPASS", "α3", "全熱交換器系統（有外氣旁通自動控制）*1", 0.06, f"2019 表 2-4.10：0.06（各系統）。{GAMMA_345_DEF}", alpha_ahu=0.06, alpha_fcu=0.06, alpha_vrf=0.06, ratio_definition=GAMMA_345_DEF, dep_group="a3"),
    SavingTechRule("A4", "α4", "CO2 濃度控制外氣系統 *1", 0.04, f"2019 表 2-4.10：0.04（各系統）。{GAMMA_345_DEF}", alpha_ahu=0.04, alpha_fcu=0.04, alpha_vrf=0.04, ratio_definition=GAMMA_345_DEF, dep_group="a4"),
    SavingTechRule("A5_DAY_FCU", "α5", "外氣冷房系統（日間：FCU/PAH/VRF 外氣處理器）*1", 0.03, f"2019 表 2-4.10：北0.03/中0.02/南0.01。{GAMMA_345_DEF}", alpha_ahu=None, alpha_fcu=0.03, alpha_vrf=0.03, ratio_definition=GAMMA_345_DEF, dep_group="a5", is_climate_a5=True, climate_alphas=(0.03, 0.02, 0.01)),
    SavingTechRule("A5_DAY_AHU", "α5", "外氣冷房系統（日間：AHU 附回風機及排氣控制，不計入相依折減）", 0.04, "2019 表 2-4.10：北0.04/中0.03/南0.02。", alpha_ahu=0.04, alpha_fcu=None, alpha_vrf=None, dep_group=None, is_climate_a5=True, climate_alphas=(0.04, 0.03, 0.02)),
    SavingTechRule("A5_24H_FCU", "α5", "外氣冷房系統（24Hr：FCU/PAH/VRF 外氣處理器）*1", 0.03, f"2019 表 2-4.10：北0.03/中0.02/南0.01。{GAMMA_345_DEF}", alpha_ahu=None, alpha_fcu=0.03, alpha_vrf=0.03, ratio_definition=GAMMA_345_DEF, dep_group="a5", is_climate_a5=True, climate_alphas=(0.03, 0.02, 0.01)),
    SavingTechRule("A5_24H_AHU", "α5", "外氣冷房系統（24Hr：AHU 附回風機及排氣控制，不計入相依折減）", 0.05, "2019 表 2-4.10：北0.05/中0.04/南0.03。", alpha_ahu=0.05, alpha_fcu=None, alpha_vrf=None, dep_group=None, is_climate_a5=True, climate_alphas=(0.05, 0.04, 0.03)),
    SavingTechRule("A6", "α6", "冷卻水 VWV 系統（一次變頻冷卻水系統）", 0.01, "2019 表 2-4.10：0.01。", alpha_ahu=0.01, alpha_fcu=0.01, alpha_vrf=0.01),
    SavingTechRule("A7_1", "α7", "冷卻散熱系統：出水溫度控制", 0.02, "2019 表 2-4.10：AHU/VRF 0.02、FCU 0.03。", alpha_ahu=0.02, alpha_fcu=0.03, alpha_vrf=0.02),
    SavingTechRule("A7_2", "α7", "冷卻散熱系統：濕球溫度及水溫變頻控制", 0.03, "2019 表 2-4.10：AHU/VRF 0.03、FCU 0.04。", alpha_ahu=0.03, alpha_fcu=0.04, alpha_vrf=0.03),
    SavingTechRule("A7_3", "α7", "冷卻散熱系統：最佳趨近溫度變頻控制", 0.04, "2019 表 2-4.10：AHU/VRF 0.04、FCU 0.05。", alpha_ahu=0.04, alpha_fcu=0.05, alpha_vrf=0.04),
    SavingTechRule("A8_C", "α8", "BEMS 能源管理系統：C 級 BEMS *4", 0.03, f"{BEMS_C_DEF} 若只控制熱源系統僅以 60% 計。", alpha_ahu=0.03, alpha_fcu=0.03, alpha_vrf=0.03, is_bems=True),
    SavingTechRule("A8_B", "α8", "BEMS 能源管理系統：B 級 BEMS *4", 0.06, f"{BEMS_B_DEF} 若只控制熱源系統僅以 60% 計。", alpha_ahu=0.06, alpha_fcu=0.06, alpha_vrf=0.06, is_bems=True),
    SavingTechRule("A8_A", "α8", "BEMS 能源管理系統：A 級 BEMS *4", 0.10, f"{BEMS_A_DEF} 若只控制熱源系統僅以 60% 計。", alpha_ahu=0.10, alpha_fcu=0.10, alpha_vrf=0.10, is_bems=True),
    SavingTechRule("A9_TAB", "α9", "空調系統測試調整平衡（TAB）*5", 0.04, "附合格 TAB 測試調整平衡報告書。", alpha_ahu=0.04, alpha_fcu=0.04, alpha_vrf=0.04),
    SavingTechRule("A10_CX", "α10", "空調系統效能驗證（Cx）*5", 0.06, "附空調系統功能驗證（Cx）報告書。", alpha_ahu=0.06, alpha_fcu=0.06, alpha_vrf=0.06),
    SavingTechRule("A11_ICE", "α11", "空調儲冰系統優惠係數（0.4 × 融冰使用率）", 0.40, "採用率欄請填「融冰使用率（0~1）」。", alpha_ahu=0.40, alpha_fcu=0.40, alpha_vrf=0.40),
    SavingTechRule("A12_CUSTOM", "α12", "自薦空調節能技術（須經審查委員會認可）", 0.00, "請於自訂 α 欄位填入經審查認可之優惠係數。", alpha_ahu=0.00, alpha_fcu=0.00, alpha_vrf=0.00),
]

# Legacy T01-T08 backward compatibility map for previously saved .eewh.json files
LEGACY_SAVING_TECH_RULES: dict[str, SavingTechRule] = {
    "T01": SavingTechRule("T01", "α1", "冰水主機變頻控制（舊版代碼）", 0.06, "舊版專案代碼相容"),
    "T02": SavingTechRule("T02", "α2", "冰水泵變頻 VWV（舊版代碼）", 0.04, "舊版專案代碼相容"),
    "T03": SavingTechRule("T03", "α7", "冷卻水泵／冷卻水塔變頻（舊版代碼）", 0.03, "舊版專案代碼相容"),
    "T04": SavingTechRule("T04", "α1", "空調箱變風量控制 VAV（舊版代碼）", 0.04, "舊版專案代碼相容"),
    "T05": SavingTechRule("T05", "α3", "全熱交換器 ERV（舊版代碼）", 0.03, "舊版專案代碼相容", dep_group="a3"),
    "T06": SavingTechRule("T06", "α4", "CO2 濃度外氣控制 DCV（舊版代碼）", 0.03, "舊版專案代碼相容", dep_group="a4"),
    "T07": SavingTechRule("T07", "α8", "BEMS 群控（舊版代碼）", 0.04, "舊版專案代碼相容", is_bems=True),
    "T08": SavingTechRule("T08", "α11", "儲冰／熱回收（舊版代碼）", 0.05, "舊版專案代碼相容"),
}

SAVING_TECH_RULES: list[SavingTechRule] = SAVING_TECH_RULES_2023

NORTH_CITIES = {"台北市", "新北市", "基隆市", "桃園市", "新竹市", "新竹縣", "宜蘭縣"}
CENTRAL_CITIES = {"苗栗縣", "台中市", "彰化縣", "南投縣", "雲林縣", "花蓮縣"}


def get_climate_zone_index(city: str) -> int:
    """Return 0=北部, 1=中部, 2=南部 for Table 2-4.8 α5 climate lookup."""
    if city in NORTH_CITIES:
        return 0
    if city in CENTRAL_CITIES:
        return 1
    return 2


def get_saving_tech_rules(ruleset_id: str) -> list[SavingTechRule]:
    return SAVING_TECH_RULES_2019 if ruleset_id == "eewh_2019_bc" else SAVING_TECH_RULES_2023


def get_pd_table(ruleset_id: str) -> list[PdAdjustmentItem]:
    return PD_ADJUSTMENT_2019 if ruleset_id == "eewh_2019_bc" else PD_ADJUSTMENT_2023

BERS_RATING_TIERS: list[dict[str, Any]] = [
    {"grade": "1+", "label": "第 1+ 級（近零碳建築）", "min_score": 90.0, "next_grade": None, "next_score": None},
    {"grade": "1", "label": "第 1 級", "min_score": 80.0, "next_grade": "1+", "next_score": 90.0},
    {"grade": "2", "label": "第 2 級", "min_score": 70.0, "next_grade": "1", "next_score": 80.0},
    {"grade": "3", "label": "第 3 級", "min_score": 60.0, "next_grade": "2", "next_score": 70.0},
    {"grade": "4", "label": "第 4 級（基準）", "min_score": 50.0, "next_grade": "3", "next_score": 60.0},
    {"grade": "5", "label": "第 5 級", "min_score": 40.0, "next_grade": "4", "next_score": 50.0},
    {"grade": "6", "label": "第 6 級", "min_score": 20.0, "next_grade": "5", "next_score": 40.0},
    {"grade": "7", "label": "第 7 級", "min_score": -999.0, "next_grade": "6", "next_score": 20.0},
]

CITY_UR_DEFAULTS: dict[str, float] = {
    "台北市": 1.00, "新北市": 0.95, "桃園市": 0.90, "台中市": 0.90, "台南市": 0.85,
    "高雄市": 0.90, "基隆市": 0.85, "新竹市": 0.90, "新竹縣": 0.85, "苗栗縣": 0.75,
    "彰化縣": 0.80, "南投縣": 0.70, "雲林縣": 0.75, "嘉義市": 0.80, "嘉義縣": 0.75,
    "屏東縣": 0.75, "宜蘭縣": 0.80, "花蓮縣": 0.75, "台東縣": 0.70, "澎湖縣": 0.70,
}

DEFAULT_CATALOG_ITEMS: list[dict[str, Any]] = [
    {"id": "cat_chiller_01", "category": "chiller", "brand": "通用參考（變頻螺旋冰機）", "model": "CH-WSC-100V", "chillerType": "水冷變頻螺旋", "capacityUsrt": 100.0, "cop": 5.85, "powerKw": 60.1, "notes": "中型變頻螺旋機參考"},
    {"id": "cat_vrf_01", "category": "vrf", "brand": "通用參考（一級變頻 VRF）", "model": "VRF-16HP-INV", "capacityKw": 45.0, "cspf": 5.20, "powerKw": 11.8, "notes": "16 HP 變頻多聯外機參考"},
    {"id": "cat_split_01", "category": "individual", "brand": "通用參考（一級分離式）", "model": "SPLIT-7.1KW-T1", "capacityKw": 7.1, "cspf": 5.80, "powerKw": 1.75, "efficiencyTier": 1, "notes": "1 級能效變頻壁掛參考"},
    {"id": "cat_light_01", "category": "lighting", "brand": "通用 LED 平板燈", "model": "LED-PANEL-6060-36W", "watts": 36.0, "efficacyLmW": 125.0, "notes": "辦公室常用高光效平板燈"},
    {"id": "cat_light_02", "category": "lighting", "brand": "通用 LED T8 燈管", "model": "LED-T8-4FT-16W", "watts": 16.0, "efficacyLmW": 130.0, "notes": "4 呎高效率 LED 燈管"},
    {"id": "cat_light_03", "category": "lighting", "brand": "既有傳統 T8 螢光燈", "model": "FL-T8-4FT-40W", "watts": 40.0, "efficacyLmW": 65.0, "notes": "既有改善前基準燈具"},
    {"id": "cat_light_04", "category": "lighting", "brand": "通用 LED 嵌燈", "model": "LED-DL-15CM-12W", "watts": 12.0, "efficacyLmW": 110.0, "notes": "廊道／梯廳常用嵌燈"},
]


def lookup_chiller_copci(chiller_type: str, capacity_usrt: float) -> float:
    ct = (chiller_type or "").lower()
    if "氣冷" in ct or "air" in ct:
        return 3.10 if capacity_usrt >= 150 else 2.95
    if "離心" in ct or "centrifugal" in ct:
        return 6.30 if capacity_usrt >= 600 else (6.10 if capacity_usrt >= 300 else 5.60)
    if "螺旋" in ct or "screw" in ct:
        return 5.75 if capacity_usrt >= 300 else (5.45 if capacity_usrt >= 150 else 4.90)
    if "渦卷" in ct or "scroll" in ct or "往復" in ct:
        return 4.65 if capacity_usrt >= 75 else 4.45
    if "vrf" in ct or "多聯" in ct:
        return 3.90 if capacity_usrt >= 15 else 3.70
    return 4.90


def lookup_vrf_cspf_base(capacity_kw: float) -> float:
    return 3.90 if capacity_kw >= 28.0 else (4.10 if capacity_kw >= 14.0 else 4.30)


def get_ruleset(ruleset_id: str) -> dict[str, Any]:
    return RULESET_VERSIONS.get(ruleset_id, RULESET_VERSIONS["eberse_2024"])


def _serialize_tech(t: SavingTechRule) -> dict[str, Any]:
    return {
        "code": t.code,
        "alphaCode": t.alphaCode,
        "label": t.label,
        "alpha": t.alpha,
        "alphaAhu": t.alpha_ahu,
        "alphaFcu": t.alpha_fcu,
        "alphaVrf": t.alpha_vrf,
        "evidenceHint": t.evidence_hint,
        "ratioDefinition": t.ratio_definition,
        "depGroup": t.dep_group,
        "isBems": t.is_bems,
        "isClimateA5": t.is_climate_a5,
        "climateAlphas": list(t.climate_alphas) if t.climate_alphas else None,
    }


def serialize_rulesets_payload() -> dict[str, Any]:
    return {
        "rulesets": list(RULESET_VERSIONS.values()),
        "zones": [{"code": z.code, "label": z.label, "aeui": z.aeui, "leui": z.leui, "eeui": z.eeui, "lpdBase": z.lpd_base, "exempt": z.exempt} for z in ZONE_BENCHMARKS.values()],
        "savingTechs": [_serialize_tech(t) for t in SAVING_TECH_RULES_2023],
        "savingTechsByVersion": {
            "2023": [_serialize_tech(t) for t in SAVING_TECH_RULES_2023],
            "2019": [_serialize_tech(t) for t in SAVING_TECH_RULES_2019],
        },
        "pdTablesByVersion": {
            "2023": [{"code": p.code, "label": p.label, "pdPa": p.pd_pa, "note": p.note} for p in PD_ADJUSTMENT_2023],
            "2019": [{"code": p.code, "label": p.label, "pdPa": p.pd_pa, "note": p.note} for p in PD_ADJUSTMENT_2019],
        },
        "fanSubTypes": list(FAN_SUBTYPE_COEFFS.values()),
        "ratingTiers": BERS_RATING_TIERS,
        "cities": [{"name": k, "ur": v} for k, v in CITY_UR_DEFAULTS.items()],
        "eewhCategories": list(EEWH_RS42_RULES.values()),
        "hscLimits": HSC_LIMITS,
        "defaultCatalog": DEFAULT_CATALOG_ITEMS,
    }
