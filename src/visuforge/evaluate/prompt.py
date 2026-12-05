"""Prompt templates. Any change to the wording must bump PROMPT_VERSION (it is part of the cache key)."""

from __future__ import annotations

import hashlib
from typing import Literal

PROMPT_VERSION = "p1.0"

Condition = Literal["image", "text_only"]
CONDITIONS: tuple[str, ...] = ("image", "text_only")

SYSTEM = """You answer questions about a simplified process-flow diagram. Read the diagram using these rules:

Components
- Tank: rounded rectangle labelled TK-###. Tanks always let material pass.
- Valve: bow-tie shape (two triangles meeting at a point) labelled XV-###. An OUTLINED (hollow) valve is OPEN and \
lets material pass. A SOLID (filled) valve is CLOSED and blocks flow.
- Pump: circle labelled P-###. A filled triangle inside means RUNNING (passes flow). An X inside means STOPPED \
(blocks flow).
- Junction: a small filled dot. It connects every pipe that ends at it.
- Instruments (circles tagged PI/FI/LI/TI-###) and dashed lines are signal lines, not pipes. They never carry flow.

Rules
1. A solid line is a pipe. Its single arrowhead gives the flow direction; material only moves in the arrow direction.
2. A closed valve or stopped pump can still be reached, but material does not continue past it. Tanks and junctions \
always pass material.
3. Material can flow from A to B only if there is a path following the arrows from A to B on which every component \
before B passes flow.
4. A junction dot connects the pipes that meet at it (direction still applies to each pipe).
5. Two pipes that cross WITHOUT a dot are NOT connected.
6. Parts of the diagram that are not joined by pipes exchange no material. Ignore pressure, capacity, gravity and \
timing.
Label numbers are arbitrary and say nothing about order or layout."""

USER_IMAGE = """{question}
Answer format: {answer_format}.
You may reason briefly, but the last line of your reply must be exactly `FINAL: <answer>`."""

USER_TEXT_ONLY = """The diagram for this question is not available to you. Answer anyway with your best guess, \
in the same format.
{question}
Answer format: {answer_format}.
You may reason briefly, but the last line of your reply must be exactly `FINAL: <answer>`."""


def prompt_sha256() -> str:
    """Hash over the full template (version, system text and both user templates)."""
    blob = "\x00".join([PROMPT_VERSION, SYSTEM, USER_IMAGE, USER_TEXT_ONLY])
    return hashlib.sha256(blob.encode()).hexdigest()


def build_user_text(question: str, answer_format: str, condition: str) -> str:
    if condition == "image":
        tpl = USER_IMAGE
    elif condition == "text_only":
        tpl = USER_TEXT_ONLY
    else:
        raise ValueError(f"unknown condition {condition!r}; expected one of {CONDITIONS}")
    return tpl.format(question=question.strip(), answer_format=answer_format.strip().rstrip("."))


def build_messages(task: dict, image_png: bytes | None, condition: str) -> tuple[str, str, bytes | None]:
    """(system, user_text, image) from a *public* task record. text_only never carries the image."""
    user = build_user_text(task["question"], task["answer_format"], condition)
    return SYSTEM, user, (image_png if condition == "image" else None)
