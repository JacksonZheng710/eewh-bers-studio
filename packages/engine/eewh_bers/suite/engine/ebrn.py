"""2026 年版 EEWH-EB&RN 建築能效指標：現況評估法、改善評估法、減碳評估法。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Sequence

from eewh_bers.suite.data import eewh2026_ebrn as E
from eewh_bers.suite.data import bers2024 as D


# ------------------------------------------------------------------ 現況／改善評估法
def rs_from_score(score: float, kind: str = "BC") -> float:
    """2026 能效得分換算：BC 類 RS = 0.68(S−50)（0~34）；RS 類 0.6(S−50)（0~30）。"""
    k, top = (0.68, 34) if kind == "BC" else (0.6, 30)
    return max(0.0, min(top, k * (score - 50)))


def rs_current(rs: float) -> float:
    """現況評估法：RS* = 1.2 × RS。"""
    return E.CURRENT_FACTOR * rs


def rs_improve(rs_before: float, rs_after: float) -> float:
    """改善評估法：RS* = RSb + 3 × (RSa − RSb)。"""
    return rs_before + E.IMPROVE_FACTOR * (rs_after - rs_before)


# ------------------------------------------------------------------ 減碳評估法
def _use(use: str):
    return E.USES[use]


def loads(use: str) -> dict:
    return dict(zip(E.LOAD_COLUMNS, _use(use)[4]))


@dataclass
class CentralZone:
    """中央空調 i 分區系統（只填有更新的設備，未更新者留 0）。"""
    use: str
    af: float                     # i 系統空調樓地板面積
    chiller_type: str = "chiller_vc"    # chiller_vc / chiller_abs
    fan_b: float = 0.0
    fan_a: float = 0.0
    pump_b: float = 0.0
    pump_a: float = 0.0


@dataclass
class CentralRetrofit:
    zones: list = field(default_factory=list)
    ths_b: float = 0.0            # 更新前總主機功率
    ths_a: float = 0.0
    hs_bs: float = 0.0            # 備載主機功率
    hs_as: float = 0.0
    tct_b: float = 0.0            # 總冷卻塔功率
    tct_a: float = 0.0
    ct_bs: float = 0.0
    ct_as: float = 0.0
    rb: float = 1.0
    ra: float = 1.0


def ce_central(c: CentralRetrofit, gamma: float, after: bool) -> float:
    """式6–7。"""
    tafa = sum(z.af for z in c.zones)
    ths, hss, tct, cts, R = ((c.ths_a, c.hs_as, c.tct_a, c.ct_as, c.ra) if after
                             else (c.ths_b, c.hs_bs, c.tct_b, c.ct_bs, c.rb))
    tot = 0.0
    for z in c.zones:
        L = loads(z.use)
        yah = _use(z.use)[1]
        hs = z.af * (ths - hss) / tafa if ths else 0.0
        ct = z.af * (tct - cts) / tafa if tct else 0.0
        f = z.fan_a if after else z.fan_b
        p = z.pump_a if after else z.pump_b
        tot += (hs * L[z.chiller_type] + ct * L["Lf"] + f * L["Lf"] + p * L["Lp"]) * yah
    return tot * R * gamma


def ocr_central(c: CentralRetrofit, gamma: float) -> float:
    return ce_central(c, gamma, False) - ce_central(c, gamma, True)


@dataclass
class IndivUnit:
    use: str
    kw: float                       # TACP 總功率
    grade_b: Optional[int] = None   # 更新前等級（None 或機齡 >5 年 → Rj = 1.0）
    old_b: bool = True
    grade_a: Optional[int] = 1


def _rj(grade, old=False):
    if old or grade is None:
        return E.INDIV_RJ_OLD
    return E.INDIV_RJ[grade]


def ocr_individual(units: Sequence[IndivUnit], gamma: float) -> tuple[float, float, float]:
    """式8–10，個別空調負載率採 <14kW 欄。回傳 (CEb2, CEa2, OCR2)。"""
    ceb = cea = 0.0
    for u in units:
        ls = loads(u.use)["indiv_lt14"]
        yah = _use(u.use)[1]
        ceb += u.kw * ls * yah * _rj(u.grade_b, u.old_b) * gamma
        cea += u.kw * ls * yah * _rj(u.grade_a) * gamma
    return ceb, cea, ceb - cea


@dataclass
class LightZone:
    use: str
    lp_b: float          # 更新前總功率 kW
    lp_a: float
    beta: float = 1.0


def ocr_lighting(zones: Sequence[LightZone], gamma: float) -> tuple[float, float, float]:
    """式11–13。"""
    ceb = sum(z.lp_b * _use(z.use)[2] * z.beta for z in zones) * gamma
    cea = sum(z.lp_a * _use(z.use)[2] * z.beta for z in zones) * gamma
    return ceb, cea, ceb - cea


def ch_value(equip: str, purpose: str, gamma: float) -> float:
    kind, v = E.HOT_WATER_EQUIP[equip][purpose]
    return v * gamma if kind == "elec" else v


def ocr_hot_water(qh: float, equip_b: str, equip_a: str, purpose: str, gamma: float,
                  ir_b: float = 1.0, ir_a: float = 1.0) -> tuple[float, float, float]:
    """式14–16：CE4 = Qh × Ch × Ir。"""
    ceb = qh * ch_value(equip_b, purpose, gamma) * ir_b
    cea = qh * ch_value(equip_a, purpose, gamma) * ir_a
    return ceb, cea, ceb - cea


@dataclass
class ElevatorGroup:
    use: str
    count: int
    ec: float              # 表2.6（同 BERS 表3.1）
    ee_b: float = 1.0
    ee_a: float = 0.5


def ocr_elevator(groups: Sequence[ElevatorGroup], gamma: float) -> tuple[float, float, float]:
    """式17–19：CE5 = Σ EOR·NE·EC·YOH·EE（×γ 換算為碳排）。"""
    def ce(after):
        return sum(_use(g.use)[3] * g.count * g.ec * _use(g.use)[0] * (g.ee_a if after else g.ee_b)
                   for g in groups) * gamma
    b, a = ce(False), ce(True)
    return b, a, b - a


def gco_pv(sr: float, kw: float, gamma: float, dm: float = 1.0, sellback: bool = False) -> float:
    """2-3.4：SR × 0.9 × kW × 365 × γ × DM；賣電型折半。"""
    v = sr * E.PV_SYSTEM_EFF * kw * 365 * gamma * dm
    return v * (E.PV_SELLBACK_FACTOR if sellback else 1.0)


def geui_of(code: str, intermittent: bool = False) -> float:
    code = D.ALIASES.get(code, code)
    v = D.GEUI[code][1 if intermittent else 0]
    if v is None:
        raise ValueError(f"{code} 無{'間歇' if intermittent else '全年'}空調型 GEUI")
    return v


@dataclass
class CarbonResult:
    cr: float
    crr: float
    grade: str
    items: dict


def carbon_reduction(ocr: dict, gamma: float, tafr: float, geui: float,
                     ecr_total: float = 0.0, years: float = 0.0, gco: float = 0.0,
                     scope: str = "全棟") -> CarbonResult:
    """式3–4：CR = ΣOCR + ECR/年 + ΣGCO；CRR = CR/(γ·TAFr·GEUI)。"""
    cr = sum(ocr.values()) + (ecr_total / years if years else 0.0) + gco
    if gamma * tafr * geui <= 0:
        raise ValueError("減碳率分母 γ·TAFr·GEUI 為 0：請填電力排碳係數 γ、評估面積 TAFr 與 GEUI")
    crr = cr / (gamma * tafr * geui)
    g = "合格級"
    for lo, name in E.CRR_GRADES[scope]:
        if crr * 100 >= lo:
            g = name
    return CarbonResult(cr, crr, g, dict(ocr))
