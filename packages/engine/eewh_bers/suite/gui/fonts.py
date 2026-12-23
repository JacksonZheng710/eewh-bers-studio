"""輸出檔字型統一：中文標楷體、英文與數字 Times New Roman；符號上標／下標。

官方製作格式範本本身混用新細明體、Arial、Calibri 與佈景主題字型，填完後再整份改寫：
每個 w:rFonts 設 ascii/hAnsi/cs = Times New Roman、eastAsia = 標楷體（去掉 *Theme 屬性，否則佈景主題會蓋過），
docDefaults 補上同樣設定（沒指定字型的文字也會套用），佈景主題字型一併改掉作為後備。
符號字型（Wingdings 勾選框、Symbol、Cambria Math 等）保留，不然符號會變亂碼。
"""
import io
import re
import shutil
import tempfile
import zipfile
from pathlib import Path

KAI = "標楷體"
TNR = "Times New Roman"
KEEP = ("symbol", "wingdings", "webdings", "cambria math", "segoe ui symbol", "segoe ui emoji", "marlett", "ms gothic",
        "ms mincho", "mt extra")

_RFONTS = re.compile(r"<w:rFonts\b([^>]*?)(/?)>")
_ATTR = re.compile(r'(w:[A-Za-z]+)="([^"]*)"')
_PARTS = re.compile(r"word/(document|styles|stylesWithEffects|numbering|footnotes|endnotes|header\d*|footer\d*)\.xml$")
RFONTS = f'<w:rFonts w:ascii="{TNR}" w:hAnsi="{TNR}" w:eastAsia="{KAI}" w:cs="{TNR}"/>'


def _keep(attrs: dict) -> bool:
    return any(attrs.get(k, "").strip().lower().startswith(KEEP) for k in ("w:ascii", "w:hAnsi", "w:eastAsia"))


def _rfonts(m: re.Match) -> str:
    attrs = dict(_ATTR.findall(m.group(1)))
    if _keep(attrs):
        return m.group(0)
    out = {k: v for k, v in attrs.items() if not k.endswith(("Theme", "theme"))}
    out.update({"w:ascii": TNR, "w:hAnsi": TNR, "w:eastAsia": KAI, "w:cs": TNR})
    return "<w:rFonts " + " ".join(f'{k}="{v}"' for k, v in out.items()) + m.group(2) + ">"


def _defaults(xml: str) -> str:
    """styles.xml：docDefaults 一定有 rFonts（沒指定字型的文字照這個顯示）。"""
    m = re.search(r"<w:rPrDefault>(.*?)</w:rPrDefault>", xml, re.S)
    if m:
        inner = m.group(1)
        if "<w:rFonts" in inner:
            return xml
        if "<w:rPr>" in inner:
            new = inner.replace("<w:rPr>", "<w:rPr>" + RFONTS, 1)
        elif "<w:rPr/>" in inner:
            new = inner.replace("<w:rPr/>", f"<w:rPr>{RFONTS}</w:rPr>", 1)
        else:
            new = f"<w:rPr>{RFONTS}</w:rPr>" + inner
        return xml[:m.start(1)] + new + xml[m.end(1):]
    blk = f"<w:rPrDefault><w:rPr>{RFONTS}</w:rPr></w:rPrDefault>"
    if "<w:docDefaults>" in xml:
        return xml.replace("<w:docDefaults>", "<w:docDefaults>" + blk, 1)
    if "<w:docDefaults/>" in xml:
        return xml.replace("<w:docDefaults/>", f"<w:docDefaults>{blk}</w:docDefaults>", 1)
    return re.sub(r"(<w:styles\b[^>]*>)", r"\1<w:docDefaults>" + blk + "</w:docDefaults>", xml, count=1)


def _theme(xml: str) -> str:
    xml = re.sub(r'(<a:(?:major|minor)Font>\s*<a:latin typeface=")[^"]*(")', rf"\g<1>{TNR}\2", xml)
    xml = re.sub(r'(<a:(?:major|minor)Font>(?:(?!</a:(?:major|minor)Font>).)*?<a:ea typeface=")[^"]*(")',
                 rf"\g<1>{KAI}\2", xml, flags=re.S)
    return re.sub(r'(<a:font script="Hant" typeface=")[^"]*(")', rf"\g<1>{KAI}\2", xml)


def fix_xml(name: str, xml: str) -> str:
    if name.startswith("word/theme/"):
        return _theme(xml)
    xml = _RFONTS.sub(_rfonts, xml)
    if name in ("word/styles.xml", "word/stylesWithEffects.xml"):
        return _defaults(xml)
    return scripts_xml(xml) if name != "word/numbering.xml" else xml


def _rewrite(src, dst) -> None:
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for it in zin.infolist():
            data = zin.read(it.filename)
            if _PARTS.match(it.filename) or re.match(r"word/theme/theme\d*\.xml$", it.filename):
                data = fix_xml(it.filename, data.decode("utf-8")).encode("utf-8")
            zout.writestr(it, data)


def unify_docx(path) -> None:
    """就地改寫 .docx 的字型；path 可為檔名或已寫入的 BytesIO（Excel 輸出用）。"""
    if hasattr(path, "write"):
        src = io.BytesIO(path.getvalue())
        path.seek(0)
        path.truncate()
        _rewrite(src, path)
        return
    path = Path(path)
    with tempfile.NamedTemporaryFile(delete=False, suffix=".docx", dir=path.parent) as tmp:
        tmp_path = Path(tmp.name)
    try:
        _rewrite(path, tmp_path)
        shutil.move(str(tmp_path), str(path))
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


# ------------------------------------------------------------------ Excel
def _east(ch: str) -> bool:
    """標楷體負責的字：中日文、全形符號、℃ 等（U+2000 以上）；拉丁、希臘、數字、×÷ 用 Times New Roman。"""
    return ord(ch) >= 0x2000


def split_script(text: str):
    """切成 [(片段, 是否中文)]；空白與換行併入前一段（不單獨成段，否則 Excel 判定檔案損毀）。"""
    segs = []
    for ch in text:
        if ch.isspace():
            if segs:
                segs[-1][0] += ch
            else:
                segs.append([ch, None])
            continue
        e = _east(ch)
        if segs and segs[-1][1] in (e, None):
            segs[-1][0] += ch
            segs[-1][1] = e
        else:
            segs.append([ch, e])
    return [(t, bool(e)) for t, e in segs]


def unify_xlsx(wb) -> None:
    """每格依文字切成中文（標楷體）／英數（Times New Roman）的 rich text；純數字格設 Times New Roman。"""
    from copy import copy
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont

    def inline(base, east, va=None):
        va = {"sup": "superscript", "sub": "subscript"}.get(va) or base.get("vertAlign")
        return InlineFont(rFont=KAI if east else TNR, sz=base.get("sz"), b=base.get("b"), i=base.get("i"),
                          color=base.get("color"), u=base.get("u"), strike=base.get("strike"), vertAlign=va)

    def font_dict(f):
        return dict(sz=f.sz, b=f.b or None, i=f.i or None, color=f.color, u=f.u, strike=f.strike or None)

    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                v = c.value
                if v is None or c.data_type == "f" or (isinstance(v, str) and v.startswith("=")):
                    continue
                if isinstance(v, (int, float)):
                    if c.font.name != TNR:
                        f = copy(c.font); f.name = TNR; c.font = f
                    continue
                if isinstance(v, CellRichText):
                    out = CellRichText()
                    base_cell = font_dict(c.font)
                    for blk in v:
                        if isinstance(blk, TextBlock):
                            fb = blk.font
                            base = dict(sz=fb.sz or base_cell["sz"], b=fb.b, i=fb.i, color=fb.color, u=fb.u,
                                        strike=fb.strike, vertAlign=fb.vertAlign)
                            txt = blk.text
                        else:
                            base, txt = base_cell, str(blk)
                        for t, e, va in split_runs(txt):
                            out.append(TextBlock(inline(base, e, va), t))
                    c.value = out
                    continue
                if not isinstance(v, str):
                    continue
                segs = split_runs(v)
                f = copy(c.font)
                if len(segs) <= 1 and not (segs and segs[0][2]):
                    f.name = KAI if (segs and segs[0][1]) else TNR
                    c.font = f
                    continue
                f.name = KAI if any(e for _, e, _ in segs) else TNR
                c.font = f
                base = font_dict(c.font)
                c.value = CellRichText([TextBlock(inline(base, e, va), t) for t, e, va in segs])


# ------------------------------------------------------------------ 上標／下標
# 只轉換確定是符號的字（白名單），設備編號（IU-36、CH-01）、RS41、B1F 等不動。
_GEN = r"(?:max|min|[a-z]{1,3}\d{0,2}|\d{1,2}[a-z]?)"          # 全大寫符號的下標：EUIg、PFci、AFc1、EAC2
_SUB_BASES = {
    **{b: _GEN for b in ("EUI", "AEUI", "EEUI", "LEUI", "CEI", "PF", "PP", "PR", "PT", "PW", "COP", "HC", "HT", "HS",
                         "HSC", "SA", "SW", "LPD", "AF", "AFI", "AC", "BD", "EAC", "EL", "EEV", "EV", "IE", "WI", "GI",
                         "CT", "PI", "SDI", "SF", "EHW", "FM", "CF")},
    "Af": r"(?:[ciu]\d{0,2}|\d{1,2})", "Ac": "s", "Ht": "i", "Hs": r"[ab][i\d]", "Tac": r"(?:i|\d{1,2})", "Tl": "i",
    "Lp": r"(?:[ab]j?|i|\d)", "Lf": r"(?:i|\d)", "Ls": r"(?:i|\d)", "Rg": "c", "Rv": "i", "Nr": "i", "Ar": r"\d",
    "Req": r"(?:c|min)", "SCORE": "EE",
}
_SUB_EXACT = {"Xi", "Yi", "Zi", "Gi", "Gic", "Ai", "Ck", "Qs", "Qc", "Qe", "Qi", "Qn", "Es", "Ea", "Eb", "Rs", "Rw",
              "Ra", "Rb", "Rc", "Ws", "Wr", "Wd", "Wt", "Wf", "Wi", "Pf", "Pp", "Ps", "Pt", "Pa1", "Pai", "Pb1", "Pbi",
              "Fa1", "Fai", "Fb1", "Fbi", "Fd", "Mc", "Mr", "Nf", "Ns", "Sr", "Lw", "Li", "Vp", "Vt", "cp",
              "ri", "rj", "ni", "nij", "wij", "yi", "ai", "bi"}
_SUB_RE = {b: re.compile(re.escape(b) + "(" + s + r"(?:-\d+)?)") for b, s in _SUB_BASES.items()}
_TOKEN = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z0-9]+")
_GREEK = re.compile(r"([α-λν-ωΑ-ΡΤ-Ω])(\d{1,2}|[a-z]{1,3}(?![A-Za-z0-9]))")   # β1、α10、ηc（不含 μ、Σ）
_UNIT = re.compile(r"(?:\d*(?:\.\d+)?)(?:mm|cm|km|hm|k|h)?m([23])")            # m2、m3、2m3/hm2 → 上標


def _token_marks(tok: str):
    """一個英數字串內要上／下標的範圍 [(起, 迄, 'sup'|'sub')]（相對位置）。"""
    m = _UNIT.fullmatch(tok)
    if m:
        return [(m.start(1), m.end(1), "sup")]
    out = [(m.start(1), m.end(1), "sub") for m in re.finditer(r"CO(2)", tok)]          # CO2、kgCO2、CO2e
    if out:
        return out
    if re.fullmatch(r"[abr]\d{1,2}", tok):                                          # 係數 a0、b1、r12
        return [(1, len(tok), "sub")]
    if tok in _SUB_EXACT:
        return [(1, len(tok), "sub")]
    for b in sorted(_SUB_BASES, key=len, reverse=True):
        if tok.startswith(b) and _SUB_RE[b].fullmatch(tok):
            return [(len(b), len(tok), "sub")]
    return []


def script_marks(text: str):
    """整段文字要上／下標的位置 [(起, 迄, 'sup'|'sub')]。"""
    marks = []
    for m in _TOKEN.finditer(text):
        tok, s = m.group(0), m.start()
        hy = re.match(r"-\d+(?![A-Za-z0-9])", text[m.end():])                      # Afc1-1、EAC1-1
        got = _token_marks(tok + hy.group(0)) if hy and tok[-1].isdigit() else []
        if got:
            tok = tok + hy.group(0)
        else:
            got = _token_marks(tok)
        marks += [(s + a, s + b, k) for a, b, k in got]
    for m in _GREEK.finditer(text):
        if m.start() and text[m.start() - 1].isalnum() and ord(text[m.start() - 1]) < 0x80:
            continue
        marks.append((m.start(2), m.end(2), "sub"))
    return sorted(marks)


def split_runs(text: str):
    """切成 [(片段, 是否中文, 上下標)]，上下標為 None／'sup'／'sub'；空白併入前一段（不單獨成段）。"""
    va = [None] * len(text)
    for a, b, k in script_marks(text):
        for i in range(a, b):
            va[i] = k
    segs = []
    for ch, v in zip(text, va):
        if ch.isspace():
            if segs:
                segs[-1][0] += ch
            else:
                segs.append([ch, None, None])
            continue
        key = (_east(ch), v)
        if segs and (segs[-1][1] is None or (segs[-1][1], segs[-1][2]) == key):
            segs[-1][0] += ch
            segs[-1][1], segs[-1][2] = key
        else:
            segs.append([ch, *key])
    return [(t, bool(e), v) for t, e, v in segs]


_SIMPLE_RUN = re.compile(r"(<w:r\b[^>]*>)(<w:rPr>(?:(?!</w:rPr>).)*</w:rPr>)?(<w:t(?: [^>]*)?>)([^<]*)</w:t></w:r>"
                         r"|<w:p\b|</w:p>|<w:r\b|<w:tab\b|<w:br\b|<w:sym\b|<w:fldSimple\b", re.S)
_VA_AFTER = ("rtl", "cs", "em", "lang", "eastAsianLayout", "specVanish", "oMath")


def _with_va(rpr: str, va: str) -> str:
    tag = f'<w:vertAlign w:val="{"superscript" if va == "sup" else "subscript"}"/>'
    if not rpr:
        return f"<w:rPr>{tag}</w:rPr>"
    m = re.search(r"<w:(?:%s)\b" % "|".join(_VA_AFTER), rpr)
    pos = m.start() if m else len(rpr) - len("</w:rPr>")
    return rpr[:pos] + tag + rpr[pos:]


def _esc(t: str) -> str:
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def scripts_xml(xml: str) -> str:
    """把同一段落內連續的純文字 run 接起來找符號，該上標／下標的字切成獨立 run 並加 w:vertAlign。
    原本已有上下標設定的 run 不動。"""
    import html
    out, last, chain = [], 0, []

    def flush():
        if not chain:
            return
        text = "".join(c[4] for c in chain)
        marks = script_marks(text)
        if not marks:
            chain.clear()
            return
        va = [None] * len(text)
        for a, b, k in marks:
            for i in range(a, b):
                va[i] = k
        pos = 0
        for m, r_open, rpr, t_open, t in chain:
            seg, pos = va[pos:pos + len(t)], pos + len(t)
            if not any(seg) or "<w:vertAlign" in rpr:
                continue
            parts, i = [], 0
            while i < len(t):
                j = i
                while j < len(t) and seg[j] == seg[i]:
                    j += 1
                parts.append((t[i:j], seg[i]))
                i = j
            new = "".join(f'{r_open}{_with_va(rpr, v) if v else rpr}<w:t xml:space="preserve">{_esc(s)}</w:t></w:r>'
                          for s, v in parts)
            repl.append((m.start(), m.end(), new))
        chain.clear()

    repl = []
    for m in _SIMPLE_RUN.finditer(xml):
        if m.group(1) is None:
            flush()
            continue
        chain.append((m, m.group(1), m.group(2) or "", m.group(3), html.unescape(m.group(4))))
    flush()
    for s, e, new in repl:
        out.append(xml[last:s]); out.append(new); last = e
    out.append(xml[last:])
    return "".join(out)
