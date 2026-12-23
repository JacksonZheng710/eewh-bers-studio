"""Report → HTML／Excel。"""
from __future__ import annotations

import datetime as dt
import html

from eewh_bers.suite.gui.theme import GRADE_COLOR
from eewh_bers.suite.methods.core import Method, Report, fmt

CSS = """
body{font-family:'Times New Roman','標楷體','DFKai-SB',serif;font-size:10pt;color:#1f2933}
h2{color:#1f2933;margin:2px 0 2px;font-size:15pt}
h3{color:#1f6f5c;margin:16px 0 6px;font-size:11pt}
table.t{border-collapse:collapse;width:100%}
table.t td{border-bottom:1px solid #edf0f2;padding:5px 8px;vertical-align:top}
table.t th{background:#f1f4f6;text-align:left;padding:5px 8px;color:#3e4c59}
td.v{text-align:right;font-family:Consolas,monospace;white-space:nowrap;font-weight:bold}
td.u{color:#6b7785}
.ok{color:#1a7f37;font-weight:bold}.ng{color:#c0392b;font-weight:bold}
.note{color:#8a6100}.meta{color:#6b7785;font-size:9pt}
"""


def e(s):
    return html.escape(str(s))


def _warn_box(warns) -> str:
    if not warns:
        return ""
    return ("<table width='100%' cellspacing='0' style='margin:4px 0'><tr><td bgcolor='#fff7e0' style='padding:10px 14px'>"
            f"<span style='color:#8a6100;font-weight:bold'>請確認輸入（{len(warns)} 項，僅提醒，不擋計算）</span><br>"
            "<span style='color:#5c4300'>" + "<br>".join("• " + e(w) for w in warns) + "</span></td></tr></table>")


def _box(bg, fg, body_fg, title, lines) -> str:
    return (f"<table width='100%' cellspacing='0' style='margin:4px 0'><tr><td bgcolor='{bg}' style='padding:10px 14px'>"
            f"<span style='color:{fg};font-size:11pt;font-weight:bold'>{title}</span><br>"
            f"<span style='color:{body_fg}'>" + "<br>".join(lines) + "</span></td></tr></table>")


def _review_box(review, error=None, bad=()) -> str:
    """審查模式：錯誤（申請書數值不符、檢核不合格、無法計算）與缺少的資料；點缺少的項目跳到欄位。"""
    errs = [f"• {e(k)}：申請書 {e(d)}，軟體計算 {e(c)}" for k, d, c in review.get("diff", [])]
    errs += [f"• 檢核不合格：{e(c[0])}" + (f"（{e(c[2])}）" if c[2] else "") for c in bad]
    if error:
        errs.insert(0, f"• 無法計算：{e(error)}")
    link = lambda k, t: f"<a href='field:{e(k)}'>{e(t)}</a>"     # noqa: E731
    miss = [f"• {link(k, t)}" for k, t, sure in review.get("missing", []) if sure]
    groups = {}                                                     # 同一張卡片的併成一行
    for k, t, sure in review.get("missing", []):
        if not sure:
            head, _, lab = t.rpartition("：")
            groups.setdefault(head, []).append(link(k, lab))
    maybe = [f"• {e(g)}：" + "、".join(x) if g else "• " + "、".join(x) for g, x in groups.items()]
    h = []
    if errs:
        h.append(_box("#fdecea", "#a12a1f", "#7a1f17", f"發現錯誤 {len(errs)} 項", errs))
    if miss:
        h.append(_box("#eef2f7", "#334e68", "#334e68", f"缺少資料 {len(miss)} 項（點項目跳到欄位）", miss))
    if maybe:
        n = sum(len(x) for x in groups.values())
        h.append(_box("#f5f7fa", "#52606d", "#52606d", f"目前為 0 或沒有資料 {n} 項（本案有的話請補；沒有可不理）", maybe))
    if not h and not review.get("warns"):
        h.append(_box("#e6f4ea", "#0b6e4f", "#0b6e4f", "✔ 沒有發現錯誤或缺少的資料", []))
    if not review.get("declared"):
        h.append("<p class='note'>右上表格填入申請書上的數值，會自動和軟體計算比對。</p>")
    return "".join(h)


def report_html(rep: Report, method: Method = None, project: dict = None, inputs: dict = None,
                error: str = None, warns: list = None, review: dict = None) -> str:
    h = [f"<html><head><meta charset='utf-8'><style>{CSS}</style></head><body>"]
    if project and any(project.values()):
        h.append("<p class='meta'>" + "　".join(f"{e(k)}：{e(v)}" for k, v in project.items() if v) + "</p>")
    if error:
        if review is not None:
            h.append(f"<h2>{e(method.name if method else '')}</h2>" + _review_box(review, error))
            return "".join(h) + _warn_box(warns) + "</body></html>"
        h.append(f"<h2>{e(method.name if method else '')}</h2>"
                 f"<table cellspacing='8' style='margin-left:-8px'><tr><td bgcolor='#fff7e0' style='padding:12px 16px'>"
                 f"<span style='color:#8a6100;font-weight:bold'>尚待輸入</span><br>"
                 f"<span style='color:#5c4300'>{e(error)}</span></td></tr></table>")
        if method and method.desc:
            h.append(f"<p class='meta'>{e(method.desc)}</p>")
        return "".join(h) + _warn_box(warns) + "</body></html>"
    h.append(f"<h2>{e(rep.title)}</h2>")
    if method:
        h.append(f"<p class='meta'>{e(method.edition)} ／ {e(method.btype)} ／ {e(method.name)}</p>")
    if review is not None:
        h.append(_review_box(review, bad=[c for c in rep.checks if not c[1]]))
    if rep.summary:
        cells = []
        for k, v in rep.summary:
            col = GRADE_COLOR.get(str(v)) if "等級" in k else None
            bg, fg = (col, "#ffffff") if col else ("#e8f3ef", "#155244")
            cells.append(f"<td bgcolor='{bg}' align='center' style='padding:10px 18px'>"
                         f"<span style='color:{fg};font-size:9pt'>{e(k)}</span><br>"
                         f"<span style='color:{fg};font-size:20pt;font-weight:bold'>{e(v)}</span></td>")
        h.append("<table cellspacing='8' style='margin:6px 0 4px -8px'><tr>" + "".join(cells) + "</tr></table>")
    h.append(_warn_box(warns))
    if rep.checks:
        bad = [c for c in rep.checks if not c[1]]
        if bad:
            h.append("<table width='100%' cellspacing='0' style='margin:4px 0'><tr><td bgcolor='#fdecea' "
                     "style='padding:10px 14px'><span style='color:#a12a1f;font-size:12pt;font-weight:bold'>"
                     f"✘ 不合格：{len(bad)} 項未通過</span><br><span style='color:#7a1f17'>"
                     + "<br>".join(e(f"{c[0]}（{c[2]}）" if c[2] else c[0]) for c in bad) + "</span></td></tr></table>")
        else:
            h.append("<table width='100%' cellspacing='0' style='margin:4px 0'><tr><td bgcolor='#e6f4ea' "
                     "style='padding:10px 14px'><span style='color:#0b6e4f;font-size:12pt;font-weight:bold'>"
                     + ("✔ 軟體計算的檢核全部通過" if review is not None else "✔ 全部檢核通過") + "</span></td></tr></table>")
        h.append("<h3>檢核</h3><table class='t' width='100%' cellspacing='0'><tr><th>項目</th><th>結果</th><th>說明</th></tr>")
        for name, ok, detail in rep.checks:
            h.append(f"<tr><td>{e(name)}</td><td class='{'ok' if ok else 'ng'}'>{'✔ 合格' if ok else '✘ 不合格'}</td>"
                     f"<td>{e(detail)}</td></tr>")
        h.append("</table>")
    for sec in rep.sections:
        title, rows, heads = (list(sec) + [None])[:3]
        if heads:
            h.append(f"<h3>{e(title)}</h3><table class='t' width='100%' cellspacing='0'><tr>"
                     + "".join(f"<th>{e(x)}</th>" for x in heads) + "</tr>")
            for row in rows:
                h.append("<tr>" + "".join(f"<td>{e(x)}</td>" for x in row) + "</tr>")
            h.append("</table>")
            continue
        h.append(f"<h3>{e(title)}</h3><table class='t' width='100%' cellspacing='0'>")
        for row in rows:
            k, v, u = (list(row) + ["", ""])[:3]
            h.append(f"<tr><td>{e(k)}</td><td class='v'>{e(fmt(v, 3) if isinstance(v, float) else v)}</td>"
                     f"<td class='u'>{e(u)}</td></tr>")
        h.append("</table>")
    if rep.notes:
        h.append("<h3>附註</h3><ul>" + "".join(f"<li class='note'>{e(n)}</li>" for n in rep.notes) + "</ul>")
    if inputs and method:
        h.append("<h3>輸入資料</h3><table class='t' width='100%' cellspacing='0'>")
        for f in method.fields:
            if f.kind == "header":
                h.append(f"<tr><th colspan='2'>{e(f.label)}</th></tr>")
            elif f.kind == "table":
                rows = inputs.get(f.key) or []
                cols = f.options
                h.append(f"<tr><td>{e(f.label)}</td><td><table class='t' width='100%' cellspacing='0'><tr>"
                         + "".join(f"<th>{e(c.label)}</th>" for c in cols) + "</tr>"
                         + "".join("<tr>" + "".join(f"<td>{e(fmt(r.get(c.key), 3) if isinstance(r.get(c.key), float) else (r.get(c.key) if r.get(c.key) is not None else ''))}</td>"
                                                   for c in cols) + "</tr>" for r in rows)
                         + "</table></td></tr>")
            else:
                x = inputs.get(f.key)
                h.append(f"<tr><td>{e(f.label)}{('〔' + e(f.unit) + '〕') if f.unit else ''}</td>"
                         f"<td>{e('（預設）' if x is None else fmt(x, 4) if isinstance(x, float) else fmt(x))}</td></tr>")
        h.append("</table>")
    h.append(f"<p class='meta'>產出時間 {dt.datetime.now():%Y-%m-%d %H:%M}　EEWH 日常節能綠建築軟體</p>")
    return "".join(h) + "</body></html>"
