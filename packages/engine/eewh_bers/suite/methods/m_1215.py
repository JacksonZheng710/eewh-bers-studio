"""2012、2015 年版綠建築評估手冊日常節能（BC 基本型、RS 住宿類、GF 廠房類、RN 舊建築改善類）。"""
from __future__ import annotations

from eewh_bers.suite.engine import eewh1215 as E
from eewh_bers.suite.engine import itemized as I
from eewh_bers.suite.methods.core import F, H, Report, fmt, register

ED15 = "2015 EEWH 綠建築評估手冊"
ED12 = "2012 EEWH 綠建築評估手冊"
CALC, DIRECT = "依設備計算", "直接輸入"
C_MODES = ["無中央空調", CALC, "直接輸入 EAC"]
I_MODES = ["無個別空調", "依能源效率標示計算", "直接輸入 EAC"]
EL_MODES = ["依燈具計算", "直接輸入 EL", "全部空間免評估"]
SMALL_MODES = ["COP 法（式2-4.5）", "改依 HDC 法評估"]
EEV_MODES = ["EV／EVc 計算", "直接輸入 EEV", "多類複合建築（各類面積加權）"]


def _ed(e):
    return e if e in (E.ED15, E.ED12, E.ED19) else E.ED15 if e == ED15 else E.ED12


# ------------------------------------------------------------------ 欄位
def eev_fields(rs=False, p="", label="外殼節能 EEV"):
    m = ((p + "eev_mode", (EEV_MODES[0],)),)
    d = ((p + "eev_mode", (EEV_MODES[1],)),)
    out = [H(label, "EEV = EV／EVc ≦ 0.8",
             guide="從外殼節能計算書抄外殼耗能指標 EV（ENVLOAD、AWSG、Uar 或 SF；住宿類為 Req 或 SF）與綠建築專章基準值 EVc。"),
           F(p + "eev_mode", "取得方式", "choice", options=EEV_MODES if not (p or rs) else EEV_MODES[:2]),
           F(p + "ev", "外殼耗能指標 EV", default=None, optional=True, show=m),
           F(p + "evc", "基準值 EVc", default=None, optional=True, show=m),
           F(p + "eev", "EEV", default=0.8, show=d)]
    if not p:
        if rs:
            out += [F("ei", "權重係數 ei", "choice", options=["其他住宿類 15.0", "連棟住宅 10.0", "混合（自填）"]),
                    F("ei_v", "自填 ei（依樓地板面積加權）", default=15.0, show=(("ei", ("混合（自填）",)),)),
                    F("uaw", "外牆平均熱傳透率 Uaw", default=3.0, unit="W/m²K", tip="RS42 = 4.0×(3.0−Uaw)，0～4"),
                    F("uaf", "窗平均熱傳透率 Uaf", default=5.5, unit="W/m²K", tip="RS43 = 2.0×(5.5−Uaf)，0～4")]
        else:
            one = ((p + "eev_mode", (EEV_MODES[0], EEV_MODES[1])),)
            out += [F("bclass", "建築類別（表2-4.1）", "choice", options=list(E.EEV_A), show=one),
                    F("ev_kind", "外殼指標種類", "choice", options=E.EV_KINDS, tip="權重係數 a 依指標種類不同", show=one),
                    F("eev_parts", "各類別外殼（單棟多類複合建築）", "table", rows=2,
                      show=((p + "eev_mode", (EEV_MODES[2],)),),
                      options=[F("bclass", "建築類別（表2-4.1）", "choice", options=list(E.EEV_A)),
                               F("ev_kind", "外殼指標種類", "choice", options=E.EV_KINDS),
                               F("ev", "EV", optional=True, default=None), F("evc", "EVc", optional=True, default=None),
                               F("area", "樓地板面積 m²", optional=True, default=None)])]
        out.append(F("hws_ok", "水平天窗 HWs 合格（或免評估）", "bool", True, tip="HWs < HWsc；天窗仰角 > 80° 或 HWa < 1 m² 免評估"))
    return out


def eac_fields(ed, p="", label="空調"):
    cm = lambda *x: ((p + "c_mode", x),)  # noqa: E731
    im = lambda *x: ((p + "i_mode", x),)  # noqa: E731
    hm = cm(CALC) + ((p + "hsc_mode", ("計算 ACsc",)),)
    ch_cols = [F("no", "主機編號", "text", ""), F("kind", "機種（表2-4.6）", "choice", options=E.CH_KINDS),
               F("rt", "每台容量 USRT", optional=True, default=None), F("count", "台數", "int", 1),
               F("backup", "其中備載", "int", 0), F("cop", "設計 COP", optional=True, default=None),
               F("kw", "每台耗電 kW", optional=True, default=None), F("copc", "自訂 COPc", optional=True, default=None)]
    fan_cols = [F("no", "風機編號", "text", ""), F("kind", "型式", "choice", options=E.FAN_KINDS), F("count", "台數", "int", 1),
                F("kw", "每台耗電 kW", optional=True, default=None), F("sa", "每台送風量 SAi L/s", optional=True, default=None),
                F("pd", "附加壓降 PD Pa（表2-4.9）", optional=True, default=None)]
    pump_cols = [F("no", "水泵編號", "text", ""), F("use", "用途", "choice", options=E.PUMP_USES),
                 F("count", "台數（不含備用）", "int", 1), F("kw", "每台耗電 kW", optional=True, default=None)]
    tech_cols = [F("key", "節能技術（表2-4.10）", "choice", options=list(E.techs(_ed(ed)))),
                 F("r", "採用率 r", default=1.0), F("alpha", "自填 α", optional=True, default=None)]
    pr_tip = ("2012 版依 102.5.7 修正函，PRf、PRp、PRt 項不乘耗電比，只需設計功率" if ed == ED12 else
              "PFci = PWi/FMe；空調箱 PWi = SAi×0.00175 + ΣPD·Fd/650100，FCU／分離式室內機 PWi = SAi×係數且 FMe = 1；"
              "PPci = 0.698×SWc + 0.372×SWh（每 kW 冷凍能力 0.0379／0.0427 L/s）")
    out = [H(f"{label}：中央空調", "≦50USRT：COP 法；＞50USRT：HDC 法（HSC ≦ HSCc 且式 2-4.7 EAC ≦ 0.8）",
             guide="有冰水主機或 5HP 以上非單體機組就屬中央空調；無人常在且無空調的機房、倉庫可選「無中央空調」。"),
           F(p + "c_mode", "中央空調", "choice", options=C_MODES, default=CALC),
           F(p + "c_area", "中央空調樓地板面積 Afc'", unit="m²", optional=True, default=None, show=cm(CALC, "直接輸入 EAC"),
             tip="同時有中央與個別空調時，RS42 依兩者面積加權"),
           F(p + "c_eac", "中央空調 EAC", default=0.8, show=cm("直接輸入 EAC")),
           H(f"{label}：冰水主機（表2-4.6）", show=cm(CALC),
             guide="每種主機一列；容量合計 ≦ 50 USRT 時用 COP 法，> 50 USRT 時才需填下方 HSC、設計功率與節能技術。"),
           F(p + "c_ch", "冰水主機", "table", options=ch_cols, rows=1, show=cm(CALC)),
           F(p + "c_small", "≦50USRT 評估方式", "choice", options=SMALL_MODES, show=cm(CALC),
             tip="主機總容量 ≦ 50USRT 時可用 COP 法，也可選擇依 > 50USRT 的 HDC 法評估"),
           H(f"{label}：主機容量 HSC（＞50USRT）", "HSC = ACsc／ACs ≦ HSCc；ACsc = a0 + a1·ENVLOAD + a2·γ（表2-4.2）",
             show=cm(CALC), guide="從 ENVLOAD 計算書抄 ENVLOAD 值與外周區、內部區空調面積。"),
           F(p + "hsc_mode", "HSC 檢核方式", "choice", options=["計算 ACsc", "直接輸入 HSC", "依最大熱負荷計算審查合格"], show=cm(CALC)),
           F(p + "zone", "空調系統分區（表2-4.2）", "choice", options=list(E.ACSC), default="B 10 小時（辦公類）", show=hm),
           F(p + "region", "氣候分區", "choice", options=E.REGIONS, show=hm),
           F(p + "envload", "ENVLOAD", unit="kWh/m²·yr", optional=True, default=None, show=hm),
           F(p + "afp", "外周區空調面積 AFp", unit="m²", optional=True, default=None, show=hm),
           F(p + "afi", "內部區空調面積 AFi", unit="m²", optional=True, default=None, show=hm),
           F(p + "hsc", "HSC", default=1.0, show=cm(CALC) + ((p + "hsc_mode", ("直接輸入 HSC",)),)),
           F(p + "hscc_opt", "HSCc 基準（表2-4.3～5）", "choice", options=list(E.HSCC), show=cm(CALC)),
           F(p + "hscc", "自訂 HSCc", default=1.35, show=cm(CALC) + ((p + "hscc_opt", ("自訂",)),)),
           H(f"{label}：設計功率與耗電比（＞50USRT）", pr_tip, show=cm(CALC),
             guide="熱源系統功率 Ps 由主機表的耗電 × 運轉台數計算；送風 Pf、送水 Pp 由下表加總（或直接填合計），冷卻水塔填 Pt。"),
           F(p + "fans", "送風機（AHU、FCU、室內機）", "table", options=fan_cols, rows=1, show=cm(CALC)),
           F(p + "pumps", "水泵", "table", options=pump_cols, rows=1, show=cm(CALC)),
           F(p + "pf_kw", "送風系統 Pf 合計（未填用上表）", unit="kW", optional=True, default=None, show=cm(CALC)),
           F(p + "pp_kw", "送水系統 Pp 合計（未填用上表）", unit="kW", optional=True, default=None, show=cm(CALC)),
           F(p + "pt_kw", "冷卻水塔 Pt", unit="kW", default=0.0, show=cm(CALC))]
    if ed == ED15:
        out += [F(p + "pf_ratio", "ΣPFi/ΣPFci（直接輸入，未填則計算）", optional=True, default=None, show=cm(CALC)),
                F(p + "pp_ratio", "ΣPPi/ΣPPci（直接輸入，未填則計算）", optional=True, default=None, show=cm(CALC))]
    out += [H(f"{label}：空調節能技術（表2-4.10）", "Rs = 1 − Σαj·rj" + ("（Rs ≧ 0.5）" if ed == ED15 else "")
              + "；Rf、Rp、Rt 同理；Rm = 1 − Σβk", show=cm(CALC), fold=True,
              guide="有採用才填；r 為採用該技術的空調面積比（儲冰為分量儲冰率、吸收式為容量比"
              + ("、BEMS 的 r 填 b 值：熱源 0.6、送水 0.2、送風 0.2 可累加" if ed == ED15 else "") + "）。"),
            F(p + "techs", "節能技術", "table", options=tech_cols, rows=0, show=cm(CALC)),
            H(f"{label}：個別空調", "EAC = 0.8 − (0.4Ar + 0.2Ar')" + ("，再 ×Vac" if ed == ED15 else "") + "；無證明 EAC = 0.8",
              guide="窗型、分離式（含 VRF）屬個別空調；非明顯中央空調的居室，不論有無裝機都視同個別空調。"),
            F(p + "i_mode", "個別空調", "choice", options=I_MODES),
            F(p + "i_area", "個別空調樓地板面積 Afc''", unit="m²", optional=True, default=None, show=im(*I_MODES[1:])),
            F(p + "i_proof", "能提出能源效率標示證明", "bool", True, show=im(I_MODES[1])),
            F(p + "i_a1", "一級能效空調服務面積", unit="m²", default=0.0, show=im(I_MODES[1])),
            F(p + "i_a2", "二級能效空調服務面積", unit="m²", default=0.0, show=im(I_MODES[1])),
            F(p + "i_eac", "個別空調 EAC", default=0.8, show=im("直接輸入 EAC"))]
    if ed == ED15:
        out.append(F(p + "vac", "自然通風空調耗能折減率 Vac", default=1.0, tip="依 BC 附錄3 計算並附計算書，無則 1.0"))
    return out


BETA_NAMES = {E.ED15: ("β1", "β2", "β4"), E.ED12: ("β1", "β2", "β4"), E.ED19: ("β2", "δ1", "δ2")}
BETA_TIPS = {E.ED15: "β1 = 20 × 再生能源比例 Rr；β2 照明 BEMS；β4 光導管等特殊採光",
             E.ED12: "β1 = 20 × 再生能源比例 Rr；β2 照明 BEMS；β4 光導管等特殊採光",
             E.ED19: "β2 再生能源優惠（表2-4.10）；δ1 照明 BEMS：計測與控制管理 0.05、最佳化策略控制 0.10；δ2 光導管、光纖集光等特殊採光（自提計算值）"}


def el_fields(ed, p="", label="照明", rs=False):
    e = _ed(ed)
    m = ((p + "el_mode", (EL_MODES[0],)),)
    lamp_cols = [F("name", "樓層／光源", "text", "")]
    if ed == ED12:
        lamp_cols += [F("src", "光源種類（表2-4.11）", "choice", options=list(E.R12)),
                      F("ri", "自填 ri", optional=True, default=None)]
    lamp_cols += [F("n", "燈具數 ni", "int", 0), F("w", "每盞功率 wi W", optional=True, default=None)]
    if E.B_OPTS[e]:
        lamp_cols.append(F("b", "安定器 Bi", "choice", next(k for k, x in E.B_OPTS[e].items() if x == 1.0),
                           options=list(E.B_OPTS[e]), tip="未確認安定器種類時以 1.0 計"))
    lamp_cols += [F("c", "照明控制 Ci", "choice", options=list(E.C_OPTS)),
                  F("d", "燈具效率 Di", "choice", options=list(E.D_OPTS[e]))]
    room_cols = [F("name", "空間名稱", "text", ""), F("space", "空間型態（LPDc 表）", "choice", options=list(E.LPDC[e])),
                 F("area", "面積 Aj m²", optional=True, default=None), F("watt", "空間燈具總功率 W", optional=True, default=None),
                 F("h", "樓高 m（註2 加成）", optional=True, default=None, tip="7m 以上每滿 3.5m 加 20%（10.5m 加 20%、9m 不加），只限表中可加成的空間"), F("lpdc", "自訂 LPDc", optional=True, default=None)]
    ier = ("IER = Σni·wi·Ci·Di／Σni·wi" if e == E.ED19 else "IER = Σni·wi·Bi·Ci·Di／Σni·wi" + ("·ri" if e == E.ED12 else ""))
    bn = BETA_NAMES[e]
    out = [H(f"{label}節能 EL", f"EL = IER × IDR × (1 − {' − '.join(bn)}) ≦ {E.EL_BASE[e]:g}；{ier}；IDR = Σ空間功率／ΣLPDc·Aj",
             guide="燈具表依燈具配置圖逐層列燈具數與功率；主要作業空間表列各空間面積與燈具總功率。儲藏室、停車場、廁所等非居室免評估。"),
           F(p + "el_mode", "取得方式", "choice", options=EL_MODES),
           F(p + "el", "EL", default=E.EL_BASE[e], show=((p + "el_mode", (EL_MODES[1],)),)),
           F(p + "lamps", "燈具（IER）", "table", options=lamp_cols, rows=2, show=m),
           F(p + "lpd_rooms", "主要作業空間（IDR）", "table", options=room_cols, rows=2, show=m),
           H(f"{label}：再生能源與其他優惠 β", BETA_TIPS[e], show=m, fold=True),
           F(p + "el_b1", bn[0], default=0.0, show=m), F(p + "el_b2", bn[1], default=0.0, show=m),
           F(p + "el_b4", bn[2], default=0.0, show=m)]
    if rs:
        out += [H("住宿單元照明", "RS45 = (RS45'·Afi' + RS45''·Afi'')／(Afi' + Afi'')",
                  guide="毛坯交屋、住宿單元沒有照明設計資料時勾選：住宿單元 RS45' 以 1.5 分計，上面只填公共空間，最後依面積加權。"),
                F("unit_none", "住宿單元無照明設計資料", "bool", False),
                F("unit_area", "住宿單元樓地板面積 Afi'", unit="m²", optional=True, default=None, show=(("unit_none", (True,)),)),
                F("pub_area", "公共空間居室面積 Afi''", unit="m²", optional=True, default=None, show=(("unit_none", (True,)),))]
    return out


# ------------------------------------------------------------------ 計算
def _n(x, d=0.0):
    return d if x in (None, "") else x


def r2(x):
    """手冊案例將 EEV、EAC、IER、IDR、EL 取至小數第二位後再計分。"""
    return round(x + 1e-12, 2)


def eev_parts(v):
    """多類複合建築：各類 EEV、a 依樓地板面積加權。回傳 (EEV, a, 明細列)。"""
    rows, sa = [], 0.0
    se = sw = 0.0
    for r in v.get("eev_parts") or []:
        a_, ev, evc = _n(r.get("area")), _n(r.get("ev")), _n(r.get("evc"))
        if not a_:
            continue
        if not ev or not evc:
            raise ValueError(f"複合建築「{r.get('bclass')}」：請填 EV 與 EVc")
        w = E.EEV_A[r["bclass"]][E.EV_KINDS.index(r["ev_kind"])]
        se += ev / evc * a_
        sw += w * a_
        sa += a_
        rows.append([r["bclass"], r["ev_kind"], f"{ev:g}", f"{evc:g}", f"{ev / evc:.3f}", f"{w:g}", f"{a_:,.1f}"])
    if not sa:
        raise ValueError("複合建築：請在各類別外殼表填 EV、EVc 與面積")
    return r2(se / sa), sw / sa, rows


def resolve_eev(v, rep, p=""):
    if v[p + "eev_mode"] == EEV_MODES[1]:
        return v[p + "eev"]
    if v[p + "eev_mode"] == EEV_MODES[2]:
        e, a, rows = eev_parts(v)
        rep.table("外殼：各類別 EEV", ["類別", "指標", "EV", "EVc", "EV/EVc", "a", "面積 m²"], rows)
        rep.sec("外殼節能 EEV", [("EEV（面積加權）", f"{e:.2f}", "單棟多類複合建築依樓地板面積加權"),
                                 ("權重係數 a（面積加權）", f"{a:.2f}", "")])
        return e
    ev, evc = v.get(p + "ev"), v.get(p + "evc")
    if not ev or not evc:
        raise ValueError("外殼：請填 EV 與基準值 EVc（或改為直接輸入 EEV）")
    e = r2(ev / evc)
    rep.data["eev15"] = dict(ev=ev, evc=evc)
    rep.sec("外殼節能 EEV", [("EEV = EV／EVc", f"{e:.2f}", f"{ev}／{evc} = {ev / evc:.4f}，取至小數第二位")])
    return e


def resolve_eac(v, rep, ed, p="", label="空調"):
    """回傳 [(子系統, 面積, EAC)]；皆無空調時回傳空串列。"""
    e = _ed(ed)
    vac = v.get(p + "vac", 1.0) or 1.0
    parts = []
    info = rep.data.setdefault("eac15" + p, dict(vac=vac, central=None, indiv=None, rt=None))
    cmode = v[p + "c_mode"]
    if cmode == "直接輸入 EAC":
        parts.append(("中央空調", _n(v.get(p + "c_area")), v[p + "c_eac"]))
    elif cmode == CALC:
        ch = E.chillers(v.get(p + "c_ch"))
        if not ch:
            raise ValueError(f"{label}：請在冰水主機表填至少一列容量、台數與 COP")
        tot = sum(c["rt"] * c["n"] for c in ch)
        if tot <= 50 and v.get(p + "c_small", SMALL_MODES[0]) == SMALL_MODES[0]:
            part = E.eac_small(e, ch, vac)
            head = f"{label}：中央空調（主機總容量 {tot:g} USRT ≦ 50，COP 法）"
        else:
            techs = [(r.get("key"), _n(r.get("r"), 1.0), _n(r.get("alpha"))) for r in v.get(p + "techs") or []]
            h = E.HDC(e, ch, v[p + "hsc_mode"], v[p + "zone"], v[p + "region"], _n(v.get(p + "envload")),
                      _n(v.get(p + "afp")), _n(v.get(p + "afi")), v[p + "hsc"], v[p + "hscc_opt"], v[p + "hscc"],
                      v.get(p + "fans") or [], v.get(p + "pumps") or [], v.get(p + "pf_kw"), v.get(p + "pp_kw"),
                      _n(v.get(p + "pt_kw")), v.get(p + "pf_ratio"), v.get(p + "pp_ratio"), techs, vac)
            part = E.eac_hdc(h)
            head = f"{label}：中央空調（主機總容量 {tot:g} USRT {'> 50' if tot > 50 else '≦ 50，選擇'}，HDC 法）"
        rep.sec(head, part.rows)
        info.update(central=part.vals, rt=tot)
        rep.checks += part.checks
        rep.notes += part.notes
        rep.notes.append(f"{label}：EAC 計算值 {part.eac:.4f}，取至小數第二位 {r2(part.eac):.2f} 計分")
        parts.append(("中央空調", _n(v.get(p + "c_area")), r2(part.eac)))
    imode = v[p + "i_mode"]
    if imode == "直接輸入 EAC":
        parts.append(("個別空調", _n(v.get(p + "i_area")), v[p + "i_eac"]))
    elif imode == I_MODES[1]:
        part = E.eac_indiv(e, _n(v.get(p + "i_area")), v[p + "i_proof"], _n(v.get(p + "i_a1")), _n(v.get(p + "i_a2")), vac)
        if v[p + "i_proof"] and not v.get(p + "i_area"):
            raise ValueError(f"{label}：請填個別空調樓地板面積")
        rep.sec(f"{label}：個別空調", part.rows)
        info["indiv"] = part.vals
        parts.append(("個別空調", _n(v.get(p + "i_area")), r2(part.eac)))
    if len(parts) == 2 and not all(a for _, a, _ in parts):
        raise ValueError(f"{label}：中央與個別空調並存時，請填兩者樓地板面積（依面積加權）")
    for n, _, x in parts:
        rep.checks.append((f"{label} {n} EAC ≦ 0.8", x <= 0.8 + 1e-9, f"EAC {x:.3f}"))
    info["parts"] = parts
    return parts


def weighted(parts, f):
    """依面積加權 f(EAC)；只有一個子系統時直接計算。"""
    if len(parts) == 1:
        return f(parts[0][2])
    a = sum(x[1] for x in parts)
    return sum(f(e) * ar for _, ar, e in parts) / a


def resolve_el(v, rep, ed, p="", label="照明"):
    e = _ed(ed)
    mode = v[p + "el_mode"]
    if mode == EL_MODES[2]:
        rep.notes.append(f"{label}：全部空間免評估，EL = {E.EL_BASE[e]}")
        return E.EL_BASE[e]
    if mode == EL_MODES[1]:
        el = v[p + "el"]
    else:
        b = (v[p + "el_b1"], v[p + "el_b2"], v[p + "el_b4"])
        el, ier, idr, lrows, rrows = E.el_calc(e, v.get(p + "lamps"), v.get(p + "lpd_rooms"), *b)
        h = ["燈具", "ni", "wi", "ri", "Bi", "Ci", "Di", "Σni·wi" + ("·ri" if e == E.ED12 else ""), "Σni·wi·Bi·Ci·Di"]
        if e == E.ED15:
            h, lrows = h[:3] + h[4:], [r[:3] + r[4:] for r in lrows]
        elif e == E.ED19:
            h = h[:3] + h[5:8] + ["Σni·wi·Ci·Di"]
            lrows = [r[:3] + r[5:] for r in lrows]
        rep.table(f"{label}：燈具效率 IER", h, lrows)
        rep.table(f"{label}：主要作業空間 IDR", ["空間", "Aj m²", "LPDc", "照明功率 W", "LPDc·Aj"], rrows)
        ier, idr = r2(ier), r2(idr)
        el = r2(ier * idr * (1 - sum(b)))
        rep.data["el15" + p] = dict(ier=ier, idr=idr, b=b)
        bn = BETA_NAMES[e]
        rep.sec(f"{label}節能 EL", [("IER", f"{ier:.2f}", ""), ("IDR", f"{idr:.2f}", ""),
                                  (f"EL = IER×IDR×(1−{'−'.join(bn)})", f"{el:.2f}",
                                   "、".join(f"{n} = {x:g}" for n, x in zip(bn, b)))])
    rep.checks.append((f"{label} EL ≦ {E.EL_BASE[e]:g}", el <= E.EL_BASE[e] + 1e-9, f"EL {el:.3f}"))
    return el


def _hws(v, rep):
    rep.checks.append(("水平天窗 HWs < HWsc", bool(v.get("hws_ok", True)), "依表2-4.15 檢討" if v.get("hws_ok", True) else "不合格"))


def _finish(rep, items, total_max):
    total = sum(s for _, s, _, _ in items)
    rep.sec("日常節能得分", [(k, f"{s:.2f} / {mx:g}", f) for k, s, mx, f in items]
            + [("日常節能合計 RS4", f"{total:.2f} / {total_max:g}", "")])
    ok = all(c[1] for c in rep.checks)
    rep.summary = [("日常節能得分", f"{total:.2f}"), ("門檻", "合格" if ok else "不合格")]
    rep.outputs["rs"] = total
    rep.data["items"] = items
    return rep


# ------------------------------------------------------------------ BC
def _bc(ed):
    def compute(v):
        e = _ed(ed)
        rep = Report(f"{ed[:4]} EEWH-BC 日常節能")
        eev = resolve_eev(v, rep)
        rep.checks.append(("外殼 EEV ≦ 0.8", eev <= 0.8 + 1e-9, f"EEV {eev:.3f}"))
        _hws(v, rep)
        if v["eev_mode"] == EEV_MODES[2]:
            a, acls = eev_parts(v)[1], "複合建築面積加權"
        else:
            a, acls = E.EEV_A[v["bclass"]][E.EV_KINDS.index(v["ev_kind"])], v["bclass"]
        parts = resolve_eac(v, rep, ed)
        el = resolve_el(v, rep, ed)
        if parts:
            s42 = weighted(parts, E.rs42)
            f42 = "18.6×(0.8−EAC)/0.8 + 1.5" + ("，依空調面積加權" if len(parts) > 1 else "")
        else:
            s42, f42 = 1.5, "無空調，基本分 1.5"
        f43 = "10.5×(0.7−EL)/0.7 + 1.5" if e == E.ED12 else "9.0×(0.8−EL)/0.8 + 1.5"
        items = [("RS41 外殼", E.rs41(eev, a), 14, f"{a:.2f}×(0.8−EEV)/0.8 + 2.0（{acls}）"),
                 ("RS42 空調", s42, 12, f42), ("RS43 照明", E.rs43(e, el), 6, f43)]
        rep.outputs.update({"eev": eev, "el": el, "eac": weighted(parts, lambda x: x) if parts else 0.8})
        return _finish(rep, items, 32)
    return compute


for _ed_name in (ED15, ED12):
    register(_ed_name, "BC 基本型", "日常節能指標",
             eev_fields() + eac_fields(_ed_name) + el_fields(_ed_name),
             "RS41 = a(0.8−EEV)/0.8+2；RS42 = 18.6(0.8−EAC)/0.8+1.5；"
             + ("RS43 = 10.5(0.7−EL)/0.7+1.5" if _ed_name == ED12 else "RS43 = 9(0.8−EL)/0.8+1.5"))(_bc(_ed_name))


# ------------------------------------------------------------------ RS46 固定耗能設備（2015 表2-4.1、2019 表2-4.2）
EQ = {
    "2015": {"Eq1 熱水：電熱水爐 0": 0, "Eq1 熱水：一級能效瓦斯熱水爐 1.5": 1.5, "Eq1 熱水：二級能效瓦斯熱水爐 1.0": 1.0,
             "Eq1 熱水：其他瓦斯熱水爐 0.5": 0.5, "Eq1 熱水：熱泵熱水器 3.0": 3.0,
             "Eq1 熱水：太陽能熱水器（每戶 3.6m² 滿分，U 填面積比例）3.0": 3.0,
             "Eq2 熱水管：無保溫 0": 0, "Eq2 熱水管：保溫 4.1<U<4.7 1.5": 1.5, "Eq2 熱水管：保溫 U≦4.1 2.0": 2.0,
             "Eq3 烹飪：電熱爐 0": 0, "Eq3 烹飪：瓦斯爐 0.5": 0.5, "Eq3 烹飪：IH 爐 1.5": 1.5,
             "Eq4 沐浴：按摩浴缸 0": 0, "Eq4 沐浴：淋浴加浴缸 0.5": 0.5, "Eq4 沐浴：淋浴 1.0": 1.0,
             "Eq5 電梯：一般電梯 0": 0, "Eq5 電梯：能源回收型電梯 2.0": 2.0},
    "2019": {"Eq1 熱水：無蓄熱之瞬間電熱器 0": 0, "Eq1 熱水：一級能效電熱水爐或瓦斯熱水爐 1.5": 1.5,
             "Eq1 熱水：二級能效電熱水爐或瓦斯熱水爐 1.0": 1.0, "Eq1 熱水：熱泵熱水器 3.0": 3.0,
             "Eq1 熱水：太陽能熱水器（每戶 3.6m² 滿分，U 填面積比例）3.0": 3.0,
             "Eq2 熱水管：無保溫 0": 0, "Eq2 熱水管：中央熱源全管路保溫 U<4.1 1.0": 1.0,
             "Eq2 熱水管：端末蓄熱瞬熱一體＋端末管路保溫 U<4.1 3.0": 3.0,
             "Eq3 烹飪：電熱爐 0": 0, "Eq3 烹飪：瓦斯爐 0.5": 0.5, "Eq3 烹飪：IH 爐 1.5": 1.5,
             "Eq4 沐浴：按摩浴缸 0": 0, "Eq4 沐浴：淋浴加浴缸 0.5": 0.5, "Eq4 沐浴：淋浴 1.0": 1.0,
             "Eq5 電梯：一般電梯 0": 0, "Eq5 電梯：能源回收型電梯 2.0": 2.0},
}


def eq_fields(year, key="rs46"):
    return [F("eq_rows", "固定耗能設備（逐項）", "table", rows=0,
              options=[F("item", "設備與得分 Eqi", "choice", options=list(EQ[year])),
                       F("u", "使用率 Ui（0～1）", default=1.0, tip="使用數量／總數量，全採用為 1.0")]),
            F(key, "RS46（未填逐項設備時直接輸入）", default=0.0)]


def eq_score(v, rep, year, key="rs46"):
    """RS46 = Σ(Eqi×Ui)，0～6；未填逐項時用直接輸入值。"""
    rows = [r for r in v.get("eq_rows") or [] if r.get("item") in EQ[year]]
    if not rows:
        return E.clamp(v.get(key) or 0.0, 0, 6)
    tab, tot = [], 0.0
    for r in rows:
        u = _n(r.get("u"), 1.0)
        sc = EQ[year][r["item"]]
        tot += sc * u
        tab.append([r["item"], f"{sc:g}", f"{u:g}", f"{sc * u:.2f}"])
    rep.table("固定耗能設備 RS46", ["設備", "Eqi", "Ui", "Eqi×Ui"], tab + [["合計", "", "", f"{tot:.2f}"]])
    return E.clamp(tot, 0, 6)


# ------------------------------------------------------------------ 2015 RS
@register(ED15, "RS 住宿類", "日常節能指標", eev_fields(rs=True) + eac_fields(ED15) + el_fields(ED15, rs=True)
          + [H("固定耗能設備（熱水、廚房、衛浴、電梯）RS46", "RS46 = Σ(Eqi × Ui)，0～6（表2-4.1）",
               guide="每項設備選一列（熱水 Eq1、熱水管保溫 Eq2、烹飪 Eq3、沐浴 Eq4、節能電梯 Eq5），填使用率；"
                     "同一項有兩種設備時分兩列、使用率依比例。沒填逐項時可直接輸入 RS46。")] + eq_fields("2015"),
          "RS41 = ei(0.8−EEV)/0.8+2；RS42 = 4(3−Uaw)；RS43 = 2(5.5−Uaf)；RS44 = 10(0.8−EAC)/0.8+1.5；RS45 = 9(0.8−EL)/0.8+1.5")
def m15rs(v):
    rep = Report("2015 EEWH-RS 日常節能")
    eev = resolve_eev(v, rep)
    rep.checks.append(("外殼 EEV（Req／SF）≦ 0.8", eev <= 0.8 + 1e-9, f"EEV {eev:.3f}"))
    _hws(v, rep)
    ei = {"其他住宿類 15.0": 15.0, "連棟住宅 10.0": 10.0}.get(v["ei"], v["ei_v"])
    parts = resolve_eac(v, rep, ED15)
    s44 = E.clamp(weighted(parts, lambda x: 10.0 * (0.8 - x) / 0.8 + 1.5), 0, 6) if parts else 1.5
    el = resolve_el(v, rep, ED15)
    s45 = 9.0 * (0.8 - el) / 0.8 + 1.5
    f45 = "9.0×(0.8−EL)/0.8 + 1.5"
    if v["unit_none"]:
        a1, a2 = _n(v.get("unit_area")), _n(v.get("pub_area"))
        if not (a1 and a2):
            raise ValueError("住宿單元無照明資料時，請填住宿單元與公共空間面積")
        s45 = (1.5 * a1 + s45 * a2) / (a1 + a2)
        f45 += f"；住宿單元 1.5 分依面積加權（{a1:g}／{a2:g} m²）"
    items = [("RS41 外殼一 EEV", E.rs41(eev, ei, 8), 8, f"{ei}×(0.8−EEV)/0.8 + 2.0"),
             ("RS42 外殼二 Uaw", E.clamp(4.0 * (3.0 - v["uaw"]), 0, 4), 4, f"4.0×(3.0−{v['uaw']})"),
             ("RS43 外殼三 Uaf", E.clamp(2.0 * (5.5 - v["uaf"]), 0, 4), 4, f"2.0×(5.5−{v['uaf']})"),
             ("RS44 空調", s44, 6, "10.0×(0.8−EAC)/0.8 + 1.5" if parts else "無空調，基本分 1.5"),
             ("RS45 照明", E.clamp(s45, 0, 5), 5, f45),
             ("RS46 固定耗能設備", eq_score(v, rep, "2015"), 6, "Σ(Eqi×Ui)")]
    rep.outputs.update({"eev": eev, "el": el})
    return _finish(rep, items, 33)


# ------------------------------------------------------------------ 2015 GF
F_GF_ENV = [H("外殼節能 Ren1", "Ren1 = a(AWSGc − AWSG)/AWSGc，0～1；a = (0.4Af1 + 2.0Af2 + 2.0Af3)/(Af1+Af2+Af3)",
              guide="從外殼計算書抄 AWSG 與基準 AWSGc；Af1～Af3 為地上層各類空間面積。屋頂 Uar、天窗 HWs、玻璃反射率 Gri 須先合格。"),
            F("central", "中央空調型工廠", "bool", True, tip="配分：中央 Ren1 11、Ren2 17；非中央 17、11；Ren3 7"),
            F("awsg", "AWSG", default=None, optional=True, unit="kWh/m²·yr"), F("awsgc", "AWSGc", default=None, optional=True),
            F("af1", "Af1 密閉型製程廠房、倉儲 m²", default=0.0), F("af2", "Af2 辦公型製程廠房 m²", default=0.0),
            F("af3", "Af3 辦公、餐廳、展示、研發等廠務空間 m²", default=0.0),
            F("env_ok", "屋頂 Uar、天窗 HWs、玻璃 Gri 均合格", "bool", True)]


@register(ED15, "GF 廠房類", "逐項節能評估法", F_GF_ENV + eac_fields(ED15) + el_fields(ED15),
          "Ren1 = a(AWSGc−AWSG)/AWSGc；Ren2 = 1.67−1.67EAC；Ren3 = 2.5(0.8−EL)；配分 中央 11/17/7、非中央 17/11/7")
def m15gf(v):
    rep = Report("2015 EEWH-GF 日常節能（逐項節能評估法）")
    aw, awc = v.get("awsg"), v.get("awsgc")
    if not aw or not awc:
        raise ValueError("外殼：請填 AWSG 與 AWSGc")
    af = v["af1"] + v["af2"] + v["af3"]
    if af <= 0:
        raise ValueError("外殼：請填 Af1～Af3 面積（計算換算係數 a）")
    a = (0.4 * v["af1"] + 2.0 * v["af2"] + 2.0 * v["af3"]) / af
    ren1 = E.clamp(a * (awc - aw) / awc, 0, 1)
    rep.sec("外殼節能 Ren1", [("a = (0.4Af1+2.0Af2+2.0Af3)/ΣAf", f"{a:.3f}", ""),
                           ("AWSG/AWSGc", f"{aw / awc:.3f}", f"{aw}／{awc}"), ("Ren1", f"{ren1:.3f}", "")])
    rep.checks += [("AWSG/AWSGc ≦ 0.8", aw / awc <= 0.8 + 1e-9, f"{aw / awc:.3f}"),
                   ("屋頂 Uar、天窗 HWs、玻璃 Gri 合格", bool(v["env_ok"]), "")]
    parts = resolve_eac(v, rep, ED15)
    eac = weighted(parts, lambda x: x) if parts else 0.8
    if len(parts) > 1:
        rep.notes.append(f"中央、個別空調 EAC 依面積加權 = {eac:.3f}")
    el = resolve_el(v, rep, ED15)
    ren2, ren3 = E.clamp(1.67 - 1.67 * eac, 0, 1), E.clamp(2.5 * (0.8 - el), 0, 1)
    w1, w2 = (11, 17) if v["central"] else (17, 11)
    items = [("Ren1 外殼 × Wen1", ren1 * w1, w1, f"{ren1:.3f}×{w1}"),
             ("Ren2 空調 × Wen2", ren2 * w2, w2, f"(1.67−1.67×{eac:.3f}) = {ren2:.3f}，×{w2}"),
             ("Ren3 照明 × Wen3", ren3 * 7, 7, f"2.5×(0.8−{el:.3f}) = {ren3:.3f}，×7")]
    rep.outputs.update({"eac": eac, "el": el})
    rep.notes.append("綠色交通 Ren5、再生能源 Ren6（各配分 3）不屬日常節能，未計入")
    return _finish(rep, items, 35)


@register(ED15, "GF 廠房類", "能源成本評估法",
          [H("能源成本評估法", guide="中央空調型工廠須先通過 HSC 檢核；由動態模擬取得基準模型與設計模型年能源成本。"),
           F("sec", "基準能源成本 SEC", unit="元/yr", decimals=0), F("dec", "設計能源成本 DEC", unit="元/yr", decimals=0)],
          "Ren4 = 3(SEC−DEC)/SEC，0～1，配分 35")
def m15gf_cost(v):
    if not v["sec"]:
        raise ValueError("請填基準能源成本 SEC")
    ren = I.energy_cost_ren(v["sec"], v["dec"])
    rep = Report("2015 EEWH-GF 日常節能（能源成本評估法）")
    rep.sec("能源成本法", [("節約率 (SEC−DEC)/SEC", fmt((v["sec"] - v["dec"]) / v["sec"] * 100, 2), "%"),
                       ("Ren4 = 3(SEC−DEC)/SEC", fmt(ren, 3), "0～1"), ("得分 Ren4×35", fmt(ren * 35, 2), "")])
    rep.summary = [("日常節能得分", fmt(ren * 35, 2))]
    return rep


# ------------------------------------------------------------------ 2015 RN 性能效益評估法
def rn_grade(rep, rsb, d, afi, scope="全建築改善案"):
    """EEWH 性能效益法分級：β = α1×α2，門檻 = 表列 × β。回傳等級。"""
    from eewh_bers.suite.engine import rn2019 as R
    a1 = E.clamp(1.0 - 0.02 * (rsb - 10.0), 0.5, 1.0)
    a2 = R.alpha2(afi or 0.0)
    g, th = R.grade(d * 100, a1 * a2, scope)
    rep.table("分級評估（β = α1×α2）", ["項目", "值"],
              [["α1 = 1−0.02(RSb−10)，0.5～1", f"{a1:.3f}"], ["α2 = 1−0.000005×AFI，0.5～1", f"{a2:.3f}"],
               ["β", f"{a1 * a2:.3f}"]] + [[f"{k} 門檻", f"{t:.2f} %"] for k, t in th] + [["判定", g]])
    if not afi:
        rep.notes.append("未填 AFI，α2 以 1.0 計")
    rep.data["rn_grade"] = dict(a1=a1, a2=a2, beta=a1 * a2, grade=g, scope=scope)
    return g


def _rn_side(v, rep, p, label):
    eev = resolve_eev(v, rep, p)
    parts = resolve_eac(v, rep, ED15, p, label + "空調")
    el = resolve_el(v, rep, ED15, p, label + "照明")
    a = E.EEV_A[v["bclass"]][E.EV_KINDS.index(v["ev_kind"])]
    s = [E.rs41(eev, a), weighted(parts, E.rs42) if parts else 1.5, E.rs43(E.ED15, el)]
    eac = weighted(parts, lambda e: e) if parts else None             # 評定書表B 的 EAC 設計值（面積加權）
    return eev, el, s, eac


@register(ED15, "RN 舊建築改善類", "EEWH 性能效益評估法（BC）",
          [H("RN 性能效益評估", "ΔRSr = (RSa − RSb)/(RSmax − RSb)",
             guide="改善前、改善後分別依 2015 BC 規定計算日常節能；其他指標（生態、減廢、健康）得分合計另填。"),
           F("rsmax", "RSmax 類別", "choice", options=["BC", "BC(免生物多樣性)"]),
           F("bclass", "建築類別（表2-4.1）", "choice", options=list(E.EEV_A)),
           F("ev_kind", "外殼指標種類", "choice", options=E.EV_KINDS),
           F("other_b", "其他指標得分合計 改善前"), F("other_a", "其他指標得分合計 改善後"),
           F("afi", "總室內樓地板面積 AFI", unit="m²", tip="分級修正 α2 = 1−0.000005×AFI（0.5～1.0）")]
          + eev_fields(p="b_", label="改善前外殼 EEV") + eac_fields(ED15, "b_", "改善前空調") + el_fields(ED15, "b_", "改善前照明")
          + eev_fields(p="a_", label="改善後外殼 EEV") + eac_fields(ED15, "a_", "改善後空調") + el_fields(ED15, "a_", "改善後照明"),
          "ΔRSr = (RSa−RSb)/(RSmax−RSb)；日常節能依 2015 BC")
def m15rn(v):
    rep = Report("2015 EEWH-RN 性能效益評估法（日常節能依 BC）")
    eb, lb, sb, cb = _rn_side(v, rep, "b_", "改善前")
    ea, la, sa, ca = _rn_side(v, rep, "a_", "改善後")
    rep.checks = []          # RN 不設門檻
    rsb, rsa = sum(sb) + v["other_b"], sum(sa) + v["other_a"]
    mx = I.RN_RSMAX[v["rsmax"]]
    d = I.rn_improvement(rsb, rsa, mx)
    rep.sec("日常節能 RS41／RS42／RS43", [("改善前", " / ".join(f"{x:.2f}" for x in sb), f"合計 {sum(sb):.2f}"),
                                       ("改善後", " / ".join(f"{x:.2f}" for x in sa), f"合計 {sum(sa):.2f}")])
    rep.sec("性能效益", [("RSb", fmt(rsb, 2), ""), ("RSa", fmt(rsa, 2), ""), ("RSmax", fmt(mx, 1), v["rsmax"]),
                     ("ΔRSr", fmt(d * 100, 2), "%")])
    g = rn_grade(rep, rsb, d, v.get("afi"))
    rep.summary = [("ΔRSr", f"{d * 100:.2f} %"), ("等級", g)]
    rep.outputs = {"dcrr": d}
    rep.data["rn_perf"] = dict(rsmax=v["rsmax"], mx=mx, afi=v.get("afi") or 0.0, rsb=rsb, rsa=rsa, d=d,
                               b=dict(eev=eb, eac=cb, el=lb, rs=tuple(sb), other=v["other_b"]),
                               a=dict(eev=ea, eac=ca, el=la, rs=tuple(sa), other=v["other_a"]),
                               **rep.data.pop("rn_grade"))
    return rep
