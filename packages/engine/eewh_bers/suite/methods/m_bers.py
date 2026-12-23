"""2024 BERS（BERSn、BERSe、E-BERSe、R-BERSn）與 2026 EEWH 各類（BC、RS、GF、EB&RN）。"""
from __future__ import annotations

import dataclasses

from eewh_bers.suite.data import bers2024 as D
from eewh_bers.suite.data import eewh2026_ebrn as E
from eewh_bers.suite.engine import bers as B
from eewh_bers.suite.engine import ebrn as R
from eewh_bers.suite.engine import eewh2026 as N
from eewh_bers.suite.engine import rbers as RB
from eewh_bers.suite.engine.itemized import gf_ren1_2026
from eewh_bers.suite.methods import calc_fields as C
from eewh_bers.suite.methods import f_bills as FB
from eewh_bers.suite.methods.core import F, H, Report, fmt, register

CODE_OPTS = [f"{c} {v['name']}" for c, v in D.CATEGORIES.items()] + ["M5 （依 B2）", "M6 （依 C2）", "M7 （依 L1）"]
ET_OPTS = list(D.ELEVATOR_ET)
ESG_OPTS = list(D.ES_YOH)
EHW_OPTS = ["（無中央熱水）"] + list(D.EHW)


def code_of(s):
    return s.split()[0]


# ------------------------------------------------------------------ 欄位群組
def f_site(es=True):
    out = [
        H("建築基本資料", guide="依建照圖說填寫：使用分類、樓地板面積、樓層數。停車場、機房、倉庫等面積填在「免評估分區」。"),
        F("code", "附錄一表A 分類", "choice", options=CODE_OPTS, tip="依建築使用分類選擇"),
        F("zone", "城鄉係數分區 UR", "choice", options=list(D.ZONES), tip="A 1.0／B 0.95／C 0.8／D 0.7（依類別）"),
        F("intermittent", "間歇空調型", "bool", False, tip="無勾選＝全年空調型"),
        F("af", "總樓地板面積 AF", unit="m²", decimals=2),
        F("exempt_areas", "免評估分區面積 ΣAfk", unit="m²", decimals=2, tip="停車場、機房、倉庫等"),
        F("floors_above", "地上樓層數", "int", 1, tip="取 CFn"),
    ]
    if es:
        out.append(F("es_group", "表3.2 類組（Es、YOH）", "choice", options=ESG_OPTS))
    out.append(F("yoh", "電梯年營運時間 YOH", optional=True, default=None, unit="h/yr", tip="留空依表3.2；工廠等需自填"))
    return out


F_ELEV = [
    H("電梯（表3.1）", guide="依電梯設備表，每一組相同規格的電梯填一列；沒有電梯就把台數改成 0。"),
    F("elevators", "電梯", "table", options=[
        F("count", "台數", "int", 1), F("floors", "服務樓層數", "int", 6),
        F("speed", "額定速度 m/min（31F↑）", optional=True, default=None),
        F("et", "驅動型式", "choice", options=ET_OPTS)], rows=1),
]

F_EFF = C.eev_fields() + C.eac_fields() + C.el_fields()


def pre_std(v, rep):          # 新建建築：2024 附錄二
    if v.get("intermittent") and not v.get("ac_intermittent"):
        v["ac_intermittent"] = True       # 間歇空調型建築 → INAC 1.2（手冊同一認定原則）
    v["eev"], v["eac"], v["el"] = C.resolve_all(v, rep, rule="2024")
    rep.outputs.update(eev=v["eev"], eac=v["eac"], el=v["el"])


def pre_exist(v, rep):        # 既有建築：附錄四（EEV 依標章／預設，不計算）
    if v.get("intermittent") and not v.get("ac_intermittent"):
        v["ac_intermittent"] = True       # 建築為間歇空調型 → 小型中央／個別空調 INAC 1.2，免重複勾選
    _, v["eac"], v["el"] = C.resolve_all(v, rep, rule="exist", eev=False)
    rep.outputs.update(eac=v["eac"], el=v["el"])
    if str(v.get("approach", "")).startswith("改善"):
        v["eac_a"] = C.resolve_eac(v, rep, "a_", rule="exist", label="改善後空調")
        v["el_a"] = C.resolve_el(v, rep, "a_", label="改善後照明", exist=True)
        rep.sections.insert(0, ("效率指標彙整", [("改善前 EAC／EL", f"{v['eac']:.3f} / {v['el']:.3f}", ""),
                                             ("改善後 EAC／EL", f"{v['eac_a']:.3f} / {v['el_a']:.3f}", "")], None))


def pre_res(v, rep):          # 住宅：住戶（1）＋共用（2）
    v["eev"] = C.resolve_eev(v, rep)
    v["eac1"] = C.resolve_eac(v, rep, "p1_", rule="2024", residential=True, label="住戶空調")
    v["el1"] = C.resolve_el(v, rep, "p1_", label="住戶照明")
    if v.get("house") == "透天住宅":
        v["eac2"], v["el2"] = v["eac1"], v["el1"]
    else:
        v["eac2"] = C.resolve_eac(v, rep, "p2_", rule="2024", residential=False, label="共用空調")
        v["el2"] = C.resolve_el(v, rep, "p2_", label="共用照明")
    rep.sections.insert(0, ("效率指標彙整", [("EEV", f"{v['eev']:.3f}", ""),
                                         ("EAC1 住戶／EAC2 共用", f"{v['eac1']:.3f} / {v['eac2']:.3f}", ""),
                                         ("EL1 住戶／EL2 共用", f"{v['el1']:.3f} / {v['el2']:.3f}", "")], None))
    rep.outputs.update(eev=v["eev"], eac=v["eac1"], el=v["el1"])

F_HW = [
    H("中央熱水（旅館、醫院、宿舍、健身休閒）", guide="只有設置中央熱水系統的旅館、醫院、宿舍、健身休閒建築才需要填，其他可略過。", fold=True),
    F("hpc", "熱水相當功率 HPC", unit="kW", tip="HPC = 2.08×Σ(HW×NP)"),
    F("ehw", "熱水系統", "choice", options=EHW_OPTS),
]

F_PV = [
    H("3-8 再生能源優惠／3-9 淨零建築", guide="有設置太陽光電等再生能源才需要填，可加分。", fold=True),
    F("pv", "再生能源優惠", "choice", options=["無", "A 法（設置面積比）", "B 法（發電量）"]),
    F("pv_t", "再生能源形式係數 T", default=1.0, tip="太陽光電 1.0"),
    F("pv_rs", "設置比例 Rs（A 法）", default=0.0),
    F("pv_kw", "設置容量（B 法）", unit="kW"),
    F("pv_yield", "最大發電效率（B 法）", default=3.0, unit="kWh/kW·day", tip="表3.5 依地區"),
    F("tge", "全年再生能源發電量 TGE（淨零檢核）", unit="kWh/yr", tip="0 則不檢核"),
]

F_BETA = [F("beta1", "電力排碳係數 β1", default=B.BETA1, unit="kgCO2e/kWh", decimals=3, tip="預設為目前能源署公告值；公告更新時直接修改，數值存在專案檔")]


def _elevators(v):
    out = []
    for r in v.get("elevators", []):
        if not r.get("count"):
            continue
        out.append(B.Elevator(int(r["count"]), B.elevator_eel(int(r.get("floors") or 6), r.get("speed")),
                              D.ELEVATOR_ET[r.get("et") or ET_OPTS[0]]))
    return out


def need(cond, msg):
    if not cond:
        raise ValueError(msg)


def bersn_input(v, **kw):
    need(v["af"] - v["exempt_areas"] > 0, "請輸入總樓地板面積 AF（需大於免評估面積）")
    ehw = v.get("ehw", EHW_OPTS[0])
    return B.BERSnInput(
        code=code_of(v["code"]), zone=v["zone"], intermittent=v["intermittent"], af=v["af"],
        exempt_areas=v["exempt_areas"], floors_above=int(v["floors_above"]), es_group=v["es_group"],
        yoh=v.get("yoh"), elevators=_elevators(v), eac=v["eac"], eev=v["eev"], el=v["el"],
        hpc=v.get("hpc", 0.0), ehw=D.EHW.get(ehw, 1.0), beta1=v["beta1"], **kw)


def zone_table(rep: Report, inp):
    if inp.zones:
        t = sum(z[0] for z in inp.zones)
        rep.table("耗能分區面積加權", ["Afi m²", "AEUIi", "LEUIi", "EEUIi"],
                  [[f"{a:,.2f}", fmt(x, 2), fmt(y, 2), fmt(z, 2)] for a, x, y, z in inp.zones] +
                  [[f"Σ {t:,.2f}", fmt(sum(a * x for a, x, _, _ in inp.zones) / t, 2),
                    fmt(sum(a * y for a, _, y, _ in inp.zones) / t, 2), fmt(sum(a * z for a, _, _, z in inp.zones) / t, 2)]])


def bers_sections(rep: Report, r: B.BERSResult, label="SCOREEE"):
    b = r.base
    rep.sec("基準值（附錄一表A）", [
        ("分類／空調型", f"{b.code}／{'間歇' if b.intermittent else '全年'}", ""),
        ("AEUI / LEUI / EEUI", f"{fmt(b.aeui, 2)} / {fmt(b.leui, 2)} / {fmt(b.eeui, 2)}", "kWh/m²·yr"),
        ("城鄉係數 UR", fmt(b.ur, 2), ""),
        ("評估面積 AFe", fmt(r.afe, 2), "m²"),
        ("EtEUI（電梯／HtEUI）", fmt(r.eteui), "kWh/m²·yr"),
        ("HpEUI（熱水）", fmt(r.hpeui), "kWh/m²·yr"),
    ])
    rows = []
    if r.weights:
        rows.append(("權重 a / b / c / d", " / ".join(fmt(x, 3) for x in r.weights.values()), ""))
        rows.append(("外殼最大節能率 Es", fmt(r.es, 2), ""))
        rows.append(("電梯效率 Et（加權）", fmt(r.et, 3), ""))
    if r.index == r.index:
        rows.append(("能效指標 EEI／SI*", fmt(r.index, 4), ""))
    rows += [(f"{label}（未封頂）", fmt(r.score_raw, 2), ""), (label, fmt(r.score, 2), "上限 100"),
             ("能效等級", r.grade, "")]
    rep.sec("能效計算", rows)
    sc = r.scale
    rep.sec("EUI 尺度", [
        ("EUIn（50% 節能）", fmt(sc.euin, 2), "kWh/m²·yr"), ("EUIg（綠建築）", fmt(sc.euig, 2), ""),
        ("EUIm（中位）", fmt(sc.euim, 2), ""), ("EUImax", fmt(sc.euimax, 2), ""),
        ("EUI*", fmt(r.eui_star, 2), "kWh/m²·yr"), ("CEI*", fmt(r.cei_star, 2), "kgCO2e/m²·yr"),
        ("TEUI", fmt(r.teui, 2), "kWh/m²·yr"), ("節能率 ESR", fmt((r.esr or 0) * 100, 1), "%"),
    ])
    rep.sec("能效等級 EUI 上限", [(f"{g} 級", fmt(x, 1), "kWh/m²·yr") for g, x in sc.grade_limits()])
    rep.notes += r.notes


def pv_apply(rep: Report, r: B.BERSResult, v) -> float:
    s = r.score
    if v.get("pv") == "A 法（設置面積比）" and v.get("pv_rs"):
        s = min(100.0, B.pv_area_bonus(r.score, v["pv_t"], v["pv_rs"]))
        rep.sec("再生能源優惠 A 法", [("γ = 0.1·T·Rs", fmt(0.1 * v["pv_t"] * min(v["pv_rs"], 1), 3), ""),
                                    ("修正後得分", fmt(s, 2), "")])
    elif v.get("pv") == "B 法（發電量）" and v.get("pv_kw"):
        ge = B.pv_ge(v["pv_kw"], v["pv_yield"], v["pv_t"])
        s = min(100.0, B.pv_generation_bonus(r, ge))
        rep.sec("再生能源優惠 B 法", [("GE", fmt(ge, 0), "kWh/yr"), ("修正後得分（≤1.1 倍）", fmt(s, 2), "")])
    if v.get("tge"):
        ok = B.nzb_ok(r, v["tge"])
        rep.checks.append(("3-9 淨零建築（1+ 級且 TGE ≥ TEUI×AFe）", ok,
                           f"TGE {fmt(v['tge'], 0)} vs {fmt(r.teui * r.afe, 0)} kWh/yr"))
    return s


def summary(rep, s, grade=None):
    rep.summary.append(("能效得分", fmt(s, 2)))
    rep.summary.append(("能效等級", grade or B.grade_of(s)))


# ================================================================== 2024 BERS
ED24 = "2024 BERS 建築能效評估手冊"
F_BERSN = f_site() + FB.F_EXEMPT_N + F_ELEV + F_EFF + F_HW + F_PV + F_BETA


@register(ED24, "新建建築（各類：辦公、商場、學校、廠房…）", "BERSn 新建建築能效評估", F_BERSN, "第3章：EEI = a(EAC−EEV·Es) + b·EL + c·Et + d·EHW", pre=pre_std)
def m_bersn(v):
    v = dict(v)
    ex = FB.exempt_areas(v)
    r = B.bersn(bersn_input(v))
    rep = Report("2024 BERSn 新建建築能效評估")
    bers_sections(rep, r)
    s = pv_apply(rep, r, v)
    summary(rep, s)
    rep.outputs = {"score": s}
    rep.data["bersn"] = dict(v=v, r=r, score=s, exempt=ex)
    return rep


F_BERSE = f_site() + F_ELEV + [
    H("用電資料（電費單）", guide="TE 取最近連續 24 個月電費單的年平均用電量；下方「電費單」填了會自動算 TE（這格可留 0）。"
                             "免評估分區（停車場等）的 EN 依表4.2 計算，可在下方「免評估分區明細」逐區填。"),
    F("te", "全年總用電量 TE", unit="kWh/yr", decimals=0),
    F("en", "免評估分區用電 EN", unit="kWh/yr", decimals=0),
    F("esc_n", "電扶梯台數 Ns", "int", 0),
    F("esc_eec", "電扶梯用電功率基準 Eec", unit="kW", tip="表4.3：提升一層樓 5.5 kW；提升二層樓以上 8 kW"),
    F("pump_hp", "水塔高度 HP", unit="m", tip="式4.14 揚水耗電；0 則不計。多棟以各棟樓板面積加權"),
    F("pump_qdp", "每人日用水量 Qdp", unit="L/人·日", default=100.0, tip="表4.4：金融辦公、圖書館、美術館博物館文化中心皆 100"),
    F("pump_pd", "人員密度 Pd", unit="人/m²", default=0.15, tip="表4.4：金融辦公、圖書館 0.15；美術館、博物館、文化中心 0.1"),
    F("pump_rf", "有效面積比 Rf", default=0.8, tip="表4.4：金融辦公、圖書館 0.8；美術館、博物館、文化中心 0.6"),
    F("ee", "其他特殊用電 Ee", unit="kWh/yr", decimals=0),
] + FB.F_BILLS + FB.F_EXEMPT + [
    H("閒置空間", fold=True, guide="評定書「閒置空間檢驗」用；沒有就留 0。"),
    F("idle_area", "閒置未使用空間面積（≥100 m² 者）", unit="m²", decimals=2),
    F("mixed_area", "閒置或 2 類 3 組以外空間（≥總樓地板 10% 者）", unit="m²", decimals=2),
] + F_BETA


@register(ED24, "既有建築（各類）", "BERSe 既有建築（電費單法）", F_BERSE, "第4章 4-1：EUI* = [TE−UR(EN+Ees+Ep)−Ee]/AFe")
def m_berse(v):
    v = dict(v)
    rep = Report("2024 BERSe 既有建築能效評估（電費單法）")
    bc, ex = FB.apply(v, rep, "exempt_areas")
    need(v["af"] - v["exempt_areas"] > 0, "請輸入總樓地板面積 AF（需大於免評估面積）")
    need(v["te"] > 0, "請輸入全年總用電量 TE（或填電費單）")
    afe = v["af"] - v["exempt_areas"]
    yoh = v.get("yoh") or B.yoh_value(v["es_group"]) or 0
    ees = B.escalator_energy(v["esc_n"], v["esc_eec"], yoh) if v["esc_n"] else 0.0
    ep = B.pump_energy(v["pump_hp"], afe, v["pump_qdp"], v["pump_pd"], v["pump_rf"]) if v["pump_hp"] else 0.0
    r = B.berse(B.BERSeInput(code=code_of(v["code"]), zone=v["zone"], intermittent=v["intermittent"], af=v["af"],
                             exempt_areas=v["exempt_areas"], te=v["te"], en=v["en"], ees=ees, ep=ep, ee=v["ee"],
                             es_group=v["es_group"], yoh=v.get("yoh"), elevators=_elevators(v), beta1=v["beta1"]))
    rep.sec("扣除用電", [("電扶梯 Ees", fmt(ees, 0), "kWh/yr"), ("揚水 Ep", fmt(ep, 0), "kWh/yr")])
    bers_sections(rep, r)
    if v.get("idle_area") or v.get("mixed_area"):
        rep.notes.append("有閒置未使用空間或 2 類 3 組以外空間：請依手冊 4-1 確認評估範圍")
    summary(rep, r.score, r.grade)
    rep.outputs = {"score": r.score}
    rep.data["berse"] = dict(v=v, r=r, ees=ees, ep=ep, bills=bc, exempt=ex)
    return rep


EB_GROUPS = list(D.EBERSE_WEIGHTS)
F_EBERSE = [
    H("建築基本資料", guide="依使用執照或竣工圖填寫。"),
    F("code", "附錄一表A 分類", "choice", options=CODE_OPTS),
    F("group", "表4.6 類組（a、b、Es）", "choice", options=EB_GROUPS),
    F("zone", "城鄉係數分區 UR", "choice", options=list(D.ZONES)),
    F("intermittent", "間歇空調型", "bool", False),
    F("afu", "地上總樓地板面積 AFu", unit="m²", decimals=2),
    F("floors_above", "地上樓層數", "int", 1),
    F("has_elevator", "有電梯", "bool", True),
    H("耗能分區（多種用途才填）", fold=True,
      guide="建築有兩種以上用途（例如展覽區＋演藝廳）時，每個耗能分區填一列分類與面積 Afi，軟體以面積加權算 AEUI、LEUI、EEUI"
            "（評估資料總表第三項）；計算書另有數值時填在 AEUI／LEUI／EEUI 欄覆蓋查表值。UR 依面積最大的分區，Es、權重依上方類組。"
            "單一用途免填。"),
    F("ezones", "耗能分區", "table", rows=0, options=[
        F("code", "附錄一表A 分類", "choice", options=CODE_OPTS), F("area", "面積 Afi m²"),
        F("ac", "空調型", "choice", options=["同上方", "全年空調", "間歇空調"]),
        F("aeui", "AEUIi（空白查表）", optional=True, default=None), F("leui", "LEUIi", optional=True, default=None),
        F("eeui", "EEUIi", optional=True, default=None)]),
    H("外殼（附錄四既有建築）", guide="既有建築外殼通常沒有計算資料：EEV 留空會採預設 0.2；若曾取得綠建築標章，選標章等級即可。"),
    F("eev", "外殼 EEV（留空採預設）", optional=True, default=None, tip="無資料 0.2；有既有標章依等級"),
    F("label", "既有綠建築標章", "choice", options=["無", "銅級", "銀級", "黃金級", "鑽石級"]),
] + C.eac_fields(exist=True) + C.el_fields() + [
    H("中央熱水", guide="有中央熱水系統才需要填。", fold=True),
    F("hpc", "熱水相當功率 HPC", unit="kW"), F("acp", "空調總功率 ACP", unit="kW"),
    F("ehwe", "熱水效率 EHWe", default=1.0, tip="EHWe = EHWn×HF/Hn"),
    H("再生能源（式4.29）", guide="有設置再生能源才需要填。", fold=True),
    F("ge", "再生能源相當節電量 GE", unit="kWh/yr"),
] + F_BETA


def eberse_zones(v):
    out = []
    for r in v.get("ezones") or []:
        if not r.get("area"):
            continue
        inter = v["intermittent"] if r.get("ac") in (None, "", "同上方") else r["ac"].startswith("間歇")
        try:
            b = B.baseline(code_of(r["code"]), v["zone"], inter)
        except ValueError:
            if any(r.get(k) is None for k in ("aeui", "leui", "eeui")):
                raise
            b = None
        if b is None:
            out.append((r["area"], r["aeui"], r["leui"], r["eeui"]))
            continue
        out.append((r["area"], *(b_ if r.get(k) is None else r[k]
                                  for k, b_ in (("aeui", b.aeui), ("leui", b.leui), ("eeui", b.eeui)))))
    return tuple(out)


def main_code(v):
    """有填耗能分區時，主要分類（取 UR、GEUI）以面積最大的分區為準，免得上方分類忘了改。"""
    zs = [r for r in v.get("ezones") or [] if r.get("area")]
    return code_of(max(zs, key=lambda r: r["area"])["code"] if zs else v["code"])


def eberse_input(v, **over):
    need(v["afu"] > 0, "請輸入地上總樓地板面積 AFu")
    d = dict(code=main_code(v), group=v["group"], zone=v["zone"], intermittent=v["intermittent"],
             afu=v["afu"], floors_above=int(v["floors_above"]), has_elevator=v["has_elevator"], eac=v["eac"],
             eev=v.get("eev"), label=None if v["label"] == "無" else v["label"], el=v["el"], hpc=v["hpc"],
             acp=v["acp"], ehwe=v["ehwe"], ge=v["ge"], beta1=v["beta1"], zones=eberse_zones(v))
    d.update(over)
    return B.EBERSeInput(**d)


@register(ED24, "既有建築（各類）", "E-BERSe 既有建築（專家評估法）", F_EBERSE, "第4章 4-2：SI* = a(EAC−EEV·Es) + b·EL", pre=pre_exist)
def m_eberse(v):
    inp = eberse_input(v)
    r = B.eberse(inp)
    rep = Report("2024 E-BERSe 既有建築專家評估法")
    zone_table(rep, inp)
    bers_sections(rep, r)
    summary(rep, r.score, r.grade)
    rep.outputs = {"score": r.score}
    rep.data["eberse"] = dict(inp=inp, r=r)
    return rep


@register("2022 BERS／EEWH-EB", "既有建築（各類）", "E-BERSe 既有建築能效專家評估系統", F_EBERSE,
          "2022 年版既有建築能效專家評估系統：SI* = a(EAC−EEV·Es) + b·EL（公式與 2024 E-BERSe 相同）", pre=pre_exist)
def m22_eberse(v):
    inp = eberse_input(v)
    r = B.eberse(inp)
    rep = Report("2022 既有建築能效專家評估系統（E-BERSe）")
    zone_table(rep, inp)
    bers_sections(rep, r)
    summary(rep, r.score, r.grade)
    rep.outputs = {"score": r.score}
    rep.data["eberse"] = dict(inp=inp, r=r)
    return rep


F_RBERS = [
    H("住宅基本資料", guide="依建照圖說填寫住宅型式、所在地區與住宅單位總樓地板面積；集合住宅另列大廳、梯廳等共用分區面積。"),
    F("house", "建築型式", "choice", options=["透天住宅", "非透天集合住宅"]),
    F("region", "氣候分區", "choice", options=["北", "中", "南"]),
    F("unit_zone", "住宅分區", "choice", options=RB.UNIT_ZONES),
    F("taf1", "住宅單位樓地板面積 TAF1", unit="m²", decimals=2),
    F("common", "共用分區（集合住宅）", "table", options=[
        F("zone", "分區", "choice", options=RB.COMMON_ZONES), F("area", "面積 m²")], rows=2),
] + C.eev_fields(default_method=C.Q.EEV_METHODS[1])   + C.eac_fields("p1_", "住戶空調", residential=True) + C.el_fields("p1_", "住戶照明", default_space="住宅單位")   + C.eac_fields("p2_", "共用空調（集合住宅）") + C.el_fields("p2_", "共用照明（集合住宅）", default_space="P3 非透天集合住宅一般共用分區") + [
    H("住戶與熱水爐台（表5.3）", guide="依設備表填戶數與各型熱水器、爐台的設置戶數；未設置者填 0。"),
    F("nfs", "小套房戶數 NFs", "int", 0), F("nfm", "二房以上戶數 NFm（透天填戶數）", "int", 1),
    F("nf1", "即熱式燃氣熱水器戶數", "int", 0),
    F("e1n", "燃氣熱水器等級", "choice", options=list(RB.E_WATER_GAS)),
    F("nf2", "用電熱水器戶數", "int", 0),
    F("e2n", "用電熱水器型式", "choice", options=list(RB.E_WATER_ELEC)),
    F("nf3", "燃氣爐台戶數", "int", 0),
    F("e3n", "燃氣爐台等級", "choice", options=list(RB.E_STOVE_GAS)),
    F("nf4", "用電爐台戶數", "int", 0),
    F("e4n", "用電爐台型式", "choice", options=list(RB.E_STOVE_ELEC)),
    F("if_", "熱水管保溫", "choice", options=["無（1.0）", "有（0.97）"]),
    H("共用機械（集合住宅，表5.4、5.5）", guide="集合住宅才需填：停車場面積與通風方式、電梯、揚水泵。透天住宅可略過。", fold=True),
    F("parking_b1", "地下一樓以上停車面積", unit="m²"), F("parking_b2", "地下二樓以下停車面積", unit="m²"),
    F("ev", "停車場通風", "choice", options=list(RB.EV)),
    F("ne", "電梯台數", "int", 0), F("eec_k", "電梯基準", "choice", options=list(RB.EEC)),
    F("ee", "電梯型式", "choice", options=list(RB.EE)),
    F("phc", "揚水揚程 PHc", unit="m"), F("peb", "揚水泵效率 PEB", default=1.0),
    F("qn", "非住宅分區年用水量 Qn", unit="m³/yr"),
    F("ge", "再生能源相當節電量 GE", unit="kWh/yr"),
] + F_BETA


def rbers_input(v):
    need(v["taf1"] > 0, "請輸入住宅單位樓地板面積 TAF1")
    house = v["house"] == "透天住宅"
    return RB.RBERSnInput(
        house=house, region=v["region"], unit_zone=v["unit_zone"], taf1=v["taf1"],
        common={} if house else {r["zone"]: r["area"] for r in v.get("common", []) if r.get("area")},
        eev=v["eev"], eac1=v["eac1"], eac2=v["eac2"], el1=v["el1"], el2=v["el2"],
        nfs=int(v["nfs"]), nfm=int(v["nfm"]), nf1=int(v["nf1"]), nf2=int(v["nf2"]), nf3=int(v["nf3"]),
        nf4=int(v["nf4"]), e1n=RB.E_WATER_GAS[v["e1n"]], e2n=RB.E_WATER_ELEC[v["e2n"]],
        e3n=RB.E_STOVE_GAS[v["e3n"]], e4n=RB.E_STOVE_ELEC[v["e4n"]], if_=0.97 if v["if_"].startswith("有") else 1.0,
        parking_b1=v["parking_b1"], parking_b2=v["parking_b2"], ev=RB.EV[v["ev"]], ne=int(v["ne"]),
        eec=RB.EEC[v["eec_k"]], ee=RB.EE[v["ee"]], phc=v["phc"], peb=v["peb"], qn=v["qn"], beta1=v["beta1"],
        ge=v["ge"])


def rbers_report(v, title):
    inp = rbers_input(v)
    r = RB.rbersn(inp)
    rep = Report(title)
    p = r.parts
    rep.sec("碳排基準", [("TAF", fmt(p["TAF"], 2), "m²"), ("MP 平均人數", fmt(p["MP"], 2), "人/戶"),
                      ("年用水量 Q", fmt(p["Q"], 1), "m³/yr"), ("FCE 固定設備基準", fmt(p["FCE"], 1), "kgCO2e/yr"),
                      ("MCE 共用機械基準", fmt(p["MCE"], 1), "kgCO2e/yr"),
                      ("CEImax", fmt(r.ceimax, 2), "kgCO2e/m²·yr"), ("CEIm", fmt(r.ceim, 2), ""),
                      ("CEIg = 0.9CEIm", fmt(r.ceig, 2), ""), ("CEIn = 0.7CEIm", fmt(r.cein, 2), "")])
    rep.sec("設計碳排", [("ACE* 空調", fmt(p["ACE"], 1), "kgCO2e/yr"), ("LCE* 照明", fmt(p["LCE"], 1), ""),
                      ("FCE* 熱水爐台", fmt(p["FCE_s"], 1), ""), ("MCE* 共用機械", fmt(p["MCE_s"], 1), ""),
                      ("CEI*", fmt(r.cei_star, 2), "kgCO2e/m²·yr"), ("減碳率 CRR", fmt(r.crr * 100, 1), "%"),
                      ("SCOREEE", fmt(r.score, 2), ""), ("能效等級", r.grade, "")])
    rep.notes += r.notes
    summary(rep, r.score, r.grade)
    rep.outputs = {"score": r.score}
    rep.data["rbersn"] = dict(v=dict(v), inp=inp, r=r)
    return rep, r


@register(ED24, "住宅（透天、集合住宅）", "R-BERSn 新建住宅能效評估", F_RBERS, "第5章：以碳排 CEI 評分", pre=pre_res)
def m_rbers(v):
    return rbers_report(v, "2024 R-BERSn 新建住宅能效評估")[0]


# ================================================================== 2026 EEWH
ED26 = "2026 EEWH 綠建築評估手冊"
F_OWNER = [H("2026 門檻", guide="選起造人身分，決定合格門檻（公有 80 分、民間 75 分）。"), F("owner", "起造人", "choice", options=["民間", "公有"], tip="公有 ≥80、民間 ≥75")]
F_ENV = [
    H("外殼基本檢核（STEP1）", guide="屋頂 U 值、天窗、玻璃反射率的基本檢核，有資料再填；留空不檢核。", fold=True),
    F("uar", "屋頂平均熱傳透率 Uar", optional=True, default=None, unit="W/m²K"),
    F("hws", "天窗日射透過率 HWs", optional=True, default=None),
    F("hwa", "天窗面積 HWa", unit="m²"),
    F("rvi", "玻璃可見光反射率 Rvi", optional=True, default=None),
]


def eewh26_report(rep, kind, score, v):
    env = N.EnvelopeCheck(v.get("uar"), v.get("hws"), v.get("hwa", 0.0), v.get("rvi"))
    e = N.evaluate(kind, score, v.get("owner", "民間"), env)
    rows = [("能效得分（取整）", e.score, "")]
    if e.threshold is not None:
        rows.append(("門檻", e.threshold, v["owner"]))
    rows.append(("RS3 日常節能得分", fmt(e.rs3, 2), "0.68(S−50)，0~34" if kind == "BC" else "0.6(S−50)，0~30"))
    rep.sec(f"2026 EEWH-{kind} 日常節能", rows)
    if e.threshold is not None:
        rep.checks.append((f"能效得分 ≥ {e.threshold}", e.score >= e.threshold, f"得分 {e.score}" + (f"，還差 {e.threshold - e.score} 分" if e.score < e.threshold else "")))
    rep.checks += e.envelope
    rep.notes += e.notes
    rep.summary.insert(0, ("RS3", fmt(e.rs3, 2)))
    return e


@register(ED26, "BC 基本型", "BERSn 建築能效評估", F_OWNER + F_ENV + F_BERSN, "日常節能採 2024 BERSn；RS3 = 0.68(S−50)", pre=pre_std)
def m26_bc(v):
    rep = m_bersn(v)
    rep.title = "2026 EEWH-BC 日常節能（BERSn）"
    eewh26_report(rep, "BC", rep.outputs["score"], v)
    return rep


@register(ED26, "RS 住宿類", "住宅／集合住宅（R-BERSn）", F_ENV + F_RBERS, "H-2 住宅、集合住宅採 R-BERSn", pre=pre_res)
def m26_rs_res(v):
    rep, r = rbers_report(v, "2026 EEWH-RS 日常節能（R-BERSn）")
    eewh26_report(rep, "RS", r.score, v)
    return rep


@register(ED26, "RS 住宿類", "其他住宿類（BERSn）", F_ENV + F_BERSN, "宿舍、旅館等其他住宿類採 BERSn", pre=pre_std)
def m26_rs_oth(v):
    rep = m_bersn(v)
    rep.title = "2026 EEWH-RS 日常節能（BERSn）"
    eewh26_report(rep, "RS", rep.outputs["score"], v)
    return rep


@register(ED26, "GF 廠房類", "BERSn 建築能效評估",
          [H("廠房型式", guide="廠房是否採中央空調，決定配分（中央 35、非中央 30）。"), F("central", "中央空調型工廠", "bool", True, tip="配分 中央 35／非中央 30")] + F_BERSN,
          "Ren1 = (S−50)/50", pre=pre_std)
def m26_gf(v):
    rep = m_bersn(v)
    rep.title = "2026 EEWH-GF 日常節能"
    ren, sc = gf_ren1_2026(rep.outputs["score"], v["central"])
    rep.sec("GF 日常節能", [("Ren1 = (S−50)/50", fmt(ren, 3), "0~1"),
                         ("得分", fmt(sc, 2), f"配分 {35 if v['central'] else 30}")])
    rep.summary.insert(0, ("日常節能得分", fmt(sc, 2)))
    return rep


F_EB_PRE = [H("評估方式", guide="只評估現況選「現況評估法」；有做改善工程（換主機、換燈具等）選「改善評估法」，下方會多出改善後的設備輸入。"), F("approach", "方法", "choice", options=["現況評估法 RS*=1.2RS", "改善評估法 RS*=RSb+3(RSa−RSb)"]),
            F("kind", "RS 換算類別", "choice", options=["BC", "RS"], tip="BC 0.68(S−50)；RS 0.6(S−50)")]
_IMP = (("approach", ("改善評估法 RS*=RSb+3(RSa−RSb)",)),)
F_EB_AFTER = [H("改善後外殼（改善評估法）", show=_IMP),
              F("eev_a", "改善後 EEV（留空同改善前）", optional=True, default=None)] + [
    dataclasses.replace(f, show=f.show + _IMP)
    if f.kind == "header" else f
    for f in C.eac_fields("a_", "改善後空調", exist=True) + C.el_fields("a_", "改善後照明")]


def _eb_rs(rep, v, sb, sa=None):
    k = v["kind"]
    rsb = R.rs_from_score(sb, k)
    if sa is None:
        rs = R.rs_current(rsb)
        rep.sec("EB&RN 現況評估法", [("現況得分 S", fmt(sb, 2), ""), ("RS", fmt(rsb, 2), ""),
                                   ("RS* = 1.2×RS", fmt(rs, 2), "")])
    else:
        rsa = R.rs_from_score(sa, k)
        rs = R.rs_improve(rsb, rsa)
        rep.sec("EB&RN 改善評估法", [("改善前 Sb / RSb", f"{fmt(sb, 2)} / {fmt(rsb, 2)}", ""),
                                   ("改善後 Sa / RSa", f"{fmt(sa, 2)} / {fmt(rsa, 2)}", ""),
                                   ("RS* = RSb + 3(RSa−RSb)", fmt(rs, 2), "")])
    rep.summary.insert(0, ("RS*", fmt(rs, 2)))


@register(ED26, "EB&RN 既有／舊建築改善", "建築能效法（E-BERSe）", F_EB_PRE + F_EBERSE + F_EB_AFTER,
          "以 E-BERSe 得分換算 RS", pre=pre_exist)
def m26_eb_e(v):
    inp = eberse_input(v)
    rb = B.eberse(inp)
    rep = Report("2026 EEWH-EB&RN 日常節能（E-BERSe）")
    rep.data["eberse"] = dict(inp=inp, r=rb)
    zone_table(rep, inp)
    bers_sections(rep, rb)
    if v["approach"].startswith("改善"):
        ia = eberse_input(v, eac=v["eac_a"], el=v["el_a"], eev=v["eev_a"] if v.get("eev_a") is not None else v.get("eev"))
        ra = B.eberse(ia)
        rep.data["eberse_after"] = dict(inp=ia, r=ra)
        rep.sec("改善後", [("SI*", fmt(ra.index, 4), ""), ("SCOREEE", fmt(ra.score, 2), ""), ("等級", ra.grade, "")])
        _eb_rs(rep, v, rb.score, ra.score)
        summary(rep, ra.score, ra.grade)
    else:
        _eb_rs(rep, v, rb.score)
        summary(rep, rb.score, rb.grade)
    return rep


@register(ED26, "EB&RN 既有／舊建築改善", "建築能效法（BERSe 電費單）", F_EB_PRE[:1] + F_EB_PRE[2:] + F_BERSE,
          "現況評估法：RS* = 1.2RS")
def m26_eb_b(v):
    rep = m_berse(v)
    rep.title = "2026 EEWH-EB&RN 日常節能（BERSe）"
    _eb_rs(rep, v, rep.outputs["score"])
    return rep


USE_OPTS = list(E.USES)
HW_OPTS = list(E.HOT_WATER_EQUIP)
F_CARBON = [
    H("建築資料"),
    F("code", "GEUI 分類（附錄一表A）", "choice", options=CODE_OPTS),
    F("intermittent", "間歇空調型", "bool", False),
    F("tafr", "評估樓地板面積 TAFr", unit="m²", decimals=2),
    F("scope", "範圍", "choice", options=["全棟", "局部"]),
    F("gamma", "電力排碳係數 γ", default=B.BETA1, unit="kgCO2e/kWh", decimals=3, tip="預設為目前能源署公告值；公告更新時直接修改，數值存在專案檔"),
    H("中央空調改善（式6–7）"),
    F("central", "空調系統分區", "table", options=[
        F("use", "使用類型", "choice", options=USE_OPTS), F("af", "空調面積 m²"),
        F("chiller_type", "主機", "choice", options=["chiller_vc", "chiller_abs"]),
        F("fan_b", "風機 kW 前"), F("fan_a", "風機 kW 後"), F("pump_b", "泵 kW 前"), F("pump_a", "泵 kW 後")], rows=0),
    F("ths_b", "總主機功率 前", unit="kW"), F("ths_a", "總主機功率 後", unit="kW"),
    F("hs_bs", "備載主機 前", unit="kW"), F("hs_as", "備載主機 後", unit="kW"),
    F("tct_b", "冷卻塔 前", unit="kW"), F("tct_a", "冷卻塔 後", unit="kW"),
    F("ct_bs", "備載冷卻塔 前", unit="kW"), F("ct_as", "備載冷卻塔 後", unit="kW"),
    F("rb", "節能技術係數 Rb", default=1.0), F("ra", "節能技術係數 Ra", default=1.0),
    H("個別空調汰換（式8–10）"),
    F("indiv", "個別空調", "table", options=[
        F("use", "使用類型", "choice", options=USE_OPTS), F("kw", "總功率 kW"),
        F("grade_b", "汰換前等級", "choice", options=["機齡>5年/無", "1", "2", "3", "4"]),
        F("grade_a", "汰換後等級", "choice", options=["1", "2", "3", "4"])], rows=0),
    H("照明更新（式11–13）"),
    F("light", "照明", "table", options=[
        F("use", "使用類型", "choice", options=USE_OPTS), F("lp_b", "更新前 kW"), F("lp_a", "更新後 kW"),
        F("beta", "控制係數 β", default=1.0)], rows=0),
    H("熱水（式14–16）"),
    F("qh", "年熱水量 Qh", unit="m³/yr", tip="表2.5：住宅 0.05×3×戶×0.8×365 等"),
    F("hw_b", "改善前熱水設備", "choice", options=HW_OPTS), F("hw_a", "改善後熱水設備", "choice", options=HW_OPTS),
    F("hw_purpose", "用途", "choice", options=["淋浴", "泳池SPA"]),
    F("ir_b", "管路保溫 前", "choice", options=list(E.PIPE_IR)), F("ir_a", "管路保溫 後", "choice", options=list(E.PIPE_IR)),
    H("電梯（式17–19）"),
    F("elev", "電梯", "table", options=[
        F("use", "使用類型", "choice", options=USE_OPTS), F("count", "台數", "int", 1), F("ec", "EC kWh/台h", default=3.49),
        F("ee_b", "效率 前", default=1.0), F("ee_a", "效率 後", default=0.5)], rows=0),
    H("太陽光電與其他"),
    F("pv_kw", "太陽光電容量", unit="kW"), F("pv_sr", "日照發電量 SR", default=3.0, unit="kWh/kW·day"),
    F("pv_sell", "賣電型（折半）", "bool", False),
    F("ecr", "其他減碳量合計 ECR", unit="kgCO2e"), F("ecr_years", "ECR 分攤年數", default=0.0),
]


@register(ED26, "EB&RN 既有／舊建築改善", "減碳評估法", F_CARBON, "CR = ΣOCR + ECR/年 + ΣGCO；CRR = CR/(γ·TAFr·GEUI)")
def m26_carbon(v):
    need(v["tafr"] > 0, "請輸入評估樓地板面積 TAFr")
    g = v["gamma"]
    rep = Report("2026 EEWH-EB&RN 減碳評估法")
    ocr, rows = {}, []
    zones = [R.CentralZone(r["use"], r["af"], r.get("chiller_type") or "chiller_vc", r.get("fan_b", 0), r.get("fan_a", 0),
                           r.get("pump_b", 0), r.get("pump_a", 0)) for r in v["central"] if r.get("af")]
    if zones:
        c = R.CentralRetrofit(zones, v["ths_b"], v["ths_a"], v["hs_bs"], v["hs_as"], v["tct_b"], v["tct_a"],
                              v["ct_bs"], v["ct_as"], v["rb"], v["ra"])
        b, a = R.ce_central(c, g, False), R.ce_central(c, g, True)
        ocr["OCR1 中央空調"] = b - a
        rows.append(("OCR1 中央空調", f"{fmt(b, 0)} → {fmt(a, 0)}", fmt(b - a, 0)))
        rep.notes.append(f"中央空調改善容量 ≥{E.CENTRAL_REPORT_RT} RT 者須附冷凍空調技師性能報告")
    units = [R.IndivUnit(r["use"], r["kw"], None if not str(r.get("grade_b", "")).isdigit() else int(r["grade_b"]),
                         not str(r.get("grade_b", "")).isdigit(), int(r.get("grade_a") or 1))
             for r in v["indiv"] if r.get("kw")]
    if units:
        b, a, o = R.ocr_individual(units, g)
        ocr["OCR2 個別空調"] = o
        rows.append(("OCR2 個別空調", f"{fmt(b, 0)} → {fmt(a, 0)}", fmt(o, 0)))
    lz = [R.LightZone(r["use"], r["lp_b"], r["lp_a"], r.get("beta") or 1.0) for r in v["light"] if r.get("lp_b")]
    if lz:
        b, a, o = R.ocr_lighting(lz, g)
        ocr["OCR3 照明"] = o
        rows.append(("OCR3 照明", f"{fmt(b, 0)} → {fmt(a, 0)}", fmt(o, 0)))
    if v["qh"]:
        b, a, o = R.ocr_hot_water(v["qh"], v["hw_b"], v["hw_a"], v["hw_purpose"], g, E.PIPE_IR[v["ir_b"]],
                                  E.PIPE_IR[v["ir_a"]])
        ocr["OCR4 熱水"] = o
        rows.append(("OCR4 熱水", f"{fmt(b, 0)} → {fmt(a, 0)}", fmt(o, 0)))
        if "熱泵" in (v["hw_b"], v["hw_a"]) and v["hw_purpose"] == "泳池SPA":
            rep.notes.append(E.HOT_WATER_NOTE)
    eg = [R.ElevatorGroup(r["use"], int(r["count"]), r["ec"], r.get("ee_b", 1.0), r.get("ee_a", 0.5))
          for r in v["elev"] if r.get("count")]
    if eg:
        b, a, o = R.ocr_elevator(eg, g)
        ocr["OCR5 電梯"] = o
        rows.append(("OCR5 電梯", f"{fmt(b, 0)} → {fmt(a, 0)}", fmt(o, 0)))
    gco = R.gco_pv(v["pv_sr"], v["pv_kw"], g, sellback=v["pv_sell"]) if v["pv_kw"] else 0.0
    if gco:
        rows.append(("GCO 太陽光電", "", fmt(gco, 0)))
    geui = R.geui_of(code_of(v["code"]), v["intermittent"])
    cr = R.carbon_reduction(ocr, g, v["tafr"], geui, v["ecr"], v["ecr_years"], gco, v["scope"])
    rep.sec("各項減碳量（kgCO2e/yr：改善前 → 改善後｜減碳量）", rows)
    rep.sec("減碳率", [("GEUI", fmt(geui, 1), "kWh/m²·yr"), ("總減碳量 CR", fmt(cr.cr, 0), "kgCO2e/yr"),
                     ("減碳率 CRR", fmt(cr.crr * 100, 2), "%"), ("等級", cr.grade, v["scope"])])
    rep.summary = [("CRR", f"{cr.crr * 100:.2f} %"), ("等級", cr.grade)]
    return rep
