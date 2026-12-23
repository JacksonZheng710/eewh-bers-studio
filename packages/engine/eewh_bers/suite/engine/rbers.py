"""2024 BERS 第 5 章 R-BERSn（新建住宅能效評估）：透天住宅／非透天集合住宅。"""
from __future__ import annotations

from dataclasses import dataclass, field

from eewh_bers.suite.engine.bers import BETA1, grade_of

# 表5.2 住宅類耗能分區 EUI 基準：分區 -> (LEUI(min, m, max), {北/中/南: AEUI(min, m, max)})
ZONES = {
    "R1 透天獨棟住宅": ((5.87, 9.78, 19.54), {"北": (7.02, 8.69, 20.74), "中": (8.12, 10.06, 24.20), "南": (9.91, 12.36, 29.65)}),
    "R2 透天連棟住宅": ((5.87, 9.78, 19.54), {"北": (5.13, 6.48, 15.48), "中": (5.93, 7.52, 18.36), "南": (7.23, 9.23, 21.66)}),
    "R3 非透天集合住宅住戶專用分區": ((6.9, 11.51, 23.04), {"北": (8.25, 10.22, 24.38), "中": (9.97, 12.35, 29.7), "南": (10.11, 12.61, 30.26)}),
    "P1 大廳分區": ((22.13, 44.05, 73.42), {"北": (9.95, 15.78, 24.49), "中": (11.15, 18.85, 28.03), "南": (14.26, 22.62, 32.67)}),
    "P2 梯廳分區（梯廳與住戶連通走廊）": ((3.78, 7.57, 12.60), {"北": (0, 0, 0), "中": (0, 0, 0), "南": (0, 0, 0)}),
    "P3 一般共用分區（健身房、閱覽室、會議室等）": ((13.06, 25.93, 43.27), {"北": (14.15, 21.79, 32.69), "中": (16.44, 26.91, 38.98), "南": (21.34, 32.97, 46.40)}),
}
UNIT_ZONES = [k for k in ZONES if k.startswith("R")]
COMMON_ZONES = [k for k in ZONES if k.startswith("P")]

# 表5.3 碳排基準 YCE (kgCO2/人·yr)：1 即熱式燃氣熱水器、2 用電熱水器、3 燃氣爐台、4 用電爐台
YCE = {
    "北": (74.9, 149.8, 78.5, 70.1),
    "中": (72.5, 145.0, 78.5, 70.1),
    "南": (70.1, 140.1, 78.5, 70.1),
}
# 表5.3 效率係數 Emn
E_WATER_GAS = {"一級": 0.80, "二級": 0.91, "三級": 0.95, "四級": 1.0, "毛胚屋/無資料": 1.0}
E_WATER_ELEC = {
    "貯備型 一級": 0.94, "貯備型 二級": 0.95, "貯備型 三級": 0.97, "貯備型 四級": 0.98, "貯備型 五級": 1.00,
    "端末蓄熱式 一級": 0.89, "端末蓄熱式 二級": 0.90, "端末蓄熱式 三級": 0.92, "端末蓄熱式 四級": 0.93,
    "端末蓄熱式 五級": 0.95, "熱泵（節能標章）": 0.26, "熱泵（無標章）": 0.30, "瞬熱型": 1.0,
}
E_STOVE_GAS = {"一級": 0.85, "二級": 0.90, "三級": 0.95, "四級": 1.00, "毛胚屋/無資料": 1.0}
E_STOVE_ELEC = {"IH 電磁爐": 0.78, "鹵素爐/電陶爐": 1.0}

# 表5.4 停車場通風年耗電基準 VEc (kWh/m2·yr)
VEC = {"地下一樓以上": 7.6, "地下二樓以下": 13.3}
# 表5.5 電梯年耗電基準 EEc (kWh/台·yr)
EEC = {"透天住宅": 2062, "7F 以下": 4889, "8F~16F": 10695, "17~30F": 12223, "30F 以上": 15279}
# 電梯效率 EE、停車場風機 EV
EE = {"ACVV": 1.0, "VVVF 螺旋齒輪": 0.6, "VVVF 永磁同步": 0.5, "VVVF 螺旋齒輪+回生": 0.5, "VVVF 永磁同步+回生": 0.4}
EV = {"一般通風": 1.0, "節能標章風機": 0.8, "CO 偵測變頻控制": 0.7}


@dataclass
class RBERSnInput:
    house: bool = True                    # True 透天住宅；False 非透天集合住宅
    region: str = "北"
    unit_zone: str = "R1 透天獨棟住宅"
    taf1: float = 0.0                     # 住宅單位面積合計
    common: dict = field(default_factory=dict)    # {共用分區: 面積}
    eev: float = 0.2
    eac1: float = 0.9
    eac2: float = 0.9
    el1: float = 1.0
    el2: float = 1.0
    # 住戶與固定設備
    nfs: int = 0                          # 小套房戶數
    nfm: int = 0                          # 二房以上戶數（透天住宅填戶數）
    nf1: int = 0                          # 即熱式燃氣熱水器戶數
    nf2: int = 0                          # 用電熱水器戶數
    nf3: int = 0                          # 燃氣爐台戶數
    nf4: int = 0                          # 用電爐台戶數
    e1n: float = 1.0
    e2n: float = 1.0
    e3n: float = 1.0
    e4n: float = 1.0
    if_: float = 1.0                      # 熱水管保溫 If（0.97 / 1.0）
    # 共用機械（集合住宅）
    parking_b1: float = 0.0               # 地下一樓以上停車面積
    parking_b2: float = 0.0               # 地下二樓以下停車面積
    ev: float = 1.0
    ne: int = 0
    eec: float = 0.0
    ee: float = 1.0
    phc: float = 0.0                      # 揚程基準
    peb: float = 1.0                      # 揚水泵能源成本效率
    qn: float = 0.0                       # 非住宅分區年用水量
    beta1: float = BETA1
    ge: float = 0.0                       # 再生能源相當節電量（式5.23）


@dataclass
class RBERSnResult:
    ceimax: float
    ceim: float
    ceig: float
    cein: float
    cei_star: float
    crr: float
    score: float
    grade: str
    parts: dict
    notes: list = field(default_factory=list)


def score_from_cei(cei, ceig, cein, ceimax):
    if ceig - cein <= 0 or ceimax - ceig <= 0:
        raise ValueError("碳排基準 CEIn < CEIg < CEImax 不成立：請檢查 β1、面積等輸入（不可為 0）")
    if cei <= ceig:
        s = 50 + 40 * (ceig - cei) / (ceig - cein)
    else:
        s = 50 * (ceimax - cei) / (ceimax - ceig)
    return max(0.0, min(100.0, s))


def rbersn(i: RBERSnInput) -> RBERSnResult:
    b1 = i.beta1
    leui1, aeui1_by = ZONES[i.unit_zone]
    a1 = aeui1_by[i.region]
    yce = YCE[i.region]
    nf = i.nfs + i.nfm
    if i.house:
        mp = 3.0
        tai = i.taf1
    else:
        mp = (2.0 * i.nfs + 3.0 * i.nfm) / nf if nf else 3.0
        tai = i.taf1 + sum(i.common.values())

    fce = mp * (yce[0] * i.nf1 + yce[1] * i.nf2 + yce[2] * i.nf3 + yce[3] * i.nf4)
    fce_s = mp * (yce[0] * i.nf1 * i.e1n * i.if_ + yce[1] * i.nf2 * i.e2n * i.if_
                  + yce[2] * i.nf3 * i.e3n + yce[3] * i.nf4 * i.e4n)

    def common_sum(idx):          # idx 0=min 1=m 2=max
        a = sum(ZONES[z][1][i.region][idx] * af for z, af in i.common.items())
        l = sum(ZONES[z][0][idx] * af for z, af in i.common.items())
        return a, l

    if i.house:
        mce = mce_s = 0.0
        ca_max = cl_max = ca_m = cl_m = 0.0
        q = 0.0
    else:
        ca_max, cl_max = common_sum(2)
        ca_m, cl_m = common_sum(1)
        q = 0.6 * (225 / 1000) * 365 * mp * nf + i.qn
        vent = VEC["地下一樓以上"] * i.parking_b1 + VEC["地下二樓以下"] * i.parking_b2
        mce = (vent + i.eec * i.ne + 0.0183 * q * i.phc) * b1
        mce_s = (vent * i.ev + i.eec * i.ne * i.ee + 0.0183 * q * i.phc * i.peb) * b1

    ceimax = ((a1[2] + leui1[2]) * i.taf1 * b1 + fce + (ca_max + cl_max) * b1 + mce) / tai
    ceim = ((a1[1] + leui1[1]) * i.taf1 * b1 + fce + (ca_m + cl_m) * b1 + mce) / tai
    ceig, cein = 0.9 * ceim, 0.7 * ceim

    ace = (a1[1] * i.taf1 * (i.eac1 - 0.12 * i.eev) + ca_m * (i.eac2 - 0.12 * i.eev)) * b1
    lce = (leui1[1] * i.taf1 * i.el1 + cl_m * i.el2) * b1
    etc = ace + lce + fce_s + mce_s
    cei0 = etc / tai                                  # 未計再生能源
    s0 = score_from_cei(cei0, ceig, cein, ceimax)
    notes = []
    cei, s = cei0, s0
    if i.ge:                                          # B 法：修正 CEI* =(ETC−GE×β1)/TAF，修正後得分不得大於 1.1×SCOREEE
        cei = (etc - i.ge * b1) / tai
        s = min(score_from_cei(cei, ceig, cein, ceimax), 1.1 * s0)
        notes.append("已依式5.23 扣除再生能源 GE×β1（修正後得分不大於 1.1×SCOREEE）")
    return RBERSnResult(ceimax, ceim, ceig, cein, cei, (ceim - cei) / ceim, s, grade_of(s),
                        dict(TAF=tai, MP=mp, Q=q, FCE=fce, MCE=mce, ACE=ace, LCE=lce, FCE_s=fce_s,
                             MCE_s=mce_s, ETC=etc, CEI0=cei0, S0=s0, CRR0=(ceim - cei0) / ceim), notes)
