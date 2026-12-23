"""依評估方法輸出對應的評定書／計算書（Word）。

範本對照（依手冊年份，不可混用）：
  E-BERSe2024  台灣建築中心官方製作格式 13-18（2024年E-BERSe版）→ off_eberse.py
               適用：2024 BERS E-BERSe、2026 EEWH-EB&RN 建築能效法（E-BERSe，官網無 2026 格式）
  E-BERSe2022  官方製作格式 13-11（2022年E-BERSe版）→ off_eberse.py
               適用：2022 BERS E-BERSe 既有建築能效專家評估系統
  BERSe2024    官方製作格式 13-17（2024年BERSe版）→ off_berse.py
               適用：2024 BERS BERSe（電費單法）、2026 EEWH-EB&RN 建築能效法（BERSe，官網無 2026 格式）
  BERSe2022    官方製作格式 13-10（2022年BERSe版）→ off_berse.py
               適用：2022 BERS BERSe（分區制）、2022 EEWH-EB 日常節能
  BC2023+BERSn2024  官方製作格式 13-12（2023年BC版修正函版＋2024年BERSn版）→ off_bersn.py
               適用：2024 BERS BERSn 新建建築；2026 EEWH BC、RS 其他住宿類、GF（官網無 2026 格式，沿用並改印 2026 換算式）
  RS2023+R-BERSn2024  官方製作格式 13-13（2023年RS版修正函版＋2024年R-BERSn版）→ off_rbersn.py
               適用：2024 BERS R-BERSn 新建住宅（透天、集合住宅）
  BC2023+BERSn2022  官方製作格式 13-8（2023年BC版＋2022年BERSn版）→ off_bersn22.py
               適用：2023 EEWH-BC 建築能效評估法（2022 BERSn）
  BC2019+BERSn2022  官方製作格式 13-7（2019年BC版＋2022年BERSn版）→ off_bersn22.py
               適用：2022 BERS BERSn 新建建築（分區制）
               （2023 RS 建築能效評估法的官方格式 13-9 為碳排制 R-BERS，軟體以分區 EUI 計算，不套用）
  RN2019減碳   官方製作格式 2019版-舊建築改善類(EEWH-RN)-減碳效益評估 → off_rn19.py
               適用：2019 EEWH-RN 減碳效益評估法
  空調2019     官方 中央空調系統節能計畫書製作格式 2019版 → off_ac19.py
               適用：2019 EEWH-BC 原規定、OS 分項評估法（以設備資料計算 EAC）
  空調2019更新 官方 中央空調系統節能計畫書製作格式 2019版(更新版) → off_ac19.py
               適用：2019 EEWH-BC 修正規定（第三版第二刷）
  ac           空調系統節能計算書（新建建築，非住宿類；官網沒有 2023 以後與 2015、2012 的空調格式）
               範本：石棹空調計畫書0914.pdf、v3-烏日綜合社福館空調計畫書、新高國小空調計畫書_0521V3.pdf
               適用：以設備資料計算中央／個別空調 EAC 的新建建築方法（2019～2026 BC／GF／OS、BERSn）
  ac_rs        空調系統節能計算書（住宿類）
               範本：20250605川騰建設百齡段空調計畫書.pdf
               適用：同上，住宿類（RS）與住宅（R-BERSn）
"""
from __future__ import annotations

import copy
import datetime as _dt
import re

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from eewh_bers.suite import methods as M
from eewh_bers.suite.data import bers2024 as D
from eewh_bers.suite.engine import equipment as Q
from eewh_bers.suite.gui import calcbook as CB
from eewh_bers.suite.gui.calcbook import (KAI, RED, TNR, _PENDING, _add_text, _cell, _font, _heading, _page_break, _para,
                               _table, g, manual)

L = WD_ALIGN_PARAGRAPH.LEFT
C = WD_ALIGN_PARAGRAPH.CENTER
R = WD_ALIGN_PARAGRAPH.RIGHT
ORG = "財團法人台灣建築中心"

# ------------------------------------------------------------------ 專案（評定書）欄位
# (分組, 欄位, 說明)；鍵名即專案檔 project 內的欄位名稱
DOC_FIELDS = [
    ("申請人", "申請人", "單位名稱（例：彰化縣田尾鄉公所）"), ("申請人", "統一編號", ""), ("申請人", "負責人", ""),
    ("申請人", "承辦人", ""), ("申請人", "申請人電話", ""), ("申請人", "申請人傳真", ""), ("申請人", "申請人E-mail", ""),
    ("申請人", "申請人住址", ""), ("申請人", "通訊處", ""),
    ("設計／委任人", "建築師／技師", "姓名"), ("設計／委任人", "開業證書字號", "例：技執字第007714號"),
    ("設計／委任人", "事務所名稱", ""), ("設計／委任人", "事務所電話", ""), ("設計／委任人", "傳真", ""),
    ("設計／委任人", "事務所住址", ""), ("設計／委任人", "E-mail", ""), ("設計／委任人", "聯絡人", ""),
    ("設計／委任人", "內政部登記號碼", "空調計算書簽證欄"), ("設計／委任人", "評估專家／會勘人員", "E-BERSe 評估資料總表"),
    ("委任人", "委任單位名稱", "沒有委任人請留白（評定書就不附委任切結書、授權書）"), ("委任人", "委任技師", "姓名"),
    ("委任人", "委任開業證書字號", ""), ("委任人", "委任電話", ""), ("委任人", "委任住址", ""),
    ("建築物", "所屬行政區", "例：彰化縣"), ("建築物", "地號", ""), ("建築物", "建築物門牌", "空白＝同地址"), ("建築物", "建築物概要", "例：地下1層，地上6層，鋼筋混凝土造"),
    ("建築物", "建築執照字號", ""), ("建築物", "使用執照字號", ""), ("建築物", "土地使用分區", ""),
    ("建築物", "建築物類別", "公有／民間"), ("建築物", "基地面積", "m²"), ("建築物", "總樓地板面積", "m²"),
    ("建築物", "樓層數", "例：地上3層"), ("建築物", "氣候分區", "北部／中部／南部地區"),
    ("評定", "申請評定類別", "候選建築能效證書／建築能效標示／綠建築標章／候選綠建築證書"),
    ("評定", "案件類別", "新案／變更／延續（新案不附變更差異表、原證書影本）"), ("評定", "受法規要求", "是／否"),
    ("評定", "申請範圍", "全建築／局部空間"), ("評定", "申請標號", "空調計算書「申請標號」"),
    ("評定", "能效等級", "空白＝依計算結果；分項評估法等沒有能效等級時，可在此勾選評定書的能效等級"), ("評定", "評定日期", "空白＝今天；例：113/10/17"),
    ("評定", "空調面積ACF", "空白＝依設備資料"), ("評定", "空調總冷凍噸數", "USRT；空白＝依設備資料"),
    ("評定", "空調設備總用電功率APC", "kW；空白＝依設備資料"), ("評定", "設計概說", "評定書計算書（a）設計概說；空白自動產生"),
]
DOC_KEYS = tuple(k for _, k, _ in DOC_FIELDS)

TEMPLATES = {
    "E-BERSe2024": ("既有建築專家診斷評估(E-BERSe)評定書（2024 年版）", "官方製作格式 13-18（2024年E-BERSe版）"),
    "E-BERSe2022": ("既有建築專家診斷評估(E-BERSe)評定書（2022 年版）", "官方製作格式 13-11（2022年E-BERSe版）"),
    "BERSe2024": ("既有建築(BERSe)評定書（2024 年版）", "官方製作格式 13-17（2024年BERSe版）"),
    "BERSe2022": ("既有建築(BERSe)評定書（2022 年版）", "官方製作格式 13-10（2022年BERSe版）"),
    "BC2023+BERSn2024": ("綠建築標章評定書（2023 BC＋2024 BERSn）", "官方製作格式 13-12（2023年BC版修正函版＋2024年BERSn版）"),
    "RS2023+R-BERSn2024": ("綠建築標章評定書（2023 RS＋2024 R-BERSn）", "官方製作格式 13-13（2023年RS版修正函版＋2024年R-BERSn版）"),
    "BC2023+BERSn2022": ("綠建築標章評定書（2023 BC＋2022 BERSn）", "官方製作格式 13-8（2023年BC版＋2022年BERSn版）"),
    "BC2019+BERSn2022": ("綠建築標章評定書（2019 BC＋2022 BERSn）", "官方製作格式 13-7（2019年BC版＋2022年BERSn版）"),
    "RN2019減碳": ("舊建築改善類 減碳效益評估評定書（2019 年版）", "官方製作格式 2019版-舊建築改善類(EEWH-RN)-減碳效益評估"),
    "RN2019性能BC": ("舊建築改善類 EEWH 性能效益評估評定書（2019 年版基本型）",
                     "官方製作格式 2019版-舊建築改善類(EEWH-RN)-(2019基本型)-性能效益評估"),
    "RN2015性能2015BC": ("舊建築改善類 EEWH 性能效益評估評定書（2015 年版基本型）",
                         "官方製作格式 2015版-舊建築改善類(EEWH-RN)-(2015基本型)-性能效益評估"),
    "BC2019": ("綠建築標章評定書（2019 BC）", "官方製作格式 13-1（2019年BC版）"),
    "BC2019更新": ("綠建築標章評定書（2019 BC 更新版）", "官方製作格式 13-1（2019年BC更新版）"),
    "RS2019": ("綠建築標章評定書（2019 RS）", "官方製作格式 13-2（2019年RS版）"),
    "GF2019": ("綠建築標章評定書（2019 GF）", "官方製作格式 13-3（2019年GF版）"),
    "BC2015": ("綠建築標章評定書（2015 BC）", "官方製作格式（2015年BC版）"),
    "RS2015": ("綠建築標章評定書（2015 RS）", "官方製作格式（2015年RS版）"),
    "GF2015": ("綠建築標章評定書（2015 GF）", "官方製作格式（2015年GF版）"),
    "BC2012": ("綠建築標章評定書（2012 BC）", "官方製作格式（2012年BC版）"),
    "RS2023+R-BERS2022": ("綠建築標章評定書（2023 RS＋2022 R-BERS）", "官方製作格式 13-9（2023年RS版＋2022年R-BERS版）"),
    "空調2019": ("中央空調系統節能計算書（2019 年版）", "官方製作格式 中央空調系統節能計畫書製作格式 2019版"),
    "空調2019更新": ("中央空調系統節能計算書（2019 年版更新版）", "官方製作格式 中央空調系統節能計畫書製作格式 2019版(更新版)"),
    "ac": ("空調系統節能計算書", "石棹空調計畫書0914.pdf／v3-烏日綜合社福館空調計畫書／新高國小空調計畫書"),
    "ac_rs": ("空調系統節能計算書（住宿類）", "20250605川騰建設百齡段空調計畫書.pdf"),
}


def template_for(m, rep=None) -> str | None:
    """評估方法 → 範本代碼；沒有對應範本回傳 None。"""
    if m is None:
        return None
    if "E-BERSe" in m.name:
        if m.edition.startswith("2022"):
            return "E-BERSe2022"
        return "E-BERSe2024"
    if rep is not None and "berse" in rep.data:
        return "BERSe2024"
    if rep is not None and "berse22" in rep.data:
        return "BERSe2022"
    y26 = m.edition.startswith("2026") and m.btype.startswith(("BC", "RS", "GF"))   # 2026 官網尚無格式 → 沿用 2023 格式
    if rep is not None and "bersn" in rep.data and (m.edition.startswith("2024") or y26):   # RS 其他住宿類、GF 也用 BC 格式
        return "BC2023+BERSn2024"
    if rep is not None and "rbersn" in rep.data and (m.edition.startswith("2024") or y26):
        return "RS2023+R-BERSn2024"
    if rep is not None and "bersn22" in rep.data:
        return "BC2023+BERSn2022" if m.edition.startswith("2023") else "BC2019+BERSn2022"
    if m.edition.startswith("2019") and m.btype.startswith("RN") and m.name.startswith("減碳"):
        return "RN2019減碳"
    if rep is not None and "rn_perf" in rep.data and rep.data["rn_perf"]["rsmax"].startswith("BC"):
        return "RN2019性能BC" if m.edition.startswith("2019") else "RN2015性能2015BC"   # 住宿類／廠房類公式不同，不套用
    if rep is not None and "rule23" in rep.data:      # 2023 分項評估法：官方格式「請填三、四」
        new = rep.data["rule23"] == "2024"
        if m.btype.startswith("BC"):
            return "BC2023+BERSn2024" if new else "BC2023+BERSn2022"
        return "RS2023+R-BERSn2024" if new else "RS2023+R-BERS2022"
    k = eewh_key(m)
    if k:
        return k
    if rep is not None and CB.books_of([(m, None, rep)]):
        return ac_key(m, rep)
    return None


EEWH_KEYS = {("2019", "BC", "原規定"): "BC2019", ("2019", "BC", "修正規定"): "BC2019更新", ("2019", "RS", "分項"): "RS2019",
             ("2019", "GF", "分項"): "GF2019", ("2019", "GF", "能源成本"): "GF2019", ("2015", "BC", "日常節能"): "BC2015",
             ("2015", "RS", "日常節能"): "RS2015", ("2015", "GF", "逐項"): "GF2015", ("2015", "GF", "能源成本"): "GF2015",
             ("2012", "BC", "日常節能"): "BC2012"}


def eewh_key(m):
    """舊版 EEWH 日常節能分項評估法 → 同年份官方評定書製作格式（2019 OS 官網無格式，不套用）。"""
    for (ed, bt, name), k in EEWH_KEYS.items():
        if m.edition.startswith(ed) and m.btype.startswith(bt) and m.name.startswith(name):
            return k
    return None


def ac_key(m, rep):
    """空調計算書範本：2019 手冊非住宿類用官方 2019／2019更新格式，其他年份官網沒有格式，用自製計算書。"""
    rule = next(b.get("rule") for b in rep.books if b.get("central") or b.get("indiv") or b.get("small"))
    if m.edition.startswith("2019") and not m.btype.startswith(("RS", "GF", "RN")):
        if rule == "2019orig":
            return "空調2019"
        if rule == "2019rev":
            return "空調2019更新"
    if m.btype.startswith(("RS", "住宅")) or "住宅" in m.name:
        return "ac_rs"
    return "ac"


def template_name(key):
    return TEMPLATES[key][0] if key in TEMPLATES else ""


def source_of(key):
    """官方製作格式 (檔名, 下載網址)；舊範本回傳 None。"""
    from eewh_bers.suite.gui.official import FORMATS
    return FORMATS.get(key)


B23_KEYS = ("BC2023+BERSn2024", "BC2023+BERSn2022", "RS2023+R-BERSn2024", "RS2023+R-BERS2022")


def suffix_of(key):
    return {"E-BERSe2024": "E-BERSe評定書", "E-BERSe2022": "E-BERSe評定書", "BERSe2024": "BERSe評定書",
            "BERSe2022": "BERSe評定書", "BC2023+BERSn2024": "綠建築評定書",
            "RS2023+R-BERSn2024": "綠建築評定書", "BC2023+BERSn2022": "綠建築評定書",
            "BC2019+BERSn2022": "綠建築評定書", "RS2023+R-BERS2022": "綠建築評定書", "RN2019減碳": "RN減碳效益評定書",
            "RN2019性能BC": "RN性能效益評定書", "RN2015性能2015BC": "RN性能效益評定書",
            "空調2019": "空調系統節能計算書", "空調2019更新": "空調系統節能計算書",
            **{k: "綠建築評定書" for k in EEWH_KEYS.values()},
            "ac": "空調系統節能計算書", "ac_rs": "空調系統節能計算書"}.get(key, "評定書")


# ------------------------------------------------------------------ 共用版面
def ck(b):
    return "■" if b else "□"


def num(x, d=2, dash="-"):
    if x is None or x == "":
        return dash
    if isinstance(x, str):
        return x
    return f"{x:.{d}f}"


def roc_date(text=""):
    """「113/10/17」或空白（今天）→ 中華民國113年10月17日。"""
    m = re.match(r"\s*(\d{2,4})\D+(\d{1,2})\D+(\d{1,2})", text or "")
    if m:
        y, mo, d = (int(x) for x in m.groups())
        if y > 1911:
            y -= 1911
    else:
        t = _dt.date.today()
        y, mo, d = t.year - 1911, t.month, t.day
    return f"中華民國{y}年{mo:02d}月{d:02d}日"


def _page_field(p, prefix=""):
    if prefix:
        _font(p.add_run(prefix), 10)
    r = _font(p.add_run(), 10)
    for tag, txt in (("begin", None), (None, " PAGE "), ("end", None)):
        if tag:
            e = OxmlElement("w:fldChar")
            e.set(qn("w:fldCharType"), tag)
        else:
            e = OxmlElement("w:instrText")
            e.set(qn("xml:space"), "preserve")
            e.text = txt
        r._element.append(e)


def _side_label(p, label, sec):
    """頁尾放一個直排文字框，定位在頁面左緣中央（文字由上往下，同範本 D-1）。"""
    from docx.oxml import parse_xml
    h_pt = 60
    xml = (
        '<w:r xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office">'
        '<w:pict><v:shape id="side_pn" o:spid="_x0000_s2049" '
        f'style="position:absolute;margin-left:27pt;margin-top:{(sec.page_height.pt - h_pt) / 2:.1f}pt;width:16pt;height:{h_pt}pt;'
        'z-index:251659264;mso-position-horizontal-relative:page;mso-position-vertical-relative:page" '
        'filled="f" stroked="f"><v:textbox style="layout-flow:vertical" inset="0,0,0,0"><w:txbxContent>'
        '<w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:rPr><w:rFonts w:ascii="Times New Roman" '
        'w:hAnsi="Times New Roman" w:eastAsia="標楷體"/><w:sz w:val="20"/></w:rPr>'
        f'<w:t>{label}</w:t></w:r></w:p></w:txbxContent></v:textbox></v:shape></w:pict></w:r>')
    p._p.append(parse_xml(xml))


class Book:
    """Word 文件：每呼叫一次 page() 開新頁（新節），頁尾可放固定頁碼標籤（A-1）或「前綴-頁碼」。"""

    def __init__(self):
        self.doc = Document()
        st = self.doc.styles["Normal"]
        st.font.name = TNR
        st.font.size = Pt(10)
        st.element.rPr.rFonts.set(qn("w:eastAsia"), KAI)
        self.first = True

    def page(self, label=None, prefix=None, landscape=False, restart=False, side=False):
        """side=True：頁碼直排放在左側邊緣（範本 D-1 橫向頁：頁碼仍在裝訂後的直式頁面底邊）。"""
        doc = self.doc
        _PENDING.discard(id(doc))
        if self.first:
            sec = doc.sections[0]
            self.first = False
        else:
            sec = CB._no_restart(doc.add_section(WD_SECTION.NEW_PAGE))
        sec.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
        w, h = (29.7, 21.0) if landscape else (21.0, 29.7)
        sec.page_width, sec.page_height = Cm(w), Cm(h)
        sec.left_margin = sec.right_margin = Cm(2.0)
        sec.top_margin, sec.bottom_margin = Cm(2.0), Cm(2.0)
        sec.header_distance = Cm(1.5)
        sec.footer_distance = Cm(1.5)       # 範本頁碼距下緣 15 mm
        ft = sec.footer
        ft.is_linked_to_previous = False
        p = ft.paragraphs[0]
        for r in list(p.runs):
            r._element.getparent().remove(r._element)
        p.alignment = C
        if side and label is not None:
            _side_label(p, label, sec)
        elif label is not None:
            # 「X-n」標籤用「X-」＋頁碼欄位、從 n 起算：內容超過一頁時自動遞增（範本 H-1、H-2…）
            mm = re.match(r"^(.*-)(\d+)$", label)
            if mm:
                _page_field(p, mm.group(1))
                pg = sec._sectPr.find(qn("w:pgNumType"))
                if pg is None:
                    pg = OxmlElement("w:pgNumType")
                    sec._sectPr.append(pg)
                pg.set(qn("w:start"), mm.group(2))
            else:
                _font(p.add_run(label), 10)
        elif prefix is not None:
            _page_field(p, prefix)
        if restart:
            pg = sec._sectPr.find(qn("w:pgNumType"))
            if pg is None:
                pg = OxmlElement("w:pgNumType")
                sec._sectPr.append(pg)
            pg.set(qn("w:start"), "1")
        return sec

    def save(self, path):
        _PENDING.discard(id(self.doc))
        self.doc.save(path)


def title(doc, text, size=16, red_tail=""):
    p = _para(doc, "", align=C, space_after=8)
    _add_text(p, text, size, bold=True)
    if red_tail:
        _font(p.add_run(red_tail), 10, bold=True, color=RED)
    return p


_TOC_RE = re.compile(r"^(.*?)…{2,}(\S+)$")


def grid(doc, widths, rows, size=10, height=None):
    """rows：每列 len(widths) 格；None＝併入左格、"^"＝併入上格；(文字, 對齊) 指定對齊（預設置中）。
    dict 列：{"h": 高度cm, "cells": [...]}。"""
    t = _table(doc, len(widths), widths)
    spec = []
    for row in rows:
        h = height
        if isinstance(row, dict):
            h = row.get("h", height)
            row = row["cells"]
        assert len(row) == len(widths), row
        r = t.add_row()
        for c, w in zip(r.cells, widths):
            c.width = Cm(w)
        for i, it in enumerate(row):
            if it is None or it == "^":
                continue
            text, al = it if isinstance(it, tuple) else (it, C)
            _cell(r.cells[i], text, size, align=al)
        if h:
            r.height = Cm(h)
        spec.append(row)
    for ri, row in enumerate(spec):
        i = 0
        while i < len(row):
            j = i
            while j + 1 < len(row) and row[j + 1] is None:
                j += 1
            if j > i:
                t.cell(ri, i).merge(t.cell(ri, j))
            i = j + 1
    for ci in range(len(widths)):
        ri = 0
        while ri < len(spec):
            k = ri
            while k + 1 < len(spec) and spec[k + 1][ci] == "^":
                k += 1
            if k > ri:
                t.cell(ri, ci).merge(t.cell(k, ci))
            ri = k + 1
    keep_together(t, len(spec) <= 30)
    return t


def keep_together(t, whole=True):
    """列不跨頁斷開；whole=True 時整張表保持在同一頁（範本表格不會被頁尾切開）。"""
    rows = t._tbl.tr_lst
    for k, tr in enumerate(rows):
        trpr = tr.get_or_add_trPr()
        if trpr.find(qn("w:cantSplit")) is None:
            trpr.append(OxmlElement("w:cantSplit"))
        if whole and k < len(rows) - 1:
            for p in tr.iter(qn("w:p")):
                ppr = p.get_or_add_pPr()
                if ppr.find(qn("w:keepNext")) is None:
                    ppr.insert(0, OxmlElement("w:keepNext"))


def vlabel(text):
    return "\n".join(text)


def _sign(doc, who, date=True):
    _para(doc, "", space_after=24)
    _para(doc, f"簽 章　　{who}　　{manual('（簽名蓋章）')}", 12, space_after=30)
    if date:
        _para(doc, f"中　　華　　民　　國　{manual('　　')}　年　{manual('　　')}　月　{manual('　　')}　日", 12, align=C)


def _raw(info, k):
    return (info.get(k) or "").strip()


def _info(info, k, dash=""):
    """專案資料欄位；空白時輸出人工填寫標記（紅字＋螢光）。"""
    return _raw(info, k) or manual(dash or "（待填）")


def _first(info, *keys):
    for k in keys:
        if _raw(info, k):
            return _raw(info, k)
    return manual()


# ------------------------------------------------------------------ 空調資料彙整
def ac_figures(rep, v, info):
    """由計算書原始資料求 ACF、USRT、APC（專案資料有填則以填寫者為準）。"""
    acf = usrt = apc = None
    for b in rep.books or []:
        c = b.get("central")
        ind = b.get("indiv")
        if c:
            usrt = (usrt or 0) + c["hc"]
            apc = (apc or 0) + c["ps"] + c["pf"] + c["pp"] + c["pt"]
            if b.get("c_area"):
                acf = (acf or 0) + b["c_area"]
        if ind:
            usrt = (usrt or 0) + sum(u.kw * u.count for u, _ in ind["units"]) / Q.RT_KW
            if ind.get("area"):
                acf = (acf or 0) + ind["area"]
        for s, _ in b.get("small") or []:
            if getattr(s, "area", 0):
                acf = (acf or 0) + s.area
    if v.get("acp"):
        apc = v["acp"]

    def over(key, val):
        t = _raw(info, key)
        try:
            return float(t.replace(",", "")) if t else val
        except ValueError:
            return val
    return over("空調面積ACF", acf), over("空調總冷凍噸數", usrt), over("空調設備總用電功率APC", apc)


# ================================================================== E-BERSe 評定書
GRADES = ["1", "2", "3", "4", "5", "6", "7"]


def _grade_key(gr):
    m = re.search(r"1\+|[1-7]", str(gr))
    return m.group(0) if m else str(gr)


class EB:
    """E-BERSe 評定書的數值（由引擎結果整理）。"""

    def __init__(self, m, v, rep, info):
        d = rep.data.get("eberse_after") or rep.data["eberse"]
        self.inp, self.r = d["inp"], d["r"]
        self.after = "eberse_after" in rep.data
        r, inp = self.r, self.inp
        b = r.base
        self.v, self.info, self.rep = v, info, rep
        self.eev = inp.eev if inp.eev is not None else D.EBERSE_EEV_BY_LABEL.get(inp.label, D.EBERSE_EEV_DEFAULT)
        self.a, self.bw, self.c = r.weights["a"], r.weights["b"], r.weights.get("c")
        self.hw = self.c is not None
        tot = b.aeui + b.leui + b.eeui
        self.ef = r.eteui * 0.9 / tot if r.eteui and tot else None
        self.cfe = r.eui_star / r.teui if r.teui else None
        self.acf, self.usrt, self.apc = ac_figures(rep, v, info)
        self.grade = _grade_key(r.grade)
        self.zones = self._zones()
        self.afz = sum(z[1] for z in self.zones)

    def _zones(self):
        from eewh_bers.suite.methods import m_bers
        rows = [x for x in self.v.get("ezones") or [] if x.get("area")]
        if rows:
            vals = m_bers.eberse_zones(self.v)
            return [(x["code"], *t) for x, t in zip(rows, vals)]
        b = self.r.base
        return [(self.v.get("code", ""), self.inp.afu, b.aeui, b.leui, b.eeui)]


# ------------------------------------------------------------------ 建築能效評估系統計算書
def _area_table(doc, rep):
    rows = []
    for b in rep.books or []:
        lab = b.get("label") or "空調"
        if b.get("central") and b.get("c_area"):
            rows.append((lab, b["c_area"], 0.0))
        if b.get("indiv") and b["indiv"].get("area"):
            rows.append((lab, 0.0, b["indiv"]["area"]))
    grid(doc, (1.2, 15.8), [["(b)", ("空調面積表:", L)]], 10.5)
    if not rows:
        return
    t = [["服務空間", "中央空調面積 (m2)", "個別空調面積 (m2)"]]
    t += [[x, g(a, 2), g(b_, 2)] for x, a, b_ in rows]
    sa, sb = sum(r[1] for r in rows), sum(r[2] for r in rows)
    t += [["小計", g(sa, 2), g(sb, 2)], ["總計", g(sa + sb, 2), None]]
    grid(doc, (5.0, 6.0, 6.0), t, 10)


# ================================================================== 空調系統節能計算書（新建）
def _rs_item(rep):
    it = rep.data.get("itemized")
    if not it:
        return None
    for x in it.items:
        if "空調" in x.label:
            return x
    return None


def _design_desc(rep, info):
    parts = []
    for b in rep.books or []:
        c = b.get("central")
        if c:
            us = []
            for u, _ in c["units"]:
                us.append(f"{u.count}台{g(u.rt * Q.RT_KW, 1)} kW")
            parts.append(f"設置中央空調主機共{g(c['hc'], 1)} RT（{'、'.join(us)}）")
        if b.get("indiv"):
            parts.append(f"個別空調設備{sum(u.count for u, _ in b['indiv']['units'])}台")
    acf, _, _ = ac_figures(rep, {}, info)
    s = f"本案為{_info(info, '建築物概要', '○○')}之建築物。" + ("，".join(parts) + "。" if parts else "")
    if acf:
        s += f"本案總空調面積為{g(acf, 2)} m2。"
    return s


def build_ac(path, m, v, rep, info, rs=False):
    bk = Book()
    doc = bk.doc
    i = lambda k: _info(info, k)  # noqa: E731
    lv = lambda s: (s, L)  # noqa: E731
    ver = CB._year(m.edition)
    bks = [b for b in rep.books or [] if b.get("central") or b.get("indiv") or b.get("small")]
    # 封面
    bk.page()
    for _ in range(8):
        _para(doc, "", space_after=8)
    _para(doc, _info(info, "案名", "《案件名稱》"), 22, bold=True, align=C, space_after=30)
    _para(doc, "空調系統節能計算書", 22, bold=True, align=C, space_after=200)
    _para(doc, roc_date(_raw(info, "評定日期")).replace("中華民國", "中華民國   "), 14, align=C)
    # 目錄
    sec = {"spec": "2", "calc": "3" if not rs else "4", "eff": "4" if not rs else "5",
           "draw": "5" if not rs else "6", "load": "6" if not rs else "7"}
    bk.page(prefix="", restart=True)
    title(doc, "目錄", 16)
    toc_at = _para(doc, "", 12, space_after=6)          # 最後換成 Word 目錄功能變數（_ac_toc）
    # 1. 設計說明
    _page_break(doc)
    _heading(doc, "1.設計說明", 16)
    acf, usrt, _ = ac_figures(rep, v, info)
    btype = "住宿型" if rs else ("基本型" if "BC" in m.btype or "新建" in m.btype else m.btype.split(" ")[0])
    grid(doc, (3.0, 5.5, 3.0, 5.5), [
        [("建築物基本資料", L), None, None, None],
        ["申請標號", i("申請標號"), "樓層數", i("樓層數")],
        ["建物名稱", i("案名"), "總空調面積" if not rs else "總樓地板面積",
         (f"{g(acf, 2)} m2" if acf else "") if not rs else i("總樓地板面積")],
        ["建物類型", btype, "氣候分區", i("氣候分區")],
        {"h": 5.0, "cells": [(_raw(info, "設計概說") or _design_desc(rep, info), L), None, None, None]},
    ], 11)
    _para(doc, "", space_after=8)
    grid(doc, (1.4, 2.6, 5.0, 8.0), [
        [vlabel("簽證欄位"), "執業機構\n名　　稱", lv(i("事務所名稱")), manual("技師簽證圖記\n（用印）")],
        ["^", "執業執照\n號　　碼", lv(i("開業證書字號")), "^"],
        ["^", "內 政 部\n登記號碼", lv(i("內政部登記號碼")), "^"],
    ], 11, 1.6)
    # 2. 設備規格表
    for k, b in enumerate(bks):
        c = b.get("central")
        if not c:
            continue
        _page_break(doc)
        hd = f"{sec['spec']}.空調設備規格表" if not rs else ("2.公設區空調設備規格表" if k == 0 else "3.住宿區空調設備規格表")
        if len(bks) > 1 and not rs:
            hd += f"（{b.get('label', '')}）"
        _heading(doc, hd, 16)
        CB._equipment(doc, c, ver, title=None)
        CB._fan_pump_eff(doc, c)
    # 3. 節能計算表
    for k, b in enumerate(bks):
        c = b.get("central")
        _page_break(doc)
        tl = f"{sec['calc']}.空調系統節能計算表" + (f"（{b.get('label')}）" if len(bks) > 1 else "")
        if c:
            CB._central_calc(doc, c, b, ver, title=tl)
        else:
            _heading(doc, tl, 14)
        if b.get("indiv"):
            CB._indiv_calc(doc, b["indiv"], b)
    # 4. 節能效率計算書
    _page_break(doc)
    _heading(doc, f"{sec['eff']}.空調系統節能效率計算書", 16)
    _para(doc, f"{sec['eff']}-1 空調系統節能之評估" + ("(住宿類)" if rs else ""), 12, bold=True, space_after=2)
    _para(doc, "空調系統節能效率評估資料EAC 計算表", 12, bold=True, align=C, space_after=4)
    it = _rs_item(rep)
    _eff_text(doc, bks, it, rep)
    for b in bks:
        c = b.get("central")
        if c:
            _page_break(doc)
            CB._tech_table(doc, c, ver, title=f"{sec['eff']}-2 空調節能技術簡易評估表")
            if CB.apply_list(c):
                CB._apply_pages(doc, c, title=f"{sec['eff']}-3 中央空調節能技術優惠計算申請表")
                bk.page(prefix="", landscape=False)
            break
    # 5. 圖說、6. 負荷計算書（附件）
    _page_break(doc)
    _heading(doc, f"{sec['draw']}.空調設計圖說" if not rs else f"{sec['draw']}.空調設備圖說", 16)
    _para(doc, f"{sec['draw']}-1 AFc 總空調區面積圖", 12, bold=True, space_after=2)
    _area_table(doc, rep)
    for s in ("空調設備規格表", "設備型錄與照片", "空調系統昇位圖", "空調系統配管圖"):
        _para(doc, "", space_after=4)
        k = ("空調設備規格表", "設備型錄與照片", "空調系統昇位圖", "空調系統配管圖").index(s) + 2
        _para(doc, f"{sec['draw']}-{k} {s}", 12, bold=True, space_after=2)
        _para(doc, manual("（請附圖說）"), 10)
    _page_break(doc)
    _heading(doc, f"{sec['load']}.空調負荷電腦計算書", 16)
    lc = next((b["central"] for b in bks if b.get("central") and b["central"].get("load")), None)
    cb = next((b for b in bks if b.get("central") and (b["central"].get("load") or not lc)), None)
    if cb:                                   # 沒附負荷資料：照格式輸出空白查核表（24 時段、待填）
        _load_pages(doc, lc or {**cb["central"], "load": Q.load_calc({})}, sec["load"], cb.get("c_area"))
    else:
        for k, s in enumerate(LOAD_ITEMS, 1):
            _para(doc, f"{sec['load']}-{k} {s}　{manual('（請附）')}", 12, space_after=4)
    _ac_toc(doc, toc_at, sec)
    bk.save(path)


LOAD_ITEMS = ("外氣計算資料輸入表[查核表1]", "中央空調各空間空調負荷計算詳細輸入表[查核表2]",
              "冰水系統建築逐時空調負荷量輸出表[查核表3]", "中央空調主機選用表[查核表5]",
              "空調負荷cooling load 電腦計算書")


def _repeat_header(t, n=1):
    """表格跨頁時重複前 n 列標題。"""
    for tr in t._tbl.tr_lst[:n]:
        trpr = tr.get_or_add_trPr()
        if trpr.find(qn("w:tblHeader")) is None:
            trpr.append(OxmlElement("w:tblHeader"))


def _load_pages(doc, c, no, area=None):
    """6. 空調負荷電腦計算書：依使用者輸入輸出查核表 1、2、3、5（格式參照烏日社福館、石棹空調計畫書）。"""
    ld = c["load"]
    h = c.get("hsc")
    sub = lambda k: _para(doc, f"{no}-{k} {LOAD_ITEMS[k - 1]}", 14, bold=True, space_after=4)  # noqa: E731
    num = lambda x, d=1: manual() if x is None else g(x, d)  # noqa: E731
    # 查核表1
    sub(1)
    src = ld.get("wsrc")
    _para(doc, "外界氣象計算資料輸入表" + (f"（{src}）" if src else ""), 12, align=C, space_after=2)
    _para(doc, f"地點：{ld.get('site') or manual()}", 12, space_after=2)
    grid(doc, (3.0, 4.6, 4.6, 4.6), [
        ["項目", "最大乾球溫度", "單日溫度最大溫差", "最大濕球溫度"],
        ["單位", "℃", "℃", "℃"],
        ["採用值", num(ld.get("tdb")), num(ld.get("trange")), num(ld.get("twb"))]], 12, 0.9)
    # 查核表2
    rooms = ld.get("rooms") or []
    _page_break(doc)
    sub(2)
    head = ["區域", "房間名稱", "面積\n(m²)", "室內人員密度\n人/m²", "照明密度\nW/m²", "事務機器\n發熱密度\n顯熱 W/m²",
            f"新鮮外氣量\n{ld.get('oa_unit') or 'm³/hr·人'}", "間隙風量\nACH"]
    rows = [head]
    prev = object()
    for r in rooms:
        z = (r.get("zone") or "").strip()
        rows.append(["^" if z and z == prev else (z or "　"), (r.get("name") or "", L)] +
                    [g(r.get(k), 2) if r.get(k) is not None else "" for k in ("area", "ppl", "light", "equip", "oa", "ach")])
        prev = z
    if not rooms:                                       # 空白表：留列給使用者填
        rows += [["", "", "", "", "", "", "", ""] for _ in range(12)]
    else:
        rows.append([("合計", C), None, g(sum(r.get("area") or 0 for r in rooms), 2), "", "", "", "", ""])
    t = grid(doc, (1.6, 3.6, 1.8, 2.0, 1.8, 2.2, 2.2, 1.8), rows, 10, 0.75)
    _repeat_header(t)
    # 查核表3
    _page_break(doc)
    sub(3)
    pk = ld.get("peak")
    rows = [["時刻", "總空調全熱負荷量 T", "總顯熱空調負荷量 S", "總潛熱空調負荷量 L", "顯熱比"],
            ["", "kW", "kW", "kW", "(=S/T)"]]
    for i, (hr, tt, s, lt, shr) in enumerate(ld.get("rows") or []):
        star = "*" if i == pk else ""
        f1 = lambda x: f"{x:,.1f}" if x is not None else ""  # noqa: E731
        rows.append([hr + star, f1(tt), f1(s), f1(lt), f"{shr:.2f}" if shr is not None else ""])
    t = grid(doc, (2.6, 3.6, 3.6, 3.6, 2.6), rows, 10, 0.62)
    if pk is not None:
        for cell in t.rows[pk + 2].cells:
            for run in (rr for p in cell.paragraphs for rr in p.runs):
                run.font.bold = True
                run.font.color.rgb = RED
    _para(doc, "註：* 為最大空調熱負荷發生時刻。" if pk is not None else f"註：{manual('（逐時負荷未填）')}", 10, space_after=2)
    # 查核表5
    _page_break(doc)
    sub(4)
    hc = c["hc"]
    afc = h["afc"] if h else area
    hour = f"{ld['rows'][pk][0]} 時" if pk is not None else manual()
    kw = lambda x: f"{x:,.1f} kW" if x is not None else manual()  # noqa: E731
    rows = [[("最大空調熱負荷發生時間：", L), (hour, L)],
            [("該時刻最大總空調全熱負荷量：", L), (kw(ld.get("peak_kw")), L)],
            [("該時刻最大總空調室內顯熱負荷量：", L), (kw(ld.get("peak_s")), L)],
            [("該時刻最大總空調室內潛熱負荷量：", L), (kw(ld.get("peak_l")), L)],
            [("該時刻之室內顯熱比：", L), (f"{ld['shr']:.2f}" if ld.get("shr") is not None else manual(), L)],
            [("中央空調總主機容量（USRT）：", L), (f"{g(hc, 2)} USRT", L)],
            [("中央空調總空調面積（m²）：", L), (f"{g(afc, 2)} m²" if afc else manual(), L)],
            [("中央空調主機容量供應面積（m²/USRT）：", L), (f"{afc / hc:.2f}" if afc and hc else manual(), L)],
            [("主機選用與台數計算說明", L), None]]
    sysname = ld.get("sys") or manual("（主機型式）")
    if h and ld.get("peak_rt"):
        ok = h["hsc"] <= h["hscc"] + 1e-9
        op = "≦" if ok else "＞"
        txt = [f"本案總中央空調面積為 {g(afc, 2)} m²，裝機容量合計為 {g(hc, 2)} USRT，平均每冷凍噸服務面積 {afc / hc:.2f} m²/USRT。",
               f"空調負荷計算經動態分析，尖峰需求為 {ld['peak_kw']:,.1f} kW＝{ld['peak_rt']:.2f} USRT，本案選用{sysname}容量共計 "
               f"{g(hc, 2)} USRT，" + ("以符合實際空調負荷需求。" if ok else
                                       f"主機容量超過設計上限（HSC＞{g(h['hscc'], 2)}），請檢討主機容量或於下方說明理由。"), "",
               f"計算檢討說明：HSC＝ACsc÷ACs＝{h['hsc']:.3f} {op} {g(h['hscc'], 2)}，其中",
               f"ACsc：主機最大供應面積基準（m²/USRT）＝AFc÷尖峰負荷＝{g(afc, 2)}÷{ld['peak_rt']:.2f}＝{h['acsc']:.2f}",
               f"ACs：主機設計供應面積（m²/USRT）＝AFc÷ΣHCi＝{g(afc, 2)}÷{g(hc, 2)}＝{h['acs']:.2f}", "",
               f"得 HSC＝{h['acsc']:.2f}÷{h['acs']:.2f}＝{h['hsc']:.3f} {op} {g(h['hscc'], 2)}……{'符合' if ok else '不符合'}"]
    elif h:                                             # 沒附逐時負荷：用手填的 ACsc
        ok = h["hsc"] <= h["hscc"] + 1e-9
        op = "≦" if ok else "＞"
        txt = [f"空調負荷計算經動態分析，尖峰需求為 {kw(ld.get('peak_kw'))}，本案選用{sysname}容量共計 {g(hc, 2)} USRT。", "",
               f"計算檢討說明：HSC＝ACsc÷ACs＝{h['acsc']:.2f}÷{h['acs']:.2f}＝{h['hsc']:.3f} {op} {g(h['hscc'], 2)}"
               f"……{'符合' if ok else '不符合'}",
               f"ACs：主機設計供應面積（m²/USRT）＝AFc÷ΣHCi＝{g(afc, 2)}÷{g(hc, 2)}＝{h['acs']:.2f}"]
    else:
        txt = [f"空調負荷計算經動態分析，尖峰需求為 {kw(ld.get('peak_kw'))}，本案選用{sysname}容量共計 {g(hc, 2)} USRT。",
               f"HSC＝ACsc÷ACs＝{manual('（請填空調總面積 AFc 與逐時負荷）')}"]
    if ld.get("note"):
        txt += ["", ld["note"]]
    rows.append([("\n".join(txt), L), None])
    rows.append([("空調負荷計算軟體程式之說明", L), None])
    rows.append([("　　" + ld["soft"] if ld.get("soft") else manual("（請說明採用之空調負荷計算軟體）"), L), None])
    t = grid(doc, (8.0, 8.6), rows, 11, 0.8)
    t.rows[9].height = Cm(9.0)
    for cell in (t.rows[9].cells[0], t.rows[11].cells[0]):
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
    _para(doc, "", space_after=6)
    sub(5)
    _para(doc, manual("（請附）"), 10)                  # 另起一段：目錄（Word 更新時取整段文字）不會帶到「（請附）」


def _toc_styles(doc, width):
    """Word 更新目錄時套用的「目錄 1／目錄 2」樣式：12 pt、段後 6 pt、點線靠右頁碼；目錄 2 縮排一字。"""
    styles = doc.styles.element
    for sid, name, left in (("TOC1", "toc 1", 0), ("TOC2", "toc 2", 480)):
        if any(s.get(qn("w:styleId")) == sid for s in styles.findall(qn("w:style"))):
            continue
        st = OxmlElement("w:style")
        st.set(qn("w:type"), "paragraph")
        st.set(qn("w:styleId"), sid)
        for tag, val in (("w:name", name), ("w:basedOn", "Normal"), ("w:next", "Normal"), ("w:uiPriority", "39")):
            e = OxmlElement(tag)
            e.set(qn("w:val"), val)
            st.append(e)
        ppr = OxmlElement("w:pPr")
        tabs = OxmlElement("w:tabs")
        tab = OxmlElement("w:tab")
        tab.set(qn("w:val"), "right")
        tab.set(qn("w:leader"), "dot")
        tab.set(qn("w:pos"), str(width))
        tabs.append(tab)
        ppr.append(tabs)
        sp = OxmlElement("w:spacing")
        sp.set(qn("w:before"), "0")
        sp.set(qn("w:after"), "120")
        ppr.append(sp)
        if left:
            ind = OxmlElement("w:ind")
            ind.set(qn("w:left"), str(left))
            ppr.append(ind)
        st.append(ppr)
        rpr = OxmlElement("w:rPr")
        for tag in ("w:sz", "w:szCs"):
            e = OxmlElement(tag)
            e.set(qn("w:val"), "24")
            rpr.append(e)
        st.append(rpr)
        styles.append(st)


def _set_outline(p, level):
    ppr = p._p.get_or_add_pPr()
    for e in ppr.findall(qn("w:outlineLvl")):
        ppr.remove(e)
    e = OxmlElement("w:outlineLvl")
    e.set(qn("w:val"), str(level))
    anchor = next((c for c in ppr if c.tag in (qn("w:divId"), qn("w:cnfStyle"), qn("w:rPr"), qn("w:sectPr"),
                                                qn("w:pPrChange"))), None)
    (anchor.addprevious(e) if anchor is not None else ppr.append(e))


def _ac_toc(doc, at, sec):
    """空調計算書目錄 = Word 目錄功能變數 { TOC \\u \\h \\z }（依段落大綱階層）。
    章標題（1.～6.）設大綱階層 1、小節（4-1～4-3、5-1～5-5）設階層 2；頁碼要 Word 排版後才知道，
    先放「○」並設定開檔時更新功能變數。之後新增章節：段落設大綱階層 1／2（或套用標題樣式），按 F9 就會列入目錄。"""
    from eewh_bers.suite.gui import official as O
    sub = re.compile(rf"^({sec['eff']}|{sec['draw']}|{sec['load']})-\d\s")
    entries = []
    started = False
    for p in doc.paragraphs:
        if p._p is at._p:
            started = True
            continue
        if not started:
            continue
        t = p.text.strip()
        bold = any(r.bold for r in p.runs if r.text.strip())
        size = max((r.font.size.pt for r in p.runs if r.text.strip() and r.font.size), default=0)
        if bold and size >= 14 and re.match(r"^\d\.(?=\S)", t):
            level = 1
        elif bold and sub.match(t):
            level = 2
        else:
            continue
        _set_outline(p, level - 1)
        entries.append((level, t))
    if not entries:
        return
    width = 9638
    _toc_styles(doc, width)
    rpr = OxmlElement("w:rPr")
    fonts = OxmlElement("w:rFonts")
    fonts.set(qn("w:eastAsia"), KAI)
    rpr.append(fonts)
    paras = []
    for level, t in entries:
        p = OxmlElement("w:p")
        ppr = OxmlElement("w:pPr")
        ps = OxmlElement("w:pStyle")
        ps.set(qn("w:val"), f"TOC{level}")
        ppr.append(ps)
        p.append(ppr)
        p.append(O._new_run(rpr, t))
        tab = OxmlElement("w:r")
        tab.append(copy.deepcopy(rpr))
        tab.append(OxmlElement("w:tab"))
        p.append(tab)
        p.append(O._new_run(rpr, "○"))
        paras.append(p)
    begin, instr, separate, _result, end = O.field_runs(rpr, "TOC \\u \\h \\z", "")
    first = paras[0]
    for k, r in enumerate((begin, instr, separate)):
        first.insert(1 + k, r)
    paras[-1].append(end)
    for p in paras:
        at._p.addprevious(p)
    at._p.getparent().remove(at._p)
    O.update_fields_on_open(doc)


def _eff_text(doc, bks, it, rep):
    """4-1：中央 EAC 代入式、RS42、個別 EAC、總系統得分。"""
    k = 1
    rs_txt = None
    if it is not None:
        f = it.formula.replace("−", "-")
        rs_txt = (it.key, f)

    def rs_line(eac, key_suffix):
        if not rs_txt:
            return
        key, f = rs_txt
        val = _eval_rs(f, eac)
        expr = f.replace("EAC", f"{eac:.2f}")
        _para(doc, f"{key}{key_suffix}＝(Σ{key}i×AFci)÷ΣAFci，i=1~n　{key}{key_suffix}＝{expr}={val:.2f}" if val is not None
              else f"{key}{key_suffix}＝{f}", 10.5, space_after=6)

    for b in bks:
        c = b.get("central")
        if c:
            lab = f"（{b.get('label')}）" if len(bks) > 1 else ""
            _para(doc, f"{k}. 中央空調系統節能效率EAC 計算{lab}", 11, bold=True, space_after=2)
            k += 1
            bw = "BW×" if abs(c["bw"] - 1) > 1e-9 or c["rule"] in ("2024",) else ""
            _para(doc, f"EAC1={bw}{{ PRs ×【Σ(HCi×COPci)÷[Σ(HCi×COPi)x Hti]】+PRf ×【Σ(PFi)÷Σ(PFci)】+PRp×"
                       "【Σ(PRi)÷Σ(PRci)】+PRt ×【Σ(PTi)÷Σ(PTci)】}-R", 10.5, space_after=2)
            hcop = g(sum(e["hc"] * e["copc"] for _, e in c["units"]), 2)
            den = "+".join(f"{g(e['hc'] * e['cop'], 2)}x{g(e['ht'] * e['rej'], 2)}" for _, e in c["units"])
            pre = f"{g(c['bw'], 2)}×" if bw else ""
            _para(doc, f"EAC={pre}{{{c['prs']:.3f}×[{hcop}/({den})]+({c['prf']:.3f}×{c['rf']:.3f})+({c['prp']:.3f}×"
                       f"{c['rp']:.3f})+({c['prt']:.3f}×1)}}-{c['r_sum']:.3g}={c['eac']:.2f}", 10.5, color=RED, space_after=2)
            if bw:
                _para(doc, f"本案建築物立面透光開窗率{'<' if c['bw'] == 1 else '≧'}50%，故BW={g(c['bw'], 2)}。", 10.5, space_after=2)
            rs_line(c["eac"], "’")
        ind = b.get("indiv")
        if ind:
            _para(doc, f"{k}. 個別空調系統節能效率EAC 計算", 11, bold=True, space_after=2)
            k += 1
            _para(doc, f"EAC2={ind['formula']}", 10.5, space_after=2)
            ar = ind["ratios"]
            _para(doc, f"個別空調EAC：Ar1={g(ar.get(1, 0), 3)}、Ar2={g(ar.get(2, 0), 3)}、Ar3={g(ar.get(3, 0), 3)}、"
                       f"Ar4={g(ar.get(4, 0), 3)}　EAC2={ind['eac']:.2f}", 10.5, color=RED, space_after=2)
            rs_line(ind["eac"], "’’")
    parts = [p for b in bks for p in (b.get("parts") or [])]
    _para(doc, f"{k}. 總系統得分", 11, bold=True, space_after=2)
    eac = rep.outputs.get("eac")
    if eac is None and parts and sum(a for _, _, a in parts) > 0:  # 方法沒輸出總 EAC（如 RN 性能效益）→ 依面積加權
        eac = sum(x * a for _, x, a in parts) / sum(a for _, _, a in parts)
    if len(parts) > 1 and eac is not None:
        sub = "+".join(f"{x:.2f}×{g(a, 2)}" for _, x, a in parts)
        den = "+".join(g(a, 2) for _, _, a in parts)
        _para(doc, f"EAC =({sub})/({den})={eac:.2f}", 10.5, color=RED, space_after=2)
    if eac is not None:
        s = f"空調系統節能加權計算後EAC＝{eac:.2f}"
        if it is not None:
            s += f" , {it.key} ＝{it.score:.2f}。"
        _para(doc, s, 10.5, space_after=6)
    for b in bks:
        c = b.get("central")
        h = c and c.get("hsc")
        if h:
            _para(doc, f"{k + 1}. 主機容量設計HSC 說明", 11, bold=True, space_after=2)
            _para(doc, f"HSC=ACsc÷Acs={h['hsc']:.2f}（基準 ≦{h['hscc']}）。", 10.5, space_after=2)
            break


def _eval_rs(f, eac):
    try:
        expr = f.replace("×", "*").replace("EAC", f"({eac})")
        if not re.fullmatch(r"[\d\.\s\(\)\*\-\+/]+", expr):
            return None
        return eval(expr, {"__builtins__": {}}, {})  # noqa: S307 — 僅限數字運算式
    except Exception:  # noqa: BLE001
        return None


# ================================================================== 進入點
def extra_for(m, rep) -> str | None:
    """評定書之外另附的空調系統節能計算書（評定書附錄二）；沒有回傳 None。"""
    key = template_for(m, rep)
    if key in (None, "ac", "ac_rs", "空調2019", "空調2019更新") or rep is None or not CB.books_of([(m, None, rep)]):
        return None
    return ac_key(m, rep)


def export_document(path, m, v, rep, info, key=None) -> str | None:
    """依方法選範本並輸出；回傳範本代碼（None 表示此方法沒有對應範本）。key 指定時輸出該範本（空調計算書附件）。"""
    key = key or template_for(m, rep)
    if key is None:
        return None
    v = {**M.defaults(m.fields), **(v or {})}
    if rep is not None and "rule23" in rep.data and key in B23_KEYS:    # 2023 分項評估法
        from eewh_bers.suite.gui import off_eewh
        off_eewh.build(path, m, v, rep, info, key)
    elif key in ("E-BERSe2024", "E-BERSe2022"):
        from eewh_bers.suite.gui import off_eberse
        off_eberse.build(path, m, v, rep, info, key)
    elif key in ("BERSe2024", "BERSe2022"):
        from eewh_bers.suite.gui import off_berse
        off_berse.build(path, m, v, rep, info, key)
    elif key == "BC2023+BERSn2024":
        from eewh_bers.suite.gui import off_bersn
        off_bersn.build(path, m, v, rep, info, key)
    elif key == "RS2023+R-BERSn2024":
        from eewh_bers.suite.gui import off_rbersn
        off_rbersn.build(path, m, v, rep, info, key)
    elif key in ("BC2023+BERSn2022", "BC2019+BERSn2022"):
        from eewh_bers.suite.gui import off_bersn22
        off_bersn22.build(path, m, v, rep, info, key)
    elif key == "RN2019減碳":
        from eewh_bers.suite.gui import off_rn19
        off_rn19.build(path, m, v, rep, info, key)
    elif key in ("RN2019性能BC", "RN2015性能2015BC"):
        from eewh_bers.suite.gui import off_rnperf
        off_rnperf.build(path, m, v, rep, info, key)
    elif key in EEWH_KEYS.values():
        from eewh_bers.suite.gui import off_eewh
        off_eewh.build(path, m, v, rep, info, key)
    elif key in ("空調2019", "空調2019更新"):
        from eewh_bers.suite.gui import off_ac19
        off_ac19.build(path, m, v, rep, info, key)
    else:
        build_ac(path, m, v, rep, info, rs=key == "ac_rs")
    from eewh_bers.suite.gui import official as O
    O.clean_examples(path)                              # 總表算例格的範本舊結果
    from eewh_bers.suite.gui.fonts import unify_docx
    unify_docx(path)                                     # 中文標楷體、英數 Times New Roman
    return key
