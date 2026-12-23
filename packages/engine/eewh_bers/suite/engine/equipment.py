"""由設備資料計算 EAC、EL、EEV（2024 BERS 附錄二／附錄四，並支援 2019、2023 舊規定）。

規則鍵 rule：
  "2024"      2024 BERS 附錄二（2026 版、2023 版 2025-07-01 修正後亦同）：R≤0.4、BW、EAC≥0.4
  "exist"     2024 BERS 附錄四既有建築：同 2024 並計散熱修正、節能技術營運現況、既有個別空調等級
  "2019rev"   2019 BC 修正規定：R≤0.3、α 舊表、個別 1−Σ(0.39…)Ar、≦50RT 1−EE
  "2023orig"  2023 BC/RS 原規定：同 2019rev，但非住宅個別空調 0.9×(1−Σ(0.39…)Ar)
  "2019orig"  2019 BC 原規定（OS、RN、GF 同）：ACE×(1−ΣR)、個別 0.9−Σ(0.25…)Ar(2−Vac)、≦50RT 0.9−(COP−COPc)/COPc
  "2019rs"    2019 RS：個別 0.9−Σ(0.3…)Ar·Vac，其餘同 2019orig
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from eewh_bers.suite.data import bers2024_app2 as A
from eewh_bers.suite.engine import efficiency as X
from eewh_bers.suite.engine import itemized as I

RT_KW = 3.516                         # 1 USRT = 3.516 kW（附錄二）
CHILLER_KINDS = [r[0] for r in A.CHILLER_COPC]
CHILLER_KINDS = sorted(set(CHILLER_KINDS), key=CHILLER_KINDS.index)
CSPF_KINDS = sorted({k for k, _ in A.CSPF_GRADES}, key=lambda k: ("單體" not in k, k))
VRF_KINDS = [f"VRF {k}" for k in sorted(CSPF_KINDS, key=lambda k: ("分離" not in k, "單體" in k))]
SA_UNITS = {"L/s": 1.0, "CMM": 1000 / 60, "CMH": 1000 / 3600}


RHO_AIR, CP_AIR, DT11 = 1.2, 1.005, 11.0    # 空氣密度 kg/m³、比熱 kJ/(kg·℃)、送風溫差 ℃


def sa_11(cap_kw: float) -> float:
    """11℃ 溫差風量 L/s：冷凍能力視為全顯熱，Qs = 冷凍能力 = ρ×SA×cp×ΔT → SA = 冷凍能力×1000÷(1.2×1.005×11)。"""
    return cap_kw * 1000 / (RHO_AIR * CP_AIR * DT11) if cap_kw else 0.0


def sa_design(sa_ls: float, cap_kw: float = 0.0) -> float:
    """SAi：設計風量與 11℃ 溫差風量（冷凍能力視為全顯熱，ρ1.2、cp1.005）取大者；沒填冷凍能力採設計風量。"""
    return max(sa_ls, sa_11(cap_kw)) if cap_kw else sa_ls


def sa11_formula() -> str:
    return (f"11℃溫差修正：送風機冷凍能力視為全顯熱，Qs(kW) = 冷凍能力 = ṁ × cp × ΔT = ρ × SA × cp × ΔT，"
            f"ρ = {RHO_AIR} kg/m³、cp = {CP_AIR} kJ/(kg·℃)、ΔT = {DT11:g} ℃\n"
            f"⇒ SA(L/s) = 冷凍能力 × 1000 ÷ ({RHO_AIR} × {CP_AIR} × {DT11:g})；SAi 取設備表設計風量與 SA 之大者")


SA11_MISSING = "未填冷凍能力，未做 11℃ 修正（採設計風量）"


def sa11_rows(fans, name):
    """11℃ 溫差修正計算過程（每台送風機都列）：[編號, 冷凍能力, SA 代入式, SA11, 設計風量, 採用 SAi]。
    沒填冷凍能力的列：冷凍能力／SA11 為 None、代入式為 SA11_MISSING。"""
    out = []
    for i, f in enumerate(fans):
        if not f.sa11:
            continue
        sa0 = f.sa_in or f.sa
        if not f.cap_kw:
            out.append([name(f, i), None, SA11_MISSING, None, sa0, f.sa])
            continue
        q = f"{f.cap_kw:,.3f}".rstrip("0").rstrip(".")
        out.append([name(f, i), f.cap_kw, f"{q}×1000÷({RHO_AIR}×{CP_AIR}×{DT11:g})", sa_11(f.cap_kw), sa0, f.sa])
    return out


def hr_pd(eff: float) -> float:
    """表8 熱回收設備（非盤管迴路）每股氣流壓降 (550×焓值熱回收率) − 125 Pa；eff 可填 % 或 0~1。"""
    if not eff:
        return 0.0
    e = eff / 100 if eff > 1 else eff
    return max(550 * e - 125, 0.0)
UNIT_KINDS = CHILLER_KINDS + VRF_KINDS
FAN_KINDS = ["AHU 空調箱", "MAU 外氣空調箱", "全熱交換器風機", "隱藏式FCU", "露明式FCU", "隱藏式分離式室內機", "露明式分離式室內機"]
ORIENTS = list(A.DK)
RULES = ("2024", "exist", "2019rev", "2023orig", "2019orig", "2019rs")
OLD_REV = ("2019rev", "2023orig")
HT_OPTS = {"定頻 HT1.0": None, "全變頻 HT1.1": 1.1, "部分變頻 1+0.1x": "x"}
GRADE_SRC = ["依 CSPF 判定", "1 級", "2 級", "3 級", "4 級", "5 級／無標示"]


def cspf_grade(kind: str, kw: float, cspf: float) -> int:
    """表6：依機種、額定冷氣能力與 CSPF 判定能源效率等級（1 最佳，未達 5 級下限仍以 5 級計）。"""
    for (k, lim), bounds in A.CSPF_GRADES.items():
        if k == kind and kw <= lim:
            g = 5
            for i, b in enumerate(bounds):          # bounds = 5,4,3,2,1 級下限
                if cspf >= b:
                    g = 5 - i
            return g
    raise ValueError(f"表6 無 {kind} {kw} kW 之分級")


def pipe_factor(length: float) -> float:
    for lim, f in A.VRF_PIPE_FACTOR:
        if length <= lim:
            return f
    raise ValueError("配管等效長度 >150 m 須依冷媒管路計算壓損")


# ================================================================== 中央空調（>50 USRT）
@dataclass
class Unit:                      # 冰水主機或 VRF／箱型主機
    kind: str
    rt: float                    # 單台容量 USRT
    count: int = 1
    backup: int = 0              # 其中備載台數（計入 HC，不計入 Ps）
    cop: float = 0.0             # 設計 COP；VRF 為 CSPF
    kw: Optional[float] = None   # 單台設計耗電；None → RT×3.516/COP
    ht: str = "定頻 HT1.0"
    ht_x: float = 0.0
    pipe_len: float = 0.0        # VRF 配管等效長度
    rej: str = "尚可"            # 既有建築散熱狀況
    use_iplv: bool = False
    no: str = ""                 # 設備編號
    model: str = ""              # 型號


@dataclass
class Fan:
    kind: str
    count: int
    sa: float                    # 單台最大基準送風量 L/s
    kw: float                    # 單台馬達功率 kW
    pd: float = 0.0              # 表8 附加設備壓降合計 Pa
    poles: int = 4
    no: str = ""
    model: str = ""
    cap_kw: float = 0.0          # 冷凍能力 kW（計算書列示用）
    sa_in: float = 0.0           # 設備表設計風量 L/s（11℃ 溫差修正前；0＝與 sa 相同）
    sa11: bool = False           # 有勾 11℃ 溫差修正（冷凍能力視為全顯熱）


@dataclass
class Pump:
    use: str                     # 冰水泵／冷卻水泵／熱水泵
    count: int
    kw: float
    no: str = ""
    model: str = ""


@dataclass
class Tower:
    count: int
    kw: float
    no: str = ""
    model: str = ""


@dataclass
class Facade:
    orient: str
    wall: float                  # 簷高以下立面面積 EAk
    window: float                # 透光開窗面積 OAk


@dataclass
class CentralInput:
    units: list
    fans: list = field(default_factory=list)
    pumps: list = field(default_factory=list)
    towers: list = field(default_factory=list)
    techs: list = field(default_factory=list)      # [Technique]
    ice_ratio: float = 0.0
    facades: list = field(default_factory=list)
    dk_region: str = "北部"
    roof: float = 0.0
    skylight: float = 0.0
    floors: int = 1
    afc: float = 0.0             # 空調總面積（HSC）
    acsc: Optional[float] = None
    hscc: Optional[float] = None
    load: Optional[dict] = None  # 空調負荷計算（查核表 1、2、3、5）：load_calc() 的結果；有尖峰負荷時 ACsc 自動計算


# ================================================================== 空調負荷計算（查核表）
LOAD_UNITS = {"kW": 1.0, "W": 0.001, "kcal/h": 0.001163, "Btu/h": 0.00029307, "USRT": RT_KW}
HOURS = tuple(f"{h:02d}-{h + 1:02d}" for h in range(24))


def load_calc(ld: dict) -> dict:
    """查核表3 逐時負荷 → 尖峰時刻、全熱 T／顯熱 S／潛熱 L（kW）、顯熱比、尖峰冷凍噸。
    ld["hours"]：24 列 {t, s, l}（單位 ld["unit"]）；T 空白時 T = S + L，S、L 只填一個時以 T 減出另一個。
    回傳 ld 的副本加上 rows=[(時段, T, S, L, SHR)]（kW）、peak（列索引）、peak_kw、peak_s、peak_l、shr、peak_rt。"""
    k = LOAD_UNITS.get(ld.get("unit") or "kW", 1.0)
    out = dict(ld)
    rows = []
    for i, r in enumerate((list(ld.get("hours") or []) + [{}] * 24)[:24]):
        t, s, lt = (r.get(x) for x in ("t", "s", "l"))
        t = None if t in (None, "") else float(t) * k
        s = None if s in (None, "") else float(s) * k
        lt = None if lt in (None, "") else float(lt) * k
        if t is None and (s is not None or lt is not None):
            t = (s or 0.0) + (lt or 0.0)
        elif t is not None:
            if s is None and lt is not None:
                s = t - lt
            elif lt is None and s is not None:
                lt = t - s
        rows.append((HOURS[i], t, s, lt, (s / t) if t and s is not None else None))
    out["rows"] = rows
    vals = [(r[1], i) for i, r in enumerate(rows) if r[1] is not None]
    if not vals or max(vals)[0] <= 0:
        out.update(peak=None, peak_kw=None, peak_s=None, peak_l=None, shr=None, peak_rt=None)
        return out
    pk, i = max(vals, key=lambda x: (x[0], -x[1]))
    out.update(peak=i, peak_kw=pk, peak_s=rows[i][2], peak_l=rows[i][3], shr=rows[i][4], peak_rt=pk / RT_KW)
    return out


@dataclass
class CalcResult:
    value: float
    rows: list                   # [(項目, 值, 說明)]
    tables: list = field(default_factory=list)     # [(標題, 欄名, 列)]
    checks: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    data: dict = field(default_factory=dict)       # 計算書用原始數值


def _unit_eval(u: Unit, rule: str):
    vrf = u.kind.startswith("VRF")
    if vrf:
        k = next(x for x in CSPF_KINDS if x in u.kind)
        cap_kw = u.rt * RT_KW
        copc = X.cspf_copc(k, cap_kw)
        f = (u.pipe_len if u.pipe_len <= 1 else pipe_factor(u.pipe_len)) if u.pipe_len else 1.0  # ≤1 視為已查好的修正係數
        cop = u.cop * f
    else:
        copc = X.chiller_copc(u.kind, u.rt, u.use_iplv)
        cop = u.cop
    if cop <= 0:
        raise ValueError(f"請輸入 {u.kind} 的設計 COP／CSPF")
    h = HT_OPTS.get(u.ht)
    ht = 1.0 if h is None else (1.1 if h == 1.1 else X.ht_value(False, u.ht_x))
    rej = X.HEAT_REJ.get(u.rej, 1.0) if rule == "exist" else 1.0
    run = max(u.count - u.backup, 0)
    kw = u.kw if u.kw else u.rt * RT_KW / cop
    return dict(hc=u.rt * u.count, copc=copc, cop=cop, ht=ht, rej=rej, ps=kw * run, cap_kw=u.rt * RT_KW * run,
                water=not vrf and u.kind.startswith("水冷"))


# 2019 原規定 表2-4.10 空調節能技術簡易評估表：名稱 -> (分類, (冰水AHU, 冰水FCU, 直膨VRF))
# 每格 (k, c)：節能效率 = k × r + c（r 為採用率；β3 的 r 為修正係數 b；β1 的 r 為分量儲冰率；β2 的 r 為再生能源比例 Rr）
# None＝該系統不適用；"自填"＝依計算證明在 α 欄自填
TECH19_SYS = ["冰水 AHU 系統", "冰水 FCU 系統", "直膨 VRF 系統"]
TECH19_DIRECT = "直接輸入 R 值（計算書只列合計）"
TECH19_NONE = "（請選擇節能技術）"
_A = lambda a, f, v: ((a, 0.0), (f, 0.0), None if v is None else (v, 0.0))  # noqa: E731
TECH19 = {
    TECH19_NONE: ("合計", ((0.0, 0.0),) * 3),
    TECH19_DIRECT: ("合計", ((1.0, 0.0),) * 3),
    "α1 冰水主機台數控制": ("Rs", _A(0.01, 0.01, None)),
    "α1 冰水出水溫重置": ("Rs", _A(0.01, 0.01, None)),
    "α1 主機台數控制＋出水溫重置": ("Rs", _A(0.03, 0.02, None)),
    "α2 變頻主機": ("Rs", _A(0.06, 0.04, 0.13)),
    "α3 CO2 濃度外氣量控制": ("Rs", _A(0.03, 0.04, 0.05)),
    "α4 全熱交換器（有外氣旁通自動控制）": ("Rs", _A(0.04, 0.06, 0.06)),
    "α4 全熱交換器（無外氣旁通自動控制）": ("Rs", _A(0.03, 0.05, 0.05)),
    "α5 外氣冷房系統": ("Rs", _A(0.14, 0.16, 0.12)),
    "α6 其他熱源節能系統（自填 α）": ("Rs", ("自填",) * 3),
    "α7 有 VAV／風扇可自動變速": ("Rf", _A(0.0, 0.0, 0.0)),
    "α7 無 VAV／風扇不可自動變速（負值）": ("Rf", _A(-0.23, -0.13, -0.15)),
    "α8 一次冰水變頻 VPF": ("Rp", _A(0.10, 0.12, None)),
    "α8 一次及二次冰水變頻": ("Rp", _A(0.09, 0.11, None)),
    "α8 一次定頻、二次冰水變頻": ("Rp", _A(0.07, 0.08, None)),
    "α9 一次冷卻水變頻": ("Rp", _A(0.01, 0.01, None)),
    "α10 冷卻水塔出水溫度控制": ("Rt", _A(0.05, 0.06, None)),
    "α10 冷卻水塔濕球接近溫度控制": ("Rt", _A(0.07, 0.06, None)),
    "α10 冷卻水塔最佳濕球接近溫度重置": ("Rt", _A(0.08, 0.09, None)),
    "β1 儲冰空調（採用率填分量儲冰率）": ("Rm", ((0.30, 0.0), (0.30, 0.0), (0.30, 0.0))),
    "β2 再生能源 自用型（採用率填 Rr）": ("Rm", ((16.0, 0.0),) * 3),
    "β2 再生能源 賣電型（採用率填 Rr）": ("Rm", ((8.0, 0.0),) * 3),
    "β3 完全無建築能源管理系統（負值）": ("Rm", ((0.0, -0.10), (0.0, -0.10), (0.0, -0.05))),
    "β31 BEMS 監視警報運轉計測（採用率填 b）": ("Rm", ((0.03, -0.10), (0.03, -0.10), (0.015, -0.05))),
    "β32 BEMS 能源效率計測控制管理（採用率填 b）": ("Rm", ((0.05, -0.10), (0.05, -0.10), (0.025, -0.05))),
    "β33 BEMS 最佳化策略控制（採用率填 b）": ("Rm", ((0.10, -0.10), (0.10, -0.10), (0.05, -0.05))),
    "β4 無 TAB 或 Cx（負值）": ("Rm", ((0.0, -0.15), (0.0, -0.15), (0.0, -0.08))),
    "β4 只執行 TAB": ("Rm", ((0.0, -0.05), (0.0, -0.05), (0.0, -0.03))),
    "β4 執行 TAB 及 Cx": ("Rm", ((0.0, 0.0),) * 3),
    "β5 其他（自填 α）": ("Rm", ("自填",) * 3),
}
TECH19_NOTE = ("2019 原規定 R = 1 − (Rs+Rf+Rp+Rt+Rm)：無 VAV（α7）、無 BEMS（β3）、無 TAB／Cx（β4）為負值，"
               "計算書未列時也應填入；b 為 BEMS 控制項目修正係數（冰水只控熱源 0.6、水系統或送風各 0.2，可累加）")


def tech19_value(key: str, system: str, r: float, alpha: float = 0.0):
    """回傳 (分類, 節能效率)；不適用時回傳 (分類, None)。"""
    grp, cells = TECH19.get(key, TECH19[TECH19_DIRECT])
    i = TECH19_SYS.index(system) if system in TECH19_SYS else 0
    cell = cells[i]
    if cell is None:
        return grp, None
    if cell == "自填":
        return grp, alpha * (r if r is not None else 1.0)
    k, c0 = cell
    return grp, k * r + c0


def eac_central(c: CentralInput, rule: str = "2024") -> CalcResult:
    if not c.units:
        raise ValueError("請輸入空調主機")
    ev = [_unit_eval(u, rule) for u in c.units]
    rows, notes, checks = [], [], []
    if any(u.kind.startswith("VRF") and "分離" in u.kind and u.rt * RT_KW > 71 for u in c.units):
        notes.append("表6 氣冷分離式最大級距為 71 kW，超過者沿用「高於 10.0，71.0 以下」級距之二級底標 4.62")
    ps = sum(e["ps"] for e in ev)
    pf = sum(f.kw * f.count for f in c.fans)
    pp = sum(p.kw * p.count for p in c.pumps)
    pt = sum(t.kw * t.count for t in c.towers)
    acp = ps + pf + pp + pt
    num = sum(e["hc"] * e["copc"] for e in ev)
    den = sum(e["hc"] * e["cop"] * e["ht"] * e["rej"] for e in ev)
    rs = num / den

    fan_rows, pfc_sum = [], 0.0
    for f in c.fans:
        fme = X.motor_eff(f.kw, f.poles) if f.kind.startswith(("AHU", "MAU", "全熱")) else 1.0
        if f.kind.startswith(("AHU", "MAU", "全熱")):
            one = (f.sa * 0.0021 + f.pd * f.sa / 650000) / fme
        else:
            one = X.pfc(f.kind, f.sa)
        pfc_sum += one * f.count
        fan_rows.append([f.kind, f.count, f"{f.sa:,.0f}", f"{f.kw:.2f}", f"{fme:.3f}", f"{one:.3f}", f"{f.kw / one:.2f}" if one else "—"])
    rf = pf / pfc_sum if pfc_sum else 1.0
    cool_kw = sum(e["cap_kw"] for e in ev)
    cond_kw = sum(e["cap_kw"] for e in ev if e["water"])
    ppc = 0.698 * 0.0379 * cool_kw + 0.372 * 0.0427 * cond_kw
    rp = pp / ppc if ppc and pp else 1.0
    if not c.fans:
        notes.append("未輸入風機：風機比以 1.0 計")
    all_vrf = all(u.kind.startswith("VRF") for u in c.units)
    if not c.pumps and not all_vrf:
        notes.append("未輸入水泵：送水比以 1.0 計")

    # BW
    bw, tor, hor = 1.0, 0.0, 0.0
    if c.facades:
        reg = A.DK_REGIONS.index(c.dk_region)
        oa_dk = sum(f.window * A.DK[f.orient][reg] for f in c.facades)
        ea = sum(f.wall for f in c.facades)
        bw, tor = X.bw_factor(oa_dk, ea, c.skylight, c.roof, max(c.floors, 1))
        hor = c.skylight / c.roof if c.roof else 0.0
    if rule in OLD_REV + ("2019orig", "2019rs"):
        bw = 1.0

    prs, prf, prp, prt = (p / acp for p in (ps, pf, pp, pt)) if acp else (1, 0, 0, 0)
    ace = bw * (prs * rs + prf * rf + prp * rp + prt)

    # 節能技術
    tech_tab = None
    if rule == "2019orig" or rule == "2019rs":
        grp = {"Rs": 0.0, "Rf": 0.0, "Rp": 0.0, "Rt": 0.0, "Rm": 0.0, "合計": 0.0}
        tech_tab = []
        for t in c.techs:                                # 表2-4.10（舊資料只有 R 值時以合計計）
            g, val = tech19_value(getattr(t, "key", TECH19_DIRECT), getattr(t, "system", TECH19_SYS[0]), t.r,
                                  getattr(t, "alpha", 0.0))
            if val is None:
                notes.append(f"{t.key} 不適用於{t.system}，不計")
                continue
            grp[g] += val
            tech_tab.append([getattr(t, "key", TECH19_DIRECT), getattr(t, "system", ""), f"{t.r:g}", g, f"{val:+.4f}"])
        r_sum = sum(grp.values())
        eac = ace * (1 - r_sum)
        r_text = (f"R = 1−(Rs+Rf+Rp+Rt+Rm) = 1−({grp['Rs']:.3f}+{grp['Rf']:.3f}+{grp['Rp']:.3f}+{grp['Rt']:.3f}"
                  f"+{grp['Rm']:.3f}{'+' + format(grp['合計'], '.3f') if grp['合計'] else ''}) = {1 - r_sum:.3f}")
        notes.append(TECH19_NOTE)
    else:
        rmax = 0.3 if rule in OLD_REV else A.R_MAX
        r_sum, rn = X.r_value(c.techs, rmax, c.ice_ratio, old=rule in OLD_REV)
        notes += rn
        eac = ace - r_sum
        if rule in ("2024", "exist"):
            if eac < A.EAC_MIN:
                notes.append("EAC 已取下限 0.4")
            eac = max(A.EAC_MIN, eac)
        r_text = f"R = {r_sum:.3f}（上限 {rmax}）"
        if rule == "exist":
            notes.append(X.EXIST_R_NOTE)

    acsc = c.acsc
    if c.load and c.load.get("peak_rt") and c.afc:          # 有逐時負荷：ACsc = AFc ÷ 尖峰冷凍噸
        acsc = c.afc / c.load["peak_rt"]
    if c.afc and acsc and c.hscc and rule != "exist":
        acs = c.afc / sum(e["hc"] for e in ev)
        hsc, ok = X.hsc_check(acsc, acs, c.hscc)
        checks.append((f"主機容量效率 HSC ≤ {c.hscc}", ok, f"ACs = {acs:.1f} m²/RT，HSC = {hsc:.3f}"))

    rows = [("主機總容量 ΣHC（含備載）", f"{sum(e['hc'] for e in ev):,.1f}", "USRT"),
            ("主機效率比 ΣHC·COPc/ΣHC·COP·HT", f"{rs:.3f}", ""),
            ("Ps / Pf / Pp / Pt", f"{ps:,.1f} / {pf:,.1f} / {pp:,.1f} / {pt:,.1f}", "kW"),
            ("PRs / PRf / PRp / PRt", f"{prs:.3f} / {prf:.3f} / {prp:.3f} / {prt:.3f}", ""),
            ("風機比 ΣPF/ΣPFc", f"{rf:.3f}", f"ΣPFc = {pfc_sum:,.2f} kW"),
            ("送水比 ΣPP/ΣPPc", f"{rp:.3f}", "VRF 系統無送水" if all_vrf else f"ΣPPc = {ppc:,.2f} kW"),
            ("TOR / HOR / BW", f"{tor:.3f} / {hor:.3f} / {bw:.3f}", "TOR<0.5 時 BW=1"),
            ("ACE", f"{ace:.3f}", ""), ("節能技術", r_text, ""), ("EAC", f"{eac:.3f}", "")]
    if c.load and c.load.get("peak_rt"):
        ld = c.load
        rows.insert(1, ("尖峰空調負荷（查核表3）", f"{ld['peak_kw']:,.1f} kW＝{ld['peak_rt']:,.2f} USRT",
                        f"{ld['rows'][ld['peak']][0]} 時段" + (f"，ACsc = {acsc:,.2f} m²/USRT" if acsc and c.afc else "")))
    elif c.load:
        notes.append("已勾選空調負荷計算，但查核表3 逐時負荷未填，HSC 無法自動計算")
    summary_rows = rows

    def f2(x, d=2):
        return f"{x:,.{d}f}"

    def nm(o, i, pre):
        return o.no or f"{pre}-{i + 1:02d}"

    tables = []
    unit_rows = []
    for i, (u, e) in enumerate(zip(c.units, ev)):
        cap = u.rt * RT_KW
        unit_rows.append([nm(u, i, "CH"), u.model or "—", u.kind, f"{u.count}" + (f"（備用 {u.backup}）" if u.backup else ""),
                          f2(cap, 1), f2(e["ps"] / max(u.count - u.backup, 1)) if e["ps"] else "—",
                          f2(e["cop"]), f2(e["copc"]), f2(e["ht"])])
    tables.append(("中央空調主機性能係數 COP", ["設備編號", "型號", "機種", "台數", "製冷容量 kW", "總耗電輸入功率 kW",
                                         "性能係數 COPi", "性能係數基準 COPci", "HTi"], unit_rows))
    num_t = " + ".join(f"{e['hc'] * RT_KW:,.1f}×{e['copc']:.2f}" for e in ev)
    den_t = " + ".join(f"{e['hc'] * RT_KW:,.1f}×{e['cop']:.2f}×{e['ht'] * e['rej']:.2f}" for e in ev)
    tables.append(("主機效率", ["Σ(HCi×COPci)/Σ(HCi×COPi×HTi)", "結果"], [[f"({num_t}) / ({den_t})", f"{rs:.3f}"]]))
    ps_rows = [[nm(u, i, "CH"), u.model or "—", u.count - u.backup, f2(e["ps"] / max(u.count - u.backup, 1)),
                f2(e["ps"])] for i, (u, e) in enumerate(zip(c.units, ev))]
    tables.append(("熱源系統", ["設備編號", "型號", "台數（不含備用）", "耗電量 kW", "小計 kW"],
                   ps_rows + [["熱源系統之設計功率 Ps", "", "", "", f2(ps)]]))

    big = [f for f in c.fans if f.kind.startswith(("AHU", "MAU", "全熱"))]
    small = [f for f in c.fans if not f.kind.startswith(("AHU", "MAU", "全熱"))]
    for title, grp, pre in (("送風系統（空調箱）", big, "AH"), ("送風系統（冰水送風機／室內機）", small, "FC")):
        if not grp:
            continue
        rows = [[nm(f, i, pre), f.model or "—", f.count, f2(f.cap_kw, 3) if f.cap_kw else "—", f2(f.kw, 3),
                 f2(f.kw * f.count, 3)] for i, f in enumerate(grp)]
        tot_cap = sum(f.cap_kw * f.count for f in grp)
        tables.append((title, ["設備編號", "型號", "台數", "冷凍能力 kW", "耗電 kW", "小計 kW"],
                       rows + [[f"送風系統之設計功率 Pf = {sum(f.kw * f.count for f in grp):,.3f} kW", "", "",
                                f"總冷凍能力 {tot_cap:,.3f}" if tot_cap else "", "", ""]]))
    def sa_cols(grp):
        """有 11℃ 溫差修正時，SAi 分兩欄：設備表設計風量、11℃溫差修正後採用值。"""
        if any(f.sa11 and f.cap_kw for f in grp):
            return ["設計 SAi L/s", "11℃溫差修正 SAi L/s"], lambda f: [f"{f.sa_in or f.sa:,.0f}", f"{f.sa:,.0f}"]
        return ["SAi L/s"], lambda f: [f"{f.sa:,.0f}"]

    if small:
        rows, tot = [], 0.0
        hs, sv = sa_cols(small)
        for i, f in enumerate(small):
            one = X.pfc(f.kind, f.sa)
            k = one / f.sa if f.sa else 0.0
            tot += one * f.count
            rows.append([nm(f, i, "FC"), *sv(f), f"{k:.6f}", f.count, f2(one, 3), "100", f2(one, 3)])
        tables.append(("PFci 送風系統統計（冰水送風機／室內機）", ["設備編號", *hs, "常數", "台數", "PWi", "FMe %", "PFci"],
                       rows + [["ΣPFci", *[""] * (len(hs) + 4), f2(tot, 2)]]))
    if big:
        rows, tot = [], 0.0
        hs, sv = sa_cols(big)
        for i, f in enumerate(big):
            fme = X.motor_eff(f.kw, f.poles)
            aa = f.pd * f.sa / 650000
            pw = f.sa * 0.0021 + aa
            tot += pw / fme * f.count
            rows.append([nm(f, i, "AH"), *sv(f), "0.0021", f.count, f"{f.pd:,.0f}", f2(aa, 3), f2(pw, 3),
                         f"{fme * 100:.1f}", f2(pw / fme, 3)])
        tables.append(("PFci 送風系統統計（空調箱）", ["設備編號", *hs, "常數", "台數", "PD Pa", "A", "PWi", "FMe %", "PFci"],
                       rows + [["ΣPFci", *[""] * (len(hs) + 6), f2(tot, 2)]]))
    r11 = sa11_rows(big, lambda f, i: nm(f, i, "AH")) + sa11_rows(small, lambda f, i: nm(f, i, "FC"))
    if r11:
        tables.append(("11℃ 溫差修正 SAi 計算", ["設備編號", "冷凍能力 kW（全顯熱）", "SA = 冷凍能力×1000÷(ρ×cp×ΔT)",
                                             "11℃ 溫差風量 L/s", "設計風量 L/s", "採用 SAi L/s"],
                       [[a, f2(b, 3) if b else "—", e, f"{s:,.0f}" if s else "—", f"{x:,.0f}", f"{y:,.0f}"]
                        for a, b, e, s, x, y in r11]))
        notes.append(sa11_formula().replace("\n", "；"))
        if any(r[1] is None for r in r11):
            notes.append("11℃溫差修正：部分送風機未填冷凍能力，SAi 暫採設計風量；請在送風系統設備表填「冷凍能力 kW」。")

    if c.pumps:
        rows = [[p.no or f"P-{i + 1:02d}", p.model or "—", p.use, p.count, f2(p.kw), f2(p.kw * p.count)]
                for i, p in enumerate(c.pumps)]
        tables.append(("送水系統", ["設備編號", "型號", "用途", "台數（不含備用）", "耗電 kW", "小計 kW"],
                       rows + [["送水系統之設計功率 Pp（備用設備不採計耗電）", "", "", "", "", f2(pp)]]))
    sw_rows = []
    for i, (u, e) in enumerate(zip(c.units, ev)):
        if e["cap_kw"]:
            sw_rows.append(["冰水 SWci", nm(u, i, "CH"), u.count - u.backup, f2(e["cap_kw"], 1), "0.0379",
                            f2(0.0379 * e["cap_kw"], 2)])
    for i, (u, e) in enumerate(zip(c.units, ev)):
        if e["cap_kw"] and e["water"]:
            sw_rows.append(["冷卻水 SWhi", nm(u, i, "CH"), u.count - u.backup, f2(e["cap_kw"], 1), "0.0427",
                            f2(0.0427 * e["cap_kw"], 2)])
    sw_rows.append([f"PPci = 0.698×ΣSWci + 0.372×ΣSWhi = 0.698×{0.0379 * cool_kw:,.2f} + 0.372×{0.0427 * cond_kw:,.2f}",
                    "", "", "", "", f2(ppc, 2)])
    if c.pumps:
        tables.append(("PPci 送水系統統計（水泵）", ["項目", "主機編號", "台數", "冷凍能力 kW", "常數 L/s", "送水量 L/s"], sw_rows))
    if c.towers:
        rows = [[t.no or f"CT-{i + 1:02d}", t.model or "—", t.count, f2(t.kw), f2(t.kw * t.count)]
                for i, t in enumerate(c.towers)]
        tables.append(("冷卻水塔系統", ["設備編號", "型號", "台數", "耗電 kW", "小計 kW"],
                       rows + [["冷卻水塔系統之設計功率 Pt", "", "", "", f2(pt)]]))
    if rule != "2019orig" and rule != "2019rs" and any(u.backup for u in c.units):
        notes.append("備載主機計入 ΣHC，不計入 Ps")
    if tech_tab:
        tables.append(("節能技術（表2-4.10）", ["技術", "系統", "採用率／係數", "分類", "節能效率"], tech_tab))
    hsc_d = None
    if c.afc and acsc and c.hscc and rule != "exist":
        acs = c.afc / sum(e["hc"] for e in ev)
        hsc_d = dict(afc=c.afc, acs=acs, acsc=acsc, hsc=acsc / acs, hscc=c.hscc,
                     load=c.load if c.load and c.load.get("peak_rt") else None)
    data = dict(units=list(zip(c.units, ev)), fans=c.fans, pumps=c.pumps, towers=c.towers, techs=c.techs,
                ps=ps, pf=pf, pp=pp, pt=pt, acp=acp, prs=prs, prf=prf, prp=prp, prt=prt, rs=rs, rf=rf, rp=rp,
                pfc_sum=pfc_sum, ppc=ppc, cool_kw=cool_kw, cond_kw=cond_kw, bw=bw, tor=tor, hor=hor, ace=ace,
                r_sum=r_sum, r_text=r_text, eac=eac, hc=sum(e["hc"] for e in ev), hsc=hsc_d, rule=rule,
                tech_tab=tech_tab, ice=c.ice_ratio, load=c.load)
    return CalcResult(eac, summary_rows, tables, checks, notes, data)


# ================================================================== ≦50 USRT 小型中央空調
@dataclass
class SmallSys:
    name: str
    area: float
    grade: str = "1 級"          # 能效等級
    ht: float = 1.0
    cop: float = 0.0             # 舊規定／既有分級前
    copc: float = 0.0
    intermittent: bool = False


def eac_small(s: SmallSys, rule: str, bw: float = 1.0) -> float:
    inac = A.INAC_INTERMITTENT if s.intermittent else 1.0
    g = int(s.grade[0]) if s.grade[0].isdigit() and int(s.grade[0]) <= 3 else None
    if rule == "2019orig" or rule == "2019rs":
        return I.eac_small_2019_orig(s.cop, s.copc)
    if rule in OLD_REV:
        return 1.0 - A.EE_GRADE.get(g, 0.0)
    if rule == "exist" and g is None and s.cop:
        return X.exist_eac_small_old(s.cop, s.copc, s.ht, inac)
    return X.eac_small_central(g, s.ht, inac, bw)


# ================================================================== 個別空調
@dataclass
class IndivUnit:
    name: str
    kind: str                    # 氣冷分離式 / 氣冷單體式 / 水冷式
    kw: float                    # 單台額定冷氣能力 kW
    count: int = 1
    area: float = 0.0            # 服務面積
    grade_src: str = "依 CSPF 判定"
    cspf: float = 0.0
    year: int = 0                # 既有建築：製造年份
    inverter: bool = True
    poor_rej: bool = False


def indiv_grade(u: IndivUnit, rule: str) -> int:
    if rule == "exist" and u.year and u.year <= 2016:
        return X.exist_indiv_grade(u.year, u.inverter, None, u.poor_rej)
    if u.grade_src.startswith("依"):
        if not u.cspf:
            return 5
        g = cspf_grade(u.kind, u.kw, u.cspf)
    else:
        g = int(u.grade_src[0])
    if rule == "exist" and u.poor_rej:
        g = min(5, g + 1)
    return g


def eac_individual(units: list, rule: str, residential: bool, intermittent: bool = False,
                   vac: float = 1.0, bw: float = 1.0) -> CalcResult:
    if not units:
        raise ValueError("請輸入個別空調機")
    use_area = all(u.area for u in units)
    w = [(u.area if use_area else u.count * u.kw) for u in units]
    tot = sum(w)
    grades = [indiv_grade(u, rule) for u in units]
    ratios = {}
    for g, x in zip(grades, w):
        if g <= 4:
            ratios[g] = ratios.get(g, 0.0) + x / tot
    inac = A.INAC_INTERMITTENT if intermittent else 1.0
    if rule in ("2024", "exist"):
        eac = X.eac_individual(ratios, residential, inac, bw)
        f = "BW(1−ΣE·Ar)" if residential else "0.9·BW(1−ΣE·Ar·INAC)"
    elif rule == "2019rev" or (rule == "2023orig" and residential):
        eac, f = I.eac_indiv_rev(ratios), "1−(0.39,0.29,0.25,0.12)·Ar"
    elif rule == "2023orig":
        eac, f = 0.9 * I.eac_indiv_rev(ratios), "0.9×[1−(0.39,0.29,0.25,0.12)·Ar]（2023 原規定式2-4.16b）"
    elif rule == "2019orig":
        eac, f = I.eac_indiv_2019_orig(ratios, vac), "0.9−(0.25,0.13,0.06,0.03)·Ar·(2−Vac)"
    else:
        eac, f = I.eac_indiv_rs2019(ratios, vac), "0.9−(0.3,0.2,0.1,0.05)·Ar·Vac"
    if not ratios and rule in ("2024", "exist", "2023orig"):
        eac = 0.8 if rule == "2023orig" else A.EAC_DEFAULT_NO_PROOF["住宅" if residential else "非住宅"]
        f = f"全部無能源效率標示，令 EAC＝{eac:g}"
    rows = [(f"{g} 級比例 Ar{g}", f"{ratios.get(g, 0):.3f}", "") for g in (1, 2, 3, 4)]
    rows.append(("比例依據", "服務面積" if use_area else "冷氣能力×台數", ""))
    rows.append(("EAC", f"{eac:.3f}", f))
    tab = [[u.name or "-", u.kind, f"{u.kw:.1f}", u.count, f"{u.area:,.1f}" if u.area else "—",
            f"{u.cspf:.2f}" if u.cspf else "—", f"{g} 級"] for u, g in zip(units, grades)]
    notes = []
    if any(g == 5 for g in grades):
        notes.append("5 級或無標示機種不計節能（Ar 以 0 計）")
    data = dict(units=list(zip(units, grades)), ratios=ratios, use_area=use_area, eac=eac, formula=f, rule=rule,
                residential=residential, area=sum(u.area for u in units))
    return CalcResult(eac, rows, [("個別空調", ["名稱", "機種", "kW", "台數", "面積", "CSPF", "等級"], tab)], [], notes, data)


# ================================================================== EL
def el_rooms(rows: list, el_min: float = A.EL_MIN) -> CalcResult:
    rooms = {}
    for i, r in enumerate(rows):
        name = r.get("room") or f"#{i + 1}"
        if name not in rooms:
            if not r.get("area"):
                continue
            rooms[name] = X.LightingRoom(r["space"], r["area"], [], A.BETA[r.get("beta") or "無"], r.get("h") or 0.0,
                                         r.get("lpd"))
        if r.get("n"):
            rooms[name].fixtures.append((r["n"], r.get("w") or 0))
    if not rooms:
        raise ValueError("請輸入照明空間（面積 > 0）")
    el, det = X.el_value(list(rooms.values()), el_min)
    tab = [[n, d["space"], f"{d['area']:,.1f}", f"{d['power']:,.0f}", f"{d['actual_lpd']:.2f}", f"{d['lpd']:.1f}",
            f"{rooms[n].beta:.2f}"] for n, d in zip(rooms, det)]
    num = sum(d["power"] * rooms[n].beta for n, d in zip(rooms, det))
    den = sum(d["lpd"] * d["area"] for d in det)
    rows = [("Σ(n·w·β)", f"{num:,.0f}", "W"), ("Σ(LPD·A)", f"{den:,.0f}", "W"), ("EL", f"{el:.3f}", f"下限 {el_min}")]
    return CalcResult(el, rows, [("照明空間", ["空間", "類型", "面積", "功率 W", "實際 LPD", "基準 LPD", "β"], tab)],
                      [("附錄四抽樣：最大空間類型面積 ≥ 50%（既有建築抽樣時）", X.el_sample_ok(list(rooms.values())), "")])


# ================================================================== EEV（依外殼指標值）
EEV_METHODS = ["ENVLOAD（空調型建築）", "Req 等價開窗率（住宿類）", "AWSG（學校類）", "AWSG（大型空間）",
               "SF 窗平均遮陽係數（住宿類，依立面開窗率）", "其他指標（自填基準／極限）"]


def uaf_sf_row(x: float):
    """分項規範（海拔 <800m）依立面開窗率 X（0~1）取 (Uafc, Uafmin, SF住宿c, SF非住宿c, SF住宿min, SF非住宿min)。"""
    for hi, lo, vals in A.UAF_SF:
        if x > lo or lo == 0.0:
            return vals
    return A.UAF_SF[-1][2]


def eev_calc(method: str, region: str, value: float, kind: str = "", row_house: bool = False, x: float = 0.0,
             base: float = 0.0, lim: float = 0.0) -> CalcResult:
    if method.startswith("ENVLOAD"):
        base, lim = A.ENVLOAD[kind][region]
        a, label = 1.0, "ENVLOAD"
    elif method.startswith("Req"):
        b, lr, lo = A.REQ[region]
        base, lim = b, (lr if row_house else lo)
        a, label = (0.8 if row_house else 1.0), "Req"
    elif method.startswith("AWSG（學校"):
        base, lim = A.AWSG_SCHOOL[region]
        a, label = 1.0, "AWSG"
    elif method.startswith("AWSG（大型"):
        (p, q, r), (p2, q2, r2) = A.AWSG_LARGE[region]
        base, lim = p * x * x + q * x + r, p2 * x * x + q2 * x + r2
        a, label = 1.0, "AWSG"
    elif method.startswith("SF"):
        r = uaf_sf_row(x)
        base, lim = r[2], r[4]
        a, label = 1.0, "SF"
    else:
        a, label = 1.0, "指標"
    if base == lim:
        raise ValueError("基準值與極限值不可相同")
    eev = min(1.0, a * (base - value) / (base - lim))
    rows = [(f"設計值 {label}", f"{value:,.2f}", ""), ("基準值", f"{base:,.2f}", ""), ("極限值", f"{lim:,.2f}", "")]
    if a != 1.0:
        rows.append(("係數 α", a, "透天或連棟"))
    rows.append(("EEV = α(基準−設計)/(基準−極限)", f"{eev:.3f}", "上限 1.0"))
    checks = [(f"技術規則 {label} < 基準值 {base:,.1f}", value < base, "")] if not method.startswith("其他") else []
    return CalcResult(eev, rows, [], checks, [])
