"""通用表單規格、計算報告與方法登錄表。

每個「評估方法」= 版本 × 建築類型 × 方法，提供欄位規格 fields 與計算函式 compute(values) -> Report。
GUI 依 fields 自動產生表單，因此新增版本只要在 methods/ 加登錄即可。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional


@dataclass
class F:
    key: str
    label: str
    kind: str = "float"          # float / int / choice / bool / text / table / header
    default: Any = 0.0
    options: Any = None          # choice: list；table: 欄位 [F, ...]
    unit: str = ""
    tip: str = ""
    decimals: int = 3
    optional: bool = False       # float 可留空（None）
    rows: int = 3                # table 預設列數
    show: tuple = ()             # 顯示條件 ((key, (值, ...)), ...)，全部成立才顯示；header 控制整張卡片
    guide: str = ""              # header：白話填寫說明（資料從哪裡來）；tip 則放公式，滑鼠停留顯示
    fold: bool = False           # header：選填卡片，預設收合
    hint: str = ""               # text：輸入框灰色提示文字
    multiline: bool = False      # text：多行輸入框
    row_labels: tuple = ()       # table：固定列（列標題，例：24 個時段），不可增刪列


def H(title: str, tip: str = "", show: tuple = (), guide: str = "", fold: bool = False) -> F:
    return F("_h_" + title, title, "header", tip=tip, show=show, guide=guide, fold=fold)


def visible(f: F, v: dict) -> bool:
    return all(v.get(k) in vals for k, vals in f.show)


@dataclass
class Report:
    title: str
    sections: list = field(default_factory=list)      # [(標題, [(項目, 值, 單位/說明)], 欄名或 None)]
    checks: list = field(default_factory=list)        # [(項目, 通過, 細節)]
    notes: list = field(default_factory=list)
    summary: list = field(default_factory=list)       # [(標籤, 值)] 醒目顯示
    outputs: dict = field(default_factory=dict)       # 可帶入其他方法的值 {eac: .., el: ..}
    books: list = field(default_factory=list)         # 計算書用原始資料（空調節能計算書匯出）
    data: dict = field(default_factory=dict)          # 評定書用原始資料（引擎輸入／結果）

    def sec(self, title, rows):
        self.sections.append((title, rows, None))
        return self

    def table(self, title, headers, rows):
        self.sections.append((title, rows, headers))
        return self


@dataclass
class Method:
    edition: str
    btype: str
    name: str
    fields: list
    compute: Callable[[dict], Report]
    desc: str = ""

    @property
    def mid(self):
        return f"{self.edition}|{self.btype}|{self.name}"


REGISTRY: list[Method] = []


def register(edition, btype, name, fields, desc="", pre=None):
    """pre(v, rep)：計算前先由設備資料算出 EAC／EL／EEV 寫回 v；其計算過程併入報告。"""
    def deco(fn):
        comp = fn
        if pre:
            def comp(v, fn=fn):
                v = dict(v)
                tmp = Report("")
                pre(v, tmp)
                rep = fn(v)
                head = [s for s in tmp.sections if s[0] == "效率指標彙整"]
                rep.sections = head + rep.sections + [s for s in tmp.sections if s[0] != "效率指標彙整"]
                rep.checks += tmp.checks
                rep.notes += tmp.notes
                rep.books = tmp.books + rep.books
                rep.data = {**tmp.data, **rep.data}
                rep.outputs = {**tmp.outputs, **rep.outputs}   # 方法本身的結果優先
                return rep
        def full(v, comp=comp):              # 舊專案檔缺少後來新增的欄位 → 補表單預設值
            return comp({**defaults(fields), **v})
        REGISTRY.append(Method(edition, btype, name, fields, full, desc))
        return fn
    return deco


def editions():
    seen = []
    for m in REGISTRY:
        if m.edition not in seen:
            seen.append(m.edition)
    return seen


def btypes(edition):
    seen = []
    for m in REGISTRY:
        if m.edition == edition and m.btype not in seen:
            seen.append(m.btype)
    return seen


def methods(edition, btype):
    return [m for m in REGISTRY if m.edition == edition and m.btype == btype]


def find(mid) -> Optional[Method]:
    for m in REGISTRY:
        if m.mid == mid:
            return m
    return None


def defaults(fields) -> dict:
    v = {}
    for f in fields:
        if f.kind == "header":
            continue
        if f.kind == "table":
            v[f.key] = []
        elif f.kind == "choice" and f.default in (None, 0.0):
            v[f.key] = f.options[0]
        else:
            v[f.key] = f.default
    return v


def fmt(x, d=3):
    if x is None:
        return "—"
    if isinstance(x, bool):
        return "是" if x else "否"
    if isinstance(x, (int, float)):
        if x != x:
            return "—"
        return f"{x:,.{d}f}"
    return str(x)
