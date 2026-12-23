"""2012、2015 年版 EEWH 綠建築評估手冊（基本型 BC 2-4 章）日常節能計算。

外殼 EEV = EV/EVc；空調 EAC：≦50USRT 用 COP 法、＞50USRT 用 HDC 法（HSC 檢核＋設計功率比加權）；
個別空調 EAC = 0.8 − (0.4Ar + 0.2Ar')；照明 EL = IER × IDR × (1 − β1 − β2 − β4)。
2012 版中央空調 EAC 依建研所 102.5.7 函修正：PRf、PRp、PRt 項不再乘耗電比。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from eewh_bers.suite.engine import efficiency as X

ED12, ED15 = "2012", "2015"
ED19 = "2019"   # 2019 BC 原規定照明（IER×IDR，無安定器係數，LPDc 表2-4.13）
RT_KW = 3.516

# ---------------------------------------------------------------- 表2-4.1 外殼權重係數 a：(ENVLOAD/AWSG/Uar, SF)
EEV_A = {
    "辦公類": (29.3, 29.3), "百貨商場類": (19.3, 19.3), "醫院類": (32.0, 19.3), "旅館類": (29.3, 19.3),
    "學校類": (29.3, 29.3), "大型空間類（B1、C1、C2）": (14.7, 14.7), "其他大型空間類": (29.3, 29.3),
    "其他類（屋頂 Uar）": (14.7, 14.7)}
EV_KINDS = ["ENVLOAD／AWSG／Uar", "窗平均遮陽係數 SF"]

# ---------------------------------------------------------------- 表2-4.2 ACsc 參數 (a0 北/中/南, a1, a2)
ACSC = {
    "A 6 小時（夜間娛樂類）": ((20.54, 21.38, 22.78), -0.14, -1.88),
    "B 10 小時（辦公類）": ((42.2, 43.4, 46.4), -0.15, -12.6),
    "C 10 小時（醫院行政及門診部）": ((31.19, 32.27, 34.07), -0.09, -7.22),
    "D 12 小時（百貨及商店類）": ((31.16, 32.10, 33.56), -0.04, -7.75),
    "E 12 小時（餐廳類）": ((29.78, 31.46, 33.98), -0.07, -4.24),
    "F 24 小時（旅館客房部）": ((44.31, 45.59, 58.79), -0.16, -13.17),
    "G 24 小時（醫院病房與急診部）": ((43.09, 44.41, 46.61), -0.11, -12.91)}
REGIONS = ["北部", "中部", "南部"]
HSCC = {"辦公建築、旅館 1.35": 1.35, "醫院、百貨商場、展覽場 1.50": 1.50,
        "特殊建築（依總主機台數，表2-4.5）": None, "自訂": "custom"}


def hscc_by_count(n: int) -> float:
    """表2-4.5：總主機台數（含備載）。"""
    return 2.00 if n <= 2 else 1.70 if n <= 5 else 1.50 if n <= 8 else 1.35


# ---------------------------------------------------------------- 表2-4.6 COPc
CH_KINDS = ["水冷容積式", "水冷離心式", "氣冷式", "吸收式（單效）", "吸收式（雙效）",
            "箱型氣冷（EER）", "箱型水冷（EER）", "分離式變頻", "自訂 COPc"]


def copc(kind: str, rt: float) -> float | None:
    if kind == "水冷容積式":
        return 4.45 if rt < 150 else 4.90 if rt <= 500 else 5.50
    if kind == "水冷離心式":
        return 5.00 if rt < 150 else 5.55 if rt < 300 else 6.10
    return {"氣冷式": 2.79, "吸收式（單效）": 0.75, "吸收式（雙效）": 1.00, "箱型氣冷（EER）": 2.84,
            "箱型水冷（EER）": 3.69, "分離式變頻": 2.73}.get(kind)


# ---------------------------------------------------------------- 表2-4.10 空調節能技術 (說明, 系統, α)
def techs(ed: str) -> dict:
    t = {
        "α1 主機台數控制：手動 ON-OFF": ("Rs", 0.05), "α1 主機台數控制：時程自動": ("Rs", 0.10),
        "α1 主機台數控制：邏輯策略自動": ("Rs", 0.15),
        "α2 儲冰：時程自動（r＝分量儲冰率）": ("Rs", 0.10), "α2 儲冰：邏輯策略自動（r＝分量儲冰率）": ("Rs", 0.20),
        "α3 吸收式：瓦斯直燃或熱泵（r＝容量比）": ("Rs", 0.15), "α3 吸收式：熱回收（r＝容量比）": ("Rs", 0.30),
        "α4 變頻主機或變冷媒量熱源": ("Rs", 0.20), "α5 CO2 濃度外氣量控制": ("Rs", 0.15),
        "α6 全熱交換器": ("Rs", 0.13), "α7 外氣冷房": ("Rs", 0.06), "α8 空調風扇並用": ("Rs", 0.03),
        "α9 其他熱源節能（自填 α）": ("Rs", None),
        "α10 VAV：變頻無段變速": ("Rf", 0.50), "α10 VAV：自動分段變速": ("Rf", 0.40),
        "α10 VAV：手動分段變速": ("Rf", 0.20), "α10 VAV：風車入口導流控制": ("Rf", 0.30),
        "α10 VAV：出風口風門控制": ("Rf", 0.20),
        "α11 VWV：一次冰水變頻 VPF": ("Rp", 0.75), "α11 VWV：變頻無段變速": ("Rp", 0.50),
        "α11 VWV：冰水泵台數控制": ("Rp", 0.25),
        "α12 冷卻水塔：出水溫度控制": ("Rt", 0.20), "α12 冷卻水塔：濕球接近溫度控制": ("Rt", 0.35),
        "α12 冷卻水塔：最佳策略控制": ("Rt", 0.50),
        "β1 再生能源（r＝再生能源比例 Rr，α＝20）": ("Rm", 20.0)}
    if ed == ED15:
        t.update({"β2 BEMS：監視、警報、運轉控制、計測（r＝b）": ("Rm", 0.03),
                  "β2 BEMS：能源效率設施計測與控制管理（r＝b）": ("Rm", 0.05),
                  "β2 BEMS：電能管理最佳化＋TAB／Cx（r＝b）": ("Rm", 0.10),
                  "β3 執行 TAB": ("Rm", 0.04), "β3 執行 TAB 及 Cx": ("Rm", 0.08),
                  "β4 其他（自填 α）": ("Rm", None)})
    else:
        t.update({"β2 BEMS：監視、警報、運轉控制、計測": ("Rm", 0.03),
                  "β2 BEMS：能源效率設施計測與控制管理": ("Rm", 0.05),
                  "β2 BEMS：電能管理、最佳化策略控制": ("Rm", 0.10),
                  "β3 其他（自填 α）": ("Rm", None)})
    return t


FAN_KINDS = ["空調箱 AHU", "隱藏式 FCU", "露明式 FCU", "隱藏式分離式室內機", "露明式分離式室內機"]
PW15 = {"隱藏式 FCU": 0.000841, "露明式 FCU": 0.000663, "隱藏式分離式室內機": 0.000448, "露明式分離式室內機": 0.000194}
PUMP_USES = ["冰水泵", "冷卻水泵"]

# ---------------------------------------------------------------- 照明 表2-4.11～15
B_OPTS = {ED15: {"電子安定器 0.9": 0.9, "高功率安定器 1.0": 1.0, "普通安定器 1.1": 1.1},
          ED12: {"電子安定器 0.8": 0.8, "高功率安定器 0.9": 0.9, "普通安定器 1.0": 1.0}, ED19: {}}
C_OPTS = {"無自動控制 1.0": 1.0, "良好分區開關或自動點滅 0.95": 0.95, "自動調光、紅外線點滅 0.90": 0.90,
          "低背景照度＋檯燈作業照明 0.85": 0.85, "晝光感知自動點滅 0.80": 0.80, "照明 BEMS 最佳營運自動開關 0.75": 0.75}
D_OPTS = {ED15: {"一般反射板或裸露光源 1.0": 1.0, "防眩光鏡面隔柵＋高反射鏡面反射板 0.8": 0.8,
                 "防眩光隔柵或高反射反射板 0.9": 0.9, "無玻璃罩筒燈、外加玻璃／壓克力／裝飾燈罩 1.1": 1.1,
                 "外加玻璃罩筒燈、嵌入天花間接照明 1.2": 1.2},
          ED12: {"一般反射板或裸露光源 1.0": 1.0, "防眩光隔柵或燈罩＋高反射反射板 0.9": 0.9,
                 "無玻璃罩筒燈、外加玻璃／壓克力／裝飾燈罩 1.1": 1.1, "外加玻璃罩筒燈、嵌入天花間接照明 1.2": 1.2},
          ED19: {"一般反射板或裸露光源、LED 燈具 1.00": 1.0, "防眩光鏡面隔柵＋高反射鏡面反射板、LED 燈具 0.9": 0.9,
                 "防眩光隔柵或高反射塗裝反射板 0.95": 0.95, "無玻璃罩筒狀嵌燈 1.05": 1.05,
                 "外加玻璃罩／裝飾罩筒燈、嵌入天花間接照明 1.10": 1.10}}
R12 = {"一般型螢光燈管（≧100cm）1.2": 1.2, "三波長／T5／冷陰極管（≧100cm）1.4": 1.4, "節能標章燈管（≧100cm）1.5": 1.5,
       "一般型螢光燈管（<100cm）1.0": 1.0, "三波長／T5／冷陰極管（<100cm）1.2": 1.2, "節能標章燈管（<100cm）1.35": 1.35,
       "小型 PL 螢光燈管 1.0": 1.0, "30W 以上大型 PL 螢光燈管 1.33": 1.33, "螺旋式緊湊型螢光燈 0.9": 0.9,
       "附玻璃罩緊湊型螢光燈 0.65": 0.65, "白熾燈泡 0.20": 0.20, "鹵素燈泡 0.28": 0.28, "水銀燈泡 0.64": 0.64,
       "複金屬燈、氙氣燈 1.35": 1.35, "高壓鈉氣燈泡 1.66": 1.66, "低壓鈉氣燈泡 2.00": 2.00,
       "LED（依實驗數據自填 ri）": None}

# (空間型態, LPDc, 適用註2 樓高加成)
_LPD15 = [("辦公室、行政空間、會議室、視聽室", 15, 0), ("辦公、百貨、商場、藝文、展覽等商業大廳、中庭天井、梯廳", 20, 1),
          ("教室、階梯教室", 15, 0), ("旅館、住宿、醫療、宗教、工廠、車站、航站等大廳、中庭天井、梯廳", 15, 1),
          ("實驗室、研究室（學校、機關）", 12, 0), ("各式餐廳、宴會廳、喜宴場", 20, 1), ("酒吧、俱樂部", 12, 0),
          ("藝文展覽空間、表演舞台區、講演台區", 25, 1), ("閱覽室、書庫", 15, 0), ("旅館客房、醫院病房", 10, 0),
          ("健身房、舞蹈室、室內球場、運動區", 20, 1), ("住宅、療養院住房", 10, 0), ("宿舍單元", 10, 0),
          ("觀眾／座位區（會議中心、禮堂、教堂）", 13, 0), ("休息室、休閒室、會客室", 10, 0),
          ("醫院醫療、門診、加護病房、護理站", 15, 0), ("觀眾／座位區（航站、車站、運輸站）", 10, 0),
          ("工廠實驗室、研究室", 22, 0), ("觀眾／座位區（體育館、運動競技場、電影院）", 5, 0), ("工廠作業區", 20, 1),
          ("精密製造區（裝配、檢查、試驗、設計、製圖等）", 25, 0), ("自動化設備區", 16, 0), ("電影院（前廳、售票大廳）", 20, 0),
          ("電腦電信機房", 7, 0), ("電影院（放映廳）", 10, 0), ("專用倉庫（含冷凍冷藏倉庫）", 7, 0),
          ("中央廚房、中央洗衣房", 10, 0), ("娛樂空間（KTV、網咖、撞球、舞廳、SPA、三溫暖等）", 12, 0)]
_LPD12 = [("辦公室、行政空間、會議室、視聽室", 15, 0), ("辦公、百貨、商場、藝文、展覽等商業大廳、中庭天井", 20, 1),
          ("教室、階梯教室", 15, 0), ("旅館、住宿、醫療、宗教、工廠、車站、航站等大廳、中庭天井", 15, 1),
          ("實驗室、研究室（學校、機關）", 12, 0), ("各式餐廳、宴會廳、喜宴場", 20, 1), ("酒吧、俱樂部", 12, 0),
          ("藝文展覽空間、表演舞台區、講演台區", 25, 1), ("閱覽室、書庫", 15, 0), ("旅館客房、醫院病房", 12, 0),
          ("健身房、舞蹈室、室內球場、運動區", 20, 1), ("住宅、療養院住房", 10, 0), ("宿舍單元", 8, 0),
          ("觀眾／座位區（會議中心、禮堂、教堂）", 13, 0), ("休息室、休閒室、會客室", 10, 0),
          ("醫院醫療、門診、加護病房、護理站", 20, 0), ("觀眾／座位區（航站、車站、運輸站）", 10, 0), ("門廳、梯廳", 10, 1),
          ("觀眾／座位區（體育館、運動競技場、電影院）", 5, 0), ("工廠實驗室、研究室", 22, 0),
          ("精密製造區（裝配、檢查、試驗、設計、製圖等）", 25, 0), ("工廠作業區", 20, 1), ("自動化設備區", 16, 0)]
_LPD19 = [("辦公室、行政空間、會議室、視聽室", 10, 0), ("健身房、舞蹈室、室內球場、運動區", 10, 1),
          ("教室、階梯教室", 10, 0), ("實驗室、研究室（學校、機關）", 10, 0), ("圖書館閱覽室", 10, 0), ("圖書館書庫區", 6, 0),
          ("藝文展覽空間、表演舞台區、講演台區", 15, 1), ("娛樂空間（電子遊樂場、KTV、網咖、撞球、酒吧、舞廳、SPA、三溫暖等）", 10, 0),
          ("電影院（前廳、售票大廳）", 10, 0), ("休息室、休閒室、會客室", 6, 0), ("電影院（放映廳）", 6, 0),
          ("旅館客房、醫院病房", 6, 0), ("醫院檢查、醫療室、手術房", 15, 0), ("醫院門診、加護病房、護理站", 10, 0),
          ("旅館、住宿、學校、醫療、宗教、工廠類之大廳、天井中庭、梯廳", 6, 1),
          ("辦公、百貨、商場、藝文、展覽、車站、航站、交通運輸類之大廳、天井中庭、梯廳", 10, 1),
          ("商用餐廳", 15, 0), ("機關學校餐廳、咖啡廳", 10, 0), ("觀眾／座位區（會議中心、禮堂、教堂）", 10, 0),
          ("觀眾／座位區（航站、車站、運輸站）", 6, 0), ("觀眾／座位區（體育館、運動競技場、電影院）", 4, 0),
          ("中央廚房、中央洗衣房", 6, 0), ("住宅、療養院住房", 6, 0), ("宿舍單元", 6, 0), ("工廠實驗室、研究室", 10, 0),
          ("工廠精密製造區（裝配、檢查、試驗、篩選、設計、製圖等）", 15, 0), ("工廠作業區", 10, 1), ("自動化設備區", 6, 0),
          ("電腦電信機房", 6, 0)]
LPDC = {ED15: {n: (v, bool(h)) for n, v, h in _LPD15}, ED12: {n: (v, bool(h)) for n, v, h in _LPD12},
        ED19: {n: (v, bool(h)) for n, v, h in _LPD19}}
EL_BASE = {ED15: 0.8, ED12: 0.7, ED19: 1.0}
LPD_CAP = {ED19: 1.5}      # 2019 註2：加成以 150% 為上限


def lpdc_height(base: float, tall: bool, h: float | None, cap: float = 0.0) -> float:
    """註2：樓高 7m 以下為準，每增一層樓高（3.5m）可增加 20%（2019 版以 150% 為上限）。"""
    if not tall or not h or h <= 7.0:
        return base
    f = 1 + 0.2 * math.floor((h - 7.0) / 3.5 + 1e-9)     # 滿 3.5m 才算一層（10.5m +20%、9m 不加）
    return base * (min(f, cap) if cap else f)


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


# ---------------------------------------------------------------- 計算結果
@dataclass
class Part:
    eac: float
    rows: list = field(default_factory=list)     # [(項目, 值, 說明)]
    vals: dict = field(default_factory=dict)     # 評定書用中間值（HSC、a1～c5、Ar…）
    checks: list = field(default_factory=list)
    notes: list = field(default_factory=list)


def _n(x, d=0.0):
    return d if x in (None, "") else float(x)


def chillers(rows) -> list[dict]:
    out = []
    for r in rows or []:
        rt, n = _n(r.get("rt")), int(_n(r.get("count"), 1))
        if not rt or n <= 0:
            continue
        cop = _n(r.get("cop"))
        if not cop:
            raise ValueError(f"主機「{r.get('no') or r.get('kind')}」請填設計 COP")
        c = _n(r.get("copc")) if r.get("kind") == "自訂 COPc" else copc(r.get("kind"), rt)
        if not c:
            raise ValueError(f"主機「{r.get('no') or r.get('kind')}」機種為自訂，請填 COPc")
        out.append({"no": r.get("no") or r.get("kind"), "rt": rt, "n": n, "backup": int(_n(r.get("backup"))),
                    "cop": cop, "copc": c, "kw": _n(r.get("kw")), "kind": r.get("kind")})
    return out


def eac_small(ed: str, ch: list[dict], vac: float = 1.0) -> Part:
    """主機總容量 ≦ 50USRT：2015 EAC = [0.8 − Σ(COPi−COPci)/ΣCOPci]·Vac；2012 EAC = 0.8 − (COP−COPc)/COPc。"""
    s_d = sum((c["cop"] - c["copc"]) * c["n"] for c in ch)
    s_c = sum(c["copc"] * c["n"] for c in ch)
    p = Part(0.0)
    for c in ch:
        p.checks.append((f"主機 {c['no']} COP ≧ COPc（表2-4.6）", c["cop"] >= c["copc"] - 1e-9,
                         f"COP {c['cop']:.2f}／COPc {c['copc']:.2f}"))
    e = 0.8 - s_d / s_c
    p.vals = dict(small=True, cop_r=s_d / s_c)
    if ed == ED15:
        p.eac = e * vac
        p.rows.append(("EAC = [0.8 − Σ(COPi−COPci)/ΣCOPci]×Vac", f"{p.eac:.3f}", f"Σ差 {s_d:.2f}／ΣCOPc {s_c:.2f}，Vac {vac}"))
    else:
        p.eac = e
        p.rows.append(("EAC = 0.8 − (COP−COPc)/COPc", f"{p.eac:.3f}", f"Σ差 {s_d:.2f}／ΣCOPc {s_c:.2f}"))
    return p


@dataclass
class HDC:
    ed: str
    ch: list
    hsc_mode: str = "計算 ACsc"        # 計算 ACsc／直接輸入 HSC／最大熱負荷計算審查合格
    zone: str = "B 10 小時（辦公類）"
    region: str = "北部"
    envload: float = 0.0
    afp: float = 0.0
    afi: float = 0.0
    hsc: float = 0.0
    hscc_opt: str = "辦公建築、旅館 1.35"
    hscc: float = 0.0
    fans: list = field(default_factory=list)
    pumps: list = field(default_factory=list)
    pf_kw: float | None = None
    pp_kw: float | None = None
    pt_kw: float = 0.0
    pf_ratio: float | None = None
    pp_ratio: float | None = None
    techs: list = field(default_factory=list)   # [(名稱, r, 自填α)]
    vac: float = 1.0


def eac_hdc(h: HDC) -> Part:  # noqa: C901
    """主機總容量 ＞ 50USRT：HSC 檢核＋式 2-4.7。"""
    p = Part(0.0)
    hsc = hscc = None
    hc = sum(c["rt"] * c["n"] for c in h.ch)
    units = sum(c["n"] for c in h.ch)
    # ---- HSC
    if h.hsc_mode.startswith("最大熱負荷"):
        p.checks.append(("HSC（依空調最大熱負荷計算審查）", True, "經審查合格即認定 HSC 合格"))
    else:
        if h.hsc_mode.startswith("直接"):
            hsc = h.hsc
            p.rows.append(("HSC（直接輸入）", f"{hsc:.3f}", ""))
        else:
            afc = h.afp + h.afi
            if afc <= 0 or h.envload <= 0:
                raise ValueError("HSC 檢核：請填 ENVLOAD 與外周區、內部區空調面積")
            a0s, a1, a2 = ACSC[h.zone]
            a0 = a0s[REGIONS.index(h.region)]
            g = max(0.0, h.afp / afc)
            acsc = a0 + a1 * h.envload + a2 * g
            acs = afc / hc
            hsc = acsc / acs
            p.rows += [("γ = AFp/(AFp+AFi)", f"{g:.3f}", f"{h.afp:,.1f}/{afc:,.1f}"),
                       ("ACsc = a0 + a1·ENVLOAD + a2·γ", f"{acsc:.2f}", f"{a0} + ({a1})×{h.envload} + ({a2})×{g:.3f}"),
                       ("ACs = AFc/ΣHCi", f"{acs:.2f}", f"{afc:,.1f}/{hc:,.1f} RT"),
                       ("HSC = ACsc/ACs", f"{hsc:.3f}", "")]
        sel = HSCC[h.hscc_opt]
        hscc = h.hscc if sel == "custom" else hscc_by_count(units) if sel is None else sel
        p.checks.append(("主機容量 HSC ≦ HSCc", hsc <= hscc + 1e-9, f"HSC {hsc:.3f}／HSCc {hscc:.2f}（{h.hscc_opt}）"))
    # ---- 主機效率
    s_c = sum(c["rt"] * c["n"] * c["copc"] for c in h.ch)
    s_d = sum(c["rt"] * c["n"] * c["cop"] for c in h.ch)
    cop_r = s_c / s_d
    p.rows.append(("Σ(HCi·COPci)/Σ(HCi·COPi)", f"{cop_r:.3f}", f"{s_c:,.1f}/{s_d:,.1f}"))
    # ---- 設計功率
    ps = sum(c["kw"] * (c["n"] - c["backup"]) for c in h.ch)
    if ps <= 0:
        raise ValueError("請在主機表填每台耗電 kW（計算熱源系統設計功率 Ps）")
    fans = [r for r in h.fans or [] if _n(r.get("kw")) and int(_n(r.get("count"), 1)) > 0]
    pumps = [r for r in h.pumps or [] if _n(r.get("kw")) and int(_n(r.get("count"), 1)) > 0]
    pf = h.pf_kw if h.pf_kw else sum(_n(r["kw"]) * int(_n(r.get("count"), 1)) for r in fans)
    pp = h.pp_kw if h.pp_kw else sum(_n(r["kw"]) * int(_n(r.get("count"), 1)) for r in pumps)
    pt = h.pt_kw
    tot = ps + pf + pp + pt
    prs, prf, prp, prt = ps / tot, pf / tot, pp / tot, pt / tot
    p.rows.append(("設計功率 Ps／Pf／Pp／Pt", f"{ps:,.1f}／{pf:,.1f}／{pp:,.1f}／{pt:,.1f} kW",
                   f"PRs {prs:.3f}、PRf {prf:.3f}、PRp {prp:.3f}、PRt {prt:.3f}"))
    # ---- 耗電比
    rf_ratio = rp_ratio = 1.0
    if h.ed == ED15:
        if h.pf_ratio:
            rf_ratio = h.pf_ratio
            p.rows.append(("ΣPFi/ΣPFci（直接輸入）", f"{rf_ratio:.3f}", ""))
        elif any(_n(r.get("sa")) for r in fans):
            s_pf = s_pfc = 0.0
            for r in fans:
                n, kw, sa = int(_n(r.get("count"), 1)), _n(r["kw"]), _n(r.get("sa"))
                if not sa:
                    raise ValueError(f"風機「{r.get('no') or r.get('kind')}」請填送風量 SAi（L/s）")
                kind = r.get("kind") or FAN_KINDS[0]
                a = _n(r.get("pd")) * sa / 650100
                if kind in PW15:
                    pw, fme = sa * PW15[kind], 1.0
                else:
                    pw, fme = sa * 0.00175 + a, X.motor_eff(kw)
                s_pf += kw * n
                s_pfc += pw / fme * n
            rf_ratio = s_pf / s_pfc
            p.rows.append(("ΣPFi/ΣPFci", f"{rf_ratio:.3f}", f"{s_pf:,.2f}/{s_pfc:,.2f} kW（PWi/FMe）"))
        else:
            p.notes.append("未填風機送風量：ΣPFi/ΣPFci 以 1.0 計（同手冊案例假設）")
        if h.pp_ratio:
            rp_ratio = h.pp_ratio
            p.rows.append(("ΣPPi/ΣPPci（直接輸入）", f"{rp_ratio:.3f}", ""))
        elif pumps:
            cap = sum(c["rt"] * (c["n"] - c["backup"]) for c in h.ch) * RT_KW
            kc, kh = 0.698, 0.372
            s_pp = sum(_n(r["kw"]) * int(_n(r.get("count"), 1)) for r in pumps)
            uses = {r.get("use") for r in pumps}
            s_ppc = (kc * 0.0379 * cap if "冰水泵" in uses else 0) + (kh * 0.0427 * cap if "冷卻水泵" in uses else 0)
            rp_ratio = s_pp / s_ppc
            p.rows.append(("ΣPPi/ΣPPci", f"{rp_ratio:.3f}", f"{s_pp:,.2f}/{s_ppc:,.2f} kW（冷凍能力 {cap:,.0f} kW）"))
        else:
            p.notes.append("未填水泵：ΣPPi/ΣPPci 以 1.0 計")
    # ---- 節能技術
    t = techs(h.ed)
    sums = {"Rs": 0.0, "Rf": 0.0, "Rp": 0.0, "Rt": 0.0, "Rm": 0.0}
    for name, r, a_self in h.techs:
        if name not in t:
            continue
        g, a = t[name]
        if a is None:
            a = a_self or 0.0
        sums[g] += a * r
    rs = 1 - sums["Rs"]
    if h.ed == ED15 and rs < 0.5:
        p.notes.append(f"Rs = {rs:.3f} < 0.5，依 2015 版規定以 0.5 計")
        rs = 0.5
    rf, rp, rt, rm = 1 - sums["Rf"], 1 - sums["Rp"], 1 - sums["Rt"], 1 - sums["Rm"]
    p.rows.append(("Rs／Rf／Rp／Rt／Rm", f"{rs:.3f}／{rf:.3f}／{rp:.3f}／{rt:.3f}／{rm:.3f}", "表2-4.10"))
    terms = [prs * cop_r * rs, prf * rf_ratio * rf, prp * rp_ratio * rp, prt * rt]
    eac = sum(terms) * rm
    if h.ed == ED15:
        eac *= h.vac
        f = "{PRs·COP比·Rs + PRf·PF比·Rf + PRp·PP比·Rp + PRt·Rt}·Rm·Vac"
    else:
        f = "{PRs·COP比·Rs + PRf·Rf + PRp·Rp + PRt·Rt}·Rm（102.5.7 修正）"
    p.rows.append(("EAC = " + f, f"{eac:.3f}", " + ".join(f"{x:.3f}" for x in terms) + f"，Rm {rm:.3f}"
                   + (f"，Vac {h.vac}" if h.ed == ED15 else "")))
    p.eac = eac
    p.vals = dict(hsc=hsc, hscc=hscc, a1=prs, a2=prf, a3=prp, a4=prt, b1=cop_r, b2=rf_ratio, b3=rp_ratio,
                  c1=rs, c2=rf, c3=rp, c4=rt, c5=rm)
    return p


def eac_indiv(ed: str, area: float, proof: bool, a1: float, a2: float, vac: float = 1.0) -> Part:
    """式 2-4.8：EAC = [0.8 − (0.4Ar + 0.2Ar')]（×Vac，2015）；無證明 EAC = 0.8。"""
    v = vac if ed == ED15 else 1.0
    p = Part(0.8 * v)
    if proof and area > 0:
        ar, ar2 = a1 / area, a2 / area
        if ar + ar2 > 1 + 1e-9:
            raise ValueError("個別空調：一、二級面積合計超過個別空調面積")
        p.eac = (0.8 - (0.4 * ar + 0.2 * ar2)) * v
        p.vals = dict(ar=ar, ar2=ar2)
        p.rows.append(("EAC = [0.8 − (0.4Ar + 0.2Ar')]" + ("×Vac" if ed == ED15 else ""), f"{p.eac:.3f}",
                       f"Ar {ar:.3f}、Ar' {ar2:.3f}" + (f"，Vac {vac}" if ed == ED15 else "")))
    else:
        p.rows.append(("EAC = 0.8" + ("×Vac" if ed == ED15 else "") + "（無能源效率標示證明）", f"{p.eac:.3f}", ""))
    return p


# ---------------------------------------------------------------- 照明
def el_calc(ed: str, lamps: list, rooms: list, b1=0.0, b2=0.0, b4=0.0):
    """回傳 (EL, IER, IDR, 燈具列, 空間列)。"""
    s_base = s_real = 0.0
    lrows = []
    for r in lamps or []:
        n, w = int(_n(r.get("n"))), _n(r.get("w"))
        if n <= 0 or not w:
            continue
        b = B_OPTS[ed].get(r.get("b"), 1.0) if B_OPTS[ed] else 1.0
        c = C_OPTS.get(r.get("c"), 1.0)
        d = D_OPTS[ed].get(r.get("d"), 1.0)
        ri = 1.0
        if ed == ED12:
            ri = R12.get(r.get("src"))
            if ri is None or _n(r.get("ri")):
                ri = _n(r.get("ri"))
            if not ri:
                raise ValueError(f"燈具「{r.get('name') or ''}」請填光源效率比 ri（LED 依實驗數據）")
        base = n * w * ri
        real = n * w * b * c * d
        s_base += base
        s_real += real
        lrows.append((r.get("name") or "", f"{n}", f"{w:g}", f"{ri:g}" if ed == ED12 else "", f"{b:g}", f"{c:g}", f"{d:g}",
                      f"{base:,.1f}", f"{real:,.1f}"))
    if not lrows:
        raise ValueError("照明：請在燈具表填至少一列燈具數量與功率")
    ier = s_real / s_base
    s_w = s_lpd = 0.0
    rrows = []
    for r in rooms or []:
        a, w = _n(r.get("area")), _n(r.get("watt"))
        if not a:
            continue
        base, tall = LPDC[ed].get(r.get("space"), (None, False))
        lp = _n(r.get("lpdc")) or (lpdc_height(base, tall, _n(r.get("h")), LPD_CAP.get(ed, 0.0)) if base else 0)
        if not lp:
            raise ValueError(f"空間「{r.get('name') or ''}」請選空間型態或填自訂 LPDc")
        s_w += w
        s_lpd += lp * a
        rrows.append((r.get("name") or "", f"{a:,.1f}", f"{lp:g}", f"{w:,.0f}", f"{lp * a:,.0f}"))
    if not rrows:
        raise ValueError("照明：請在主要作業空間表填至少一列面積與照明功率")
    idr = s_w / s_lpd
    el = ier * idr * (1 - b1 - b2 - b4)
    lrows.append(("合計", "", "", "", "", "", "", f"{s_base:,.1f}", f"{s_real:,.1f}"))
    rrows.append(("合計", "", "", f"{s_w:,.0f}", f"{s_lpd:,.0f}"))
    return el, ier, idr, lrows, rrows


# ---------------------------------------------------------------- 得分
def rs41(eev: float, a: float, hi: float = 14.0) -> float:
    return clamp(a * (0.8 - eev) / 0.8 + 2.0, 0.0, hi)


def rs42(eac: float, k: float = 18.6, hi: float = 12.0) -> float:
    return clamp(k * (0.8 - eac) / 0.8 + 1.5, 0.0, hi)


def rs43(ed: str, el: float, k: float | None = None, hi: float = 6.0) -> float:
    if ed == ED12:
        return clamp(10.5 * (0.7 - el) / 0.7 + 1.5, 0.0, hi)
    return clamp((k or 9.0) * (0.8 - el) / 0.8 + 1.5, 0.0, hi)
