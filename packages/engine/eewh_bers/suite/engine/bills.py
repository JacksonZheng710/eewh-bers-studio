"""BERSe 用電數據信賴度檢驗（雙月電費單）與免評估分區明細。

官方評定書「BERSe用電數據信賴度檢驗」表：
- 日平均用電 = 該期用電度數 ÷ 該期天數；
- 日平均用電變動率 = |E − C| ÷ max(C, E)（表頭「以 C、E 兩者中較大者為分母」）；
- 各期最大變動率 < 50%、年變動率 < 20% 為合格；
- TE 取兩年平均年用電量（2024 BERS 手冊 p.79：連續 24 個月平均）。
註：2024 BERS 手冊 p.53 文字以前一年為分母，與評定書表頭不同；本軟體依評定書表頭計算，另列手冊算法供參。
"""
from __future__ import annotations

from dataclasses import dataclass, field

MONTH_LIMIT = 0.50
YEAR_LIMIT = 0.20


def _var(a, b):
    m = max(a, b)
    return abs(b - a) / m if m > 0 else 0.0


@dataclass
class BillRow:
    period: str
    days: float
    b: float          # 前一年兩月用電
    d: float          # 後一年兩月用電

    @property
    def c(self):
        return self.b / self.days if self.days else 0.0

    @property
    def e(self):
        return self.d / self.days if self.days else 0.0

    @property
    def var(self):
        return _var(self.c, self.e)

    @property
    def var_manual(self):          # 手冊 p.53：以前一年為分母
        return abs(self.e - self.c) / self.c if self.c else 0.0


@dataclass
class BillCheck:
    rows: list
    y1: str = ""
    y2: str = ""
    notes: list = field(default_factory=list)

    @property
    def days(self):
        return sum(r.days for r in self.rows)

    @property
    def tot_b(self):
        return sum(r.b for r in self.rows)

    @property
    def tot_d(self):
        return sum(r.d for r in self.rows)

    @property
    def c_year(self):
        return self.tot_b / self.days if self.days else 0.0

    @property
    def e_year(self):
        return self.tot_d / self.days if self.days else 0.0

    @property
    def te(self):
        return (self.tot_b + self.tot_d) / 2

    @property
    def var_max(self):
        return max((r.var for r in self.rows), default=0.0)

    @property
    def var_year(self):
        return _var(self.c_year, self.e_year)

    @property
    def ok_month(self):
        return self.var_max < MONTH_LIMIT

    @property
    def ok_year(self):
        return self.var_year < YEAR_LIMIT


def bill_check(rows, y1="", y2="") -> BillCheck | None:
    """rows：[{period, days, kwh1, kwh2}]；沒有任何用電度數時回傳 None。"""
    out = []
    for r in rows or []:
        b, d = float(r.get("kwh1") or 0), float(r.get("kwh2") or 0)
        if b <= 0 and d <= 0:
            continue
        days = float(r.get("days") or 0)
        if days <= 0:
            raise ValueError(f"電費單「{r.get('period') or '?'}」請輸入天數")
        if b <= 0 or d <= 0:
            raise ValueError(f"電費單「{r.get('period') or '?'}」兩年的用電度數都要填")
        out.append(BillRow(str(r.get("period") or "").strip(), days, b, d))
    if not out:
        return None
    return BillCheck(out, str(y1 or "").strip(), str(y2 or "").strip())


@dataclass
class Exempt:
    name: str
    area: float
    enk: float
    basis: str = ""


def exempt_list(rows) -> list:
    """免評估分區明細：[{name, area, enk, basis}]，面積或耗電為 0 的空列略過。"""
    out = []
    for r in rows or []:
        a, e = float(r.get("area") or 0), float(r.get("enk") or 0)
        if a > 0 or e > 0:
            out.append(Exempt(str(r.get("name") or "免評估分區").strip(), a, e, str(r.get("basis") or "").strip()))
    return out
