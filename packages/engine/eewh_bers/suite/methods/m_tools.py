"""計算工具（EEV、EAC、EL、混合用途）與建築技術規則外殼檢核。計算結果可「帶入」主評估方法。"""
from __future__ import annotations

from dataclasses import replace

from eewh_bers.suite.data import bers2024_app2 as A
from eewh_bers.suite.engine import bers as B
from eewh_bers.suite.engine import efficiency as X
from eewh_bers.suite.engine import regulation as G
from eewh_bers.suite.methods import calc_fields as C
from eewh_bers.suite.methods.core import F, H, Report, fmt, register

ED = "計算工具（EEV／EAC／EL）"
CH_KINDS = sorted({r[0] for r in A.CHILLER_COPC})
ALPHA_OPTS = [f"{k} {v[0]}" for k, v in A.ALPHA.items()]
GRADE_OPTS = ["1", "2", "3", "4", "5／無標示"]


# ------------------------------------------------------------------ EEV
def _eev_tool(v):
    rep = Report("外殼節能 EEV")
    e = C.resolve_eev(dict(v, eev_mode=C.CALC), rep)
    rep.summary = [("EEV", fmt(e, 3))]
    rep.outputs = {"eev": e}
    return rep


register(ED, "EEV 外殼", "EEV 計算（ENVLOAD／Req／AWSG）", [replace(f, show=tuple(c for c in f.show if c[0] != "eev_mode")) for f in C.eev_fields() if f.key not in ("eev_mode", "eev")],
         "EEV = α(基準值−設計值)/(基準值−極限值)，上限 1.0")(_eev_tool)


# ------------------------------------------------------------------ EAC
def _strip(fields, p=""):
    """計算工具一律依設備計算：移除取得方式／直接輸入欄，並拿掉依取得方式顯示的條件（否則設備表會被隱藏）。"""
    drop = (p + "eac_mode", p + "eac", p + "el_mode", p + "el")
    return [replace(f, show=tuple(c for c in f.show if c[0] not in drop)) for f in fields if f.key not in drop]


def _eac_tool(rule, residential_key=True):
    def fn(v):
        rep = Report("空調效率 EAC")
        res = bool(v.get("residential")) if residential_key else False
        e = C.resolve_eac(dict(v, eac_mode=C.CALC), rep, rule=rule, residential=res)
        rep.sections.insert(0, ("結果", [("EAC", fmt(e, 3), {"2024": "2024 附錄二", "exist": "2024 附錄四（既有）",
                                                             "2019orig": "2019 原規定", "2019rev": "2019 修正", "2023orig": "2023 原規定"}
                                       .get(rule, rule))], None))
        rep.summary = [("EAC", fmt(e, 3))]
        rep.outputs = {"eac": e}
        return rep
    return fn


F_RESI = [H("用途"), F("residential", "住宅（個別空調 EAC 不乘 0.9）", "bool", False)]
register(ED, "EAC 空調", "新建建築 EAC（2024 附錄二，依設備）", F_RESI + _strip(C.eac_fields()),
         "中央：EAC = ACE−R；小型中央：BW(1−EE·HT·INAC)；個別：0.9·BW(1−ΣE·Ar·INAC)")(_eac_tool("2024"))
register(ED, "EAC 空調", "既有建築 EAC（2024 附錄四，依設備）", F_RESI + _strip(C.eac_fields(exist=True)),
         "含散熱修正、營運現況、製造年份等級認定")(_eac_tool("exist"))
register(ED, "EAC 空調", "2023 原規定 EAC（依設備）", F_RESI + _strip(C.eac_fields()),
         "R ≤ 0.3（α 依 2023 表2-4.8）；個別非住宅 0.9×[1−Σ(0.39,0.29,0.25,0.12)·Ar]；≦50RT 1−EE")(_eac_tool("2023orig"))
register(ED, "EAC 空調", "2019 修正規定 EAC（依設備）", F_RESI + _strip(C.eac_fields()),
         "R ≤ 0.3；個別 1−Σ(0.39,0.29,0.25,0.12)·Ar；≦50RT 1−EE")(_eac_tool("2019rev"))
register(ED, "EAC 空調", "2019 原規定 EAC（依設備）", _strip(C.eac_fields(old=True)),
         "ACE×(1−ΣR)；個別 0.9−Σ(0.25…)·Ar·(2−Vac)；≦50RT 0.9−(COP−COPc)/COPc")(_eac_tool("2019orig", False))


@register(ED, "EAC 空調", "既有個別空調等級認定（附錄四 2-4）",
          [F("year", "製造年份", "int", 2015), F("inverter", "變頻機", "bool", True),
           F("label", "能效標示等級（2017 後）", "choice", options=["無", "1", "2", "3", "4", "5"]),
           F("poor", "散熱不良（降一級）", "bool", False)], "")
def t_exist_grade(v):
    g = X.exist_indiv_grade(int(v["year"]), v["inverter"], None if v["label"] == "無" else int(v["label"]), v["poor"])
    rep = Report("既有個別空調等級")
    rep.sec("結果", [("認定等級", g, "5 級不計節能")])
    rep.summary = [("等級", str(g))]
    return rep


@register(ED, "EAC 空調", "多系統面積加權",
          [F("parts", "空調系統", "table", options=[F("name", "系統", "text", ""), F("area", "空調面積 m²"),
                                                 F("eac", "EAC", default=0.8)], rows=2)], "EAC = Σ(A·EAC)/ΣA")
def t_eac_mix(v):
    parts = [(r["area"], r["eac"]) for r in v["parts"] if (r.get("area") or 0) > 0]
    if not parts:
        raise ValueError("請在「空調系統」表格填入各系統的空調面積 m² 與 EAC")
    e = X.eac_weighted(parts)
    rep = Report("多系統 EAC")
    rep.sec("結果", [("加權 EAC", fmt(e, 3), "")])
    rep.summary = [("EAC", fmt(e, 3))]
    rep.outputs = {"eac": e}
    return rep


# ------------------------------------------------------------------ EL
def _el_tool(v):
    rep = Report("照明效率 EL")
    e = C.resolve_el(dict(v, el_mode=C.CALC), rep)
    rep.summary = [("EL", fmt(e, 3))]
    rep.outputs = {"el": e}
    return rep


register(ED, "EL 照明", "照明效率 EL（表11 LPD）", _strip(C.el_fields()), "EL = Σ(n·w·β)/Σ(LPD·A)，下限 0.4")(_el_tool)


# ------------------------------------------------------------------ 混合用途
@register(ED, "其他", "混合用途建築加權得分",
          [F("parts", "使用分類", "table", options=[F("name", "分類", "text", ""), F("area", "樓地板面積 m²"),
                                                 F("score", "能效得分")], rows=2)],
          "依樓地板面積加權；<5% 且 <1000 m² 之分類可免評估")
def t_mixed(v):
    parts = [(r["area"], r["score"]) for r in v["parts"] if (r.get("area") or 0) > 0]
    if not parts:
        raise ValueError("請在「使用分類」表格填入各分類的樓地板面積 m² 與能效得分")
    tot = sum(a for a, _ in parts)
    s = B.mixed_score(parts)
    rep = Report("混合用途加權得分")
    rep.sec("各分類", [(r.get("name") or "-", fmt(r["score"], 2),
                      f"{fmt(r['area'], 1)} m²" + ("（可免評估）" if B.mixed_exempt(r["area"], tot) else ""))
                     for r in v["parts"] if (r.get("area") or 0) > 0])
    rep.sec("結果", [("加權得分", fmt(s, 2), ""), ("等級", B.grade_of(s), "")])
    rep.summary = [("加權得分", fmt(s, 2)), ("等級", B.grade_of(s))]
    return rep


# ------------------------------------------------------------------ 建築技術規則
@register("建築技術規則 綠建築專章（節能）", "外殼節能", "外殼節能基準檢核",
          [F("category", "建築類別", "choice", options=list(G.CATEGORIES)),
           F("region", "氣候分區", "choice", options=["北", "中", "南"]),
           F("envload_kind", "ENVLOAD 類別", "choice", options=list(A.ENVLOAD), show=(("category", G.CATEGORIES[:1]),)),
           F("envload", "ENVLOAD", optional=True, default=None, unit="kWh/m²·yr", show=(("category", G.CATEGORIES[:1]),)),
           F("uaw", "外牆 Uaw", optional=True, default=None, unit="W/m²K",
             show=(("category", (G.CATEGORIES[1],) + G.CATEGORIES[4:]),)),
           F("req", "等價開窗率 Req", optional=True, default=None, unit="%", show=(("category", G.CATEGORIES[1:2]),)),
           F("awsg", "窗面平均日射取得量 AWSG", optional=True, default=None, show=(("category", G.CATEGORIES[2:4]),)),
           F("use", "分項規範建築用途", "choice", options=["住宿類", "非住宿類"],
             show=(("category", (G.CATEGORIES[4],)),)),
           F("window_ratio", "平均立面開窗率 X（0～1）", tip="大型空間、分項規範、高海拔用；例 35% 輸入 0.35",
             show=(("category", G.CATEGORIES[3:]),)),
           F("uaf", "窗平均熱傳透率 Uaf", optional=True, default=None, unit="W/m²K",
             show=(("category", G.CATEGORIES[4:]),)),
           F("sf", "窗平均遮陽係數 SF", optional=True, default=None, show=(("category", (G.CATEGORIES[4],)),)),
           F("uar", "屋頂 Uar", optional=True, default=None, unit="W/m²K"),
           F("hws", "天窗日射透過率 HWs", optional=True, default=None), F("hwa", "天窗面積 HWa", unit="m²"),
           F("rvi", "玻璃可見光反射率 Rvi", optional=True, default=None)],
          "建築技術規則建築設計施工編第十七章（節能）")
def t_reg(v):
    r = G.check(G.RegInput(**{k: v[k] for k in ("category", "region", "envload_kind", "envload", "uaw", "req", "awsg",
                                                "window_ratio", "uar", "hws", "hwa", "rvi", "use", "uaf", "sf")}))
    rep = Report("建築技術規則 外殼節能檢核")
    rep.checks = r.checks
    if not r.checks:
        rep.notes.append("請輸入檢核值")
    rep.summary = [("檢核結果", "全部合格" if r.checks and r.ok else ("有不合格項目" if r.checks else "—"))]
    return rep
