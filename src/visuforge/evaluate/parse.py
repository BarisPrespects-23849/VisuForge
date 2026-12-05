"""Answer extraction and normalisation. Pure functions; no access to references."""

from __future__ import annotations

import re
from typing import Any

# Any label-like token (also malformed ones such as "TK-12" or instrument tags "PI-104"), so that extra or
# wrong labels make an answer wrong instead of being silently dropped. Unicode dashes are normalised first.
LABEL_RE = re.compile(r"\b([A-Z]{1,3})\s?-\s?(\d{1,4})\b", re.IGNORECASE)
_DASHES = str.maketrans(
    {"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2212": "-", "\uff1a": ":"}
)
_FINAL_RE = re.compile(r"final(?:\s+answer)?\s*[:=]\s*(.*)$", re.IGNORECASE)
_PLACEHOLDER_RE = re.compile(r"^<[^>]*>$")
_NONE_PREFIX = re.compile(
    r"^(none|nothing|empty|n/a|no tanks?|no labels?|no other tanks?|no valves?(?: or pumps?)?|no gates?)\b",
    re.IGNORECASE,
)
_NONE_WORDS = {"", "[]", "{}", "()"}
_REFUSAL_RE = re.compile(
    r"\b(i\s*(?:can(?:no|')t|cannot|am unable to|'m unable to|won't|will not)\s+"
    r"(?:help|assist|comply|answer|provide|do that|fulfil|fulfill)"
    r"|i'?m sorry,? but i (?:can(?:no|')t|cannot|won't)"
    r"|against (?:my|the) (?:policy|policies|guidelines))",
    re.IGNORECASE,
)

STATUSES = ("ok", "invalid", "truncated", "refusal", "api_error", "timeout")


def extract_final(text: str | None) -> str | None:
    """Content after the last ``FINAL:`` marker (line-start or inline; markdown, unicode colon tolerated).

    Echoed format placeholders such as ``FINAL: <answer>`` are ignored.
    """
    if not text:
        return None
    for line in reversed(text.translate(_DASHES).splitlines()):
        clean = line.replace("*", "").replace("`", "").replace("__", "").strip()
        hits = list(_FINAL_RE.finditer(clean))
        for m in reversed(hits):
            val = m.group(1).strip()
            if val and not _PLACEHOLDER_RE.match(val):
                return val
    return None


def looks_like_refusal(text: str | None) -> bool:
    return bool(text) and bool(_REFUSAL_RE.search(text or ""))


def _strip(ans: str) -> str:
    a = ans.translate(_DASHES).strip().strip("\"'").strip()
    a = a.rstrip(".;!").strip()
    if len(a) >= 2 and a[0] in "[({" and a[-1] in "])}":
        a = a[1:-1].strip()
    return a.strip("\"'").strip()


def _labels(ans: str) -> list[str]:
    return [f"{p.upper()}-{n}" for p, n in LABEL_RE.findall(ans.translate(_DASHES))]


def normalise(ans: str, answer_type: str) -> Any | None:
    """Canonical value for ``ans`` or None if it does not fit ``answer_type``."""
    a = _strip(ans)
    low = a.lower()
    if answer_type == "bool":
        m = re.match(r"^(yes|true|y|no|false|n)\b", low)
        if not m:
            return None
        val = m.group(1) in ("yes", "true", "y")
        rest = low[m.end() :]
        # hedges such as "yes and no" are invalid; "No, it cannot" / "Yes, material can flow" are fine
        if re.search(r"\b(yes|true)\b" if not val else r"\b(no|false)\b", rest):
            return None
        return val
    if answer_type == "int":
        m = re.match(r"^[+]?(\d+)\b", a.replace(",", "")) if a else None
        return int(m.group(1)) if m else None
    if answer_type == "label":
        labs = sorted(set(_labels(a)))
        return labs[0] if len(labs) == 1 else None
    if answer_type in ("label_set", "label_seq"):
        if low in _NONE_WORDS or _NONE_PREFIX.match(low):
            return []  # "none (TK-123 is blocked)" is an explicit empty answer
        labs = _labels(a)
        if not labs:
            return None
        if answer_type == "label_set":
            return sorted(set(labs))
        # route answers list gates; tanks named as route endpoints are not part of the answer
        gates = [x for x in labs if not x.startswith("TK-")]
        out: list[str] = []
        for x in gates:
            if not out or out[-1] != x:
                out.append(x)
        return out
    raise ValueError(f"unknown answer_type {answer_type!r}")


def parse_response(text: str | None, answer_type: str) -> tuple[Any | None, str]:
    """(parsed, status) with status in ok | invalid | refusal.

    A missing or unparseable FINAL line is ``invalid``; it becomes ``refusal`` only when no FINAL line exists
    and the text matches a refusal heuristic.
    """
    final = extract_final(text)
    if final is None:
        return None, ("refusal" if looks_like_refusal(text) else "invalid")
    val = normalise(final, answer_type)
    return (val, "ok") if val is not None else (None, "invalid")


def canonical_reference(ref: Any, answer_type: str) -> Any:
    if answer_type == "label_set":
        return sorted(ref)
    if answer_type == "label_seq":
        return list(ref)
    return ref


def is_correct(parsed: Any, reference: Any, answer_type: str, accepted: list[Any] | None = None) -> bool:
    if parsed is None:
        return False
    if answer_type == "bool" and not isinstance(parsed, bool):
        return False
    golds = [reference, *(accepted or [])]
    return any(parsed == canonical_reference(g, answer_type) for g in golds)


def predicted_labels(parsed: Any) -> list[str]:
    if isinstance(parsed, str):
        return [parsed]
    if isinstance(parsed, list):
        return [x for x in parsed if isinstance(x, str)]
    return []


def jaccard(pred: list[str], ref: list[str]) -> float:
    p, r = set(pred), set(ref)
    if not p and not r:
        return 1.0
    return len(p & r) / len(p | r)
