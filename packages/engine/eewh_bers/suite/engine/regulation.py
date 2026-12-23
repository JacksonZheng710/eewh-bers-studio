"""建築技術規則建築設計施工編第十七章綠建築基準（節能部分）外殼節能檢核。

基準值依 2024 BERS 附錄二表1（引用建築技術規則現行規定）：
- 辦公、商場、醫院、旅館、交通等空調型建築：ENVLOAD < EVc
- 住宿類 H1、H2：外牆 Uaw < 3.5，等價開窗率 Req < Reqc
- 學校類 D3、D4、F2：窗面平均日射取得量 AWSG < 基準
- 大型空間 A1、D1：AWSG < a·X² + b·X + c（X 平均立面開窗率）
- 共同：屋頂 Uar < 0.8、天窗 HWs < HWsc、玻璃可見光反射率 Rvi < 0.2（綠建築評估手冊規定）
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from eewh_bers.suite.data import bers2024_app2 as A
from eewh_bers.suite.engine.eewh2026 import hwsc

UAW_RES = 3.5

CATEGORIES = ("空調型建築（ENVLOAD）", "住宿類（Uaw、Req）", "學校類（AWSG）", "大型空間類（AWSG）",
              "分項規範（海拔<800m：Uaf、SF、Uaw）", "海拔 800～1800 m（Uaf、Uaw）", "海拔 ≥1800 m（Uaf、Uaw）")
# 高海拔分項：立面開窗率下限 -> Uaf 基準；Uaw 基準（2024 BERS 附錄二表1）
HIGH_ALT = {CATEGORIES[5]: (((0.4, 3.5), (0.3, 4.0), (0.2, 5.0), (0.0, 5.5)), 2.5),
            CATEGORIES[6]: (((0.4, 2.0), (0.3, 2.5), (0.2, 3.0), (0.0, 3.5)), 1.5)}


def high_alt_uafc(cat: str, x: float) -> float:
    rows, _ = HIGH_ALT[cat]
    for lo, u in rows:
        if x > lo or lo == 0.0:
            return u
    return rows[-1][1]


@dataclass
class RegInput:
    category: str = CATEGORIES[0]
    region: str = "北"
    envload_kind: str = "辦公、文教、宗教、照護"
    envload: Optional[float] = None
    uaw: Optional[float] = None
    req: Optional[float] = None          # %
    awsg: Optional[float] = None
    window_ratio: float = 0.0            # 大型空間平均立面開窗率 X（0~1）
    uar: Optional[float] = None
    hws: Optional[float] = None
    hwa: float = 0.0
    rvi: Optional[float] = None
    use: str = "住宿類"                  # 分項規範：住宿類／非住宿類
    uaf: Optional[float] = None
    sf: Optional[float] = None


@dataclass
class RegResult:
    checks: list = field(default_factory=list)   # (項目, 合格, 細節)

    @property
    def ok(self):
        return all(c[1] for c in self.checks)


def check(i: RegInput) -> RegResult:
    r = RegResult()
    c = r.checks
    if i.category == CATEGORIES[0] and i.envload is not None:
        evc, evmin = A.ENVLOAD[i.envload_kind][i.region]
        c.append((f"外殼耗能量 ENVLOAD < {evc}（{i.envload_kind}／{i.region}區）", i.envload < evc,
                  f"ENVLOAD = {i.envload:.1f} kWh/m²·yr；極限值 EVmin = {evmin}"))
    if i.category == CATEGORIES[1]:
        if i.uaw is not None:
            c.append((f"外牆平均熱傳透率 Uaw < {UAW_RES}", i.uaw < UAW_RES, f"Uaw = {i.uaw:.2f} W/m²K"))
        if i.req is not None:
            reqc = A.REQ[i.region][0]
            c.append((f"等價開窗率 Req < {reqc}%（{i.region}區）", i.req < reqc, f"Req = {i.req:.2f}%"))
    if i.category == CATEGORIES[2] and i.awsg is not None:
        base = A.AWSG_SCHOOL[i.region][0]
        c.append((f"窗面平均日射取得量 AWSG < {base}（{i.region}區）", i.awsg < base, f"AWSG = {i.awsg:.1f} kWh/m²·yr"))
    if i.category == CATEGORIES[3] and i.awsg is not None:
        a, b, cc = A.AWSG_LARGE[i.region][0]
        x = i.window_ratio
        base = a * x * x + b * x + cc
        c.append((f"大型空間 AWSG < {base:.1f}（X = {x:.2f}）", i.awsg < base, f"AWSG = {i.awsg:.1f}"))
    x = i.window_ratio
    if i.category == CATEGORIES[4]:
        from eewh_bers.suite.engine.equipment import uaf_sf_row
        uafc, _, sfr, sfn, _, _ = uaf_sf_row(x)
        sfc = sfr if i.use == "住宿類" else sfn
        uawc = A.UAW[i.use][0]
        if i.uaf is not None:
            c.append((f"窗平均熱傳透率 Uaf < {uafc}（立面開窗率 X = {x:.2f}）", i.uaf < uafc, f"Uaf = {i.uaf:.2f} W/m²K"))
        if i.sf is not None:
            c.append((f"窗平均遮陽係數 SF < {sfc}（{i.use}，X = {x:.2f}）", i.sf < sfc, f"SF = {i.sf:.3f}"))
        if i.uaw is not None:
            c.append((f"外牆平均熱傳透率 Uaw < {uawc}（{i.use}）", i.uaw < uawc, f"Uaw = {i.uaw:.2f} W/m²K"))
    if i.category in HIGH_ALT:
        uafc, uawc = high_alt_uafc(i.category, x), HIGH_ALT[i.category][1]
        if i.uaf is not None:
            c.append((f"窗平均熱傳透率 Uaf < {uafc}（立面開窗率 X = {x:.2f}）", i.uaf < uafc, f"Uaf = {i.uaf:.2f} W/m²K"))
        if i.uaw is not None:
            c.append((f"外牆平均熱傳透率 Uaw < {uawc}", i.uaw < uawc, f"Uaw = {i.uaw:.2f} W/m²K"))
    if i.uar is not None:
        c.append(("屋頂平均熱傳透率 Uar < 0.8", i.uar < 0.8, f"Uar = {i.uar:.3f} W/m²K"))
    if i.hws is not None and i.hwa > 1.0:
        hc = hwsc(i.hwa)
        c.append((f"透光天窗 HWs < HWsc = {hc:.3f}（HWa = {i.hwa:.1f} m²）", i.hws < hc, f"HWs = {i.hws:.3f}"))
    if i.rvi is not None:
        c.append(("外殼玻璃可見光反射率 Rvi < 0.2", i.rvi < 0.2, f"Rvi = {i.rvi:.3f}"))
    return r
