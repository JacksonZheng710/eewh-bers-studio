"""2024 BERS 增訂第二篇：既有集合住宅共用部分能效專家評估系統 ERP-BERSe。"""
from __future__ import annotations

from eewh_bers.suite.methods.core import F, H, Report, register

ED24 = "2024 BERS 建築能效評估手冊"

EV_VENT = ["二方位以上有可開啟窗（兩向對流）", "只有一方位有 2.0m² 以上可開啟窗", "皆無 2.0m² 以上可開啟窗"]
# 表8：(通風, 開窗率≧70%, 嚴重日曬) -> EVSn
_T8 = {(0, False, False): 0.200, (0, False, True): 0.175, (0, True, False): 0.150, (0, True, True): 0.100,
       (1, False, False): 0.075, (1, False, True): 0.050, (1, True, False): 0.025, (1, True, True): 0.000,
       (2, False, False): -0.025, (2, False, True): -0.050, (2, True, False): -0.075, (2, True, True): -0.050}
AC_KINDS = ["窗型冷氣", "分離式冷氣", "氣冷式箱型冷氣", "水冷式箱型冷氣", "VRF 冷氣"]
AC_GRADE = ["1 級", "2 級", "3 級以下"]
_T10 = ((0.3, 0.2, 0.0), (0.2, 0.1, -0.1), (0.1, 0.0, -0.2))     # 表10：機齡區間 × 等級
LS_OPT = ["太亮", "照度舒適", "太暗"]
FAN_OPT = {"無節能策略之單機送排風 1.0": 1.0, "節能標章風機單機送排風 0.8": 0.8,
           "多機台數控制送排風 0.7": 0.7, "CO 偵測變頻風機控制 0.7": 0.7}
PUMP_KIND = ["直立式水泵", "非直立式（同軸式、聯軸式）"]
EL_OPT = {"無齒輪永磁同步 VVVF＋電力回升 0.6": 0.6, "無齒輪永磁同步 VVVF 0.5": 0.5, "一般交流變壓 ACVV 0": 0.0}
ERP_GRADES = [(0.30, "1+"), (0.18, "1"), (0.08, "2"), (0.04, "3"), (0.02, "4"), (-0.05, "5"), (-0.2, "6")]


def acs_room(kind, age, grade):
    """表10：窗型／分離式 <7、7～15、>15 年；箱型／VRF <10、10～20、>20 年。"""
    lo, hi = (7, 15) if AC_KINDS.index(kind) < 2 else (10, 20)
    band = 0 if age < lo else (1 if age <= hi else 2)
    return _T10[band][AC_GRADE.index(grade)], band


def pcs_unit(age, kind, rust):
    vert = kind == PUMP_KIND[0]
    if age < 15:
        return (0.0 if rust else 0.3) if vert else (-0.2 if rust else 0.0)
    return (-0.3 if rust else 0.1) if vert else (-0.5 if rust else -0.2)


def erp_grade(t):
    for th, g in ERP_GRADES:
        if t >= th - 1e-9:
            return g
    return "7"


def _wavg(pairs):
    w = sum(a for _, a in pairs)
    return sum(x * a for x, a in pairs) / w if w > 0 else 0.0


F_ERP = [
    H("ERP-BERSe 既有集合住宅共用部分", "TESR = 0.15LS + 0.13(EVS+ACS) + 0.23PCS + 0.16VS + 0.33ES（式9）",
      guide="只評住戶共用空間（門廳、會客、管理櫃檯、健身房、娛樂室、物管辦公室…）；梯廳、走道、儲藏、機械室、停車場、"
            "樓梯間、屋突、半戶外、游泳池、三溫暖不評。無電梯、無地下停車或無管委會的公寓不適用。"),
    F("erp_spaces", "共用空間：外殼、空調、照明（表8～11）", "table", rows=2,
      options=[F("name", "共用空間", "text", ""), F("area", "樓地板面積 AFn", unit="m²", optional=True, default=None),
               F("vent", "可開啟窗（通風）", "choice", options=EV_VENT),
               F("big", "開窗率 ≧70%", "bool", False, tip="鄰接外氣開窗面積 ÷ 鄰接外氣立面面積"),
               F("sun", "最大開窗面嚴重日曬", "bool", False,
                 tip="正對 SSW～W，且無遮蔽角 45° 以下外遮陽，且不在闊葉大喬木 10m×10m 遮蔭範圍內"),
               F("ac_kind", "空調型式", "choice", options=["（無空調）"] + AC_KINDS),
               F("ac_age", "空調機齡（年）", optional=True, default=None),
               F("ac_grade", "節能標章／能效等級", "choice", options=AC_GRADE),
               F("led", "燈具全面 LED", "bool", True),
               F("lux", "全面開燈時照度", "choice", options=LS_OPT, tip="評估者主觀判斷，層板燈、裝飾燈可不開")]),
    F("erp_fans", "地下室送排風機（表12，逐層）", "table", rows=0,
      options=[F("floor", "樓層", "text", ""), F("count", "台數", "int", optional=True, default=None),
               F("tp", "總功率 TPn", unit="kW", optional=True, default=None),
               F("ctrl", "控制方式", "choice", options=list(FAN_OPT))]),
    F("erp_pumps", "揚水泵（表13～14，逐水塔）", "table", rows=0,
      options=[F("no", "水塔編號", "text", ""), F("count", "台數", "int", optional=True, default=None),
               F("age", "機齡（年）", optional=True, default=None, tip="無資料以竣工日起算"),
               F("pp", "水泵功率 PPn", unit="kW", optional=True, default=None),
               F("kind", "機型", "choice", options=PUMP_KIND), F("rust", "明顯銹蝕", "bool", False)]),
    F("erp_lifts", "電梯（表15）", "table", rows=0,
      options=[F("no", "電梯編號", "text", ""), F("count", "台數", "int", optional=True, default=1),
               F("age", "機齡（年）", optional=True, default=None),
               F("kind", "電梯形式", "choice", options=list(EL_OPT))]),
]


def _spaces(v, rep, advice):
    sp = [r for r in v.get("erp_spaces") or [] if (r.get("area") or 0) > 0]
    if not sp:
        raise ValueError("請至少填一個共用空間（含樓地板面積）")
    tab, ev, ac, ls = [], [], [], []
    for r in sp:
        a, name = float(r["area"]), r.get("name") or ""
        key = (EV_VENT.index(r.get("vent") or EV_VENT[0]), bool(r.get("big")), bool(r.get("sun")))
        e = _T8[key]
        ev.append((e, a))
        if key == (2, True, True):
            rep.notes.append("表8「皆無可開啟窗、開窗率≧70%、有嚴重日曬」手冊印 −0.050（依規律似應為 −0.100），依手冊取值")
        if key[0] == 2 or (key[2] and e <= 0.05):
            advice.append(f"{name}：新增 2.0m² 以上可開啟窗；嚴重日曬方位玻璃加貼低遮蔽係數節能膜，或加隔熱窗簾、外遮陽")
        if r.get("ac_kind") in AC_KINDS:
            c, band = acs_room(r["ac_kind"], float(r.get("ac_age") or 0), r.get("ac_grade") or AC_GRADE[0])
            ctxt = f"{c:+.1f}"
            if c <= 0 or band:
                advice.append(f"{name}：空調更新時改採 1 級節能標章／能效等級")
        else:
            c, ctxt = 0.0, "0（無空調）"
        ac.append((c, a))
        led, lux = r.get("led", True) is not False, r.get("lux") or LS_OPT[1]
        l = (0.5 if lux == LS_OPT[1] else 0.2) if led else (0.2 if lux == LS_OPT[1] else 0.0)
        ls.append((l, a))
        if not led:
            advice.append(f"{name}：燈具汰舊換新時改用高效率 LED")
        elif lux != LS_OPT[1]:
            advice.append(f"{name}：" + ("減少 LED 燈數量" if lux == LS_OPT[0] else "新增一些高效率 LED 燈"))
        tab.append([name, f"{a:g}", f"{e:+.3f}", ctxt, f"{l:.1f}"])
    evs, acs, lsv = _wavg(ev), _wavg(ac), _wavg(ls)
    rep.table("共用空間 EVSn／ACSn／LSn（表8、10、11）", ["空間", "AFn m²", "EVSn", "ACSn", "LSn"],
              tab + [["面積加權", f"{sum(a for _, a in ev):g}", f"{evs:+.3f}", f"{acs:+.3f}", f"{lsv:.3f}"]])
    return evs, acs, lsv


def _fans(v, rep, advice):
    fans = [r for r in v.get("erp_fans") or [] if (r.get("tp") or 0) > 0]
    if not fans:
        rep.notes.append("未填送排風機，VS 以 0 計")
        return 0.0
    k = [FAN_OPT.get(r.get("ctrl"), 1.0) for r in fans]
    vs = sum((1.0 - x) * r["tp"] for x, r in zip(k, fans)) / sum(r["tp"] for r in fans)
    rep.table("送排風機 VS（表12）", ["樓層", "台數", "TPn kW", "VSn", "(1−VSn)×TPn"],
              [[r.get("floor") or "", f"{r.get('count') or ''}", f"{r['tp']:g}", f"{x:g}", f"{(1 - x) * r['tp']:.2f}"]
               for x, r in zip(k, fans)] + [["VS", "", "", "", f"{vs:.3f}"]])
    if 1.0 in k:
        advice.append("送排風機：改用節能標章風機、多機台數控制或 CO 偵測變頻控制")
    return vs


def _pumps(v, rep, advice):
    pumps = [r for r in v.get("erp_pumps") or [] if (r.get("pp") or 0) > 0]
    if not pumps:
        rep.notes.append("未填揚水泵，PCS 以 0 計")
        return 0.0
    rows, pr = [], []
    for r in pumps:
        p = pcs_unit(float(r.get("age") or 0), r.get("kind") or PUMP_KIND[0], r.get("rust"))
        pr.append((p, r["pp"]))
        rows.append([r.get("no") or "", f"{r.get('age') or 0:g}", r.get("kind") or PUMP_KIND[0],
                     "有" if r.get("rust") else "無", f"{r['pp']:g}", f"{p:+.1f}"])
        if p != 0.3:
            advice.append(f"揚水泵 {r.get('no') or ''}：更新為直立式高效率水泵（BERS 附錄三），功率縮小時申請契約容量變更")
    pcs = _wavg(pr)
    rep.table("揚水泵 PCS（表14）", ["水塔", "機齡", "機型", "銹蝕", "PPn kW", "PCSn"],
              rows + [["PCS（功率加權）", "", "", "", "", f"{pcs:+.3f}"]])
    rep.notes.append("PCS 手冊印 ΣPCSn/ΣPPn，依文義採水泵功率加權平均 Σ(PCSn×PPn)/ΣPPn")
    return pcs


def _lifts(v, rep, advice):
    lifts = [r for r in v.get("erp_lifts") or [] if r.get("kind") in EL_OPT]
    if not lifts:
        rep.notes.append("未填電梯，ES 以 0 計")
        return 0.0
    n = sum(int(r.get("count") or 1) for r in lifts)
    es = sum(EL_OPT[r["kind"]] * int(r.get("count") or 1) for r in lifts) / n
    rep.table("電梯 ES（表15）", ["編號", "台數", "機齡", "形式", "ESn"],
              [[r.get("no") or "", f"{int(r.get('count') or 1)}", f"{r.get('age') or ''}", r["kind"], f"{EL_OPT[r['kind']]:g}"]
               for r in lifts] + [["ES（÷台數）", f"{n}", "", "", f"{es:.3f}"]])
    if any(EL_OPT[r["kind"]] == 0 for r in lifts):
        advice.append("電梯：屆齡更換時改用無齒輪永磁同步 VVVF（加電力回升裝置更佳）")
    return es


@register(ED24, "既有建築（各類）", "ERP-BERSe 既有集合住宅共用部分", F_ERP, "增訂第二篇：TESR 依表6 分 1+～7 級")
def m_erp(v):
    rep = Report("ERP-BERSe 既有集合住宅共用部分能效專家評估")
    advice = []
    evs, acs, lsv = _spaces(v, rep, advice)
    vs, pcs, es = _fans(v, rep, advice), _pumps(v, rep, advice), _lifts(v, rep, advice)
    tesr = 0.15 * lsv + 0.13 * (evs + acs) + 0.23 * pcs + 0.16 * vs + 0.33 * es
    g = erp_grade(tesr)
    rep.sec("總節能率 TESR（式9）", [
        ("照明 0.15×LS", f"{0.15 * lsv:.4f}", f"LS {lsv:.3f}"),
        ("外殼＋空調 0.13×(EVS+ACS)", f"{0.13 * (evs + acs):.4f}", f"EVS {evs:+.3f}、ACS {acs:+.3f}"),
        ("揚水泵 0.23×PCS", f"{0.23 * pcs:.4f}", f"PCS {pcs:+.3f}"),
        ("風機 0.16×VS", f"{0.16 * vs:.4f}", f"VS {vs:.3f}"),
        ("電梯 0.33×ES", f"{0.33 * es:.4f}", f"ES {es:.3f}"),
        ("TESR", f"{tesr:.3f}", ""),
        ("能效分級（表6）", g, "1+ ≧0.30、1 ≧0.18、2 ≧0.08、3 ≧0.04、4 ≧0.02、5 ≧−0.05、6 ≧−0.2、7 <−0.2")])
    if advice:
        rep.sec("節能改善建議", [(a, "", "") for a in dict.fromkeys(advice)])
    rep.summary = [("TESR", f"{tesr:.3f}"), ("等級", g)]
    rep.outputs = {"tesr": tesr}
    return rep
