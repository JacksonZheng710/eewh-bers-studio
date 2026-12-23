"""BERSe（電費單法）評定書：以台灣建築中心官方製作格式填值。

2024 年版：13-17 綠建築標章評定申請書製作格式(2024年BERSe版)，官方檔 BERSe2024.docx。
2022 年版：13-10 綠建築標章評定申請書製作格式(2022年BERSe版)，官方檔 BERSe2022.docx（分區制，EUImin～EUImax）。
兩年版前段表單（封面～評定意見回覆表）相同；評定報告總表與計算書不同。
表格序號以官方檔為準。
"""
from __future__ import annotations

import re

from docx.oxml.ns import qn

from eewh_bers.suite.data import bers2024 as D
from eewh_bers.suite.engine import bers2022 as B22
from eewh_bers.suite.gui import docs as DS
from eewh_bers.suite.gui import official as O
from eewh_bers.suite.gui.off_eberse import _grade_ticks, _is_sect, after, drop_section, drop_toc_line, tidy_breaks
from eewh_bers.suite.gui.official import (cell, cells, ensure_rows, fill_place, manual, put, replace, replace_re, rows, text, tick,
                               tick_cell)

GRADES = ["1+", "1", "2", "3", "4", "5", "6", "7"]
GREEN = ("綠建築標章", "候選綠建築證書")


def n(x, d=2):
    return DS.num(x, d)


def _g(info, k):
    return (info.get(k) or "").strip()


def pct(x):
    return f"{x * 100:.1f}"


class X:
    """評定書要填的值（由方法的 rep.data 與專案資料整理）。"""

    def __init__(self, rep, info, key):
        self.key, self.y22 = key, key == "BERSe2022"
        d = rep.data["berse22" if self.y22 else "berse"]
        self.d, self.v, self.r, self.info = d, d["v"], d["r"], info
        self.bills, self.exempt = d.get("bills"), d.get("exempt") or []
        r = self.r
        if self.y22:
            s = r.scale
            g, mn, mx = s["EUIg"], s["EUImin"], s["EUImax"]
            self.thr = [g - (g - mn) * k / 50 for k in (40, 30, 20, 10, 0)] + [g + (mx - g) * k / 50 for k in (10, 30, 30)]
        else:
            s = r.scale
            d1, d2 = s.euig - s.euin, s.euimax - s.euig
            self.thr = [s.euin, s.euin + d1 / 4, s.euin + d1 / 2, s.euin + d1 * 3 / 4, s.euig,
                        s.euig + d2 / 5, s.euig + d2 * 3 / 5, s.euig + d2 * 3 / 5]
        self.grade = r.grade
        self.green_grade = B22.eb2022_label(r.grade)

    def i(self, k):
        return _g(self.info, k) or manual()

    @property
    def cat(self):
        return _g(self.info, "申請評定類別") or ("綠建築標章" if self.y22 else "建築能效標示")

    @property
    def green(self):
        return self.cat in GREEN

    @property
    def label(self):                   # 能效項目：建築能效標示（否則候選建築能效證書）
        return self.cat != "候選建築能效證書"

    @property
    def name(self):
        return self.i("案名")

    @property
    def case(self):
        return _g(self.info, "案件類別") or "新案"

    @property
    def score(self):
        return self.r.score

    @property
    def af(self):
        """總樓地板面積：專案資料優先，否則 AFe + 免評估面積。"""
        a = self.v.get("af") if not self.y22 else self.r.afe + (self.v.get("exempt_area") or 0)
        return _g(self.info, "總樓地板面積") or n(a, 2)


# ------------------------------------------------------------------ 前段表單（兩年版相同）
def _cover(f, x):
    replace(f.para("○○○新建工程"), "○○○新建工程", x.name, 1)
    t = f.tables[0]
    tick_cell(cell(t, 0, 1), x.green and x.cat == "綠建築標章")
    tick_cell(cell(t, 0, 3), x.cat == "候選綠建築證書")
    if not x.green:
        tick_cell(cell(t, 1, 1), x.label)
        tick_cell(cell(t, 1, 3), not x.label)
    put(cell(t, 3, 1), x.i("申請人"))
    put(cell(t, 7, 1), "")                                # 評定書編號：評定單位提供
    put(cell(t, 8, 0), DS.roc_date(_g(x.info, "評定日期")))


def _content(f, x):
    t = f.tables[1]
    i, g = x.i, lambda k: _g(x.info, k)  # noqa: E731
    put(cell(t, 0, 2), i("申請人")); put(cell(t, 0, 4), i("統一編號"))
    put(cell(t, 1, 2), i("負責人")); put(cell(t, 1, 4), i("申請人電話"))
    put(cell(t, 2, 2), i("申請人住址")); put(cell(t, 3, 2), i("通訊處"))
    put(cell(t, 4, 2), i("建築師／技師")); put(cell(t, 4, 4), i("開業證書字號"))
    put(cell(t, 5, 2), i("事務所名稱")); put(cell(t, 5, 4), i("事務所電話"))
    put(cell(t, 6, 2), i("事務所住址"))
    put(cell(t, 7, 2), x.name)
    for r_, k in ((8, "所屬行政區"), (9, "地號"), (10, "地址"), (11, "地址"), (12, "建築物概要"), (13, "建築執照字號")):
        put(cell(t, r_, 2), i(k))
    put(cell(t, 14, 2), i("土地使用分區"))
    cls = g("建築物類別")
    tick(cell(t, 14, 4), "公有", "公有" in cls)
    tick(cell(t, 14, 5), "民間", "民間" in cls)
    replace(cell(t, 14, 4), "_", "")
    put(cell(t, 15, 2), i("基地面積"))
    tick(cell(t, 15, 5), "全區檢討")
    put(cell(t, 16, 2), "")
    put(cell(t, 19, 3), x.af)
    part = "局部" in g("申請範圍")
    tick(cell(t, 22, 2), "全建築評估", not part)
    tick(cell(t, 22, 4), "局部空間評估", part)
    law = g("受法規要求")
    put(cell(t, 23, 2), law or manual())
    tick(rows(t)[24], "綠建築標章", x.cat == "綠建築標章")
    tick(rows(t)[24], "候選綠建築證書", x.cat == "候選綠建築證書")
    tick(rows(t)[25], x.case[:2])
    if x.green:
        tick(rows(t)[26], "綠建築評估手冊")
        tick(rows(t)[27], x.green_grade)
    tick(rows(t)[28], "")                                 # 能效手冊版本（2022 版官方已勾）
    tick(rows(t)[29], "BERSe")
    _grade_ticks(t, 30, x.grade)
    for r_ in (24, 25, 30, 31, 32):
        replace(rows(t)[r_], "_", "")


def _apply(f, x):
    t = f.table_after("申請評定類別")
    for k, lab in enumerate(("綠建築標章", "候選綠建築證書", "建築能效標示", "候選建築能效證書")):
        on = x.cat == lab if x.green else (k == 2 and x.label or k == 3 and not x.label)
        tick_cell(cell(t, k, 1), on)
    t = f.table_with("案件編號")
    put(cell(t, 1, 1), x.name)
    put(cell(t, 2, 1), x.i("申請人"))
    put(cell(t, 3, 1), x.i("聯絡人")); put(cell(t, 3, 3), x.i("事務所電話")); put(cell(t, 3, 5), x.i("傳真"))
    put(cell(t, 4, 1), x.i("事務所住址"))
    put(cell(t, 5, 1), x.i("E-mail"))
    after(f.para("申請人："), "申請人：", x.i("申請人"))


def _grade_table(t, x):
    """評定報告總表後的等級表：能效等級、綠建築等級。"""
    _grade_ticks(t, 0, x.grade)
    if x.green:
        tick(rows(t)[3], x.green_grade)


def _d1(t, x):
    for k in range(8):
        cs = cells(rows(t)[1 + k])
        tick_cell(cs[0], x.grade == GRADES[k])
        val = f"{x.thr[k] + 1e-9:.1f}"
        if not replace_re(cs[-1], r"(?<==)\s*(0\.00|[○_＿]+)\s*$", val, 1):
            after(cs[-1], "=", val, text(cs[-1]).count("=") - 1)


def _contacts(f, x):
    t = f.table_with("E-mail信箱")
    put(cell(t, 0, 1), x.name)
    for r_, k in ((1, "申請人"), (2, "統一編號"), (3, "負責人"), (4, "承辦人"), (5, "申請人住址"), (6, "通訊處"),
                  (7, "申請人電話"), (8, "申請人傳真"), (9, "申請人E-mail")):
        put(cells(rows(t)[r_])[-1], x.i(k))


def _change(f, x):
    """變更差異概要說明表：本次設計值由計算結果帶入，原設計值人工填寫。"""
    t = f.table_with("變更差異說明")
    replace(rows(t)[0], "○○○既有建築", "")
    after(rows(t)[0], "一、建築名稱：", x.name)
    replace(rows(t)[1], "_", "")
    after(rows(t)[1], "建物概要：", x.i("建築物概要"))
    tick_cell(cell(t, 4, 0))
    c_old, c_new = (2, 3) if x.y22 else (3, 4)
    fill_place(cell(t, 4, c_old), manual())                 # 原設計值：依原證書
    fill_place(cell(t, 4, c_new), n(x.score, 1))


def _forms(f, x):
    """切結書、授權書、回覆表。"""
    body = f.body
    replace(body, "《申請單位名稱》", x.i("申請人"))
    replace(body, "《設計單位名稱》", x.i("事務所名稱"))
    law = _g(x.info, "受法規要求")
    for t in f.tables:
        for tr in rows(t):
            cs = cells(tr)
            labels = [text(c).strip() for c in cs]
            if labels and labels[0] == "案件名稱" and len(cs) == 2:
                put(cs[1], x.name)
            elif "建照號碼" in labels and "使照號碼" in labels:
                put(cs[labels.index("建照號碼") + 1], x.i("建築執照字號"))
                put(cs[labels.index("使照號碼") + 1], x.i("使用執照字號"))
            elif labels and labels[0] == "受法規要求申請綠建築":
                yes = law.startswith(("是", "有"))
                tick_cell(cs[1], yes)
                tick_cell(cs[3], law.startswith(("否", "無")))
                replace(cs[2], "_", manual("法規名稱") if yes or not law else "")
    t = f.table_with("本人切結本申請建築能效標示")
    ps = [p for p in cell(t, 3, 0).iter(qn("w:p")) if "□" in text(p)]
    tick(ps[0] if (x.label or len(ps) == 1) else ps[1], "")
    t = f.table_with("修正辦理情形")
    after(rows(t)[0], "一、建築名稱：", x.name)


# ------------------------------------------------------------------ 共用：電費單、免評估、閒置
def _bill_text(scope, x):
    """「最大月電量變動率=_%」「年變動率=_%」兩處。"""
    b = x.bills
    replace_re(scope, r"(?<=最大月電量變動率=)\s*_+\s*", pct(b.var_max) if b else manual(), 1)
    replace_re(scope, r"(?<=年變動率=)\s*_+\s*", pct(b.var_year) if b else manual(), 1)


def _bill_ticks(paras, x):
    b = x.bills
    if not b:
        return
    for p, ok in zip(paras, (b.ok_month, b.ok_year)):
        tick(p, "合格" if ok else "不合格")


def _bills(t, x):
    """雙月電費單表（官方 6 期，列數依實際期數）。"""
    b = x.bills
    trs = rows(t)
    for c, y in zip(cells(trs[1])[1:3], (b.y1, b.y2) if b else ("", "")):
        replace(c, "○○○", y or manual("○○○"), 1)
    if not b:
        return
    data = ensure_rows(t, 3, 6, len(b.rows))
    for tr, r in zip(data, b.rows):
        for c, val in zip(cells(tr), (r.period or manual(), n(r.days, 0), n(r.b, 0), n(r.c, 1), n(r.d, 0), n(r.e, 1),
                                      pct(r.var) + "%")):
            put(c, val)
    trs = rows(t)
    tot, avg = trs[3 + len(data)], trs[4 + len(data)]
    for c, val in zip(cells(tot)[1:], (n(b.tot_b, 0), n(b.c_year, 1), n(b.tot_d, 0), n(b.e_year, 1),
                                       "最大 " + pct(b.var_max) + "%")):
        put(c, val)
    put(cells(avg)[1], n(b.te, 0))
    put(cells(avg)[2], "年 " + pct(b.var_year) + "%")


def _exempt_rows(t, x, first, count, cols):
    """免評估分區明細；cols 依序：名稱、面積、（計算式）、（耗電）。"""
    ex = x.exempt
    if not ex:
        return 0
    data = ensure_rows(t, first, count, len(ex))
    for tr, e in zip(data, ex):
        vals = {"name": e.name, "area": n(e.area, 2), "basis": e.basis or "-", "enk": n(e.enk, 0),
                "basis_enk": f"{e.basis} = {n(e.enk, 0)}" if e.basis else n(e.enk, 0)}
        for c, k in zip(cells(tr), cols):
            put(c, vals[k])
    return len(data) - count


def _idle(scopes, x):
    """閒置空間檢驗兩題（段落或儲存格）。"""
    for p, a in zip(scopes, (x.v.get("idle_area") or 0, x.v.get("mixed_area") or 0)):
        tick(p, "有" if a else "無")
        replace_re(p, r"_{3,}", n(a, 2) if a else "-", 1)


def _ac_type(scope, x):
    tick(scope, "間歇空調" if x.v.get("intermittent") else "全年空調")


def _drop_from(f, start, stop_contains):
    """刪除 start 段落起、到含 stop_contains 的段落（不含）或分節為止。"""
    els = list(f.body)
    i = els.index(start)
    j = i + 1
    while j < len(els):
        el = els[j]
        if _is_sect(el) or el.tag == qn("w:sectPr"):
            break
        if el.tag == qn("w:p") and any(s in text(el) for s in stop_contains):
            break
        j += 1
    for y in els[i:j]:
        f.body.remove(y)


def _nzb_green(f, x, te, tge_cell):
    """淨零建築頁一律刪除（官方註明無申請者刪掉）；綠建築等級頁：沒申請綠建築就刪掉。"""
    _drop_from(f, f.para("淨零建築NZB 評估"), ("綠建築等級判定(",))
    if x.green:
        if x.grade in B22.EB2022_LABEL:
            fill_place(cell(tge_cell, 0, 1), x.green_grade.rstrip("級"))    # 「○等級」→「黃金等級」
        else:
            put(cell(tge_cell, 0, 1), "未達合格級（能效第 5 級以下）")
        replace(f.para("綠建築等級判定("), "(無申請者免填並刪掉此項目)", "")
    else:
        _drop_from(f, f.para("綠建築等級判定("), ("檢附申請案", "用電資料"))
        for p in [p for p in f.body if p.tag == qn("w:p") and re.fullmatch(r"綠建築等級判定\s*\d+-\d+", text(p).strip())]:
            f.body.remove(p)


# ------------------------------------------------------------------ 2024：評定報告總表、計算書
def _et(x):
    from eewh_bers.suite.methods.m_bers import _elevators
    es = _elevators(x.v)
    w = sum(e.count * e.eel for e in es)
    return n(sum(e.count * e.eel * e.et for e in es) / w, 2) if w else "-"


def _report24(f, x):
    t = f.tables[4]
    v, r = x.v, x.r
    b = r.base
    cat = D.CATEGORIES.get(b.code, {}).get("name", "")
    for k, val in ((1, x.name), (2, x.i("地址")), (3, x.i("建築物概要"))):
        put(cell(t, k, 1), val)
    put(cell(t, 4, 1), x.af); put(cell(t, 4, 4), n(r.afe, 2))
    put(cell(t, 5, 1), f"{b.code} {cat}".strip()); put(cell(t, 5, 4), n(b.aeui, 2))
    put(cell(t, 6, 1), n(b.leui, 2)); put(cell(t, 6, 4), n(b.eeui, 2))
    put(cell(t, 7, 1), _et(x)); put(cell(t, 7, 4), n(b.ur, 2))
    _ac_type(rows(t)[8], x)
    _idle(list(cell(t, 10, 0).iter(qn("w:p"))), x)
    _bill_text(cell(t, 12, 0), x)
    _bill_ticks(list(cell(t, 12, 1).iter(qn("w:p"))), x)
    sc = r.scale
    for r_, val in ((14, n(v["exempt_areas"], 2)), (15, n(v["en"] * b.ur, 0)), (17, n(sc.euin, 2)), (18, n(sc.euig, 2)),
                    (19, n(sc.euimax, 2))):
        fill_place(cell(t, r_, 2), val)
    for r_, val in ((21, n(v["te"], 0)), (22, n(v["en"], 0)), (23, n(x.d["ees"], 0)), (24, n(x.d["ep"], 0)),
                    (25, n(r.teui, 2)), (26, n(r.eui_star, 2)), (27, n(r.cei_star, 2)), (29, n(r.score, 1))):
        fill_place(cell(t, r_, 1), val)
    _grade_table(f.tables[5], x)


def _calc24(f, x):
    T = f.tables
    v, r = x.v, x.r
    b = r.base
    t = T[14]
    fill_place(cell(t, 0, 1), x.name)
    fill_place(cell(t, 1, 1), x.i("地址"))
    part = "局部" in _g(x.info, "申請範圍")
    tick(rows(t)[2], "全建築評估", not part)
    tick(rows(t)[2], "局部空間評估", part)
    fill_place(cell(t, 3, 1), x.af); fill_place(cell(t, 3, 3), n(r.afe, 2))
    fill_place(cell(t, 4, 1), str(int(v.get("floors_above") or 1))); fill_place(cell(t, 4, 3), manual("○"))
    fill_place(cell(t, 5, 1), f"{b.code} {D.CATEGORIES.get(b.code, {}).get('name', '')}".strip())
    fill_place(cell(t, 5, 3), n(b.aeui, 2))
    fill_place(cell(t, 6, 1), n(b.leui, 2)); fill_place(cell(t, 6, 3), n(b.eeui, 2))
    fill_place(cell(t, 7, 1), _et(x)); fill_place(cell(t, 7, 3), n(b.ur, 2))
    _ac_type(rows(t)[8], x)
    ps = [p for p in f.body if p.tag == qn("w:p") and text(p).startswith("□無，□有")]
    _idle(ps, x)
    _bill_text(T[15], x)
    _bill_ticks([cell(T[15], 0, 1), cell(T[15], 1, 1)], x)
    _bills(T[16], x)
    t = T[17]
    extra = _exempt_rows(t, x, 1, 1, ("name", "area", "basis_enk"))
    fill_place(cell(t, 2 + extra, 2), n(v["exempt_areas"], 2))
    fill_place(cell(t, 3 + extra, 2), n(v["en"], 0))
    sc = r.scale
    for k, val in enumerate((sc.euin, sc.euig, sc.euimax)):
        fill_place(cell(T[18], k, 2), n(val, 2))
    for k, val in enumerate((n(v["en"], 0), n(x.d["ees"], 0), n(x.d["ep"], 0), n(r.teui, 2), n(r.eui_star, 2),
                             n(r.cei_star, 2), n(r.score, 1))):
        fill_place(cell(T[19], k, 2), val)
    fill_place(cell(T[21], 0, 1), x.grade)
    return v["te"], T[23]


# ------------------------------------------------------------------ 2022：評估資料總表、計算書
def _z22(x):
    zs, ur = x.d["zones"], x.d["ur"]
    w = lambda a: B22._w(zs, a)  # noqa: E731
    afe = sum(z.area for z in zs)
    sums = dict(afe=afe, amin=w("aeui_min"), am=w("aeui_m"), amax=w("aeui_max"), lmin=w("leui_min"), lm=w("leui_m"),
                lmax=w("leui_max"), e=w("eeui"))
    ea = ur * sum(z.aeui_m * z.sor * z.area for z in zs)
    el = ur * sum(z.leui_m * z.sor * z.area for z in zs)
    ee = ur * sum(z.eeui * z.sor * z.area for z in zs)
    return zs, ur, sums, (ea, el, ee, ea + el + ee)


def _report22(f, x):
    t = f.tables[4]
    v, r = x.v, x.r
    zs, ur, s, (ea, el, ee, et) = _z22(x)
    sc = r.scale
    for k, val in ((1, x.name), (2, x.i("地址")), (3, x.i("建築物概要"))):
        put(cell(t, k, 1), val)
    put(cell(t, 4, 1), x.af); fill_place(cell(t, 4, 3), n(ur, 2))
    fill_place(cell(t, 5, 1), n(v["beta1"], 3)); fill_place(cell(t, 5, 3), manual())
    _bill_text(cell(t, 6, 0), x)
    _bill_ticks([p for p in cell(t, 6, 1).iter(qn("w:p")) if "□" in text(p)], x)
    vals = {8: n(v["exempt_area"], 2), 9: n(v["en"], 0), 11: n(s["afe"], 2), 12: n(s["amin"], 2), 13: n(s["am"], 2),
            14: n(s["amax"], 2), 15: n(s["lmin"], 2), 16: n(s["lm"], 2), 17: n(s["lmax"], 2), 18: n(s["e"], 2),
            20: n(ea, 0), 21: n(el, 0), 22: n(ee, 0), 32: "-",
            34: n(sc["EUImin"], 2), 35: n(sc["EUIg"], 2), 36: n(sc["EUIm"], 2), 37: n(sc["EUImax"], 2),
            39: n(r.eui_star, 2), 40: n(r.cei_star, 2), 41: n(r.score, 1)}
    for r_, val in vals.items():
        fill_place(cell(t, r_, 2), val)
    d_eui = r.eui_star - sc["EUIm"]
    for r_, val in ((23, n(et, 0)), (25, n(v["te"], 0)), (26, n(v["et"], 0)), (27, n(v["ep"], 0)), (28, n(v["eh"], 0)),
                    (29, n(v["ee"], 0)), (30, n(r.teui, 2)), (31, n(sc["EUI_main"], 2)), (38, n(d_eui, 2))):
        fill_place(cell(t, r_, 1), val)
    _grade_table(f.tables[5], x)


def _calc22(f, x):
    T = f.tables
    v, r = x.v, x.r
    zs, ur, s, (ea, el, ee, et) = _z22(x)
    sc = r.scale
    t = T[14]
    for k, val in ((1, x.name), (2, x.i("地址")), (3, x.i("建築物概要"))):
        put(cell(t, k, 1), val)
    put(cell(t, 4, 1), x.af); put(cell(t, 4, 3), n(ur, 2))
    put(cell(t, 5, 1), n(r.afe, 2)); put(cell(t, 5, 3), manual())
    put(cell(t, 6, 1), n(v["te"], 0)); put(cell(t, 6, 3), n(v["beta1"], 3))
    for p in [p for p in f.body if p.tag == qn("w:p") and "變動率=" in text(p)]:
        _bill_text(p, x)
    _bills(T[15], x)
    t = T[16]
    extra = _exempt_rows(t, x, 2, 5, ("name", "area", "basis", "enk"))
    fill_place(cell(t, 7 + extra, 2), n(v["exempt_area"], 2))
    fill_place(cell(t, 8 + extra, 2), n(v["en"], 0))
    t = T[17]
    data = ensure_rows(t, 2, 5, len(zs))
    for tr, z in zip(data, zs):
        for c, val in zip(cells(tr), (z.name, n(z.area, 2), n(z.aeui_m, 2), n(z.leui_m, 2), n(z.eeui, 2), n(z.sor, 2),
                                      n(ur * (z.aeui_m + z.leui_m + z.eeui) * z.sor * z.area, 0))):
            put(c, val)
    k0 = 2 + len(data)
    for k, key in enumerate(("afe", "amin", "am", "amax", "lmin", "lm", "lmax")):
        fill_place(cell(t, k0 + k, 2), n(s[key], 2))
    for k, val in enumerate((ea, el, ee)):
        fill_place(cell(T[18], 1 + k, 2), n(val, 0))
    fill_place(cell(T[18], 4, 1), n(et, 0))
    for k, val in enumerate((v["te"], v["et"], v["ep"], v["eh"], v["ee"])):
        fill_place(cell(T[19], 1 + k, 1), n(val, 0))
    fill_place(cell(T[19], 6, 1), n(r.teui, 2))
    fill_place(cell(T[19], 7, 1), n(sc["EUI_main"], 2))
    t = T[20]
    for k, key in enumerate(("EUImin", "EUIg", "EUIm", "EUImax")):
        fill_place(cell(t, k, 2), n(sc[key], 2))
    fill_place(cell(t, 4, 1), n(r.eui_star - sc["EUIm"], 2))
    for k, val in ((5, r.eui_star), (6, r.cei_star)):
        fill_place(cell(t, k, 2), n(val, 2))
    fill_place(cell(t, 7, 2), n(r.score, 1))
    fill_place(cell(T[22], 0, 1), x.grade)
    return v["te"], T[24]


# ------------------------------------------------------------------ 選用頁
def _optional(f, x):
    """新案：刪變更差異表與原證書影本；變更／延續：目錄這兩行取消官方檔的刪除線。"""
    if x.case.startswith("新案"):
        drop_section(f, f.heading("變更差異概要說明表"))
        drop_section(f, f.heading("原證書影本"))
        drop_toc_line(f, "變更差異概要說明表")
        drop_toc_line(f, "原建築能效證書影本")
        return
    for p in [p for p in f.body if p.tag == qn("w:p") and "…" in text(p)
              and ("變更差異概要說明表" in text(p) or "原建築能效證書影本" in text(p))]:
        for e in list(p.iter(qn("w:strike"), qn("w:dstrike"))):
            e.getparent().remove(e)


def _dup_tail(f):
    """2022 官方檔最後的分節段落多一行「用電資料」（與上方清單重複），後面還有一個空白分節（會多一張空白頁）：
    刪掉重複段落與空白分節，計算書分節的版面設定改為文件最後分節。"""
    els = list(f.body)
    sects = [p for p in els if _is_sect(p)]
    if not sects:
        return
    p = sects[-1]
    s_ = text(p).strip()
    prev = [q for q in els[:els.index(p)] if q.tag == qn("w:p") and text(q).strip()]
    if not s_ or s_ not in [text(q).strip() for q in prev[-8:]]:
        return
    tail = els[els.index(p) + 1:]
    if not all(e.tag == qn("w:sectPr") or (e.tag == qn("w:p") and not text(e).strip()) or
               e.tag in (qn("w:bookmarkStart"), qn("w:bookmarkEnd")) for e in tail):
        return
    sp = p.find(qn("w:pPr")).find(qn("w:sectPr"))
    body_sp = f.body.find(qn("w:sectPr"))
    for e in tail:
        if e.tag == qn("w:p"):
            f.body.remove(e)
    f.body.remove(p)
    body_sp.addprevious(sp)
    f.body.remove(body_sp)


# ------------------------------------------------------------------ 主程式
def build(path, m, v, rep, info, key="BERSe2024"):
    f = O.Form(key)
    x = X(rep, info, key)
    _cover(f, x)
    _content(f, x)
    _apply(f, x)
    if x.y22:
        _report22(f, x)
        te, gcell = _calc22(f, x)
    else:
        _report24(f, x)
        te, gcell = _calc24(f, x)
    for t in [t for t in f.tables if "等級標示" in text(rows(t)[0])]:      # D-1（前段＋計算書）
        _d1(t, x)
    _contacts(f, x)
    _forms(f, x)
    if not x.case.startswith("新案"):
        _change(f, x)
    _nzb_green(f, x, te, gcell)
    _optional(f, x)
    _dup_tail(f)
    tidy_breaks(f)
    f.save(path)
    return key
