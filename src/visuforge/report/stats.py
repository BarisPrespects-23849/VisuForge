"""Small, dependency-free statistics and answer-normalisation helpers for the report."""

from __future__ import annotations

import math
from typing import Any

Z95 = 1.959963984540054


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion k/n. Returns (lo, hi); (0, 1) when n == 0."""
    if n <= 0:
        return (0.0, 1.0)
    if k < 0 or k > n:
        raise ValueError(f"k={k} outside [0, {n}]")
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    centre = (p + z2 / (2 * n)) / denom
    half = (z / denom) * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))
    return (max(0.0, centre - half), min(1.0, centre + half))


def proportion(k: int, n: int) -> dict[str, Any]:
    """Accuracy cell: counts, point estimate and 95% Wilson interval, rounded for a compact payload."""
    lo, hi = wilson(k, n)
    return {
        "k": k,
        "n": n,
        "acc": round(k / n, 6) if n else None,
        "lo": round(lo, 6),
        "hi": round(hi, 6),
    }


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value for discordant counts b and c: min(1, 2 * P[X <= min(b, c)]), X~Bin(b+c, .5)."""
    if b < 0 or c < 0:
        raise ValueError("discordant counts must be non-negative")
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2**n
    return min(1.0, 2 * tail)


def binom_upper_p(k: int, n: int, p0: float = 0.5) -> float:
    """Exact one-sided P(X >= k) for X ~ Binomial(n, p0) (methodology section 14, S1)."""
    if n < 0 or k < 0:
        raise ValueError("k and n must be non-negative")
    return sum(math.comb(n, i) * p0**i * (1 - p0) ** (n - i) for i in range(k, n + 1))


def _label(x: Any) -> str:
    return str(x).strip().upper()


def normalize(answer_type: str | None, v: Any) -> Any:
    """Canonical comparable form of an answer (reference, misreading answer or parsed model answer).

    Returns None when the value cannot be interpreted. This is used only for display-side attribution
    (does a wrong answer equal a misreading answer?), never to re-score a model.
    """
    if v is None:
        return None
    if answer_type == "bool":
        if isinstance(v, bool):
            return v
        s = str(v).strip().lower()
        if s in {"yes", "true", "y", "1"}:
            return True
        if s in {"no", "false", "n", "0"}:
            return False
        return None
    if answer_type == "int":
        if isinstance(v, bool):
            return None
        try:
            return int(str(v).strip())
        except ValueError:
            return None
    if answer_type in {"label_set", "label_seq"}:
        if isinstance(v, str):
            s = v.strip()
            items = [] if s.lower() in {"", "none"} else [p for p in (x.strip() for x in s.split(",")) if p]
        elif isinstance(v, list | tuple):
            items = list(v)
        else:
            return None
        labels = [_label(x) for x in items]
        return sorted(labels) if answer_type == "label_set" else labels
    if answer_type == "label":
        if isinstance(v, list | tuple):
            return _label(v[0]) if len(v) == 1 else None
        return _label(v)
    return v
