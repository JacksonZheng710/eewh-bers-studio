"""各版 EEWH「日常節能指標」分項評估法（EEV／EAC／EL → 系統得分）。

版本規則鍵（rule）：
  bc2019_orig   2019 BC 原規定（亦適用 2019 OS、2019 RN 引用之 BC）
  bc2019_rev    2019 BC 修正規定（第三版第二刷＋修正對照表）
  bc2023        2023 BC 分項評估法
  rs2019        2019 RS
  rs2023_house  2023 RS 透天住宅
  rs2023_apt    2023 RS 非透天集合住宅
  gf2019_c      2019 GF 中央空調型工廠
  gf2019_n      2019 GF 非中央空調型工廠
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


def clip(v, lo, hi):
    return max(lo, min(hi, v))


@dataclass
class Item:
    key: str
    label: str
    value: float
    score: float
    limit: float
    formula: str


@dataclass
class ItemizedResult:
    rule: str
    items: list
    total: float
    total_max: float
    checks: list = field(default_factory=list)   # (說明, 是否通過, 細節)
    notes: list = field(default_factory=list)
    base: Optional[float] = None                 # 2023：再生能源優惠前 RS4（total 為優惠後 RS4*）
    gamma: float = 0.0                           # 2023：γ = 0.1×T×Rs


RULE_LABELS = {
    "bc2019_orig": "2019 BC 原規定",
    "bc2019_rev": "2019 BC 修正規定",
    "bc2023": "2023 BC 分項評估法",
    "rs2019": "2019 RS",
    "rs2023_house": "2023 RS 透天住宅",
    "rs2023_apt": "2023 RS 非透天集合住宅",
    "gf2019_c": "2019 GF 中央空調型工廠",
    "gf2019_n": "2019 GF 非中央空調型工廠",
}


def score(rule: str, eev: float = 0.2, eac: float = 0.9, el: float = 1.0,
          t: float = 0.0, rs: float = 0.0, extra: Optional[dict] = None) -> ItemizedResult:
    """t, rs：再生能源形式 T 與設置比例 Rs（2019 BC 修正規定 (1+0.1·T·Rs) 優惠）。
    extra：RS 類其他分項，例如 {"Uaw": .., "Uawc": .., "Uawmin": .., "Uaf": .., "Uafc": .., "Uafmin": ..,
           "RS44": .., "RS45": .., "RS46": .., "RS47": ..}。"""
    x = extra or {}
    items, checks, notes = [], [], []
    bonus = 1.0 + 0.1 * t * min(rs, 1.0)

    def add(key, label, val, s, lim, f):
        items.append(Item(key, label, val, clip(s, 0.0, lim), lim, f))

    if eev < 0.2:
        checks.append(("外殼節能 EEV ≥ 0.2", False, f"EEV = {eev:.3f}"))
    else:
        checks.append(("外殼節能 EEV ≥ 0.2", True, f"EEV = {eev:.3f}"))

    if rule in ("bc2019_orig", "bc2019_rev", "bc2023"):
        if rule == "bc2023":
            add("RS41", "外殼節能", eev, 11.3 * (eev - 0.2), 9.0, "11.3×(EEV−0.2)")   # 手冊式(2-4.20)；p21 總表 11.25 為誤植
        else:
            add("RS41", "外殼節能", eev, 11.3 * eev, 9.0, "11.3×EEV")
        if rule == "bc2019_orig":
            add("RS42", "空調節能", eac, 36.0 * (0.9 - eac) / 0.9, 16.0, "36×(0.9−EAC)/0.9")
            add("RS43", "照明節能", el, 14.0 * (1.0 - el), 7.0, "14×(1.0−EL)")
            checks += [("空調 EAC ≤ 0.9", eac <= 0.9 + 1e-9, f"EAC = {eac:.3f}"),
                       ("照明 EL ≤ 1.0", el <= 1.0 + 1e-9, f"EL = {el:.3f}")]
        else:
            b = bonus if rule == "bc2019_rev" else 1.0
            add("RS42", "空調節能", eac, 53.3 * (0.8 - eac) * b, 16.0,
                "53.3×(0.8−EAC)" + ("×(1+0.1·T·Rs)" if rule == "bc2019_rev" else ""))
            add("RS43", "照明節能", el, 23.3 * (0.8 - el) * b, 7.0,
                "23.3×(0.8−EL)" + ("×(1+0.1·T·Rs)" if rule == "bc2019_rev" else ""))
            checks += [("空調 EAC ≤ 0.8", eac <= 0.8 + 1e-9, f"EAC = {eac:.3f}"),
                       ("照明 EL ≤ 0.8", el <= 0.8 + 1e-9, f"EL = {el:.3f}")]
            if rule == "bc2019_rev" and t:
                notes.append(f"再生能源優惠係數 1+0.1×T×Rs = {bonus:.3f}（最高 10%）")
        tmax = 32.0

    elif rule == "rs2019":
        add("RS41", "外殼節能一（EEV）", eev, 8.0 * eev, 8.0, "8.0×EEV")
        if "Uaw" in x:
            add("RS42", "外殼節能二（外牆 Uaw）", x["Uaw"],
                4.0 * (x["Uawc"] - x["Uaw"]) / (x["Uawc"] - x["Uawmin"]), 4.0, "4×(Uawc−Uaw)/(Uawc−Uawmin)")
        if "Uaf" in x:
            add("RS43", "外殼節能三（窗 Uaf）", x["Uaf"],
                4.0 * (x["Uafc"] - x["Uaf"]) / (x["Uafc"] - x["Uafmin"]), 4.0, "4×(Uafc−Uaf)/(Uafc−Uafmin)")
        add("RS44", "空調節能", eac, 10.8 * (0.9 - eac) / 0.9, 6.0, "10.8×(0.9−EAC)/0.9")
        add("RS45", "照明節能", el, 12.5 * (1.0 - el), 5.0, "12.5×(1.0−EL)")
        add("RS46", "固定耗能設備 ΣEq·U", x.get("RS46", 0.0), x.get("RS46", 0.0), 6.0, "Σ(Eqi×Ui)")
        tmax = 33.0

    elif rule in ("rs2023_house", "rs2023_apt"):
        house = rule == "rs2023_house"
        if house:
            add("RS41", "外殼節能", eev, 20.0 * eev, 10.0, "20.0×EEV")
            add("RS42", "空調節能", eac, 17.2 * (0.9 - eac), 5.0, "17.2×(0.9−EAC)")
            add("RS43", "照明節能", el, 12.0 * (0.9 - el), 6.0, "12.0×(0.9−EL)")
        else:
            add("RS41", "外殼節能", eev, 10.0 * eev, 5.0, "10.0×EEV")
            add("RS42", "空調節能", eac, 13.8 * (0.9 - eac), 4.0, "13.8×(0.9−EAC)")
            add("RS43", "照明節能", el, 8.0 * (0.9 - el), 4.0, "8.0×(0.9−EL)")
        add("RS44", "熱水設備（表2-4.5）", x.get("RS44", 0.0), x.get("RS44", 0.0), 6.0, "查表")
        add("RS45", "爐台設備（表2-4.5）", x.get("RS45", 0.0), x.get("RS45", 0.0), 6.0, "查表")
        if not house:
            add("RS46", "地下停車場送排風機", x.get("RS46", 0.0), x.get("RS46", 0.0), 4.0, "CO 變頻 4／節能標章 3／一般 0")
            add("RS47", "電梯", x.get("RS47", 0.0), x.get("RS47", 0.0), 4.0, "依電梯型式 0~4")
        tmax = 33.0

    elif rule in ("gf2019_c", "gf2019_n"):
        central = rule == "gf2019_c"
        w1, w2, w3 = (9, 18, 8) if central else (18, 9, 8)
        r1 = clip(eev, 0.0, 1.0) if eev >= 0.2 else 0.0
        r2 = clip(1.67 - 1.67 * eac, 0.0, 1.0)
        r3 = clip(2.0 * (1.0 - el), 0.0, 1.0)
        add("En1", f"外殼節能 Ren1×{w1}", eev, r1 * w1, w1, "Ren1 = EEV（0.2~1.0）")
        add("En2", f"空調節能 Ren2×{w2}", eac, r2 * w2, w2, "Ren2 = 1.67−1.67×EAC")
        add("En3", f"照明節能 Ren3×{w3}", el, r3 * w3, w3, "Ren3 = 2.0×(1.0−EL)")
        tmax = float(w1 + w2 + w3)
    else:
        raise KeyError(rule)

    total = min(sum(i.score for i in items), tmax)
    if rule in ("bc2023", "rs2023_house", "rs2023_apt"):   # 2023 BC 式2-4.25、2-4.27；RS 式2-4.13：RS4* = RS4×(1+γ)
        g = 0.1 * t * min(rs, 1.0)
        if g:
            notes.append(f"再生能源優惠 γ = 0.1×T×Rs = {g:.3f}，RS4* = {total:.2f}×(1+γ)")
        return ItemizedResult(rule, items, min(total * (1 + g), tmax), tmax, checks, notes, total, g)
    return ItemizedResult(rule, items, total, tmax, checks, notes)


# ------------------------------------------------------------------ 建築能效法換算
def rs4_from_bers(score: float, kind: str) -> float:
    """2023 BC：RS4 = 32(S−50)/40（0~32）；2023 RS：33(S−50)/40（0~33）。"""
    k = 32.0 if kind == "BC" else 33.0
    return clip(k * (score - 50.0) / 40.0, 0.0, k)


def gf_ren1_2026(score: float, central: bool) -> tuple[float, float]:
    """2026 GF：Ren1 = (S−50)/50（0~1），中央空調型配分 35、非中央空調型 30。"""
    r = clip((score - 50.0) / 50.0, 0.0, 1.0)
    w = 35.0 if central else 30.0
    return r, r * w


def energy_cost_ren(sec: float, dec: float) -> float:
    """能源成本評估法：Ren = 3.0×(SEC−DEC)/SEC（0~1）。GF 配分 35；OS 以 RS4 = Wen×Ren。"""
    if not sec or sec <= 0:
        raise ValueError("請填基準模型能源成本 SEC（須大於 0）")
    return clip(3.0 * (sec - dec) / sec, 0.0, 1.0)


# ------------------------------------------------------------------ 2019 RN 性能效益評估法
RN_RSMAX = {"BC": 70.0, "BC(免生物多樣性)": 63.7, "RS": 70.0, "RS(免生物多樣性)": 63.7,
            "GF中央空調": 78.0, "GF非中央空調": 68.0}


def rn_improvement(rs_before: float, rs_after: float, rsmax: float) -> float:
    """ΔRSr = (RSa − RSb)/(RSmax − RSb)。"""
    return (rs_after - rs_before) / (rsmax - rs_before)


# ------------------------------------------------------------------ 舊版 EAC 算法
def eac_indiv_2019_orig(ratios: dict, vac: float = 1.0) -> float:
    """2019 BC 原規定式2-4.14a：EAC = 0.9 − (0.25Ar1+0.13Ar2+0.06Ar3+0.03Ar4)×(2.0−Vac)。"""
    c = {1: 0.25, 2: 0.13, 3: 0.06, 4: 0.03}
    return 0.9 - sum(c[g] * r for g, r in ratios.items() if g in c) * (2.0 - vac)


def eac_indiv_rs2019(ratios: dict, vac: float = 1.0) -> float:
    """2019 RS 式2-4.10：EAC = 0.9 − (0.3Ar1+0.2Ar2+0.1Ar3+0.05Ar4)×Vac。"""
    c = {1: 0.3, 2: 0.2, 3: 0.1, 4: 0.05}
    return 0.9 - sum(c[g] * r for g, r in ratios.items() if g in c) * vac


def eac_indiv_rev(ratios: dict) -> float:
    """2019 BC 修正規定、2023 BC／RS：EAC = 1.0 − (0.39Ar1+0.29Ar2+0.25Ar3+0.12Ar4)。"""
    c = {1: 0.39, 2: 0.29, 3: 0.25, 4: 0.12}
    return 1.0 - sum(c[g] * r for g, r in ratios.items() if g in c)


def eac_small_2019_orig(cop: float, copc: float) -> float:
    """2019 BC 原規定式2-4.8（≦50USRT）：EAC = 0.9 − (COP−COPc)/COPc。"""
    return 0.9 - (cop - copc) / copc


def eac_central_2019_orig(ratio_s: float, ratio_f: float, ratio_p: float,
                          prs: float, prf: float, prp: float, prt: float,
                          rs: float = 0, rf: float = 0, rp: float = 0, rt: float = 0, rm: float = 0) -> float:
    """2019 BC 原規定式2-4.13：EAC = {PRs·主機比 + PRf·風機比 + PRp·送水比 + PRt} × R，
    R = 1 − (Rs+Rf+Rp+Rt+Rm)（各項依原表2-4.10 由使用者計算後輸入）。"""
    r = 1.0 - (rs + rf + rp + rt + rm)
    return (prs * ratio_s + prf * ratio_f + prp * ratio_p + prt) * r
