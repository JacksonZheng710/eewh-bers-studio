"""2024 BERS 附錄二（新建）與附錄四（既有建築現場診斷）之 EEV／EAC／EL 計算。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Sequence

from eewh_bers.suite.data import bers2024_app2 as A

# ================================================================== EEV 外殼
def eev_from_envload(ev: float, evc: float, evmin: float) -> float:
    """EEV = (EVc − EV)/(EVc − EVmin)，上限 1.0（下限不設，負值表示不合基準）。"""
    return min(1.0, (evc - ev) / (evc - evmin))


def envload_limits(kind: str, region: str) -> tuple[float, float]:
    return A.ENVLOAD[kind][region]


# ================================================================== EAC 空調（新建）
def chiller_copc(kind: str, rt: float, use_iplv: bool = False) -> float:
    for k, lo, hi, copc, iplv in A.CHILLER_COPC:
        if k == kind and lo <= rt < hi:
            return (iplv if use_iplv else copc) or copc
    raise KeyError(f"表5 無 {kind} {rt}RT")


def cspf_copc(kind: str, kw: float) -> float:
    """表6：無風管空調機以 CSPF 二級底標為 COPc。"""
    for (k, lim), grades in A.CSPF_GRADES.items():
        if k == kind and kw <= lim:
            return grades[3]
    if "分離" in kind:                       # 表6 最大級距 71 kW；大型 VRF 室外機沿用最大級距（實務作法）
        return max(((lim, g) for (k, lim), g in A.CSPF_GRADES.items() if k == kind))[1][3]
    lims = [lim for (k, lim) in A.CSPF_GRADES if k == kind]
    hint = "（VRF 室外機請選「氣冷分離式」）" if "單體" in kind else ""
    raise ValueError(f"表6 {kind} 只適用 ≤{max(lims):g} kW，此機 {kw:.1f} kW 超出範圍{hint}")


def motor_eff(kw: float, poles: int = 4, enclosed: bool = True) -> float:
    """表7：取不小於額定輸出之最近級距（小數）。"""
    for rated in sorted(A.MOTOR_EFF):
        if kw <= rated:
            return A.MOTOR_EFF[rated][poles][0 if enclosed else 1] / 100
    return A.MOTOR_EFF[200][poles][0 if enclosed else 1] / 100


PW_FACTOR = {"隱藏式FCU": 0.000841, "露明式FCU": 0.000663, "隱藏式分離式室內機": 0.000448,
             "露明式分離式室內機": 0.000194}


def pfc(kind: str, sa: float, pd_fd: Sequence[tuple[float, float]] = (), fme: float = 1.0) -> float:
    """式14：風機耗電基準 PFc = PW/FMe。kind="AHU" 時 PW = SA×0.0021 + Σ(PD×Fd/650000)。"""
    if kind == "AHU":
        pw = sa * 0.0021 + sum(pd * fd / 650000 for pd, fd in pd_fd)
        return pw / fme
    return sa * PW_FACTOR[kind]          # FCU、分離式 FMe = 1


def ppc(cooling_kw: float, heating_kw: float = 0.0) -> float:
    """式13：PPc = 0.698×SWc + 0.372×SWh，SWc = 0.0379 L/s·kW、SWh = 0.0427 L/s·kW。"""
    return 0.698 * 0.0379 * cooling_kw + 0.372 * 0.0427 * heating_kw


def bw_factor(oa_dk_sum: float, ea_sum: float, oah: float = 0.0, eah: float = 0.0, fn: int = 1) -> tuple[float, float]:
    """式7：回傳 (BW, TOR)。TOR = Σ(OAk·Dk)/ΣEAk；TOR < 50% 時 BW = 1。"""
    tor = oa_dk_sum / ea_sum if ea_sum else 0.0
    if tor < 0.5:
        return 1.0, tor
    hor = oah / eah if eah else 0.0
    return max(1.0, 1.0 + (tor - 0.5) / 1.5 + hor / fn), tor


def ht_value(all_variable: bool = False, x: float = 0.0) -> float:
    """HTi：全部壓縮機變轉速（且符合台數條件）→ 1.1；否則 1.0 + 0.1x（≤1.1）。"""
    return 1.1 if all_variable else min(1.1, 1.0 + 0.1 * x)


@dataclass
class Chiller:
    hc: float          # 容量 USRT（含備載）
    cop: float         # 設計 COP
    copc: float        # 基準 COPc
    ht: float = 1.0
    heat_rej: float = 1.0   # 既有建築散熱修正（附錄四：極差 0.8／不良 0.9／尚可 1.0）


@dataclass
class Technique:
    key: str                  # ALPHA 鍵
    system: str = "AHU"       # AHU / FCU / VRF
    r: float = 1.0            # 採用率
    region: str = "北部"
    status: float = 1.0       # 既有建築營運現況：故障 0、不良 0.5、尚可 1
    bems_heat_only: bool = False   # BEMS 只控熱源時以 60% 計
    desc: str = ""            # 採用情形說明（計算書優惠計算申請表用）


def alpha_of(t: Technique, old: bool = False) -> Optional[float]:
    desc, ahu, fcu, vrf = (A.ALPHA_OLD.get(t.key) if old else None) or A.ALPHA[t.key]
    v = {"AHU": ahu, "FCU": fcu, "VRF": vrf}[t.system]
    if isinstance(v, dict):
        v = v[t.region]
    return v


def r_value(techs: Sequence[Technique], r_max: float = A.R_MAX, ice_melt_ratio: float = 0.0,
            old: bool = False) -> tuple[float, list]:
    """式6：R = Σ αi × ri（α3/α4/α5 同時兩項 ×0.9、三項 ×0.8），0 ≤ R ≤ r_max。"""
    notes, parts, grp = [], [], []
    for t in techs:
        a = alpha_of(t, old)
        if a is None:
            notes.append(f"{t.key} 不適用於 {t.system}")
            continue
        if t.key.startswith("a8") and t.bems_heat_only:
            a *= 0.6
        v = a * t.r * t.status
        (grp if t.key in A.ALPHA_GROUP_345 else parts).append(v)
    if len(grp) == 2:
        grp = [g * 0.9 for g in grp]
    elif len(grp) >= 3:
        grp = [g * 0.8 for g in grp]
    r = sum(parts) + sum(grp) + 0.4 * ice_melt_ratio   # α11 儲冰 = 0.4 × 融冰比
    return max(0.0, min(r_max, r)), notes


@dataclass
class CentralAC:
    chillers: list = field(default_factory=list)        # [Chiller]
    ps: float = 0.0
    pf: float = 0.0
    pp: float = 0.0
    pt: float = 0.0
    pf_design: float = 0.0       # ΣPFi
    pf_base: float = 0.0         # ΣPFci
    pp_design: float = 0.0       # ΣPPi
    pp_base: float = 0.0         # ΣPPci
    bw: float = 1.0
    r: float = 0.0


@dataclass
class EACResult:
    eac: float
    ace: float
    parts: dict
    notes: list = field(default_factory=list)


def eac_central(c: CentralAC, eac_min: float = A.EAC_MIN, apply_bw: bool = True) -> EACResult:
    """式4–5：EAC = BW·{PRs·[ΣHC·COPc/ΣHC·COP·HT] + PRf·ΣPF/ΣPFc + PRp·ΣPP/ΣPPc + PRt} − R，EAC ≥ 0.4。"""
    acp = c.ps + c.pf + c.pp + c.pt
    prs, prf, prp, prt = (p / acp for p in (c.ps, c.pf, c.pp, c.pt))
    num = sum(ch.hc * ch.copc for ch in c.chillers)
    den = sum(ch.hc * ch.cop * ch.ht * ch.heat_rej for ch in c.chillers)
    rs = num / den
    rf = c.pf_design / c.pf_base if c.pf_base else 1.0
    rp = c.pp_design / c.pp_base if c.pp_base else 1.0
    ace = (c.bw if apply_bw else 1.0) * (prs * rs + prf * rf + prp * rp + prt)
    eac = max(eac_min, ace - c.r)
    notes = ["已取下限 0.4"] if ace - c.r < eac_min else []
    return EACResult(eac, ace, dict(PRs=prs, PRf=prf, PRp=prp, PRt=prt, 主機=rs, 風機=rf, 送水=rp), notes)


def hsc_check(acsc: float, acs: float, hscc: float) -> tuple[float, bool]:
    """主機容量效率 HSC = ACsc/ACs ≤ HSCc。"""
    hsc = acsc / acs
    return hsc, hsc <= hscc


def eac_small_central(ee_grade: Optional[int], ht: float = 1.0, inac: float = 1.0, bw: float = 1.0) -> float:
    """式15（≦50 USRT）：EAC = BW(1 − EE·HT·INAC)。"""
    ee = A.EE_GRADE.get(ee_grade, 0.0) if ee_grade else 0.0
    return bw * (1 - ee * ht * inac)


def eac_individual(ratios: dict, residential: bool, inac: float = 1.0, bw: float = 1.0) -> float:
    """式16：ratios = {等級: 面積或台數比}。住宅 EAC = BW(1 − ΣE·Ar)；非住宅 0.9·BW(1 − ΣE·Ar·INAC)。"""
    s = sum(A.INDIV_GRADE[g] * r for g, r in ratios.items() if g in A.INDIV_GRADE)
    if residential:
        return bw * (1 - s)
    return 0.9 * bw * (1 - s * inac)


def eac_weighted(parts: Sequence[tuple[float, float]]) -> float:
    """多系統：依空調面積加權 [(面積, EAC), ...]。"""
    tot = sum(a for a, _ in parts)
    return sum(a * e for a, e in parts) / tot


# ================================================================== EAC 既有建築（附錄四）
EXIST_QUALITATIVE = {      # 2-1 中央空調書圖嚴重不全：定性判斷
    "尚可": (0.8, 1.0, 1.3),
    "不良": (1.0, 1.5, 1.6),
    "極差": (1.5, 2.0, 1.9),
}
HEAT_REJ = {"尚可": 1.0, "不良": 0.9, "極差": 0.8}
OP_STATUS = {"尚可": 1.0, "不良": 0.5, "故障": 0.0}
FAN_SHARE_MISSING = {"AHU": 0.55, "PAH+FCU": 0.35, "VRF": 0.25}   # 缺風機資料時 Pf 占主機功率
FAN_RATIO_MISSING = 1.1


def heat_rej_from_approach(dt: float) -> str:
    """水冷冰水機冷凝趨近溫度：>6℃ 極差、4~5℃ 不良、≤3℃ 尚可。"""
    if dt > 6:
        return "極差"
    if dt > 3:
        return "不良"
    return "尚可"


def exist_eac_small_labelled(ee_grade: Optional[int], ht: float = 1.0, inac: float = 1.0) -> float:
    """2-3：≦50 USRT 能效分級後製造：EAC = 1 − EE·HT·INAC。"""
    return eac_small_central(ee_grade, ht, inac)


def exist_eac_small_old(cop: float, copc: float, ht: float = 1.0, inac: float = 1.0) -> float:
    """2-3：≦50 USRT 能效分級前製造：EAC = 0.8 − (COP·HT·INAC − COPc)/COPc。"""
    return 0.8 - (cop * ht * inac - copc) / copc


def exist_indiv_grade(made_year: int, inverter: bool, label_grade: Optional[int] = None, poor_heat_rej: bool = False) -> int:
    """2-4：既有個別空調等級認定（散熱不良降一級，最低 5 級）。"""
    if made_year <= 2010:
        g = 4 if inverter else 5
    elif made_year <= 2016:
        g = 3 if inverter else 5
    else:
        g = label_grade if label_grade else 5
    if poor_heat_rej:
        g = min(5, g + 1)
    return g


EXIST_R_NOTE = "附錄四式中 R 上限為 0.4，但表4 寫 R<0.3；程式採 0.4，審查時請依審查單位見解"


# ================================================================== EL 照明
def lpd_base(space: str, ceiling_h: float = 0.0) -> float:
    """表11 LPD 基準；可加成之空間樓高 >7m 時每增 3.5m 加 20%（註2，未滿 3.5m 不加）。"""
    lpd, hi = A.LPD[space]
    if hi and ceiling_h > 7:
        steps = int((ceiling_h - 7) / 3.5 + 1e-9)       # 滿 3.5m 才算一層（10.5m +20%、9m 不加）
        lpd *= 1 + 0.2 * steps
    return lpd


@dataclass
class LightingRoom:
    space: str
    area: float
    fixtures: list = field(default_factory=list)   # [(數量 n, 單燈功率 w)]
    beta: float = 1.0
    ceiling_h: float = 0.0
    lpd: Optional[float] = None      # 直接指定基準


def el_value(rooms: Sequence[LightingRoom], el_min: float = A.EL_MIN) -> tuple[float, list]:
    """EL = Σ(n·w·β) / Σ(LPD·A)，下限 0.4。回傳 (EL, 各室明細)。"""
    num = den = 0.0
    rows = []
    for r in rooms:
        lpd = r.lpd if r.lpd is not None else lpd_base(r.space, r.ceiling_h)
        p = sum(n * w for n, w in r.fixtures)
        num += p * r.beta
        den += lpd * r.area
        rows.append(dict(space=r.space, area=r.area, power=p, lpd=lpd, actual_lpd=p / r.area if r.area else 0))
    el = max(el_min, num / den) if den else 1.0
    return el, rows


def el_sample_ok(rooms: Sequence[LightingRoom]) -> bool:
    """附錄四 3：抽樣中最大空間類型面積須占抽樣面積 50% 以上。"""
    by = {}
    for r in rooms:
        by[r.space] = by.get(r.space, 0) + r.area
    tot = sum(by.values())
    return tot > 0 and max(by.values()) >= 0.5 * tot
