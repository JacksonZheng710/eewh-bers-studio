"""2022 年版 BERS（耗能分區制）：BERSn 與 BERSe。2023 BC／RS「建築能效評估法」與 2022 EB 引用。

2022 版附錄一表A 為耗能分區（辦公室、會議室…）之 AEUI／LEUI min·m·max 與 EEUI，
手冊為 35 頁圖表，本程式由使用者依表A 逐分區輸入。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from eewh_bers.suite.engine.bers import BETA1, grade_of

UR = {"A": 1.0, "B": 0.95, "C": 0.8, "D": 0.7}


@dataclass
class Zone2022:
    name: str
    area: float
    aeui_m: float
    leui_m: float
    eeui: float
    aeui_min: float = 0.0
    leui_min: float = 0.0
    aeui_max: float = 0.0
    leui_max: float = 0.0
    sor: float = 1.0           # BERSe 空間營運率


def _w(zones, attr):
    afe = sum(z.area for z in zones)
    return sum(getattr(z, attr) * z.area for z in zones) / afe


@dataclass
class Result2022:
    afe: float
    aeuim: float
    leuim: float
    eeui: float
    scale: dict
    eui_star: float
    cei_star: float
    esr: float
    score: float
    grade: str
    teui: float = 0.0
    notes: list = field(default_factory=list)


def bersn_2022(zones: Sequence[Zone2022], ur: float, eev: float, eac: float, el: float,
               es: float, ep: float = 1.0, beta1: float = BETA1,
               exempt_energy: float = 0.0, cf: float = 0.9, exempt_area: float = 0.0) -> Result2022:
    """式1–13：EUI* = UR(AEUIm·ACe + LEUIm·EL + EEUI·Ep)，ACe = EAC − EEV·Es；
    TEUI = TE/(AFe+AFn)，TE = (EUI*·AFe + ΣEnk·UR)/CF。"""
    afe = sum(z.area for z in zones)
    a, l, e = _w(zones, "aeui_m"), _w(zones, "leui_m"), _w(zones, "eeui")
    euin = ur * (0.5 * a + 0.5 * l + e)
    euig = ur * (0.8 * a + 0.8 * l + e)
    euimax = ur * (2.0 * a + 2.0 * l + e)
    ace = eac - eev * es
    eui = ur * (a * ace + l * el + e * ep)
    esr = 1.0 - (a * ace + l * el) / (a + l)
    if euig - euin <= 0 or euimax - euig <= 0:
        raise ValueError("能效基準 EUIn < EUIg < EUImax 不成立：請檢查 β1、分區面積等輸入（不可為 0）")
    if eui <= euig:
        s = 50 + 40 * (euig - eui) / (euig - euin)
    else:
        s = 50 * (euimax - eui) / (euimax - euig)
    s = max(0.0, min(100.0, s))
    if cf <= 0:
        raise ValueError("換算係數 CF 須大於 0")
    te = (eui * afe + exempt_energy * ur) / cf
    return Result2022(afe, a, l, e, dict(EUIn=euin, EUIg=euig, EUImax=euimax), eui, eui * beta1, esr,
                      s, grade_of(s), teui=te / (afe + exempt_area))


def berse_2022(zones: Sequence[Zone2022], ur: float, te: float, en: float = 0.0, et: float = 0.0,
               ep: float = 0.0, eh: float = 0.0, ee: float = 0.0, beta1: float = BETA1,
               exempt_area: float = 0.0) -> Result2022:
    """式15–31：EUI' = [TE − UR(EN+Et+Ep+Eh) − Ee]/AFe；ΔEUI = EUI' − UR·Σ(EUIi·SOri·Afi)/AFe；
    EUI* = EUIm + ΔEUI；SCORE 以 EUImin~EUIg~EUImax 計。"""
    afe = sum(z.area for z in zones)
    am, lm, e = _w(zones, "aeui_m"), _w(zones, "leui_m"), _w(zones, "eeui")
    amin, lmin = _w(zones, "aeui_min"), _w(zones, "leui_min")
    amax, lmax = _w(zones, "aeui_max"), _w(zones, "leui_max")
    euig = ur * (0.8 * am + 0.8 * lm + e)
    euim = ur * (am + lm + e)
    euimin = ur * (amin + lmin + e)
    euimax = ur * (amax + lmax + e)
    eui1 = (te - ur * (en + et + ep + eh) - ee) / afe
    base = ur * sum((z.aeui_m + z.leui_m + z.eeui) * z.sor * z.area for z in zones) / afe
    eui = euim + (eui1 - base)
    if eui <= euig:
        s = 50 + 50 * (euig - eui) / (euig - euimin)
    else:
        s = 50 * (euimax - eui) / (euimax - euig)
    s = max(0.0, min(100.0, s))
    return Result2022(afe, am, lm, e, dict(EUImin=euimin, EUIg=euig, EUIm=euim, EUImax=euimax, EUI_main=eui1),
                      eui, eui * beta1, (euim - eui) / euim, s, grade_of(s), teui=te / (afe + exempt_area))


EB2022_LABEL = {"1+": "鑽石級", "1": "黃金級", "2": "銀級", "3": "銅級", "4": "合格級"}


def eb2022_label(grade: str) -> str:
    """2022 EEWH-EB：能效等級 1+、1、2、3、4 對應鑽石、黃金、銀、銅、合格；5 級以下不合格。"""
    return EB2022_LABEL.get(grade, "未達合格")
