"""2019、2022、2023 年版日常節能評估。"""
from __future__ import annotations

from eewh_bers.suite.engine import bers2022 as B22
from eewh_bers.suite.engine.bers import BETA1
from eewh_bers.suite.engine import itemized as I
from eewh_bers.suite.engine import eewh1215 as E15
from eewh_bers.suite.methods import calc_fields as C
from eewh_bers.suite.methods import f_bills as FB
from eewh_bers.suite.methods import m_1215 as M
from eewh_bers.suite.methods.core import F, H, Report, fmt, register


def itemized_report(title, r: I.ItemizedResult):
    rep = Report(title)
    rep.sec(I.RULE_LABELS[r.rule] + " 分項得分",
            [(f"{i.key} {i.label}", f"{fmt(i.score, 2)} / {fmt(i.limit, 0)}", f"{i.formula}；輸入 {fmt(i.value, 3)}")
             for i in r.items] + [("日常節能合計", f"{fmt(r.total, 2)} / {fmt(r.total_max, 0)}", "")])
    rep.checks += r.checks
    rep.notes += r.notes
    rep.summary.append(("日常節能得分", fmt(r.total, 2)))
    rep.outputs = {"rs": r.total}
    rep.data["itemized"] = r
    return rep


def f_eel(old=False, residential=False, eev=True, el19=False):
    """el19：2019 原規定體系（BC 原規定、OS、RS、GF、RN）照明用 IER×IDR 法（表2-4.11～13）。"""
    el = (M.el_fields(E15.ED19, rs=residential) if el19 else
          C.el_fields(default_space="住宅單位" if residential else "辦公室、行政空間、會議室、視聽室"))
    return (C.eev_fields(default_method=C.Q.EEV_METHODS[1] if residential else C.Q.EEV_METHODS[0]) if eev else [])         + C.eac_fields(old=old, residential=residential) + el


F_EEL = f_eel()
F_EEL_OLD = f_eel(old=True, el19=True)
OLD_NOTE = "外殼 EEV 基準／極限值與 2024 附錄二表1 相同（均依技術規則）"


def _migrate_el_rooms(v, rep, p):
    """v1.x 存檔的 2019 原規定照明是 2024 燈具密度法（el_rooms）；若新燈具表空白，轉成 IER×IDR 的燈具表與空間表。"""
    old = [r for r in v.get(p + "el_rooms") or [] if (r.get("area") or 0) > 0 and (r.get("n") or 0) > 0]
    if not old or any((r.get("n") or 0) > 0 for r in v.get(p + "lamps") or []):
        return
    sp = set(E15.LPDC[E15.ED19])
    v[p + "lamps"] = [dict(name=r.get("room") or "", n=r["n"], w=r.get("w") or 0,
                           c=next(iter(E15.C_OPTS)), d=next(iter(E15.D_OPTS[E15.ED19]))) for r in old]
    v[p + "lpd_rooms"] = [dict(name=r.get("room") or "", space=r.get("space") if r.get("space") in sp else next(iter(sp)),
                               area=r["area"], watt=(r.get("n") or 0) * (r.get("w") or 0), h=r.get("h")) for r in old]
    rep.notes.append("照明：舊存檔為燈具密度法資料，已自動轉為 IER×IDR 燈具表（控制 Ci、燈具效率 Di 暫以 1.0 計），請到照明表確認")


def resolve_el19(v, rep, p="", label="照明"):
    _migrate_el_rooms(v, rep, p)
    el = M.resolve_el(v, rep, E15.ED19, p, label)
    v[p + "el"] = el
    return el


def pre_rule(rule, residential=False, eev=True, el19=False):
    def pre(v, rep):
        r = rule(v) if callable(rule) else rule
        e1, v["eac"], v["el"] = C.resolve_all(v, rep, rule=r, residential=residential, eev=eev,
                                              el_fn=resolve_el19 if el19 else None)
        if eev:
            v["eev"] = e1
        rep.outputs.update({k: v[k] for k in ("eev", "eac", "el") if k in v})
        if v.get("eev_mode") == C.CALC and eev:
            rep.notes.append(OLD_NOTE)
    return pre


def rule23(v):
    return "2024" if str(v.get("rev", "")).startswith("2025") else "2023orig"

# ------------------------------------------------------------------ 2022 BERS 分區制
ZONE_COLS = [F("name", "分區名稱", "text", ""), F("area", "面積 m²"),
             F("aeui_min", "AEUImin"), F("aeui_m", "AEUIm"), F("aeui_max", "AEUImax"),
             F("leui_min", "LEUImin"), F("leui_m", "LEUIm"), F("leui_max", "LEUImax"),
             F("eeui", "EEUI"), F("sor", "SOr（BERSe）", default=1.0)]
F_ZONES = [H("耗能分區（依 2022 版附錄一表A 逐分區填入）",
             "表A 為 35 頁圖表；請依手冊查各分區 AEUI、LEUI（min/m/max）與 EEUI",
             guide="每個耗能分區（辦公、餐廳、停車場…）填一列面積；AEUI、LEUI、EEUI 請翻 2022 BERS 手冊附錄一表A 查該分區的數值。"),
           F("zones", "耗能分區", "table", options=ZONE_COLS, rows=2),
           F("ur", "城鄉係數 UR", "choice", options=["A", "B", "C", "D"], tip="A 1.0／B 0.95／C 0.8／D 0.7")]


def zones_of(v):
    out = []
    for r in v.get("zones", []):
        if not r.get("area"):
            continue
        out.append(B22.Zone2022(r.get("name") or "分區", r["area"], r.get("aeui_m", 0), r.get("leui_m", 0),
                                r.get("eeui", 0), r.get("aeui_min", 0), r.get("leui_min", 0), r.get("aeui_max", 0),
                                r.get("leui_max", 0), r.get("sor") or 1.0))
    if not out:
        raise ValueError("請至少輸入一個耗能分區（面積 > 0）")
    return out


F_B22N = F_ZONES + F_EEL + [
    F("es", "外殼最大節能率 Es", default=0.04),
    F("ep", "設備待機自動關閉", "choice", options=["無（Ep=1.0）", "有（Ep=0.9）"]),
    H("其他", fold=True), F("exempt_area", "免評估分區面積 AFn", unit="m²"), F("exempt_energy", "免評估分區耗電 ΣEnk", unit="kWh/yr"),
    F("cf", "CF 係數", default=0.9), F("beta1", "電力排碳係數 β1", default=BETA1, unit="kgCO2e/kWh", decimals=3, tip="預設為目前能源署公告值；公告更新時直接修改，數值存在專案檔")]


def b22n(v):
    return B22.bersn_2022(zones_of(v), B22.UR[v["ur"]], v["eev"], v["eac"], v["el"], v["es"],
                          0.9 if v["ep"].startswith("有") else 1.0, v["beta1"], v["exempt_energy"], v["cf"],
                          v["exempt_area"])


def b22_report(title, r):
    rep = Report(title)
    rep.sec("面積加權基準", [("AFe", fmt(r.afe, 2), "m²"), ("AEUIm", fmt(r.aeuim, 2), "kWh/m²·yr"),
                         ("LEUIm", fmt(r.leuim, 2), ""), ("EEUI", fmt(r.eeui, 2), "")])
    rep.sec("EUI 尺度", [("EUI'（主設備用電密度）" if k == "EUI_main" else k, fmt(x, 2), "kWh/m²·yr") for k, x in r.scale.items()])
    rep.sec("結果", [("EUI*", fmt(r.eui_star, 2), "kWh/m²·yr"), ("CEI*", fmt(r.cei_star, 2), "kgCO2e/m²·yr"),
                   ("節能率 ESR", fmt(r.esr * 100, 1), "%"), ("TEUI", fmt(r.teui, 2), "kWh/m²·yr"),
                   ("SCOREEE", fmt(r.score, 2), ""), ("能效等級", r.grade, "")])
    rep.summary = [("能效得分", fmt(r.score, 2)), ("能效等級", r.grade)]
    rep.outputs = {"score": r.score}
    return rep


ED22 = "2022 BERS／EEWH-EB"


@register(ED22, "新建建築（各類）", "BERSn（分區制）", F_B22N, "EUI* = UR(AEUIm·ACe + LEUIm·EL + EEUI·Ep)", pre=pre_rule("2019rev"))
def m22n(v):
    r = b22n(v)
    rep = b22_report("2022 BERSn 新建建築能效評估", r)
    rep.data["bersn22"] = dict(v=v, r=r, zones=zones_of(v), ur=B22.UR[v["ur"]])
    return rep


F_B22E = F_ZONES + [H("用電資料", guide="取最近一年 12 期電費單的總用電度數。"), F("te", "全年總用電 TE", unit="kWh/yr", decimals=0),
                    F("en", "免評估分區用電 EN", unit="kWh/yr", decimals=0), F("et", "電梯電扶梯用電 Et", unit="kWh/yr"),
                    F("ep", "揚水用電 Ep", unit="kWh/yr"), F("eh", "熱水用電 Eh", unit="kWh/yr"),
                    F("ee", "其他特殊用電 Ee", unit="kWh/yr"), F("exempt_area", "免評估分區面積 AFn", unit="m²"),
                    F("beta1", "電力排碳係數 β1", default=BETA1, unit="kgCO2e/kWh", decimals=3, tip="預設為目前能源署公告值；公告更新時直接修改，數值存在專案檔")] + FB.F_BILLS + FB.F_EXEMPT


def b22e(v):
    return B22.berse_2022(zones_of(v), B22.UR[v["ur"]], v["te"], v["en"], v["et"], v["ep"], v["eh"], v["ee"],
                          v["beta1"], v["exempt_area"])


def b22e_report(title, v):
    """套電費單／免評估明細後計算，並保留評定書用資料。"""
    v = dict(v)
    tmp = Report(title)
    bc, ex = FB.apply(v, tmp, "exempt_area")
    if v["te"] <= 0:
        raise ValueError("請輸入全年總用電 TE（或填電費單）")
    r = b22e(v)
    rep = b22_report(title, r)
    rep.sections = tmp.sections + rep.sections
    rep.checks += tmp.checks
    rep.notes += tmp.notes
    rep.data["berse22"] = dict(v=v, r=r, zones=zones_of(v), ur=B22.UR[v["ur"]], bills=bc, exempt=ex)
    return rep


@register(ED22, "既有建築（各類）", "BERSe（分區制）", F_B22E, "EUI* = EUIm + ΔEUI；SCORE 以 EUImin～EUIg～EUImax")
def m22e(v):
    return b22e_report("2022 BERSe 既有建築能效評估", v)


@register(ED22, "既有建築（各類）", "2022 EEWH-EB 日常節能", F_B22E, "BERSe 能效等級對應標章等級")
def m22eb(v):
    rep = b22e_report("2022 EEWH-EB 日常節能", v)
    r = rep.data["berse22"]["r"]
    lab = B22.eb2022_label(r.grade)
    rep.sec("EEWH-EB", [("能效等級 → 標章等級", f"{r.grade} → {lab}", "")])
    rep.summary.append(("EB 等級", lab))
    return rep


F_PVT = [H("再生能源優惠", guide="有設置太陽光電才需要填。", fold=True), F("t", "再生能源形式係數 T", default=0.0, tip="自用型 1.0；賣電型或購買憑證 0.5；無則 0"),
         F("rs", "設置比例 Rs", default=0.0, tip="PV 設置面積 ÷ 屋頂水平面積，上限 1.0")]


# ------------------------------------------------------------------ 2023
ED23 = "2023 EEWH 綠建築評估手冊"
F_23RULE = [H("適用規定", guide="2025-07-01 以後申請的案件選「修正」，之前選「原規定」，空調計算規則會跟著切換。"), F("rev", "EAC 計算依據", "choice",
                             options=["原規定", "2025-07-01 修正（對齊 2024 BERS：EEV≤1.0、R≤0.4、BW）"])]


@register(ED23, "BC 基本型", "分項評估法", F_23RULE + F_EEL + F_PVT, "RS41 = 11.3(EEV−0.2)；RS42 = 53.3(0.8−EAC)；RS43 = 23.3(0.8−EL)；RS4* = RS4(1+γ)",
          pre=pre_rule(rule23))
def m23bc(v):
    rep = itemized_report("2023 EEWH-BC 日常節能（分項評估法）", I.score("bc2023", v["eev"], v["eac"], v["el"], v["t"], v["rs"]))
    rep.data["rule23"] = rule23(v)                      # 評定書格式：原規定 13-8、2025 修正 13-12
    if v["rev"].startswith("2025"):
        rep.notes.append("2025-07-01 起 EEV 上限 1.0、R ≤ 0.4、中央空調含 BW 修正（EAC 已依 2024 附錄二計算）")
    return rep


def pv23(rep, score, v):
    """2023 BC 式2-4.25～2-4.26、RS 式2-4.14：SCOREEE* = SCOREEE×(1+γ)，γ = 0.1×T×Rs。"""
    g = 0.1 * v["t"] * min(v["rs"], 1.0)
    if g:
        rep.sec("再生能源優惠", [("γ = 0.1×T×Rs", fmt(g, 3), ""), ("SCOREEE* = SCOREEE×(1+γ)", fmt(score * (1 + g), 2), "")])
    return g, score * (1 + g)


@register(ED23, "BC 基本型", "建築能效評估法（2022 BERSn）", F_B22N + F_PVT, "RS4 = 32(S*−50)/40，0～32；S* = S(1+γ)", pre=pre_rule("2023orig"))
def m23bc_b(v):
    r = b22n(v)
    rep = b22_report("2023 EEWH-BC 日常節能（建築能效評估法）", r)
    g, s2 = pv23(rep, r.score, v)
    rep.data["bersn22"] = dict(v=v, r=r, zones=zones_of(v), ur=B22.UR[v["ur"]], gamma=g, final=s2)
    rs = I.rs4_from_bers(s2, "BC")
    rep.sec("BC 換算", [("RS4 = 32(S−50)/40", fmt(rs, 2), "0～32")])
    rep.summary.insert(0, ("RS4", fmt(rs, 2)))
    return rep


RS46_OPTS = {"CO 偵測變頻控制（4）": 4, "節能標章風機（3）": 3, "一般（0）": 0, "無地下停車場（0）": 0}
RS47_OPTS = {"VVVF 永磁同步+電力回生（4）": 4, "VVVF 永磁同步（3）": 3, "VVVF 螺旋齒輪+電力回生（3）": 3,
             "VVVF 螺旋齒輪（2）": 2, "ACVV（0）": 0}
GRADES5 = ["一級", "二級", "三級", "四級", "五級"]
# 表2-4.5：設備 -> 一～五級得分（tuple）或固定分數
HW23 = {"即熱式（瓦斯）熱水器": (5, 4, 3, 2, 1), "即熱式（瓦斯）熱水器＋熱水管路保溫": (6, 5, 4, 3, 2),
        "電熱儲備型熱水器": (5, 4, 3, 2, 1), "電熱儲備型熱水器＋熱水管路保溫": (6, 5, 4, 3, 2),
        "電熱端末蓄熱式熱水器": (6, 5, 4, 3, 2), "熱泵熱水器（有節能標章）": 6, "熱泵熱水器（無節能標章）": 5,
        "電熱瞬熱型熱水器": 1}
STOVE23 = {"燃氣台爐": (6, 4, 3, 2, 1), "IH 電磁爐": 6, "鹵素爐／電陶爐": 1}


def table245(rows, opts, label):
    """表2-4.5 查分，多台取平均（以台數加權）；沒有設備列時回傳 None。"""
    tot = n = 0.0
    out = []
    for r in rows or []:
        k, c = r.get("kind"), int(r.get("count") or 0)
        if k not in opts or c <= 0:
            continue
        sc = opts[k]
        sc = sc[GRADES5.index(r.get("grade") or "一級")] if isinstance(sc, tuple) else sc
        tot += sc * c
        n += c
        out.append([k, r.get("grade") if isinstance(opts[k], tuple) else "—", f"{c}", f"{sc}"])
    return (tot / n, out) if n else (None, out)


def weighted(rows, opts, wkey):
    """RS46 停車場依面積、RS47 電梯依台數加權平均（手冊式 2-4.10b 參數說明）；沒有有效列時回傳 None。"""
    tot = n = 0.0
    out = []
    for r in rows or []:
        k, w = r.get("kind"), float(r.get(wkey) or 0)
        if k not in opts or w <= 0:
            continue
        tot += opts[k] * w
        n += w
        out.append([k, f"{w:g}", f"{opts[k]}"])
    return (tot / n, out) if n else (None, out)


def _eq_cols(opts):
    return [F("kind", "設備", "choice", options=list(opts)), F("grade", "能效等級", "choice", options=GRADES5),
            F("count", "台數", "int", 0)]


F_RS23 = [H("住宅型式"), F("house", "型式", "choice", options=["透天住宅", "非透天集合住宅"])] + F_23RULE + f_eel(residential=True) + [
    H("熱水與爐台（表2-4.5）", "RS44、RS45 依設備種類與能效等級查表，多台取平均",
      guide="每種熱水器、爐台填一列：種類、能效等級、台數，軟體查表2-4.5 並依台數平均。熱水管路全面保溫（U<4.1）請選「＋熱水管路保溫」。"
            "沒填設備時改用下方直接輸入的得分。集合住宅另選停車場風機與電梯型式。"),
    F("hw_units", "熱水設備", "table", options=_eq_cols(HW23), rows=1),
    F("stove_units", "爐台設備", "table", options=_eq_cols(STOVE23), rows=1),
    F("RS44", "RS44 熱水（未填設備時）", tip="0～6"),
    F("RS45", "RS45 爐台（未填設備時）", tip="0～6"),
    H("停車場排風與電梯（集合住宅）", "RS46 多系統依停車場面積加權平均；RS47 多台取平均",
      guide="只有一種系統時用下拉選單即可；停車場有不同排風系統、或電梯型式不同時，在表格各填一列（面積或台數），軟體加權平均。"),
    F("RS46", "RS46 地下停車場送排風機", "choice", options=list(RS46_OPTS), default="一般（0）"),
    F("park_units", "停車場排風系統（多系統時）", "table", options=[F("kind", "系統", "choice", options=list(RS46_OPTS)),
                                                         F("area", "停車場面積 m²", default=0.0)], rows=1),
    F("RS47", "RS47 電梯", "choice", options=list(RS47_OPTS), default="ACVV（0）"),
    F("elev_units", "電梯（型式不同時）", "table", options=[F("kind", "型式", "choice", options=list(RS47_OPTS)),
                                                     F("count", "台數", "int", 0)], rows=1),
] + F_PVT


@register(ED23, "RS 住宿類", "分項評估法", F_RS23, "透天 20EEV、17.2(0.9−EAC)、12(0.9−EL)；集合 10EEV、13.8(0.9−EAC)、8(0.9−EL)",
          pre=pre_rule(rule23, residential=True))
def m23rs(v):
    house = v["house"] == "透天住宅"
    s44, t44 = table245(v.get("hw_units"), HW23, "熱水")
    s45, t45 = table245(v.get("stove_units"), STOVE23, "爐台")
    x = {"RS44": v["RS44"] if s44 is None else s44, "RS45": v["RS45"] if s45 is None else s45}
    s46, t46 = weighted(v.get("park_units"), RS46_OPTS, "area")
    s47, t47 = weighted(v.get("elev_units"), RS47_OPTS, "count")
    if not house:
        x.update(RS46=RS46_OPTS[v["RS46"]] if s46 is None else s46, RS47=RS47_OPTS[v["RS47"]] if s47 is None else s47)
    rep = itemized_report("2023 EEWH-RS 日常節能（分項評估法）",
                          I.score("rs2023_house" if house else "rs2023_apt", v["eev"], v["eac"], v["el"], v["t"], v["rs"], extra=x))
    rep.data["rule23"] = rule23(v)                      # 評定書格式：原規定 13-9、2025 修正 13-13
    rep.notes.append("住宅個別空調 EAC = 1−Σ(0.39,0.29,0.25,0.12)·Ar；未設空調 EAC 以 0.9 計")
    for t, rows, sc in (("熱水設備 RS44（表2-4.5）", t44, s44), ("爐台設備 RS45（表2-4.5）", t45, s45)):
        if rows:
            rep.table(t, ["設備", "能效等級", "台數", "得分"], rows + [["平均", "", "", f"{sc:.2f}"]])
    if not house:
        for t, head, rows, sc in (("停車場排風 RS46（面積加權）", "面積 m²", t46, s46), ("電梯 RS47（台數平均）", "台數", t47, s47)):
            if rows:
                rep.table(t, ["系統", head, "得分"], rows + [["平均", "", f"{sc:.2f}"]])
    return rep


@register(ED23, "RS 住宿類", "建築能效評估法（2022 BERSn）", F_B22N + F_PVT, "RS4 = 33(S*−50)/40，0～33；S* = S(1+γ)", pre=pre_rule("2023orig"))
def m23rs_b(v):
    r = b22n(v)
    rep = b22_report("2023 EEWH-RS 日常節能（建築能效評估法）", r)
    rs = I.rs4_from_bers(pv23(rep, r.score, v)[1], "RS")
    rep.sec("RS 換算", [("RS4 = 33(S−50)/40", fmt(rs, 2), "0～33")])
    rep.summary.insert(0, ("RS4", fmt(rs, 2)))
    return rep


# ------------------------------------------------------------------ 2019
ED19 = "2019 EEWH 綠建築評估手冊"


@register(ED19, "BC 基本型", "原規定", F_EEL_OLD, "RS41 = 11.3EEV；RS42 = 36(0.9−EAC)/0.9；RS43 = 14(1−EL)",
          pre=pre_rule("2019orig", el19=True))
def m19bc(v):
    return itemized_report("2019 EEWH-BC 日常節能（原規定）", I.score("bc2019_orig", v["eev"], v["eac"], v["el"]))


@register(ED19, "BC 基本型", "修正規定（第三版第二刷）", F_EEL + F_PVT,
          "RS42 = 53.3(0.8−EAC)(1+0.1TRs)；RS43 = 23.3(0.8−EL)(1+0.1TRs)", pre=pre_rule("2019rev"))
def m19bc_rev(v):
    rep = itemized_report("2019 EEWH-BC 日常節能（修正規定）",
                          I.score("bc2019_rev", v["eev"], v["eac"], v["el"], v["t"], v["rs"]))
    rep.notes.append("修正規定：R ≤ 0.3（加總式）；個別空調 EAC = 1−(0.39,0.29,0.25,0.12)·Ar；≦50RT EAC = 1−EE")
    return rep


U_MODES = ["Req 指標建築（不分區）", "SF 指標建築（依立面開窗率）", "自填基準與極限（海拔 800m 以上等）"]
F_RS19 = f_eel(old=True, residential=True, el19=True) + [
    H("外牆與窗 U 值", "RS42 = 4(Uawc−Uaw)/(Uawc−Uawmin)；RS43 = 4(Uafc−Uaf)/(Uafc−Uafmin)；基準與極限查表2-4.1",
      guide="從外殼節能計算書抄外牆、窗的平均 U 值；基準、極限值依外殼指標類型自動查表2-4.1（海拔 800m 以上請選自填）。"),
    F("u_mode", "外殼指標類型", "choice", options=U_MODES),
    F("u_x", "立面開窗率 X（0~1）", default=0.3, show=(("u_mode", (U_MODES[1],)),)),
    F("Uaw", "外牆 Uaw", default=2.75, unit="W/m²K"), F("Uaf", "窗 Uaf", default=6.0, unit="W/m²K"),
    F("Uawc", "外牆基準 Uawc", default=2.75, show=(("u_mode", (U_MODES[2],)),)),
    F("Uawmin", "外牆極限 Uawmin", default=1.38, show=(("u_mode", (U_MODES[2],)),)),
    F("Uafc", "窗基準 Uafc", default=6.0, show=(("u_mode", (U_MODES[2],)),)),
    F("Uafmin", "窗極限 Uafmin", default=2.7, show=(("u_mode", (U_MODES[2],)),)),
    H("固定耗能設備 RS46", "RS46 = Σ(Eqi × Ui)，0～6（表2-4.2）",
      guide="每項設備選一列並填使用率；同一項有兩種設備時分兩列。沒填逐項時可直接輸入 RS46。")] + M.eq_fields("2019", "RS46")


def u_base19(v):
    """表2-4.1（海拔 <800m）：Req 建築 Uaw 3.5/1.75、Uaf 6.5/3.3；SF 建築 Uaw 2.75/1.38、Uaf 依開窗率。"""
    m = v.get("u_mode") or U_MODES[2]
    if m == U_MODES[0]:
        return 3.5, 1.75, 6.5, 3.3
    if m == U_MODES[1]:
        r = C.Q.uaf_sf_row(float(v.get("u_x") or 0.0))
        return 2.75, 1.38, r[0], r[1]
    return v["Uawc"], v["Uawmin"], v["Uafc"], v["Uafmin"]


@register(ED19, "RS 住宿類", "分項評估法", F_RS19, "RS41 = 8EEV；RS42/43 外牆、窗 U 值；RS44 = 10.8(0.9−EAC)/0.9；RS45 = 12.5(1−EL)",
          pre=pre_rule("2019rs", residential=True, el19=True))
def m19rs(v):
    uwc, uwm, ufc, ufm = u_base19(v)
    eqrep = Report("")
    x = dict(Uaw=v["Uaw"], Uawc=uwc, Uawmin=uwm, Uaf=v["Uaf"], Uafc=ufc, Uafmin=ufm, RS46=M.eq_score(v, eqrep, "2019", "RS46"))
    r = I.score("rs2019", v["eev"], v["eac"], v["el"], extra=x)
    unit = v.get("unit_none") and v.get("el_mode") != M.EL_MODES[2]
    if unit:
        a1, a2 = float(v.get("unit_area") or 0), float(v.get("pub_area") or 0)
        if a1 + a2 <= 0:
            raise ValueError("住宿單元無照明資料：請填住宿單元與公共空間面積")
        it = next(i for i in r.items if i.key == "RS45")
        pub = 12.5 * (1.0 - v["el"])          # 子系統得分不先截上限，式2-4.13 加權後才限 0～5
        it.score = I.clip((0.0 * a1 + pub * a2) / (a1 + a2), 0.0, 5.0)
        it.formula = f"(RS45'·Afi' + RS45''·Afi'')／ΣAfi，RS45' = 0（無資料）、RS45'' = {pub:.2f}"
        r.total = sum(i.score for i in r.items)
    rep = itemized_report("2019 EEWH-RS 日常節能", r)
    rep.sections += eqrep.sections
    rep.sec("外牆與窗基準（表2-4.1）", [("Uawc／Uawmin", f"{uwc:g}／{uwm:g}", "W/m²K"),
                                     ("Uafc／Uafmin", f"{ufc:g}／{ufm:g}", "W/m²K"), ("類型", v.get("u_mode") or U_MODES[2], "")])
    return rep


F_FAN = [H("負壓風扇系統（式2.4.5～2.4.6）", "Va = Vt/Ar，須 0.5～2.5 m/s，否則 EAC = 0.9；EAC = 1.0 − (VP* − VP)",
           guide="有負壓風扇（含水簾）通風空間時勾選；其 EAC 與上方空調 EAC 依面積加權。VP、VP* 依 BC 手冊附錄自然通風潛力計算"
                 "（VP* 通風路徑兩側各延伸 2.5 m）。外殼 EEV 以屋頂 U 值當 EV、當地基準 EVc（選「其他指標」自填）。", fold=True),
         F("fan", "有負壓風扇系統空間", "bool", False),
         F("fan_vt", "總通風量 Vt", unit="m³/s", show=(("fan", (True,)),)),
         F("fan_ar", "平均流場斷面積 Ar", unit="m²", show=(("fan", (True,)),)),
         F("fan_vp", "原設計自然通風潛力 VP（0～1）", show=(("fan", (True,)),)),
         F("fan_vps", "加裝後通風潛力 VP*（0～1）", show=(("fan", (True,)),)),
         F("fan_area", "負壓風扇空間面積", unit="m²", show=(("fan", (True,)),)),
         F("ac_area", "空調空間面積（中央＋個別）", unit="m²", show=(("fan", (True,)),), tip="0 表示全棟只有負壓風扇")]


def fan_eac(v, rep):
    """回傳併入負壓風扇後的 EAC。"""
    if not v.get("fan"):
        return v["eac"]
    vt, ar = v.get("fan_vt") or 0.0, v.get("fan_ar") or 0.0
    if ar <= 0:
        raise ValueError("負壓風扇：請填平均流場斷面積 Ar")
    va = vt / ar
    ok = 0.5 <= va <= 2.5
    ef = max(0.0, min(1.0, 1.0 - ((v.get("fan_vps") or 0.0) - (v.get("fan_vp") or 0.0)))) if ok else 0.9
    af, aa = v.get("fan_area") or 0.0, v.get("ac_area") or 0.0
    if af <= 0:
        raise ValueError("負壓風扇：請填負壓風扇空間面積")
    eac = (ef * af + v["eac"] * aa) / (af + aa)
    rep.table("負壓風扇系統 EAC", ["項目", "值"],
              [["Va = Vt/Ar", f"{va:.2f} m/s" + ("" if ok else "（不在 0.5～2.5，EAC 取 0.9）")],
               ["EACf = 1.0−(VP*−VP)", f"{ef:.3f}"],
               ["面積加權 EAC", f"({ef:.3f}×{af:g} + {v['eac']:.3f}×{aa:g})/{af + aa:g} = {eac:.3f}"]])
    rep.checks.append(("負壓風扇平均風速 0.5≦Va≦2.5", ok, f"Va = {va:.2f} m/s"))
    return eac


@register(ED19, "GF 廠房類", "分項評估法", [H("廠房型式", "全廠室內面積 50% 以上為中央空調者為中央空調型（配分 9/18/8），否則非中央（18/9/8）",
            guide="外殼 ENVLOAD 選「辦公、文教、宗教、照護」類即為表2-2.1 廠房非倉儲製程部分基準（北 150/108、中 170/118、南 180/123）；"
                  "EEV 須 ≧ 0.2。14kW 以上冰水機、非單體機組、變冷媒量或箱型機視同中央空調；負壓風扇系統另算 EAC 依面積加權。"),
           F("central", "中央空調型工廠", "bool", True)] + F_EEL_OLD + F_FAN,
          "Ren1 = EEV；Ren2 = 1.67−1.67EAC；Ren3 = 2(1−EL)；配分 中央 9/18/8、非中央 18/9/8", pre=pre_rule("2019orig", el19=True))
def m19gf(v):
    tmp = Report("")
    eac = fan_eac(v, tmp)
    rep = itemized_report("2019 EEWH-GF 日常節能", I.score("gf2019_c" if v["central"] else "gf2019_n", v["eev"], eac, v["el"]))
    rep.sections += tmp.sections
    rep.checks += tmp.checks
    rep.outputs["eac"] = eac
    return rep


F_COST = [H("能源成本評估法", guide="由能源模擬（eQUEST 等）取得基準案與設計案的年能源成本後填入。"), F("sec", "基準能源成本 SEC", unit="元/yr", decimals=0),
          F("dec", "設計能源成本 DEC", unit="元/yr", decimals=0)]


@register(ED19, "GF 廠房類", "能源成本評估法", F_COST, "Ren4 = 3(SEC−DEC)/SEC，配分 35")
def m19gf_cost(v):
    ren = I.energy_cost_ren(v["sec"], v["dec"])
    rep = Report("2019 EEWH-GF 日常節能（能源成本評估法）")
    rep.sec("能源成本法", [("節約率 (SEC−DEC)/SEC", fmt((v["sec"] - v["dec"]) / v["sec"] * 100, 2), "%"),
                       ("Ren4", fmt(ren, 3), "0～1"), ("得分 Ren4×35", fmt(ren * 35, 2), "")])
    rep.summary = [("日常節能得分", fmt(ren * 35, 2))]
    return rep


@register(ED19, "OS 辦公服務類", "分項評估法（同 BC 原規定）", F_EEL_OLD + F_FAN,
          "RS41 = 11.3EEV（屋頂 U 值當地基準）；RS42 = 36(0.9−EAC)/0.9；RS43 = 14(1−EL)；可含負壓風扇系統",
          pre=pre_rule("2019orig", el19=True))
def m19os(v):
    tmp = Report("")
    eac = fan_eac(v, tmp)
    rep = itemized_report("2019 EEWH-OS 日常節能", I.score("bc2019_orig", v["eev"], eac, v["el"]))
    rep.sections += tmp.sections
    rep.checks += tmp.checks
    rep.outputs["eac"] = eac
    return rep


@register(ED19, "OS 辦公服務類", "能源成本評估法", F_COST + [F("wen", "配分 Wen", default=32.0)], "RS4 = Wen×Ren")
def m19os_cost(v):
    ren = I.energy_cost_ren(v["sec"], v["dec"])
    rep = Report("2019 EEWH-OS 日常節能（能源成本評估法）")
    rep.sec("能源成本法", [("Ren", fmt(ren, 3), ""), ("RS4 = Wen×Ren", fmt(ren * v["wen"], 2), "")])
    rep.summary = [("RS4", fmt(ren * v["wen"], 2))]
    return rep


F_RN = [H("RN 性能效益評估", guide="下方分別填改善前、改善後的空調與照明設備，軟體算出改善效益 ΔRSr。"),
        F("rsmax", "RSmax 類別", "choice", options=list(I.RN_RSMAX)),
        F("scope", "改善範圍（表2.8 門檻）", "choice", options=["全建築改善案", "局部空間改善案"]),
        F("afi", "室內總樓地板面積 AFI", unit="m²", tip="分級修正 α2 = 1−0.000005×AFI"),
        H("外殼與其他指標"), F("eev_b", "EEV 改善前", default=0.2), F("eev_a", "EEV 改善後", default=0.2),
        F("other_b", "其他指標得分合計 前", tip="生物多樣性、綠化…等非節能指標"), F("other_a", "其他指標得分合計 後")]     + C.eac_fields("b_", "改善前空調", old=True) + M.el_fields(E15.ED19, "b_", "改善前照明")     + C.eac_fields("a_", "改善後空調", old=True) + M.el_fields(E15.ED19, "a_", "改善後照明")


def pre_rn(v, rep):
    v["eac_b"] = C.resolve_eac(v, rep, "b_", rule="2019orig", label="改善前空調")
    v["el_b"] = resolve_el19(v, rep, "b_", label="改善前照明")
    v["eac_a"] = C.resolve_eac(v, rep, "a_", rule="2019orig", label="改善後空調")
    v["el_a"] = resolve_el19(v, rep, "a_", label="改善後照明")
    rep.sections.insert(0, ("效率指標彙整", [("EAC 改善前 → 後", f"{v['eac_b']:.3f} → {v['eac_a']:.3f}", ""),
                                         ("EL 改善前 → 後", f"{v['el_b']:.3f} → {v['el_a']:.3f}", "")], None))


def _rs4(r):
    """ItemizedResult → (RS41, RS42, RS43)。"""
    got = {it.key: it.score for it in r.items}
    return tuple(got[k] for k in ("RS41", "RS42", "RS43"))


@register(ED19, "RN 舊建築改善類", "性能效益評估法", F_RN, "ΔRSr = (RSa−RSb)/(RSmax−RSb)", pre=pre_rn)
def m19rn(v):
    b = I.score("bc2019_orig", v["eev_b"], v["eac_b"], v["el_b"])
    a = I.score("bc2019_orig", v["eev_a"], v["eac_a"], v["el_a"])
    rsb, rsa = b.total + v["other_b"], a.total + v["other_a"]
    mx = I.RN_RSMAX[v["rsmax"]]
    d = I.rn_improvement(rsb, rsa, mx)
    rep = Report("2019 EEWH-RN 日常節能改善")
    rep.sec("日常節能", [("改善前 RS41+42+43", fmt(b.total, 2), ""), ("改善後 RS41+42+43", fmt(a.total, 2), "")])
    rep.sec("性能效益", [("RSb", fmt(rsb, 2), ""), ("RSa", fmt(rsa, 2), ""), ("RSmax", fmt(mx, 1), v["rsmax"]),
                     ("ΔRSr", fmt(d * 100, 2), "%")])
    g = M.rn_grade(rep, rsb, d, v.get("afi"), v.get("scope") or "全建築改善案")
    rep.summary = [("ΔRSr", f"{d * 100:.2f} %"), ("等級", g)]
    rep.data["rn_perf"] = dict(rsmax=v["rsmax"], mx=mx, afi=v.get("afi") or 0.0, rsb=rsb, rsa=rsa, d=d,
                               b=dict(eev=v["eev_b"], eac=v["eac_b"], el=v["el_b"], rs=_rs4(b), other=v["other_b"]),
                               a=dict(eev=v["eev_a"], eac=v["eac_a"], el=v["el_a"], rs=_rs4(a), other=v["other_a"]),
                               **rep.data.pop("rn_grade"))
    return rep
