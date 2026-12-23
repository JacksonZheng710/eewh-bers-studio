"""2024 BERS 增訂：住宅單位能效評估系統 RU-BERS、既有集合住宅共用部分能效專家評估系統 ERP-BERSe。"""
from __future__ import annotations

from eewh_bers.suite.methods.core import F, H, Report, register

ED24 = "2024 BERS 建築能效評估手冊"

# ------------------------------------------------------------------ RU-BERS
VENT = ["雙向開窗通風", "單雙向開窗通風", "單向開窗通風", "無開窗"]
ROOF = ["非頂樓", "頂樓（民國 110.1.1 以後建造）", "頂樓（民國 109.12.31 以前建造）"]
# 表3：(通風, 優良外遮陽, 嚴重日曬) -> 依屋頂三欄
_T3 = {
    ("雙向開窗通風", True, False): (0.25, 0.20, 0.15), ("雙向開窗通風", True, True): (0.20, 0.15, 0.10),
    ("雙向開窗通風", False, False): (0.20, 0.15, 0.10), ("雙向開窗通風", False, True): (0.15, 0.10, 0.05),
    ("單雙向開窗通風", True, False): (0.15, 0.10, 0.05), ("單雙向開窗通風", True, True): (0.10, 0.05, 0.0),
    ("單雙向開窗通風", False, False): (0.10, 0.05, 0.0), ("單雙向開窗通風", False, True): (0.05, 0.0, -0.05),
    ("單向開窗通風", True, False): (0.05, 0.0, -0.05), ("單向開窗通風", True, True): (0.0, -0.05, -0.10),
    ("單向開窗通風", False, False): (0.0, -0.05, -0.10), ("單向開窗通風", False, True): (-0.05, -0.10, -0.15),
    ("無開窗", False, False): (-0.05, -0.10, -0.15), ("無開窗", False, True): (-0.10, -0.15, -0.20),
}
# 表1 碳排率基準 (AR, LR, HWR, KR)
RU_RATE = {"公寓住宅（集合住宅）": (0.327, 0.205, 0.188, 0.280), "透天住宅": (0.404, 0.312, 0.148, 0.136)}
# 表5
AC = {"一級能效 0.39": 0.39, "二級能效 0.29": 0.29, "三級能效 0.25": 0.25, "四級能效 0.12": 0.12,
      "五級能效 0": 0.0, "無空調／無資料 0": 0.0}
LAMP = {"LED 燈具 0.4": 0.4, "T5 燈具 0.2": 0.2, "T8 燈具 0.1": 0.1, "鹵素燈具 0": 0.0}
HW = {"即熱式燃氣 一級 0.2": 0.2, "即熱式燃氣 二級 0.09": 0.09, "即熱式燃氣 三級 0.05": 0.05, "即熱式燃氣 四級 0": 0.0,
      "電貯備型 一級 0.06": 0.06, "電貯備型 二級 0.05": 0.05, "電貯備型 三級 0.03": 0.03, "電貯備型 四級 0.02": 0.02,
      "電貯備型 五級 0": 0.0, "端末蓄熱式 一級 0.11": 0.11, "端末蓄熱式 二級 0.10": 0.10, "端末蓄熱式 三級 0.08": 0.08,
      "端末蓄熱式 四級 0.07": 0.07, "端末蓄熱式 五級 0.05": 0.05, "熱泵（有節能標章）0.74": 0.74,
      "熱泵（無節能標章）0.7": 0.70, "瞬熱型 0": 0.0, "無熱水器／無資料 0": 0.0}
STOVE = {"燃氣爐台 一級 0.15": 0.15, "燃氣爐台 二級 0.10": 0.10, "燃氣爐台 三級 0.05": 0.05, "燃氣爐台 四級 0": 0.0,
         "IH 電磁爐 0.22": 0.22, "鹵素爐／電陶爐 0": 0.0, "無爐台／無資料 0": 0.0}
RU_GRADES = [(0.30, "1+"), (0.25, "1"), (0.20, "2"), (0.15, "3"), (0.10, "4"), (0.05, "5"), (0.0, "6")]


def acr1_room(vent, shade, sun, roof):
    shade = bool(shade) and vent != "無開窗"          # 無開窗房間無外遮陽可言
    return _T3[(vent, shade, bool(sun))][ROOF.index(roof)]


def ru_grade(tcrr):
    for t, g in RU_GRADES:
        if tcrr >= t - 1e-9:
            return g
    return "7"


F_RU = [
    H("RU-BERS 住宅單位", "TCRR = AR(ACR1+ACR2) + LR·LCR + HWR·HWCR + KR·KCR（式1、表1）",
      guide="評估範疇為所有居室（不含玄關、走道、衛浴、儲藏室、車庫、樓梯間、電梯間、屋突）。兩機能空間無隔間時視同一間；"
            "四間以下獨立房間（不含客餐廚）都要評空調，五間以上無空調的房間可不計。"),
    F("htype", "住宅型式（表1 碳排率）", "choice", options=list(RU_RATE)),
    F("ru_rooms", "各居室（表4、表6）", "table", rows=3,
      options=[F("name", "房間", "text", ""), F("vent", "開窗通風形式", "choice", options=VENT),
               F("shade", "優良外遮陽", "bool", False,
                 tip="1m 以上陽台或同等外遮陽、面對仰角 30° 以上建築物、或 10m 內高於屋頂的闊葉大喬木"),
               F("sun", "嚴重日曬", "bool", False, tip="開窗正對 SSW（202.5°）～W（270°），且外牆 U > 2.0"),
               F("roof", "屋頂", "choice", options=ROOF),
               F("ac", "空調機能效", "choice", options=list(AC), tip="窗型、分離式（含 VRV）同表"),
               F("lamp", "主燈具", "choice", options=list(LAMP)),
               F("lamp2", "混用第二種燈具", "choice", options=["（無）"] + list(LAMP), tip="兩種燈具混用時取平均")]),
    H("熱水器與爐台（表5）"),
    F("hw", "熱水器", "choice", options=list(HW)),
    F("stove", "爐台", "choice", options=list(STOVE)),
]


@register(ED24, "住宅（透天、集合住宅）", "RU-BERS 住宅單位能效評估", F_RU,
          "增訂第一篇：TCRR 依表2 分 1+～7 級（≧0.30 為 1+ 級近零碳）")
def m_ru(v):
    rows = [r for r in v.get("ru_rooms") or [] if r.get("vent") in VENT]
    if not rows:
        raise ValueError("請至少填一間居室")
    rep = Report("RU-BERS 住宅單位能效評估")
    ar, lr, hwr, kr = RU_RATE[v["htype"]]
    tab, s1, s2, sl = [], 0.0, 0.0, 0.0
    for i, r in enumerate(rows, 1):
        a1 = acr1_room(r["vent"], r.get("shade"), r.get("sun"), r.get("roof") or ROOF[0])
        a2 = AC.get(r.get("ac"), 0.0)
        l1 = LAMP.get(r.get("lamp"), 0.0)
        l = (l1 + LAMP[r["lamp2"]]) / 2 if r.get("lamp2") in LAMP else l1
        s1, s2, sl = s1 + a1, s2 + a2, sl + l
        tab.append([r.get("name") or str(i), r["vent"], "是" if r.get("shade") and r["vent"] != "無開窗" else "否",
                    "是" if r.get("sun") else "否", (r.get("roof") or ROOF[0]).split("（")[0] + (
                        "" if (r.get("roof") or ROOF[0]) == ROOF[0] else ("110 後" if "110" in r["roof"] else "109 前")),
                    f"{a1:+.2f}", f"{a2:.2f}", f"{l:.2f}"])
    n = len(rows)
    acr1, acr2, lcr = s1 / n, s2 / n, sl / n
    hwcr, kcr = HW[v["hw"]], STOVE[v["stove"]]
    tcrr = ar * (acr1 + acr2) + lr * lcr + hwr * hwcr + kr * kcr
    g = ru_grade(tcrr)
    rep.table("各居室減碳率（表3、表5）", ["房間", "通風", "優良外遮陽", "嚴重日曬", "屋頂", "ACR1i", "ACR2i", "LCRi"],
              tab + [["平均（÷N=%d）" % n, "", "", "", "", f"{acr1:+.3f}", f"{acr2:.3f}", f"{lcr:.3f}"]])
    rep.sec("總減碳率 TCRR（式1）", [
        ("住宅型式", v["htype"], f"AR {ar}、LR {lr}、HWR {hwr}、KR {kr}"),
        ("空調 AR×(ACR1+ACR2)", f"{ar * (acr1 + acr2):.4f}", f"{ar}×({acr1:.3f}+{acr2:.3f})"),
        ("照明 LR×LCR", f"{lr * lcr:.4f}", f"{lr}×{lcr:.3f}"),
        ("熱水器 HWR×HWCR", f"{hwr * hwcr:.4f}", f"{hwr}×{hwcr:g}（{v['hw']}）"),
        ("爐台 KR×KCR", f"{kr * kcr:.4f}", f"{kr}×{kcr:g}（{v['stove']}）"),
        ("TCRR", f"{tcrr:.3f}", "")])
    rep.sec("能效分級（表2）", [("等級", g + ("（近零碳住宅）" if g == "1+" else ""),
                             "1+ ≧0.30、1 ≧0.25、2 ≧0.20、3 ≧0.15、4 ≧0.10、5 ≧0.05、6 ≧0、7 <0")])
    if kcr < STOVE["IH 電磁爐 0.22"]:
        alt = tcrr + kr * (0.22 - kcr)
        rep.notes.append(f"爐台改 IH 電磁爐：TCRR → {alt:.3f}（{ru_grade(alt)} 級）")
    rep.summary = [("TCRR", f"{tcrr:.3f}"), ("等級", g)]
    rep.outputs = {"tcrr": tcrr}
    return rep
