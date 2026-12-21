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
    label: str
    alpha: float
    evidence_hint: str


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

SAVING_TECH_RULES: list[SavingTechRule] = [
    SavingTechRule("T01", "冰水主機變頻控制（VSD / 變頻螺旋／離心）", 0.06, "附主機型錄與變頻規格書"),
    SavingTechRule("T02", "冰水泵變頻一次／二次泵變流量控制（VWV）", 0.04, "附水泵變頻器規格與控制圖說"),
    SavingTechRule("T03", "冷卻水泵／冷卻水塔風機變頻與外氣濕球追蹤", 0.03, "附冷卻水塔與水泵控制圖說"),
    SavingTechRule("T04", "空調箱變風量控制（VAV）或變頻送風", 0.04, "附 AHU 變頻與風門控制圖說"),
    SavingTechRule("T05", "全熱交換器（ERV）外氣預冷回收", 0.03, "附全熱交換器型錄與效率表"),
    SavingTechRule("T06", "CO2 濃度外氣需求控制（DCV）", 0.03, "附 CO2 感測器配置圖與監控邏輯"),
    SavingTechRule("T07", "高效率冰水主機台數最佳化群控（BEMS）", 0.04, "附群控系統架構與節能邏輯說明"),
    SavingTechRule("T08", "儲冰／熱回收（空調廢熱回收供熱水）", 0.05, "附熱回收熱交換器與管路系統圖"),
]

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


def serialize_rulesets_payload() -> dict[str, Any]:
    return {
        "rulesets": list(RULESET_VERSIONS.values()),
        "zones": [{"code": z.code, "label": z.label, "aeui": z.aeui, "leui": z.leui, "eeui": z.eeui, "lpdBase": z.lpd_base, "exempt": z.exempt} for z in ZONE_BENCHMARKS.values()],
        "savingTechs": [{"code": t.code, "label": t.label, "alpha": t.alpha, "evidenceHint": t.evidence_hint} for t in SAVING_TECH_RULES],
        "ratingTiers": BERS_RATING_TIERS,
        "cities": [{"name": k, "ur": v} for k, v in CITY_UR_DEFAULTS.items()],
        "eewhCategories": list(EEWH_RS42_RULES.values()),
        "hscLimits": HSC_LIMITS,
        "defaultCatalog": DEFAULT_CATALOG_ITEMS,
    }
