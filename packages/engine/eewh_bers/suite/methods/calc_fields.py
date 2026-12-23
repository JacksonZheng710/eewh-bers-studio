"""嵌入各評估方法的設備輸入區塊：EAC（空調設備）、EL（照明燈具）、EEV（外殼指標）。

每個區塊預設「依設備資料計算」，也可切換「直接輸入」。欄位以 prefix 區分，同一方法可放多組（例：R-BERSn 住戶／共用）。
resolve_* 回傳數值，並把計算過程寫入 Report。
"""
from __future__ import annotations

from eewh_bers.suite.data import bers2024_app2 as A
from eewh_bers.suite.engine import efficiency as X
from eewh_bers.suite.engine import equipment as Q
from eewh_bers.suite.methods.core import F, H, Report

CALC, DIRECT = "依設備資料計算", "直接輸入"
MODES = [CALC, DIRECT]
ALPHA_OPTS = [f"{k} {v[0]}" for k, v in A.ALPHA.items()]
REGIONS3 = ["北", "中", "南"]


def _on(p, key, *vals):
    return ((p + key, vals),)


# ================================================================== EAC
def eac_fields(p: str = "", label: str = "空調", old: bool = False, exist: bool = False, residential: bool = False):
    """old=True：2019 原規定（節能技術以舊表 R 值輸入）。exist=True：既有建築欄位（散熱、營運現況、製造年份）。"""
    m = _on(p, "eac_mode", CALC)
    c = m + ((p + "has_c", (True,)),)
    ld = c + ((p + "c_ld_on", (True,)),)
    no_ld = c + ((p + "c_ld_on", (False,)),)
    sm = m + ((p + "has_s", (True,)),)
    iv = m + ((p + "has_i", (True,)),)
    unit_cols = [F("no", "設備編號", "text", ""), F("model", "型號", "text", ""), F("kind", "機種", "choice", options=Q.UNIT_KINDS),
                 F("count", "台數", "int", 1), F("backup", "其中備用", "int", 0),
                 F("cap", "製冷容量 kW", optional=True, default=None), F("power", "總耗電輸入功率 kW", optional=True, default=None),
                 F("ht", "壓縮機", "choice", options=list(Q.HT_OPTS)), F("ht_x", "部分變頻比 x", optional=True, default=None),
                 F("cspf", "CSPF（VRF／箱型）", optional=True, default=None), F("pipe", "配管長 m 或修正係數（VRF）", optional=True, default=None)]
    if exist:
        unit_cols.append(F("rej", "散熱狀況", "choice", options=list(X.HEAT_REJ)))
    tech_cols = ([F("key", "節能技術（表2-4.10）", "choice", options=list(Q.TECH19)),
                  F("system", "系統", "choice", options=Q.TECH19_SYS),
                  F("r", "採用率 r／係數", default=1.0, tip="一般為採用率 0～1；β3 填修正係數 b、β1 填分量儲冰率、β2 填再生能源比例 Rr；「直接輸入 R」填合計 R"),
                  F("alpha", "自填 α", optional=True, default=None, tip="α6、β5 依計算證明自填"),
                  F("name", "說明", "text", "")] if old else
                 [F("key", "節能技術（表9）", "choice", options=ALPHA_OPTS),
                  F("system", "系統", "choice", options=["AHU", "FCU", "VRF"]), F("r", "採用率 r", default=1.0),
                  F("desc", "採用情形說明（計算書用）", "text", "",
                    tip="寫進計算書「優惠計算申請表」的「本案…」說明，例：二樓會議室、辦公室 AHU 採變頻變風量控制。"
                        "留白則計算書以紅字待填。雙擊儲存格後可輸入中文")]
                 + ([F("status", "營運現況", "choice", options=list(X.OP_STATUS))] if exist else []))
    indiv_cols = [F("no", "設備編號", "text", ""), F("name", "服務空間", "text", ""), F("kind", "機種", "choice", options=Q.CSPF_KINDS),
                  F("kw", "冷氣能力 kW", optional=True, default=None), F("count", "台數", "int", 1), F("area", "服務面積 m²", optional=True, default=None),
                  F("grade_src", "能效等級", "choice", options=Q.GRADE_SRC), F("cspf", "CSPF", optional=True, default=None)]
    if exist:
        indiv_cols += [F("year", "製造年份（西元或民國）", "int", 0), F("inv", "變頻", "choice", options=["變頻", "定頻"]),
                       F("rej", "散熱", "choice", options=["正常", "散熱不良"])]
    return [
        H(f"{label}效率 EAC", "EAC 越小越節能；中央空調 EAC = ACE − R，個別空調依能效等級比例",
          guide="先勾選這棟建築有哪些空調系統，下方會出現對應的設備表。資料來源：空調設備表、設備型錄或銘牌。已有 EAC 計算書可改「直接輸入」。"),
        F(p + "eac_mode", "EAC 取得方式", "choice", options=MODES, tip="有計算書時可直接輸入"),
        F(p + "eac", "EAC", default=0.8, show=_on(p, "eac_mode", DIRECT)),
        F(p + "has_c", "有中央空調（主機 >50 USRT，或 >10kW 非單體 VRF／箱型）", "bool", False, show=m),
        F(p + "has_s", "有小型中央空調（≦50 USRT）", "bool", False, show=m),
        F(p + "has_i", "有個別空調（分離式、窗型等）", "bool", True, show=m),
        F(p + "no_ac_proof", "無空調設備或無能效證明（EAC 採預設）", "bool", False, show=m,
          tip=f"住宅 {A.EAC_DEFAULT_NO_PROOF['住宅']}、非住宅 {A.EAC_DEFAULT_NO_PROOF['非住宅']}"),
        F(p + "ac_intermittent", "間歇運轉（INAC 1.2）", "bool", False, show=m,
          tip="上方已勾「間歇空調型」者自動採 1.2，不必再勾；僅用於小型中央（≦50 USRT）與個別空調"),

        H(f"{label}：中央空調主機性能係數 COP（熱源系統）", "COPi = 製冷容量 ÷ 總耗電輸入功率；COPci 依表5（冰水主機）或表6（VRF CSPF 二級底標）自動查表；"
          "主機效率 = Σ(HCi×COPci)/Σ(HCi×COPi×HTi)；熱源系統 Ps = Σ 耗電（備用不計）", show=c,
          guide="依主機設備表，每台（或同規格一組）填一列。性能係數 COPi、基準 COPci、熱源系統 Ps 由軟體計算。VRF／箱型主機改填 CSPF。"),
        F(p + "c_area", "中央空調服務面積", unit="m²", show=c, tip="同時有個別空調等其他系統時，用於面積加權"),
        F(p + "c_units", "主機", "table", options=unit_cols, rows=1, show=c),
        F(p + "c_iplv", "冰水主機以 IPLV 為基準", "bool", False, show=c),

        H(f"{label}：送風系統（空調箱）", "PWi = SAi×0.0021 + A，A = Σ(PD×Fd/650000)；PFci = PWi/FMe（FMe 依馬達 kW 查表7）", show=c,
          guide="依空調箱／全熱交換器設備表填寫。耗電小計、PWi、FMe、PFci 由軟體計算。附加壓降 PD 依表8（過濾網等）；"
                "全熱交換器填「焓值熱回收率」會自動加上熱回收壓降 550×η−125 Pa。填冷凍能力時，"
                "SAi 自動取 11℃ 溫差風量（冷凍能力視為全顯熱）與設計風量之大者。"),
        F(p + "c_sa11", "送風機 SAi 做 11℃ 溫差修正（冷凍能力視為全顯熱）", "bool", True, show=c,
          tip="勾選時 SAi 取設計風量與 冷凍能力×1000÷(1.2×1.005×11) 之大者（空調箱與送風機都適用）；不勾直接採設計風量"),
        F(p + "c_ahu_sa", "送風量單位", "choice", "L/s", options=list(Q.SA_UNITS), show=c, tip="設備表的風量單位；CMM＝m³/min，CMH＝m³/h，軟體自動換算為 L/s"),
        F(p + "c_ahu", "空調箱", "table", options=[
            F("no", "設備編號", "text", ""), F("model", "型號", "text", ""), F("kind", "型式", "choice", options=Q.FAN_KINDS[:3]), F("count", "台數", "int", 1),
            F("cap", "冷凍能力 kW", optional=True, default=None), F("kw", "耗電 kW", optional=True, default=None),
            F("sa", "送風量 SAi", optional=True, default=None), F("pd", "附加壓降 PD Pa", optional=True, default=None), F("hr", "焓值熱回收率 %", optional=True, default=None)], rows=1, show=c),

        H(f"{label}：送風系統（冰水送風機／室內機）", "PFci = SAi × 常數：隱藏式 FCU 0.000841、露明式 FCU 0.000663、"
          "隱藏式分離式室內機 0.000448、露明式 0.000194；FMe = 1", show=c,
          guide="依送風機（FCU）／VRF 室內機設備表，同型號填一列（台數合併）。先選風量單位，小計與 PFci 由軟體計算。"
                "填冷凍能力時，SAi 自動取 11℃ 溫差風量（冷凍能力視為全顯熱：冷凍能力×1000÷(1.2×1.005×11)）與設計風量之大者。"),
        F(p + "c_fcu_sa", "送風量單位", "choice", "L/s", options=list(Q.SA_UNITS), show=c, tip="設備表的風量單位；CMM＝m³/min，CMH＝m³/h，軟體自動換算為 L/s"),
        F(p + "c_fcu", "冰水送風機", "table", options=[
            F("no", "設備編號", "text", ""), F("model", "型號", "text", ""), F("kind", "型式", "choice", options=Q.FAN_KINDS[3:]), F("count", "台數", "int", 1),
            F("cap", "冷凍能力 kW", optional=True, default=None), F("kw", "耗電 kW", optional=True, default=None), F("sa", "送風量 SAi", optional=True, default=None)], rows=1, show=c),

        H(f"{label}：送水系統", "PPci = 0.698×SWci + 0.372×SWhi；SWci = 0.0379 L/s×冷凍能力 kW，SWhi = 0.0427 L/s×水冷主機冷凍能力 kW",
          show=c, guide="冰水泵、冷卻水泵各填一列，台數不含備用。PPci 依主機冷凍能力自動計算。"),
        F(p + "c_pumps", "水泵", "table", options=[
            F("no", "設備編號", "text", ""), F("model", "型號", "text", ""), F("use", "用途", "choice", options=["冰水泵", "冷卻水泵", "熱水泵"]),
            F("count", "台數（不含備用）", "int", 1), F("kw", "耗電 kW", optional=True, default=None)], rows=2, show=c),

        H(f"{label}：冷卻水塔系統", "Pt = Σ 冷卻水塔風扇耗電", show=c, guide="氣冷主機沒有冷卻水塔，留空即可。"),
        F(p + "c_towers", "冷卻水塔", "table", options=[
            F("no", "設備編號", "text", ""), F("model", "型號", "text", ""), F("count", "台數（不含備用）", "int", 1), F("kw", "耗電 kW", optional=True, default=None)], rows=1, show=c),

        H(f"{label}：節能技術 R", "R = 1 − (Rs+Rf+Rp+Rt+Rm)，表2-4.10；無 VAV、無 BEMS、無 TAB 為負值" if old else "R = Σα·r，上限 0.4（2019 修正／2023 原規定 0.3）",
          show=c,
          guide="有採用變風量、變水量、外氣冷房、全熱交換等節能技術才填，每項一列，採用率填 0～1（全部採用填 1）。沒有就留空。計算書只給合計 R、沒列明細時，選「a12 自薦…合計 R」並在採用率欄填 R 值。", fold=True),
        F(p + "c_region", "地區（外氣冷房 α）", "choice", options=["北部", "中部", "南部"], show=c),
        F(p + "c_techs", "節能技術", "table", options=tech_cols, rows=0, show=c),
        F(p + "c_ice", "儲冰融冰比", default=0.0, show=c),

        H(f"{label}：大開窗修正 BW", "TOR = Σ(OAk·Dk)/ΣEAk ≥ 0.5 時 BW = 1+(TOR−0.5)/1.5+HOR/FN", show=c,
          guide="開窗很大的建築（玻璃帷幕）才需要：依立面圖填各方位牆面與開窗面積。沒有資料可略過。", fold=True),
        F(p + "c_dk_region", "Dk 地區", "choice", options=list(A.DK_REGIONS), show=c),
        F(p + "c_facades", "立面", "table", options=[
            F("orient", "方位", "choice", options=Q.ORIENTS), F("wall", "牆面面積 m²", optional=True, default=None),
            F("window", "開窗面積 m²", optional=True, default=None)], rows=0, show=c),
        F(p + "c_roof", "屋頂面積 EAh", unit="m²", show=c), F(p + "c_sky", "屋頂透光開窗 OAh", unit="m²", show=c),
        F(p + "c_floors", "地上樓層數 FN", "int", 1, show=c),

        H(f"{label}：主機容量 HSC 與空調負荷計算書（查核表 1、2、3、5）",
          "HSC = ACsc÷ACs ≦ HSCc；ACsc = AFc÷尖峰負荷冷凍噸（查核表3 最大全熱負荷÷3.516 kW），ACs = AFc÷ΣHCi", show=c,
          guide="有空調技師的負荷計算（Panasonic、大金、PASC、HAP 等軟體輸出）時，勾選「附空調負荷計算資料」並填入下方查核表，"
                "軟體會找出尖峰時刻、自動算 HSC，計算書第 6 章依格式輸出查核表 1、2、3、5；不勾選則照舊（第 6 章標示「請附」）。"
                "表格都可從 Excel／PDF 複製後 Ctrl+V 貼上。", fold=True),
        F(p + "c_afc", "空調總面積 AFc", unit="m²", optional=True, default=None, show=c,
          tip="空白＝採中央空調服務面積；仍為 0 則不檢核 HSC"),
        F(p + "c_hscc", "HSCc 類別", "choice", options=list(A.HSCC), show=c),
        F(p + "c_ld_on", "附空調負荷計算資料（查核表）", "bool", False, show=c,
          tip="勾選後輸入查核表 1、2、3、5 資料：計算書輸出查核表、HSC 由尖峰負荷自動計算"),
        F(p + "c_acsc", "空調主機最大供應面積基準 ACsc", unit="m²/USRT", show=no_ld,
          tip="沒有逐時負荷資料時直接填（由空調技師依附件1 負荷計算）；勾選「附空調負荷計算資料」後自動計算"),
        # 查核表1
        F(p + "c_ld_site", "【查核表1】地點", "text", "", show=ld, hint="例：臺中"),
        F(p + "c_ld_wsrc", "氣象資料來源", "text", "", show=ld, hint="例：Panasonic 內建天氣 DATA、大金內建天氣 DATA"),
        F(p + "c_ld_tdb", "最大乾球溫度", unit="℃", optional=True, default=None, show=ld),
        F(p + "c_ld_trange", "單日溫度最大溫差", unit="℃", optional=True, default=None, show=ld),
        F(p + "c_ld_twb", "最大濕球溫度", unit="℃", optional=True, default=None, show=ld),
        # 查核表2
        F(p + "c_ld_oa_unit", "【查核表2】新鮮外氣量單位", "choice", options=["m³/hr·人", "L/s·人"], show=ld),
        F(p + "c_ld_rooms", "各空間負荷計算輸入（查核表2）", "table", options=[
            F("zone", "區域／樓層", "text", ""), F("name", "房間名稱", "text", ""),
            F("area", "面積 m²", optional=True, default=None), F("ppl", "人員密度 人/m²", optional=True, default=None),
            F("light", "照明密度 W/m²", optional=True, default=None), F("equip", "事務機器發熱 W/m²", optional=True, default=None),
            F("oa", "新鮮外氣量", optional=True, default=None), F("ach", "間隙風量 ACH", optional=True, default=None)],
          rows=1, show=ld),
        # 查核表3
        F(p + "c_ld_unit", "【查核表3】逐時負荷單位", "choice", options=list(Q.LOAD_UNITS), show=ld,
          tip="負荷軟體輸出的單位；軟體換算為 kW（kcal/h×0.001163、Btu/h×0.000293、USRT×3.516）"),
        F(p + "c_ld_hours", "冰水系統建築逐時空調負荷（查核表3）", "table", options=[
            F("t", "全熱負荷 T", optional=True, default=None, tip="空白＝S＋L"),
            F("s", "顯熱負荷 S", optional=True, default=None), F("l", "潛熱負荷 L", optional=True, default=None)],
          row_labels=Q.HOURS, show=ld),
        # 查核表5
        F(p + "c_ld_sys", "【查核表5】主機選用型式", "text", "", show=ld,
          hint="例：多聯變頻式 VRF 空調機組、氣冷式冰水主機"),
        F(p + "c_ld_note", "主機選用補充說明", "text", "", multiline=True, show=ld,
          hint="選填：主機台數配置、備載等說明（尖峰負荷、HSC 計算由軟體自動寫入）"),
        F(p + "c_ld_soft", "空調負荷計算軟體程式之說明", "text", "", multiline=True, show=ld,
          hint="例：PASC 空調熱負荷分析軟體採用 RTS（Radiant Time Series）算法，計算 24 小時冷暖負荷……"),

        H(f"{label}：小型中央空調（≦50 USRT）", "2024：EAC = BW(1−EE·HT·INAC)，EE 1 級 0.40／2 級 0.30／3 級 0.15", show=sm,
          guide="每一系統填一列：服務面積與能效等級（看能源效率分級標示）。"),
        F(p + "s_sys", "系統", "table", options=[
            F("no", "設備編號", "text", ""), F("name", "系統／空間", "text", ""), F("area", "服務面積 m²", optional=True, default=None),
            F("grade", "能效等級", "choice", options=["1 級", "2 級", "3 級", "無分級"]), F("ht", "HT", default=1.0),
            F("cop", "COP（舊規定／無分級）", default=0.0), F("copc", "COPc", default=0.0)], rows=1, show=sm),

        H(f"{label}：個別空調", "依 CSPF 自動判定能效等級（表6）；Ar 以服務面積（未填則冷氣能力×台數）計", show=iv,
          guide="分離式、窗型冷氣：同型號填一列，填冷氣能力 kW、台數、服務面積與 CSPF（型錄或能效標示上都有），軟體自動判等級。不知道 CSPF 可直接選能效等級；計算書只給面積與等級時，填服務面積並選等級即可（冷氣能力可空白）。"),
        F(p + "i_units", "空調機", "table", options=indiv_cols, rows=2, show=iv),
        F(p + "i_area", "個別空調服務面積合計（各列未填面積時用）", unit="m²", optional=True, default=None, show=iv,
          tip="計算書只給個別空調總面積時填這裡；等級比例改依冷氣能力×台數"),
    ] + ([F(p + "i_vac", "Vac 空調機控制係數（舊規定）", default=1.0, show=iv)] if old else []) + [
        H(f"{label}：其他空調系統（已另行計算）", "與上方系統一起以面積加權：EAC = Σ(A·EAC)/ΣA", show=m,
          guide="同一棟有第二套中央空調（例如公設區另依 BC 計算、不同機房）時，把該系統的 EAC 與空調面積填在這裡，"
                "軟體會和上方系統一起面積加權。EAC 可用「計算工具 › EAC 空調」先算。", fold=True),
        F(p + "x_parts", "系統", "table", options=[F("name", "系統名稱", "text", ""), F("area", "空調面積 m²", optional=True, default=None),
                                                 F("eac", "EAC", optional=True, default=None)], rows=0, show=m),
    ]


def _f(x, d=0.0):
    return d if x in (None, "") else x


def resolve_eac(v: dict, rep: Report, p: str = "", rule: str = "2024", residential: bool = False,
                label: str = "空調", bw: float = 1.0) -> float:
    if v.get(p + "eac_mode") == DIRECT:
        return v[p + "eac"]
    if v.get(p + "no_ac_proof"):
        e = A.EAC_DEFAULT_NO_PROOF["住宅" if residential else "非住宅"]
        rep.sec(f"{label} EAC", [("無空調設備／無能效證明", e, "採預設值")])
        return e
    inter = v.get(p + "ac_intermittent", False)
    parts, summ = [], []
    book = dict(label=label, rule=rule, residential=residential, central=None, c_area=_f(v.get(p + "c_area")),
                small=[], indiv=None, region=v.get(p + "c_region", "北部"))
    if not v.get(p + "has_s") and not any(any(_f(r.get(c)) for r in v.get(p + t) or [])
               for t, c in (("c_units", "cap"), ("i_units", "kw"), ("x_parts", "eac"))):
        return _pending(v, rep, p, "eac", f"{label} EAC ")
    if v.get(p + "has_c"):
        units = []
        for r in v[p + "c_units"]:
            cap = _f(r.get("cap"))
            if not cap:
                continue
            vrf = str(r.get("kind", "")).startswith("VRF")
            power = r.get("power") or None
            cop = _f(r.get("cspf")) if vrf else (cap / power if power else 0.0)
            if not vrf and not power:
                raise ValueError(f"主機 {r.get('no') or r.get('kind')}：請填總耗電輸入功率 kW")
            units.append(Q.Unit(r["kind"], cap / Q.RT_KW, int(r["count"] or 1), int(r.get("backup") or 0), cop, power,
                                r.get("ht") or "定頻 HT1.0", _f(r.get("ht_x")), _f(r.get("pipe")),
                                r.get("rej") or "尚可", v.get(p + "c_iplv", False), r.get("no") or "", r.get("model") or ""))
        fans = []
        for key in ("c_ahu", "c_fcu"):
            for r in v.get(p + key, []):
                if not (r.get("sa") and r.get("kw")):
                    continue
                sa_in = r["sa"] * Q.SA_UNITS.get(v.get(p + key + "_sa") or "L/s", 1.0)
                cap, on = _f(r.get("cap")), bool(v.get(p + "c_sa11", True))
                fans.append(Q.Fan(r["kind"], int(r["count"] or 1), Q.sa_design(sa_in, cap if on else 0.0),
                                  r["kw"], _f(r.get("pd")) + Q.hr_pd(_f(r.get("hr"))), 4, r.get("no") or "",
                                  r.get("model") or "", cap, sa_in, on))
        pumps = [Q.Pump(r["use"], int(r["count"] or 1), r["kw"], r.get("no") or "", r.get("model") or "")
                 for r in v[p + "c_pumps"] if r.get("kw")]
        towers = [Q.Tower(int(r["count"] or 1), r["kw"], r.get("no") or "", r.get("model") or "")
                  for r in v[p + "c_towers"] if r.get("kw")]
        if rule in ("2019orig", "2019rs"):
            class _T:
                def __init__(self, r):
                    old_row = "system" not in r          # v2.0 以前只存 name、R 值
                    self.key = Q.TECH19_DIRECT if old_row else (r.get("key") or Q.TECH19_NONE)
                    self.system = r.get("system") or Q.TECH19_SYS[0]
                    self.r = _f(r.get("r"), 0.0 if self.key == Q.TECH19_DIRECT else 1.0)
                    self.alpha = _f(r.get("alpha"))
                    self.desc = (r.get("name") or "").strip()
            techs = [t for t in map(_T, v[p + "c_techs"]) if t.key != Q.TECH19_NONE]
        else:
            techs = [X.Technique(r["key"].split()[0], r.get("system") or "AHU", _f(r.get("r"), 1.0),
                                 v.get(p + "c_region", "北部"), X.OP_STATUS[r.get("status") or "尚可"],
                                 desc=(r.get("desc") or "").strip())
                     for r in v[p + "c_techs"] if r.get("key")]
        facades = [Q.Facade(r["orient"], r["wall"], _f(r.get("window"))) for r in v[p + "c_facades"] if r.get("wall")]
        hscc = A.HSCC.get(v.get(p + "c_hscc"))
        afc = _f(v.get(p + "c_afc")) or _f(v.get(p + "c_area"))
        load = None
        if v.get(p + "c_ld_on"):
            load = Q.load_calc(dict(
                unit=v.get(p + "c_ld_unit") or "kW", hours=v.get(p + "c_ld_hours") or [],
                site=v.get(p + "c_ld_site") or "", wsrc=v.get(p + "c_ld_wsrc") or "",
                tdb=v.get(p + "c_ld_tdb"), trange=v.get(p + "c_ld_trange"), twb=v.get(p + "c_ld_twb"),
                oa_unit=v.get(p + "c_ld_oa_unit") or "m³/hr·人",
                rooms=[r for r in v.get(p + "c_ld_rooms") or [] if r.get("name") or r.get("area")],
                sys=v.get(p + "c_ld_sys") or "", note=v.get(p + "c_ld_note") or "", soft=v.get(p + "c_ld_soft") or ""))
        cr = Q.eac_central(Q.CentralInput(units, fans, pumps, towers, techs, _f(v.get(p + "c_ice")), facades,
                                          v.get(p + "c_dk_region", "北部"), _f(v.get(p + "c_roof")), _f(v.get(p + "c_sky")),
                                          int(v.get(p + "c_floors") or 1), afc,
                                          (v.get(p + "c_acsc") or None) if not load else None, hscc, load), rule)
        _put(rep, f"{label}：中央空調", cr)
        book["central"] = cr.data
        bw = float(next((r[1].split(" / ")[2] for r in cr.rows if r[0].startswith("TOR")), bw))
        parts.append((_f(v.get(p + "c_area")), cr.value))
        summ.append(("中央空調", cr.value, _f(v.get(p + "c_area"))))
    if v.get(p + "has_s"):
        for r in v[p + "s_sys"]:
            s = Q.SmallSys(r.get("no") or r.get("name") or "小型中央", _f(r.get("area")), r.get("grade") or "1 級", _f(r.get("ht"), 1.0),
                           _f(r.get("cop")), _f(r.get("copc")), inter)
            e = Q.eac_small(s, rule, bw)
            book["small"].append((s, e))
            parts.append((s.area, e))
            summ.append((f"小型中央 {s.name}", e, s.area))
    if v.get(p + "has_i"):
        units = []
        for r in v[p + "i_units"]:
            if not r.get("kw") and not r.get("area"):
                continue
            if not r.get("kw") and str(r.get("grade_src") or Q.GRADE_SRC[0]).startswith("依"):
                raise ValueError(f"個別空調 {r.get('no') or r.get('name') or ''}：只有服務面積時請直接選能效等級（依 CSPF 判定需填冷氣能力）")
            units.append(Q.IndivUnit(" ".join(x for x in (r.get("no"), r.get("name")) if x), r["kind"], _f(r.get("kw")), int(r.get("count") or 1), _f(r.get("area")),
                                     r.get("grade_src") or Q.GRADE_SRC[0], _f(r.get("cspf")), _ad_year(r.get("year")),
                                     r.get("inv", "變頻") == "變頻", r.get("rej") == "散熱不良"))
        if units:
            ir = Q.eac_individual(units, rule, residential, inter, _f(v.get(p + "i_vac"), 1.0), bw)
            _put(rep, f"{label}：個別空調", ir)
            book["indiv"] = ir.data
            area = sum(u.area for u in units) or _f(v.get(p + "i_area"))
            parts.append((area, ir.value))
            summ.append(("個別空調", ir.value, area))
    for r in v.get(p + "x_parts") or []:
        if r.get("eac") is not None and r.get("eac") != "":
            parts.append((_f(r.get("area")), _f(r.get("eac"))))
            summ.append((r.get("name") or "其他系統", _f(r.get("eac")), _f(r.get("area"))))
    if not parts:
        raise ValueError(f"{label}：請勾選並輸入空調系統，或勾選「無空調設備」")
    if len(parts) == 1:
        e = parts[0][1]
    else:
        if any(a <= 0 for a, _ in parts):
            raise ValueError(f"{label}：同時有多種空調系統時，請填各系統的服務面積（中央空調主機卡的「服務面積」、個別空調的「服務面積」欄或「服務面積合計」），以面積加權")
        e = X.eac_weighted(parts)
        rep.table(f"{label}：多系統面積加權", ["系統", "EAC", "面積 m²"],
                  [[n, f"{x:.3f}", f"{a:,.1f}"] for n, x, a in summ] + [["加權 EAC", f"{e:.3f}", ""]])
    book.update(parts=summ, eac=e)
    rep.books.append(book)
    return e


def _ad_year(y) -> int:
    """製造年份：計算書常寫民國年（113），轉西元。"""
    y = int(y or 0)
    return y + 1911 if 0 < y < 1911 else y


def _put(rep: Report, title: str, cr: Q.CalcResult):
    for t, heads, rows in cr.tables:
        rep.table(f"{title}　{t}", heads, rows)
    rep.sec(title, cr.rows)
    rep.checks += cr.checks
    rep.notes += cr.notes


# ================================================================== EL
def el_fields(p: str = "", label: str = "照明", default_space: str = "辦公室、行政空間、會議室、視聽室"):
    m = _on(p, "el_mode", CALC)
    return [
        H(f"{label}效率 EL", "EL = Σ(燈具數×單燈功率×β)/Σ(LPD×面積)，下限 0.4",
          guide="依照明配置圖，每個空間填一列：面積、燈具數、每盞瓦數、控制方式。同一空間有兩種燈具，就用相同空間名稱再填一列。"),
        F(p + "el_mode", "EL 取得方式", "choice", options=MODES),
        F(p + "el", "EL", default=0.8, show=_on(p, "el_mode", DIRECT)),
        F(p + "el_rooms", "照明空間與燈具", "table", options=[
            F("room", "空間名稱", "text", ""), F("space", "空間類型（表11）", "choice", options=list(A.LPD), default=default_space),
            F("area", "面積 m²", optional=True, default=None), F("n", "燈具數", "int", 0), F("w", "每盞 W", optional=True, default=None),
            F("beta", "控制方式 β", "choice", options=list(A.BETA)), F("h", "樓高 m", optional=True, default=None, tip="7m 以上每滿 3.5m 加 20%（10.5m 加 20%、9m 不加），只限表中可加成的空間"),
            F("lpd", "自訂 LPD", optional=True, default=None)], rows=2, show=m),
    ]


PENDING = "尚未輸入，暫用預設值"


def _pending(v, rep, p, key, label):
    """設備計算模式但完全沒填資料：先用預設值，讓其他項目（例如只拿到空調計畫書）可以先算。"""
    if v.get(p + key) is None:
        raise ValueError(f"{label}尚未輸入")
    v[p + key + "_pending"] = True
    rep.notes.append(f"⚠ {label}{PENDING} {v[p + key]:.2f}，僅供試算；正式送審請補設備資料或改直接輸入")
    return v[p + key]


def resolve_el(v: dict, rep: Report, p: str = "", label: str = "照明", exist: bool = False) -> float:
    if v.get(p + "el_mode") == DIRECT:
        return v[p + "el"]
    if not any(_f(r.get("area")) for r in v.get(p + "el_rooms") or []):
        return _pending(v, rep, p, "el", f"{label} EL ")
    r = Q.el_rooms(v[p + "el_rooms"])
    rep.data["el_rev" + p] = r
    if not exist:
        r.checks = []                       # 抽樣檢核僅適用既有建築
    _put(rep, f"{label} EL", r)
    return r.value


# ================================================================== EEV
def eev_fields(p: str = "", default_method: str = Q.EEV_METHODS[0], extra_modes=()):
    m = _on(p, "eev_mode", CALC)
    return [
        H("外殼節能 EEV", "EEV = (基準值−設計值)/(基準值−極限值)，上限 1.0；基準／極限依技術規則（2024 BERS 附錄二表1）自動查表",
          guide="從建照的「外殼節能計算書」抄設計值（辦公商場等用 ENVLOAD、住宅用 Req、學校用 AWSG），基準與極限值軟體自動查表。"),
        F(p + "eev_mode", "EEV 取得方式", "choice", options=MODES + list(extra_modes)),
        F(p + "eev", "EEV", default=0.2, show=_on(p, "eev_mode", DIRECT)),
        F(p + "eev_method", "外殼指標", "choice", options=Q.EEV_METHODS, default=default_method, show=m),
        F(p + "eev_region", "氣候分區", "choice", options=REGIONS3, show=m),
        F(p + "eev_kind", "ENVLOAD 建築類別", "choice", options=list(A.ENVLOAD),
          show=m + ((p + "eev_method", (Q.EEV_METHODS[0],)),)),
        F(p + "eev_value", "設計值（ENVLOAD／Req%／AWSG…）", default=0.0, show=m,
          tip="由外殼節能計算書（建築節能設計技術規範）取得"),
        F(p + "eev_row", "透天或連棟住宅（α 0.8）", "bool", False, show=m + ((p + "eev_method", (Q.EEV_METHODS[1],)),)),
        F(p + "eev_x", "平均立面開窗率 X（0~1）", default=0.3, show=m + ((p + "eev_method", (Q.EEV_METHODS[3], Q.EEV_METHODS[4])),),
          tip="外窗面積／外牆面積（含窗），例如 35% 填 0.35"),
        F(p + "eev_base", "基準值", default=0.0, show=m + ((p + "eev_method", (Q.EEV_METHODS[-1],)),)),
        F(p + "eev_lim", "極限值", default=0.0, show=m + ((p + "eev_method", (Q.EEV_METHODS[-1],)),)),
    ]


def resolve_eev(v: dict, rep: Report, p: str = "") -> float:
    if v.get(p + "eev_mode") == DIRECT:
        return v[p + "eev"]
    if not v.get(p + "eev_value"):
        return _pending(v, rep, p, "eev", "外殼 EEV ")
    r = Q.eev_calc(v[p + "eev_method"], v[p + "eev_region"], v[p + "eev_value"], v.get(p + "eev_kind", ""),
                   v.get(p + "eev_row", False), _f(v.get(p + "eev_x")), _f(v.get(p + "eev_base")), _f(v.get(p + "eev_lim")))
    _put(rep, "外殼 EEV", r)
    rep.data["eev_calc" + p] = r
    return r.value


def resolve_all(v, rep, rule="2024", residential=False, eev=True, el_fn=None):  # noqa: C901
    """常用組合：回傳 (eev, eac, el)，並寫入「指標彙整」。el_fn：改用其他版本的照明計算（例如 2019 IER×IDR）。"""
    e1 = resolve_eev(v, rep) if eev else None
    e2 = resolve_eac(v, rep, rule=rule, residential=residential)
    e3 = el_fn(v, rep) if el_fn else resolve_el(v, rep, exist=rule == "exist")
    def src(k):
        m = v.get(k + "_mode") or ""
        return ("⚠ " + PENDING if v.get(k + "_pending") else "設備計算" if m == CALC or m.startswith("依")
                else m if "免評估" in m else "直接輸入")
    rows = ([("EEV", f"{e1:.3f}", src("eev"))] if eev else []) + [
        ("EAC", f"{e2:.3f}", src("eac")), ("EL", f"{e3:.3f}", src("el"))]
    rep.sections.insert(0, ("效率指標彙整", rows, None))
    return e1, e2, e3
