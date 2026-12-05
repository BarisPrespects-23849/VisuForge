"""Question specifications shared by solvers (plain data; no solving logic lives here)."""

from __future__ import annotations

import re
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Family(StrEnum):
    COUNT = "count"  # A: component recognition (baseline)
    FLOW = "flow"  # B: directed, state-conditional connectivity (yes/no)
    REACH = "reach_set"  # C: conditional reachability (set of tanks)
    ROUTE = "route_gates"  # D: multi-hop path (ordered gates on the unique route)
    BOTTLENECK = "bottleneck"  # E: unique single-point cut
    ISOLATION = "isolation"  # E': tanks that lose supply when a gate is closed


class AnswerType(StrEnum):
    BOOL = "bool"
    INT = "int"
    LABEL = "label"
    LABEL_SET = "label_set"
    LABEL_SEQ = "label_seq"


ANSWER_TYPE = {
    Family.COUNT: AnswerType.INT,
    Family.FLOW: AnswerType.BOOL,
    Family.REACH: AnswerType.LABEL_SET,
    Family.ROUTE: AnswerType.LABEL_SEQ,
    Family.BOTTLENECK: AnswerType.LABEL,
    Family.ISOLATION: AnswerType.LABEL_SET,
}

TEMPLATES = (None, "c1")
COUNT_TARGETS = ("closed_valves", "open_valves", "stopped_pumps", "running_pumps", "tanks", "junctions")


class QuestionSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    family: Family
    src: str | None = None  # labels, as visible in the image
    dst: str | None = None
    gate: str | None = None
    target: str | None = None  # for COUNT
    # question-template version. None = the frozen v1 wording. "c1" = Directional Shortcut Challenge wording
    # (ADR-010): count questions explicitly exclude the legend. Omitted from JSON when None, so frozen specs,
    # task ids and hashes are unchanged.
    template: str | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def _well_formed(self) -> QuestionSpec:
        need = {
            Family.COUNT: ("target",),
            Family.FLOW: ("src", "dst"),
            Family.REACH: ("src",),
            Family.ROUTE: ("src", "dst"),
            Family.BOTTLENECK: ("src", "dst"),
            Family.ISOLATION: ("src", "gate"),
        }[self.family]
        missing = [f for f in need if not getattr(self, f)]
        if missing:
            raise ValueError(f"{self.family} question missing {missing}")
        if self.src and self.src == self.dst:
            raise ValueError("source and destination must differ")
        if self.template not in TEMPLATES:
            raise ValueError(f"unknown question template {self.template!r}")
        return self


Answer = bool | int | str | tuple[str, ...]


def canonical(ans: Answer, atype: AnswerType) -> Answer:
    if atype == AnswerType.LABEL_SET:
        return tuple(sorted(ans))  # type: ignore[arg-type]
    if atype == AnswerType.LABEL_SEQ:
        return tuple(ans)  # type: ignore[arg-type]
    return ans


def render_question(q: QuestionSpec) -> str:
    f = q.family
    if f == Family.COUNT:
        what = {
            "closed_valves": "valves are closed",
            "open_valves": "valves are open",
            "stopped_pumps": "pumps are stopped",
            "running_pumps": "pumps are running",
            "tanks": "tanks are shown",
            "junctions": "junction dots (connected pipe joints) are shown",
        }[q.target or ""]
        if q.template == "c1":
            return (
                f"How many {what} in the diagram above the legend? Do not count the symbols in the legend box "
                "at the bottom. Answer with a single integer."
            )
        return f"How many {what} in the diagram? Answer with a single integer."
    if f == Family.FLOW:
        return f"Can material flow from {q.src} to {q.dst}? Answer yes or no."
    if f == Family.REACH:
        return (
            f"Material is released from {q.src}. Which other tanks can it reach? "
            "List every reachable tank label, or answer none."
        )
    if f == Family.ROUTE:
        return (
            f"There is exactly one route by which material can flow from {q.src} to {q.dst}. "
            "List, in flow order, the labels of the valves and pumps on that route, or answer none if there are none."
        )
    if f == Family.BOTTLENECK:
        return (
            f"Material can currently flow from {q.src} to {q.dst}. Exactly one open valve, if it were closed, "
            f"would stop all flow from {q.src} to {q.dst}. Which valve is it? Answer with its label."
        )
    if f == Family.ISOLATION:
        return (
            f"Suppose valve {q.gate} were closed and nothing else changed. Which tanks that can currently receive "
            f"material from {q.src} would no longer receive any? List their labels, or answer none."
        )
    raise ValueError(f)


LABEL_RE = re.compile(r"\b(?:TK|XV|P)-\d{3}\b")
