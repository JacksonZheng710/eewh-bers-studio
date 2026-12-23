"""BERSe 共用欄位：雙月電費單、免評估分區明細（2024、2022 共用）。"""
from __future__ import annotations

from eewh_bers.suite.engine import bills as BL
from eewh_bers.suite.methods.core import F, H, fmt

PERIODS = ["1~2月", "3~4月", "5~6月", "7~8月", "9~10月", "11~12月"]

F_BILLS = [
    H("電費單（兩年雙月用電）", fold=True,
      guide="照電費單填最近連續兩年、每期（兩個月）的天數與用電度數；填了就自動檢驗信賴度（各期 <50%、全年 <20%），"
            "並以兩年平均作為 TE（上面的 TE 可留 0）。"),
    F("bill_y1", "前一年（民國）", "text", ""), F("bill_y2", "後一年（民國）", "text", ""),
    F("bills", "雙月電費單", "table", options=[
        F("period", "月份", "text", ""), F("days", "日數", "int", 0),
        F("kwh1", "前一年用電 kWh", decimals=0), F("kwh2", "後一年用電 kWh", decimals=0)], rows=6),
]

F_EXEMPT = [
    H("免評估分區明細", fold=True,
      guide="停車場、機房等每一區填一列（面積、年耗電量）；填了就以明細合計取代上面的免評估面積與 EN。"),
    F("exempt", "免評估分區", "table", options=[
        F("name", "分區名稱", "text", ""), F("area", "面積 Afk m²", decimals=2),
        F("enk", "年耗電量 Enk kWh/yr", decimals=0), F("basis", "Enk 計算方式", "text", "")], rows=1),
]

F_EXEMPT_N = [
    H("免評估分區明細", fold=True,
      guide="停車場、機房、倉庫等每一區填一列；填了就以明細合計取代上面的免評估面積，評定書也列出各區。"),
    F("exempt", "免評估分區", "table", options=[
        F("name", "分區名稱", "text", ""), F("area", "面積 Afk m²", decimals=2)], rows=1),
]


def exempt_areas(v, key="exempt_areas"):
    """新建建築：免評估分區明細合計取代 ΣAfk；回傳 [Exempt]。"""
    ex = BL.exempt_list(v.get("exempt"))
    if ex:
        v[key] = sum(e.area for e in ex)
    return ex


def default_bills(v):
    """月份欄空白時補上 1~2 月…；回傳 BillCheck 或 None。"""
    rows = [dict(r) for r in v.get("bills") or []]
    for k, r in enumerate(rows):
        if not str(r.get("period") or "").strip() and k < len(PERIODS):
            r["period"] = PERIODS[k]
    return BL.bill_check(rows, v.get("bill_y1"), v.get("bill_y2"))


def apply(v, rep, area_key, te_key="te", en_key="en"):
    """電費單、免評估明細覆蓋 v 的 TE、EN、免評估面積；結果寫進 rep（檢核、資料）。回傳 (BillCheck, [Exempt])."""
    bc = default_bills(v)
    ex = BL.exempt_list(v.get("exempt"))
    if bc:
        if v.get(te_key) and abs(v[te_key] - bc.te) > 1:
            rep.notes.append(f"已填電費單：TE 改以兩年平均 {fmt(bc.te, 0)} kWh/yr 計算（原輸入 {fmt(v[te_key], 0)}）")
        v[te_key] = bc.te
        rep.checks.append((f"各期日平均用電最大變動率 {fmt(bc.var_max * 100, 1)}% < 50%", bc.ok_month,
                           "以 C、E 較大者為分母（評定書表頭）"))
        rep.checks.append((f"全年日平均用電變動率 {fmt(bc.var_year * 100, 1)}% < 20%", bc.ok_year, ""))
        vm = max(r.var_manual for r in bc.rows)
        if (vm < BL.MONTH_LIMIT) != bc.ok_month:
            rep.notes.append(f"依手冊 p.53（以前一年為分母）最大變動率為 {fmt(vm * 100, 1)}%，判定結果不同，請向評定單位確認")
        rep.table("電費單信賴度檢驗", ["月份", "日數", f"{bc.y1 or '前一年'} kWh", f"{bc.y2 or '後一年'} kWh", "變動率 %"],
                  [(r.period, fmt(r.days, 0), fmt(r.b, 0), fmt(r.d, 0), fmt(r.var * 100, 1)) for r in bc.rows])
    if ex:
        v[area_key] = sum(e.area for e in ex)
        v[en_key] = sum(e.enk for e in ex)
    return bc, ex
