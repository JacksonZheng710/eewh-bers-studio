"""2019 EEWH-RN 舊建築改善類：減碳效益評估法（手冊 2-2、2-3）。"""
from __future__ import annotations

from eewh_bers.suite.engine import rn2019 as RN
from eewh_bers.suite.engine.bers import BETA1
from eewh_bers.suite.methods.core import F, H, Report, register
from eewh_bers.suite.methods.m_old import ED19

SPACE_OPTS = RN.space_opts()
AC_ZONE_OPTS = [RN.SHARED] + [o for o in SPACE_OPTS if RN.code_of(o) in RN.LOAD]
F_RN_C = [
    H("RN 減碳效益：基本資料", guide="改善前後空間分類不同時，以改善後為準。γ 用申請當年能源署公告電力排碳係數。"
                                "耗能空間每種空間分類填一列；空調面積空白時，有空調的分類視為全部有空調。"),
    F("scope", "申請案件類型", "choice", options=list(RN.THRESH)),
    F("gamma", "電力排碳係數 γ", default=BETA1, unit="kgCO2/kWh", decimals=3, tip="預設為目前能源署公告值；公告更新時直接修改，數值存在專案檔"),
    F("afi", "室內總樓地板面積 AFI", unit="m²", decimals=2, optional=True, default=None,
      tip="α2 = 1−0.000005×AFI；空白則用下表面積合計"),
    F("spaces", "耗能空間（BC 2019 附錄2 表3）", "table", rows=1, options=[
        F("code", "空間分類", "choice", options=SPACE_OPTS), F("name", "說明", "text", ""),
        F("area", "面積 AFIij m²"),
        F("ac_area", "空調面積 AFi m²", optional=True, default=None)]),
    H("空調系統改善 C1（式3）",
      guide="一台（或同型一組）設備填一列：選所屬空調分區與設備類別，負載率 Ls／Lf／Lp 與運轉時間 Tac 由軟體查表2.1、2.2。"
            "主機、冷卻塔由多個分區共用時，分區選「全部空調分區」，軟體依空調面積分攤（式3.a～3.d）。"
            "未改善的設備不用填；備載台數不計入功率。計算書另用其他負載率時填在「負載率」欄。"
            "汰除的設備改善後台數填 0。數值欄可直接輸入算式或馬力（例：8+5+39×4、5HP，1 HP = 0.745 kW）。"),
    F("ac", "空調設備", "table", rows=1, options=[
        F("zone", "空調分區", "choice", options=AC_ZONE_OPTS), F("equip", "設備類別", "choice", options=RN.EQUIP_OPTS),
        F("no", "編號／說明", "text", ""),
        F("n_b", "台數 前", "int", 1), F("kw_b", "單台 kW 前"), F("n_a", "台數 後", "int", 1), F("kw_a", "單台 kW 後"),
        F("standby", "備載台數", "int", 0), F("rate", "負載率（空白查表）", optional=True, default=None)]),
    F("rb", "改善前總節能效率 Rb", default=1.0, tip="無特殊節能技術 1.0；個別空調一級 0.8、二級 0.9；中央依 BC 2019 式2-4.13a"),
    F("ra", "改善後總節能效率 Ra", default=1.0),
    H("照明系統改善 C2（式4）", guide="依燈具汰換表，每個空間（或每種燈具）一列；Tl 依空間分類查表2.2。"),
    F("light", "照明汰換", "table", rows=0, options=[
        F("code", "空間分類", "choice", options=SPACE_OPTS), F("no", "燈具／位置", "text", ""),
        F("w_b", "單燈 W 前"), F("n_b", "數量 前", "int", 0), F("w_a", "單燈 W 後"), F("n_a", "數量 後", "int", 0)]),
    H("熱水系統改善 C3（式5）", fold=True),
    F("hw_use", "熱水量計算", "choice", options=["不計"] + list(RN.QH) + ["直接輸入 Qh"]),
    F("hw_n", "戶數／面積／客房／病床", decimals=1, show=(("hw_use", tuple(RN.QH)),)),
    F("qh", "全年熱水量 Qh", unit="m³/yr", show=(("hw_use", ("直接輸入 Qh",)),)),
    F("hw_b", "改善前熱水設備", "choice", options=list(RN.CH)), F("hw_a", "改善後熱水設備", "choice", options=list(RN.CH)),
    F("ir_b", "改善前管路保溫", "choice", options=list(RN.IR)), F("ir_a", "改善後管路保溫", "choice", options=list(RN.IR)),
    H("再生能源與其他措施（表2.6）", fold=True,
      guide="太陽光電填容量 kW 與當地日射量（手冊圖2.4，kWh/m²·day）；其他再生能源填年發電量或年用量。"),
    F("renew", "再生能源", "table", rows=0, options=[
        F("kind", "項目", "choice", options=list(RN.RENEW)), F("qty", "數量"),
        F("sun", "日射量（光電）", optional=True, default=None)]),
    F("other", "其他減碳措施（自行檢附計算書）", "table", rows=0, options=[
        F("name", "措施", "text", ""), F("ck", "減碳量 kgCO2/yr")]),
]


def _spaces(v):
    sp = []
    for r in v.get("spaces") or []:
        if not r.get("area"):
            continue
        code = RN.code_of(r["code"])
        ac = r.get("ac_area")
        sp.append((code, r["area"], (r["area"] if RN.EUI[code][1] > 0 else 0.0) if ac is None else ac))
    return sp


def _c1(v, sp, g, rep):
    zones = {}
    for code, _, ac in sp:
        if ac and code in RN.LOAD:
            zones[code] = zones.get(code, 0.0) + ac
    taf = sum(zones.values())
    rows, det, eb, ea = [], [], 0.0, 0.0
    for r in v.get("ac") or []:
        if not (r.get("kw_b") or r.get("kw_a")):
            continue
        sby = int(r.get("standby") or 0)
        pb = max(int(r.get("n_b") or 0) - sby, 0) * (r.get("kw_b") or 0.0)
        pa = max(int(r.get("n_a") or 0) - sby, 0) * (r.get("kw_a") or 0.0)
        name = r.get("no") or r["equip"]
        if r["zone"] == RN.SHARED:
            if not taf:
                raise ValueError("共用設備依空調面積分攤，請在耗能空間填有空調的空間")
            parts = [(c, a / taf) for c, a in zones.items()]
        else:
            parts = [(RN.code_of(r["zone"]), 1.0)]
        for c, share in parts:
            tac = RN.hours(c)[0]
            table = RN.load_rate(c, r["equip"])
            rate = table if r.get("rate") is None else r["rate"]
            b, a = pb * share * rate * tac, pa * share * rate * tac
            eb += b
            ea += a
            det.append(dict(zone=c, equip=r["equip"], pb=pb * share, pa=pa * share, rate=rate, tac=tac, b=b, a=a))
            rows.append((f"{name}（{c}{'' if share == 1 else f' ×{share:.3f}'}）",
                         f"{pb * share:.2f} → {pa * share:.2f}", f"{rate:.2f}", f"{tac}", f"{b:,.2f} → {a:,.2f}"))
            if abs(rate - table) > 1e-6:
                rep.notes.append(f"{name}：負載率採 {rate:.2f}，表2.1「{r['equip']}」為 {table:.2f}，請確認設備類別")
    if not rows:
        return None
    rb, ra = v["rb"], v["ra"]
    rows.append(("合計 Σbi → Σai", "", "", "", f"{eb:,.2f} → {ea:,.2f}"))
    rows.append(("Eb = Σbi×Rb → Ea = Σai×Ra", "", f"{rb:.2f} / {ra:.2f}", "", f"{eb * rb:,.2f} → {ea * ra:,.2f}"))
    rep.table("空調系統改善 C1", ["設備（分區）", "kW 前 → 後", "負載率", "Tac", "耗電 kWh/yr 前 → 後"], rows)
    rep.data["rn19_ac"] = dict(rows=det, rb=rb, ra=ra, sb=eb, sa=ea)
    return ("空調系統改善 C1", g * (eb * rb - ea * ra), f"γ×(Eb−Ea) = {g}×({eb * rb:,.2f}−{ea * ra:,.2f})")


def _c2(v, g, rep):
    rows, c2 = [], 0.0
    for r in v.get("light") or []:
        lb = (r.get("w_b") or 0) * int(r.get("n_b") or 0) / 1000
        la = (r.get("w_a") or 0) * int(r.get("n_a") or 0) / 1000
        if not (lb or la):
            continue
        code = RN.code_of(r["code"])
        tl = RN.hours(code)[1]
        c = g * (lb - la) * tl
        c2 += c
        rows.append((f"{r.get('no') or code}（{code}）", f"{lb:.3f} → {la:.3f}", f"{tl}", f"{c:,.2f}"))
        rep.data.setdefault("rn19_light", []).append(
            dict(code=code, no=r.get("no") or "", w_b=r.get("w_b") or 0, n_b=int(r.get("n_b") or 0), lb=lb,
                 w_a=r.get("w_a") or 0, n_a=int(r.get("n_a") or 0), la=la, tl=tl, d=(lb - la) * tl))
    if not rows:
        return None
    rep.table("照明系統改善 C2", ["空間／燈具", "Lp kW 前 → 後", "Tl", "減碳 kgCO2/yr"], rows)
    return ("照明系統改善 C2", c2, "γ×Σ(Lpb−Lpa)×Tl")


def _c3(v, rep):
    use = v.get("hw_use")
    if not use or use == "不計":
        return None
    qh = (v.get("qh") or 0.0) if use == "直接輸入 Qh" else RN.QH[use] * (v.get("hw_n") or 0.0)
    if not qh:
        raise ValueError("熱水系統：請填戶數／面積／客房／病床數或 Qh")
    chb, cha, irb, ira = RN.CH[v["hw_b"]], RN.CH[v["hw_a"]], RN.IR[v["ir_b"]], RN.IR[v["ir_a"]]
    rep.data["rn19_hw"] = dict(use=use, n=v.get("hw_n") or 0.0, qh=qh, chb=chb, irb=irb, cha=cha, ira=ira)
    return ("熱水系統改善 C3", qh * (chb * irb - cha * ira), f"Qh {qh:,.1f} m³/yr ×({chb}×{irb} − {cha}×{ira})")


def _renew(v, g):
    out = []
    for r in v.get("renew") or []:
        if not r.get("qty"):
            continue
        k, u, q = r["kind"], RN.RENEW[r["kind"]], r["qty"]
        if u == "kW":
            if not r.get("sun"):
                raise ValueError("太陽光電請填當地每日平均日射量（手冊圖2.4，kWh/m²·day）")
            half = 0.5 if "賣電" in k else 1.0
            kwh = r["sun"] * 0.8 * q * 365 * half
            out.append((k, g * kwh, f"{r['sun']}×0.8×{q}×365{'×0.5' if half < 1 else ''} = {kwh:,.0f} kWh ×γ"))
        elif u is None:
            out.append((k, g * q, f"{q:,.0f} kWh ×γ"))
        else:
            out.append((k, u * q, f"{q:,.1f} × {u}"))
    for r in v.get("other") or []:
        if r.get("ck"):
            out.append((r.get("name") or "其他", r["ck"], "申請單位計算書"))
    return out


@register(ED19, "RN 舊建築改善類", "減碳效益評估法", F_RN_C,
          "ΔCRr = ΣCk / {γ·Σ[AFIij·(EUIaij+EUIlij)]}；門檻 × β(α2·α3)")
def m19rn_carbon(v):
    g = v["gamma"]
    sp = _spaces(v)
    if not sp:
        raise ValueError("請在「耗能空間」填至少一列空間分類與面積")
    rep = Report("2019 EEWH-RN 減碳效益評估法")
    rows, s_afi, s_eui, s_ae = [], 0.0, 0.0, 0.0
    for code, a, _ in sp:
        _, eua, eul, _, eut = RN.EUI[code]
        s_afi += a
        s_eui += a * eut
        s_ae += a * (eua + eul)
        rows.append((code, f"{a:,.2f}", f"{eua}+{eul} = {eua + eul}", f"{a * (eua + eul):,.2f}"))
    rows.append(("合計", f"{s_afi:,.2f}", "", f"{s_ae:,.2f}"))
    rep.table("減碳措施基準值", ["空間", "AFIij m²", "EUIa+EUIl", "AFIij×(EUIa+EUIl)"], rows)
    denom = g * s_ae

    ck = [c for c in (_c1(v, sp, g, rep), _c2(v, g, rep), _c3(v, rep)) if c] + _renew(v, g)
    if not ck:
        raise ValueError("請至少填一項減碳措施（空調、照明、熱水、再生能源或其他）")
    total = sum(c for _, c, _ in ck)
    if denom <= 0:
        raise ValueError("減碳基準 γ×Σ(AFI×EUI) 為 0：請填電力排碳係數 γ 與耗能空間面積")
    dcrr = total / denom * 100
    rep.sec("減碳措施及減碳效益 ΔCRr", [(n, f"{c:,.2f}", f) for n, c, f in ck] + [
        ("ΣCk", f"{total:,.2f}", "kgCO2/yr"),
        ("基準值 γ×Σ[AFIij×(EUIa+EUIl)]", f"{denom:,.2f}", f"{g}×{s_ae:,.2f}"),
        ("ΔCRr", f"{dcrr:.2f} %", "")])

    afi = v.get("afi") or s_afi
    eui = s_eui / s_afi
    a2, a3 = RN.alpha2(afi), RN.alpha3(eui)
    beta = a2 * a3
    got, th = RN.grade(dcrr, beta, v["scope"])
    rep.sec("分級評估（表2.8 × β）", [
        ("α2 = 1−0.000005×AFI", f"{a2:.3f}", f"AFI {afi:,.2f} m²" + ("（未填，用耗能空間合計）" if not v.get("afi") else "")),
        ("α3 = 1−0.002×(EUI−100)", f"{a3:.3f}", f"EUI = Σ(EUIij·AFIij)/ΣAFIij = {eui:.1f}"),
        ("β = α2×α3", f"{beta:.3f}", v["scope"])] + [(n, f"≥ {t:.2f} %", "") for n, t in th] + [
        ("評估等級", got, f"ΔCRr {dcrr:.2f} %")])
    rep.summary = [("ΔCRr", f"{dcrr:.2f} %"), ("β", f"{beta:.3f}"), ("等級", got)]
    rep.outputs = {"dcrr": dcrr}
    rep.data["rn19"] = dict(gamma=g, spaces=[(code, a, *RN.EUI[code][1:3], RN.EUI[code][4]) for code, a, _ in sp],
                            s_afi=s_afi, s_ae=s_ae, s_eui=s_eui, ck=ck, total=total, denom=denom, dcrr=dcrr, afi=afi,
                            eui=eui, a2=a2, a3=a3, beta=beta, grade=got, th=th, scope=v["scope"],
                            ac=rep.data.pop("rn19_ac", None), light=rep.data.pop("rn19_light", []),
                            hw=rep.data.pop("rn19_hw", None))
    return rep
