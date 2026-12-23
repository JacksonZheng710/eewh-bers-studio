"""2026 年版 EEWH（BC、RS、EB&RN）「建築能效指標」：BERS 得分換算、門檻與基本規定。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from eewh_bers.suite.engine import bers as B
from eewh_bers.suite.engine.ebrn import rs_from_score

# BERSn 不適用之類組：全面 LED 照明 → 80 分，否則 50 分
NOT_APPLICABLE = ("C-1", "C-2 倉儲", "F-4", "H-2 農舍", "I")

# 門檻（2026 BC 式2-3.4a、b）：公有建築 SCOREEE ≥ 80；民間建築 ≥ 75。RS、GF 手冊無得分門檻，只有外殼三項
THRESHOLD = {"公有": 80, "民間": 75}

# 六大指標總分分級（僅供對照）
TOTAL_GRADES = {
    "BC": ((42, "銅級"), (50, "銀級"), (58, "黃金級"), (71, "鑽石級")),
    "RS": ((50, "銅級"), (58, "銀級"), (66, "黃金級"), (79, "鑽石級")),
}


def hwsc(hwa: float) -> float:
    """STEP1 屋頂透光天窗：HWa<30 → 0.35；30≤HWa<230 → 0.35−0.001(HWa−30)；≥230 → 0.15。"""
    if hwa < 30:
        return 0.35
    if hwa < 230:
        return 0.35 - 0.001 * (hwa - 30)
    return 0.15


@dataclass
class EnvelopeCheck:
    uar: Optional[float] = None     # 屋頂平均熱傳透率
    hws: Optional[float] = None     # 屋頂透光天窗日射透過率
    hwa: float = 0.0                # 天窗面積
    rvi: Optional[float] = None     # 外遮陽／可見光反射率

    def items(self) -> list[tuple[str, bool, str]]:
        out = []
        if self.uar is not None:
            out.append(("屋頂 Uar < 0.8", self.uar < 0.8, f"Uar = {self.uar:.3f}"))
        if self.hws is not None:
            c = hwsc(self.hwa)
            out.append((f"天窗 HWs < HWsc ({c:.3f})", self.hws < c, f"HWs = {self.hws:.3f}"))
        if self.rvi is not None:
            out.append(("玻璃可見光反射率 Rvi < 0.2", self.rvi < 0.2, f"Rvi = {self.rvi:.3f}"))
        return out

    def ok(self) -> bool:
        return all(i[1] for i in self.items())


@dataclass
class Eewh2026Result:
    kind: str
    score: float
    rs3: float
    threshold: Optional[int]
    passed: bool
    envelope: list = field(default_factory=list)
    notes: list = field(default_factory=list)


def evaluate(kind: str, score: float, owner: str = "民間", envelope: Optional[EnvelopeCheck] = None) -> Eewh2026Result:
    """kind：BC 或 RS；score：BERS 能效得分（整數化前）。RS 無得分門檻（threshold=None）。"""
    s = B.round_score(score)
    th = THRESHOLD[owner] if kind == "BC" else None
    env = envelope.items() if envelope else []
    passed = (th is None or s >= th) and all(i[1] for i in env)
    notes = []
    if th is not None and s < th:
        notes.append(f"能效得分 {s} 未達{owner}建築門檻 {th}")
    return Eewh2026Result(kind, s, rs_from_score(score, kind), th, passed, env, notes)   # RS 用未取整得分（EB&RN 例題 76.7→18.16）


def not_applicable_score(full_led: bool) -> int:
    return 80 if full_led else 50
