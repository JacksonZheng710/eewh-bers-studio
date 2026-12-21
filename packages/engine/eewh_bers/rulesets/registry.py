"""Versioned Taiwan EEWH-2023 & BERS-2024 regulatory rulesets and baseline tables.

All engineering constants live here with explicit ruleset versions and citations
so future regulatory revisions can be added without breaking historical projects.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ZoneBenchmark:
    code: str
    label: str
    aeui: float  # kWh/(m2·yr) AC median EUI
    leui: float  # kWh/(m2·yr) Lighting median EUI
    eeui: float  # kWh/(m2·yr) Equipment median EUI
    lpd_base: float  # W/m2 statutory lighting power density baseline
    exempt: bool = False


@dataclass(frozen=True)
class SavingTechRule:
    code: str
    label: str
    alpha: float  # default saving credit α (EEWH 2023 Table 2-4.8)
    evidence_hint: str


RULESET_VERSIONS: dict[str, dict[str, Any]] = {
    "eewh_2023_bc": {
        "id": "eewh_2023_bc",
        "label": "EEWH 綠建築基本型 (2023年版)",
        "eac_min_floor": 0.40,
        "eac_pass_threshold": 0.80,
        "individual_non_res_multiplier": 0.90,
        "individual_tier_credits": {1: 0.39, 2: 0.29, 3: 0.25, 4: 0.12, 5: 0.0},
        "individual_tier5_non_res": 0.80,
        "individual_tier5_res": 0.90,
        "reference": "綠建築評估手冊－基本型（2023年版）日常節能指標 EAC",
    },
    "bersn_2024": {
        "id": "bersn_2024",
        "label": "新建建築能效評估 BERSn (2024年版)",
        "eac_min_floor": 0.40,
        "eac_pass_threshold": 0.80,
        "default_a": 0.50,
        "default_b": 0.50,
        "default_c": 0.0,
        "default_es": 0.06,
        "default_ur": 1.0,
        "default_cfe": 0.80,
        "default_beta1": 0.494,
        "reference": "2024年版建築能效評估手冊（BERSn）",
    },
    "eberse_2024": {
        "id": "eberse_2024",
        "label": "既有建築能效專家評估 E-BERSe (2024年版)",
        "eac_min_floor": 0.40,
        "eac_pass_threshold": 0.80,
        "default_a": 0.50,
        "default_b": 0.50,
        "default_c": 0.0,
        "default_es": 0.06,
        "default_ur": 0.85,
        "default_cfe": 0.80,
        "default_beta1": 0.494,
        "default_eev_fallback": 0.20,
        "reference": "既有建築能效專家評估系統 E-BERSe（2024年版）",
    },
}


# Taiwan BERS common energy-use zones (耗能分區基準表)
ZONE_BENCHMARKS: dict[str, ZoneBenchmark] = {
    "B2_OFFICE": ZoneBenchmark("B2_OFFICE", "B2 一般辦公大樓", 33.6, 28.2, 18.8, 12.0),
    "D2_LIBRARY": ZoneBenchmark("D2_LIBRARY", "D2 圖書館／文教設施", 42.5, 29.5, 14.0, 13.0),
    "D3_SCHOOL": ZoneBenchmark("D3_SCHOOL", "D3 學校教室／教學樓", 24.8, 22.0, 10.5, 12.0),
    "D1_GYM": ZoneBenchmark("D1_GYM", "D1 室內運動／體育館", 38.0, 26.5, 9.0, 14.0),
    "A1_ASSEMBLY": ZoneBenchmark("A1_ASSEMBLY", "A1 集會堂／演藝活動空間", 48.0, 30.0, 12.0, 14.0),
    "B1_RETAIL": ZoneBenchmark("B1_RETAIL", "B1 商場／百貨店鋪", 68.0, 48.0, 22.0, 18.0),
    "F1_HOSPITAL": ZoneBenchmark("F1_HOSPITAL", "F1 醫院／診所空間", 72.0, 38.0, 28.0, 14.0),
    "H1_DORM": ZoneBenchmark("H1_DORM", "H1 宿舍／旅館客房", 31.0, 18.5, 14.5, 10.0),
    "C1_LAB": ZoneBenchmark("C1_LAB", "C1 實驗室／機房資訊空間", 65.0, 32.0, 35.0, 15.0),
    "EXEMPT_PARKING": ZoneBenchmark("EXEMPT_PARKING", "免評估分區（停車空間／機電房／梯廳）", 0.0, 0.0, 0.0, 4.0, exempt=True),
}


# EEWH 2023 Table 2-4.3 statutory chiller COPci baselines (simplified by type & USRT tier)
def lookup_chiller_copci(chiller_type: str, capacity_usrt: float) -> float:
    """Return statutory baseline COPci for chiller type & USRT (EEWH 2023 Table 2-4.3)."""
    ctype = (chiller_type or "").lower()
    if "氣冷" in ctype or "air" in ctype:
        return 3.10 if capacity_usrt >= 150 else 2.95
    if "離心" in ctype or "centrifugal" in ctype:
        if capacity_usrt >= 600:
            return 6.30
        if capacity_usrt >= 300:
            return 6.10
        return 5.60
    if "螺旋" in ctype or "screw" in ctype:
        if capacity_usrt >= 300:
            return 5.75
        if capacity_usrt >= 150:
            return 5.45
        return 4.90
    if "渦卷" in ctype or "scroll" in ctype or "往復" in ctype:
        return 4.65 if capacity_usrt >= 75 else 4.45
    if "vrf" in ctype or "多聯" in ctype:
        return 3.90 if capacity_usrt >= 15 else 3.70
    return 4.90


def lookup_vrf_cspf_base(capacity_kw: float) -> float:
    """Return statutory Taiwan CSPF baseline for VRF / packaged DX units."""
    if capacity_kw >= 28.0:
        return 3.90
    if capacity_kw >= 14.0:
        return 4.10
    return 4.30


# EEWH 2023 Table 2-4.8 air-conditioning energy-saving technologies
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


# Taiwan BERS official 1+ ~ 7 rating thresholds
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


# Built-in Taiwan urban-rural factor (UR) defaults by city/county
CITY_UR_DEFAULTS: dict[str, float] = {
    "台北市": 1.00,
    "新北市": 0.95,
    "桃園市": 0.90,
    "台中市": 0.90,
    "台南市": 0.85,
    "高雄市": 0.90,
    "基隆市": 0.85,
    "新竹市": 0.90,
    "新竹縣": 0.85,
    "苗栗縣": 0.75,
    "彰化縣": 0.80,
    "南投縣": 0.70,
    "雲林縣": 0.75,
    "嘉義市": 0.80,
    "嘉義縣": 0.75,
    "屏東縣": 0.75,
    "宜蘭縣": 0.80,
    "花蓮縣": 0.75,
    "台東縣": 0.70,
    "澎湖縣": 0.70,
}


# Default editable multi-brand HVAC & Lighting catalog seeds
DEFAULT_CATALOG_ITEMS: list[dict[str, Any]] = [
    {
        "id": "cat_chiller_01",
        "category": "chiller",
        "brand": "通用參考（變頻螺旋冰機）",
        "model": "CH-WSC-100V",
        "chillerType": "水冷變頻螺旋",
        "capacityUsrt": 100.0,
        "cop": 5.85,
        "powerKw": 60.1,
        "notes": "常見中型公部門變頻螺旋機參考規格",
    },
    {
        "id": "cat_vrf_01",
        "category": "vrf",
        "brand": "通用參考（一級變頻 VRF）",
        "model": "VRF-16HP-INV",
        "capacityKw": 45.0,
        "cspf": 5.20,
        "powerKw": 11.8,
        "notes": "16 HP 變頻多聯式外機參考規格",
    },
    {
        "id": "cat_split_01",
        "category": "individual",
        "brand": "通用參考（一級分離式）",
        "model": "SPLIT-7.1KW-T1",
        "capacityKw": 7.1,
        "cspf": 5.80,
        "powerKw": 1.75,
        "efficiencyTier": 1,
        "notes": "1 級能效變頻壁掛／吊隱參考",
    },
    {
        "id": "cat_light_01",
        "category": "lighting",
        "brand": "通用 LED 輕鋼架平板燈",
        "model": "LED-PANEL-6060-36W",
        "watts": 36.0,
        "efficacyLmW": 125.0,
        "notes": "60×60 辦公室常用高光效平板燈",
    },
    {
        "id": "cat_light_02",
        "category": "lighting",
        "brand": "通用 LED T8 燈管（單管）",
        "model": "LED-T8-4FT-16W",
        "watts": 16.0,
        "efficacyLmW": 130.0,
        "notes": "4 呎高效率 T8 LED 燈管",
    },
    {
        "id": "cat_light_03",
        "category": "lighting",
        "brand": "既有傳統 T8 螢光燈管（含安定器）",
        "model": "FL-T8-4FT-40W",
        "watts": 40.0,
        "efficacyLmW": 65.0,
        "notes": "既有建築改善前常見基準燈具",
    },
    {
        "id": "cat_light_04",
        "category": "lighting",
        "brand": "通用 LED 嵌燈 15cm",
        "model": "LED-DL-15CM-12W",
        "watts": 12.0,
        "efficacyLmW": 110.0,
        "notes": "廊道／梯廳常用嵌燈",
    },
]


def get_ruleset(ruleset_id: str) -> dict[str, Any]:
    return RULESET_VERSIONS.get(ruleset_id, RULESET_VERSIONS["eberse_2024"])


def serialize_rulesets_payload() -> dict[str, Any]:
    return {
        "rulesets": list(RULESET_VERSIONS.values()),
        "zones": [
            {
                "code": z.code,
                "label": z.label,
                "aeui": z.aeui,
                "leui": z.leui,
                "eeui": z.eeui,
                "lpdBase": z.lpd_base,
                "exempt": z.exempt,
            }
            for z in ZONE_BENCHMARKS.values()
        ],
        "savingTechs": [
            {
                "code": t.code,
                "label": t.label,
                "alpha": t.alpha,
                "evidenceHint": t.evidence_hint,
            }
            for t in SAVING_TECH_RULES
        ],
        "ratingTiers": BERS_RATING_TIERS,
        "cities": [{"name": k, "ur": v} for k, v in CITY_UR_DEFAULTS.items()],
        "defaultCatalog": DEFAULT_CATALOG_ITEMS,
    }
