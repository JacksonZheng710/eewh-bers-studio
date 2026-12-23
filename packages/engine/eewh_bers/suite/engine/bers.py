"""2024 年版 BERS 建築能效評估計算引擎。

涵蓋：
- BERSn（新建建築，第 3 章）：EEI → SCOREEE、評分尺度、EUI*、CEI*、TEUI、ESR、等級
- BERSe（既有建築電費單法，4-1）：EUI* → SCOREEE
- E-BERSe（既有建築專家評估法，4-2）：SI* → SCOREEE、EUI* 倒算
- 3-8 再生能源優惠（A：PV 面積法、B：發電量法）、4-2 再生能源修正

所有中間值保留完整精度，顯示時再四捨五入；手冊例題的權重 a、b、c 取小數兩位，
可用 round_weights=True 重現手冊數字。
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Optional, Sequence

from eewh_bers.suite.data import bers2024 as D

# ------------------------------------------------------------------ 等級
GRADES = ((90, "1+"), (80, "1"), (70, "2"), (60, "3"), (50, "4"), (40, "5"), (20, "6"))

# 電力排碳係數預設值（能源署公告，kgCO2e/kWh）。每年公告更新時只改這裡；使用者也可在各方法的 β1／γ 欄位自行修改
BETA1 = 0.467
GRADE_NOTES = {
    "1+": "近零碳建築", "1": "", "2": "", "3": "", "4": "", "5": "", "6": "", "7": "",
}


def grade_of(score: float) -> str:
    for lo, g in GRADES:
        if score >= lo:
            return g
    return "7"


def _step(table, x):
    """((上限, 值), ...) 依 x ≤ 上限 取值。"""
    for limit, v in table:
        if x <= limit:
            return v
    return table[-1][1]


# ------------------------------------------------------------------ 基準值查表
@dataclass
class Baseline:
    code: str
    intermittent: bool
    aeui: float
    leui: float
    eeui: float
    ur: float
    geui: Optional[float]


def baseline(code: str, zone: str = "A", intermittent: bool = False) -> Baseline:
    """由附錄一表A 取 AEUI/LEUI/EEUI/UR/GEUI。M5/M6/M7 依手冊轉用 B2/C2/L1。"""
    code = D.ALIASES.get(code, code)
    c = D.CATEGORIES[code]
    row = c["inter"] if intermittent else c["full"]
    if row is None:
        mode = "間歇空調" if intermittent else "全年空調"
        raise ValueError(f"{code} 無{mode}型基準值")
    ur = c["ur"][D.ZONES.index(zone)]
    if ur is None:
        raise ValueError(f"{code} 不適用於 {zone} 區")
    g = D.GEUI.get(code, (None, None))[1 if intermittent else 0]
    return Baseline(code, intermittent, *row, ur, g)


def es_value(group: str, area: float) -> float:
    """表3.2 外殼最大空調節能率 Es（依地上樓地板面積）。"""
    es4, _ = D.ES_YOH[group]
    for i, brk in enumerate(D.ES_AREA_BREAKS):
        if area < brk:
            return es4[i]
    return es4[-1]


def yoh_value(group: str) -> Optional[float]:
    return D.ES_YOH[group][1]


def elevator_eel(floors: int, speed: Optional[float] = None) -> float:
    """表3.1 電梯耗電量基準 Eel。30F 以下依服務樓層數；31F 以上依額定速度就近讀取。"""
    if floors <= 30:
        return _step(D.ELEVATOR_EEL_BY_FLOORS, max(floors, 2))
    if speed is None:
        return D.ELEVATOR_EEL_HIGHRISE_BY_SPEED[0][1]
    return min(D.ELEVATOR_EEL_HIGHRISE_BY_SPEED, key=lambda r: abs(r[0] - speed))[1]


def cf_value(floors: int) -> float:
    return _step(D.CFN, floors)


# ------------------------------------------------------------------ 共用
@dataclass
class Elevator:
    count: int
    eel: float            # kWh/(台hr)
    et: float = 1.0       # 電梯效率（ACVV 1.0 … VVVF+回生 0.4）


@dataclass
class Scale:
    euin: float
    euig: float
    euim: Optional[float]
    euimax: float

    def eui_star(self, score: float) -> float:
        """式3.21 / 4.25：由得分倒算 EUI*。"""
        if score > 50:
            return self.euig - (score - 50) * (self.euig - self.euin) / 40
        return self.euig + (50 - score) * (self.euimax - self.euig) / 50

    def score_from_eui(self, eui: float) -> float:
        """式4.15：BERSe 由 EUI* 計算得分。"""
        if eui <= self.euig:
            s = 50 + 40 * (self.euig - eui) / (self.euig - self.euin)
        else:
            s = 50 * (self.euimax - eui) / (self.euimax - self.euig)
        return max(0.0, min(100.0, s))

    def grade_limits(self) -> list[tuple[str, float]]:
        """各等級的 EUI 上限（圖3.1 能效標示）。"""
        return [(g, self.eui_star(lo)) for lo, g in GRADES]


def score_from_index(eei: float, cap: bool = True) -> float:
    """式3.16 / 4.19：能效指標 → SCOREEE。"""
    if eei <= 0.8:
        s = 50 + 40 * (0.8 - eei) / 0.3
    else:
        s = 50 * (2.0 - eei) / 1.2
    if cap:
        s = min(100.0, s)
    return max(0.0, s)


def round_score(s: float) -> int:
    """手冊：得分取整數（四捨五入）。"""
    return int(s + 0.5)


def mixed_score(parts: Sequence[tuple[float, float]]) -> float:
    """混合使用建築：依樓地板面積加權 [(面積, 得分), ...]。"""
    tot = sum(a for a, _ in parts)
    return sum(a * s for a, s in parts) / tot


def mixed_exempt(area: float, total: float) -> bool:
    """混用分類小於總樓地板面積 5% 且 <1000 m² 者可免評估。"""
    return area < 0.05 * total and area < 1000


def hot_water_hpc(items: Sequence[tuple[float, float]]) -> float:
    """式3.x：HPC = 2.08 × Σ(HW × NP)，items = [(HW, 人數), ...]。"""
    return 2.08 * sum(hw * n for hw, n in items)


def hot_water_hpc_fitness(afw: float = 0.0, vp: float = 0.0, vs: float = 0.0, oh: float = 16) -> float:
    """健身休閒：淋浴 HPC1 = 2.08×0.0135×Afw×OH；泳池 HPC2 = 1.2×(Vp+Vs)×0.01×OH。"""
    return 2.08 * 0.0135 * afw * oh + 1.2 * (vp + vs) * 0.01 * oh


def hp_eui(hpc: float, area: float) -> float:
    return hpc * 8 * 365 * 0.7 / area


# ------------------------------------------------------------------ BERSn
@dataclass
class BERSnInput:
    code: str
    zone: str = "A"
    intermittent: bool = False
    af: float = 0.0                       # 總樓地板面積
    exempt_areas: float = 0.0             # 免評估分區面積合計 ΣAfk
    floors_above: int = 1                 # 地上樓層數（CFn）
    es_group: str = "G-2 辦公場所"          # 表3.2 類組
    es_area: Optional[float] = None       # 取 Es 的面積（預設 AFe）
    es: Optional[float] = None            # 直接指定 Es
    yoh: Optional[float] = None           # 直接指定 YOH
    elevators: list = field(default_factory=list)   # [Elevator]
    eac: float = 1.0
    eev: float = 0.0
    el: float = 1.0
    hpc: float = 0.0                      # 中央熱水熱泵相當功率（無則 0）
    ehw: float = 1.0
    beta1: float = BETA1                  # 電力排碳係數
    round_weights: bool = False
    index_decimals: Optional[int] = None  # EEI 取位（手冊例題 2 或 3 位）；None 不取位


@dataclass
class BERSResult:
    afe: float
    base: Baseline
    eteui: float
    hpeui: float
    weights: dict
    es: float
    et: float
    index: float                 # EEI 或 SI*
    score_raw: float             # 未封頂
    score: float                 # 封頂 100
    scale: Scale
    eui_star: float
    cei_star: float
    teui: float
    esr: Optional[float]
    grade: str
    notes: list = field(default_factory=list)

    @property
    def score_int(self) -> int:
        return round_score(self.score)


def bersn(inp: BERSnInput) -> BERSResult:
    notes = []
    b = baseline(inp.code, inp.zone, inp.intermittent)
    afe = inp.af - inp.exempt_areas
    yoh = inp.yoh if inp.yoh is not None else yoh_value(inp.es_group)
    if inp.elevators and yoh is None:
        raise ValueError(f"{inp.es_group} 的 YOH 需依實況統計輸入")
    e_sum = sum(e.count * e.eel for e in inp.elevators)
    eteui = 0.6 * e_sum * (yoh or 0) / afe if afe else 0.0
    et = (sum(e.count * e.eel * e.et for e in inp.elevators) / e_sum) if e_sum else 1.0
    hpeui = hp_eui(inp.hpc, afe) if inp.hpc else 0.0

    tot = b.aeui + b.leui + eteui + hpeui
    w = {"a": b.aeui / tot, "b": b.leui / tot, "c": eteui / tot, "d": hpeui / tot}
    if inp.round_weights:
        w = {k: round(v, 2) for k, v in w.items()}

    es = inp.es if inp.es is not None else es_value(inp.es_group, inp.es_area or afe)
    eei = w["a"] * (inp.eac - inp.eev * es) + w["b"] * inp.el + w["c"] * et + w["d"] * inp.ehw
    if inp.index_decimals is not None:
        eei = round(eei, inp.index_decimals)
    s_raw = score_from_index(eei, cap=False)
    s = min(100.0, s_raw)

    x = b.aeui + b.leui + eteui + hpeui
    sc = Scale(
        euin=b.ur * (0.5 * x + b.eeui),
        euig=b.ur * (0.8 * x + b.eeui),
        euim=b.ur * (x + b.eeui),
        euimax=b.ur * (2.0 * x + b.eeui),
    )
    eui = sc.eui_star(s)
    if inp.eac < 0.4 or inp.el < 0.4:
        notes.append("EAC、EL 下限為 0.4")
    return BERSResult(
        afe=afe, base=b, eteui=eteui, hpeui=hpeui, weights=w, es=es, et=et,
        index=eei, score_raw=s_raw, score=s, scale=sc, eui_star=eui,
        cei_star=eui * inp.beta1, teui=eui / cf_value(inp.floors_above),
        esr=(sc.euim - eui) / sc.euim, grade=grade_of(s), notes=notes,
    )


# ------------------------------------------------------------------ 3-8 再生能源優惠
def pv_area_bonus(score: float, t: float, rs: float) -> float:
    """A 法（式3.25–3.26）：γ = 0.1·T·Rs（Rs ≤ 1）；修正後 = 原 × (1+γ)。"""
    return score * (1 + 0.1 * t * min(rs, 1.0))


def pv_generation_bonus(res: BERSResult, ge: float) -> float:
    """B 法（式3.27）：EEI* = EEI × (EUI*·AFe − GE)/(AFe·EUI*)，得分 ≤ 1.1 × 原得分。"""
    eei2 = res.index * (res.eui_star * res.afe - ge) / (res.afe * res.eui_star)
    return min(score_from_index(eei2), 1.1 * res.score)


def pv_ge(capacity_kw: float, daily_yield: float, t: float = 1.0) -> float:
    """表3.5：GE = T × kW × 當地 PV 最大發電效率 kWh/(kW·day) × 0.9 × 365。"""
    return t * capacity_kw * daily_yield * 0.9 * 365


def nzb_ok(res: BERSResult, tge: float) -> bool:
    """3-9 淨零建築：須 1+ 級且 TGE ≥ TEUI × AFe。"""
    return res.grade == "1+" and tge >= res.teui * res.afe


# ------------------------------------------------------------------ BERSe（電費單法）
@dataclass
class BERSeInput:
    code: str
    zone: str = "A"
    intermittent: bool = False
    af: float = 0.0
    exempt_areas: float = 0.0
    te: float = 0.0               # 年總耗電量（電費單）
    en: float = 0.0               # 免評估分區年耗電量
    ees: float = 0.0              # 電扶梯年耗電量（式4.13）
    ep: float = 0.0               # 揚水年耗電量（式4.14）
    ee: float = 0.0               # 其他特殊用電
    es_group: str = "G-2 辦公場所"
    yoh: Optional[float] = None
    elevators: list = field(default_factory=list)
    beta1: float = BETA1


def escalator_energy(n: int, eec: float, yoh: float) -> float:
    return 0.8 * n * eec * yoh


def pump_energy(hp: float, afe: float, qdp: float, pd: float, rf: float) -> float:
    return 0.02 * (hp + 6.0) * (250 * (afe * qdp * pd * rf) / 1000)


def berse(inp: BERSeInput) -> BERSResult:
    b = baseline(inp.code, inp.zone, inp.intermittent)
    afe = inp.af - inp.exempt_areas
    yoh = inp.yoh if inp.yoh is not None else yoh_value(inp.es_group)
    eteui = 0.6 * sum(e.count * e.eel for e in inp.elevators) * (yoh or 0) / afe
    x = b.aeui + b.leui + eteui
    sc = Scale(b.ur * (0.5 * x + b.eeui), b.ur * (0.8 * x + b.eeui),
               b.ur * (x + b.eeui), b.ur * (2.0 * x + b.eeui))
    eui = (inp.te - b.ur * (inp.en + inp.ees + inp.ep) - inp.ee) / afe
    s = sc.score_from_eui(eui)
    return BERSResult(
        afe=afe, base=b, eteui=eteui, hpeui=0.0, weights={}, es=0.0, et=1.0,
        index=float("nan"), score_raw=s, score=s, scale=sc, eui_star=eui,
        cei_star=eui * inp.beta1, teui=inp.te / afe, esr=(sc.euim - eui) / sc.euim,
        grade=grade_of(s),
    )


# ------------------------------------------------------------------ E-BERSe（專家評估法）
@dataclass
class EBERSeInput:
    code: str                      # 表A 分類（取 EUI 尺度）
    group: str                     # 表4.6 類組（取 a、b、Es）
    zone: str = "A"
    intermittent: bool = False
    afu: float = 0.0               # 地上總樓地板面積
    floors_above: int = 1
    has_elevator: bool = True
    eac: float = 1.0
    eev: Optional[float] = None    # None → 預設 0.2（或依既有標章）
    label: Optional[str] = None    # 既有綠建築標章等級
    el: float = 1.0
    hpc: float = 0.0
    acp: float = 0.0               # 空調總功率（熱水權重 c = a·HPC/ACP）
    ehwe: float = 1.0
    ge: float = 0.0                # 再生能源相當節電量
    beta1: float = BETA1
    zones: tuple = ()              # 多耗能分區 ((Afi, AEUIi, LEUIi, EEUIi), ...)：面積加權取代單一分類基準


def zone_weighted(b: Baseline, zones) -> Baseline:
    """E-BERSe 評估資料總表三：AEUI = Σ(AEUIi·Afi)/ΣAfi（LEUI、EEUI 同）；UR、分類沿用主要分類。"""
    zs = [z for z in zones if z[0] > 0]
    if not zs:
        return b
    t = sum(z[0] for z in zs)
    return replace(b, aeui=sum(z[0] * z[1] for z in zs) / t, leui=sum(z[0] * z[2] for z in zs) / t,
                   eeui=sum(z[0] * z[3] for z in zs) / t, code=b.code + "＋多分區")


def eberse_ehwe(ehwn: float, hf: float, hn: float) -> float:
    """式4.18：EHWe = EHWn/HF + 0.015 × HN（HN：使用年數）。"""
    return ehwn / hf + 0.015 * hn


def eberse(inp: EBERSeInput) -> BERSResult:
    notes = []
    b = zone_weighted(baseline(inp.code, inp.zone, inp.intermittent), inp.zones)
    wpair = D.EBERSE_WEIGHTS[inp.group][1 if inp.intermittent else 0]
    if wpair is None:
        raise ValueError(f"{inp.group} 無{'間歇' if inp.intermittent else '全年'}空調型權重")
    a, bw = wpair
    eev = inp.eev
    if eev is None:
        eev = D.EBERSE_EEV_BY_LABEL.get(inp.label, D.EBERSE_EEV_DEFAULT)
        notes.append(f"EEV 採預設 {eev}")
    es = es_value(inp.group, inp.afu)
    if inp.hpc and inp.acp:
        c = a * inp.hpc / inp.acp
        t = a + bw + c
        si = a / t * (inp.eac - eev * es) + bw / t * inp.el + c / t * inp.ehwe
        w = {"a": a / t, "b": bw / t, "c": c / t}
    else:
        si = a * (inp.eac - eev * es) + bw * inp.el
        w = {"a": a, "b": bw}
    s_raw = score_from_index(si, cap=False)
    s = min(100.0, s_raw)

    ef = _step(D.EBERSE_EF, inp.floors_above) if inp.has_elevator else 0.0
    hteui = ef * (b.aeui + b.leui + b.eeui) / 0.9
    hpeui_ = hp_eui(inp.hpc, inp.afu) if inp.hpc else 0.0
    x = b.aeui + b.leui + hteui + hpeui_
    sc = Scale(b.ur * (0.5 * x + b.eeui), b.ur * (0.8 * x + b.eeui),
               b.ur * (x + b.eeui), b.ur * (2.0 * x + b.eeui))
    if inp.ge:
        s = renew_bonus_eberse(s, sc, inp.ge, inp.afu)
        notes.append("已含再生能源修正（式4.29）")
    eui = sc.eui_star(s)
    return BERSResult(
        afe=inp.afu, base=b, eteui=hteui, hpeui=hpeui_, weights=w, es=es, et=1.0,
        index=si, score_raw=s_raw, score=s, scale=sc, eui_star=eui,
        cei_star=eui * inp.beta1, teui=eui / cf_value(inp.floors_above),
        esr=(sc.euim - eui) / sc.euim, grade=grade_of(s), notes=notes,
    )


def renew_bonus_eberse(score: float, sc: Scale, ge: float, afu: float) -> float:
    """式4.29：修正後 SCOREEE（≤ 1.1 × 原得分）。"""
    if score > 50:
        s2 = score + 40 * (ge / afu) / (sc.euig - sc.euin)
    else:
        s2 = score + 50 * (ge / afu) / (sc.euimax - sc.euig)
    return min(s2, 1.1 * score, 100.0)
