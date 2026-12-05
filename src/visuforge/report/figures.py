"""Publication figures (static SVG + PNG) from `visuforge eval hypotheses` outputs.

Every number is read from the hypotheses JSON or recomputed from the scored rows of the runs it lists, with the
same strict scoring (any non-``ok`` row is wrong). Nothing is estimated beyond what those files contain.
A figure built from mock runs carries a "MOCK — not model performance" watermark.

Figures:
  fig_h3_matched_traps     control vs trap accuracy on the pooled matched groups (confirmatory H3)
  fig_h4_counterfactual    identical-answer rate, sensitivity vs invariance pairs (confirmatory H4)
  fig_level_curve          accuracy by structural level, scene/pair-clustered bootstrap 95% CIs (exploratory)
  fig_family               accuracy by question family, same CIs (exploratory)
  fig_h1_text_only         image vs text_only accuracy on shared tasks (confirmatory H1), if a text run exists
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Reference categorical slots 1-3 (validated all-pairs in light mode); models beyond three are folded by the caller.
SERIES = ("#257de0", "#f47230", "#00b894")
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
MOCK_TEXT = "MOCK — not model performance"


@dataclass
class ModelResult:
    label: str
    hyp: dict[str, Any]
    img_rows: list[dict[str, Any]]
    txt_rows: list[dict[str, Any]] | None

    @property
    def mock(self) -> bool:
        return bool(self.hyp.get("mock"))


def load(label: str, hyp_path: Path, dataset: Path) -> ModelResult:
    from visuforge.evaluate.hypotheses import merge_runs
    from visuforge.evaluate.scoring import score_run

    hyp = json.loads(Path(hyp_path).read_text())
    runs = hyp.get("runs") or {}
    img = merge_runs([score_run(Path(r), dataset) for r in runs.get("image") or []])
    txt = score_run(Path(runs["text_only"]), dataset) if runs.get("text_only") else None
    return ModelResult(label, hyp, img, txt)


def _wilson(k: int, n: int) -> tuple[float, float, float] | None:
    from visuforge.metrics import wilson_ci

    if not n:
        return None
    lo, hi = wilson_ci(k, n)
    return k / n, lo, hi


def _style(ax) -> None:
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _finish(fig, ax, title: str, subtitle: str, mock: bool, out: Path, name: str) -> list[Path]:
    import textwrap

    h_in = fig.get_figheight()
    lines = textwrap.wrap(subtitle, 96)
    head_in = 0.45 + 0.18 * len(lines)  # header height in inches, independent of figure height
    fig.text(0.02, 1 - 0.12 / h_in, title, ha="left", va="top", fontsize=12, fontweight="bold", color=INK)
    fig.text(
        0.02,
        1 - 0.40 / h_in,
        "\n".join(lines),
        ha="left",
        va="top",
        fontsize=8.5,
        color=INK2,
        linespacing=1.3,
    )
    if mock:
        fig.text(
            0.5,
            0.45,
            MOCK_TEXT,
            ha="center",
            va="center",
            fontsize=20,
            color="#ec4647",
            alpha=0.22,
            rotation=15,
            fontweight="bold",
        )
    fig.tight_layout(rect=(0, 0, 1, 1 - head_in / h_in))
    paths = []
    for ext in ("svg", "png"):
        p = out / f"{name}.{ext}"
        fig.savefig(p, dpi=200, metadata={"Date": None} if ext == "svg" else None)
        paths.append(p)
    import matplotlib.pyplot as plt

    plt.close(fig)
    return paths


def _role(h: dict[str, Any]) -> str:
    """Status line for a hypothesis, taken from the hypotheses JSON (never inferred)."""
    if h.get("role") == "confirmatory":
        return f"confirmatory, p(Holm) {h['p_holm']:.3g}" if h.get("p_holm") is not None else "confirmatory"
    if h.get("p") is not None:
        return f"exploratory (minimum sample not met), raw p {h['p']:.3g}"
    return "not tested (minimum sample not met)"


def _h3_label(m: ModelResult) -> str:
    h = m.hyp["hypotheses"]["H3"]
    d = h.get("detail") or {}
    if d.get("n") is None:
        return m.label
    return f"{m.label}\n{d['n']} groups · b={d['b']} c={d['c']}\n{_role(h)}"


def fig_h3(models: list[ModelResult], out: Path) -> list[Path]:
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6.4, 2.4 + 0.9 * len(models)))
    for i, m in enumerate(models):
        h = m.hyp["hypotheses"]["H3"]
        d = h.get("detail") or {}
        if d.get("control_accuracy") is None:
            ax.text(0.5, i, f"{m.label}: {_role(h)}", va="center", ha="center", color=INK2, fontsize=9)
            continue
        c, t = d["control_accuracy"], d["trap_accuracy"]
        ax.plot([t, c], [i, i], color=GRID, linewidth=4, solid_capstyle="round", zorder=1)
        ax.scatter([c], [i], s=70, color=SERIES[i % 3], edgecolor="white", linewidth=2, zorder=3)
        ax.scatter([t], [i], s=70, facecolor="white", edgecolor=SERIES[i % 3], linewidth=2, zorder=3)
        ax.annotate(
            f"control {c:.0%}",
            (c, i),
            textcoords="offset points",
            xytext=(0, 9),
            ha="center",
            fontsize=8,
            color=INK,
        )
        ax.annotate(
            f"trap {t:.0%}",
            (t, i),
            textcoords="offset points",
            xytext=(0, -15),
            ha="center",
            fontsize=8,
            color=INK,
        )
    ax.set_yticks(range(len(models)), [_h3_label(m) for m in models], fontsize=8.5, color=INK)
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.7, len(models) - 0.3)
    ax.set_xlabel("strict accuracy on within-scene matched pairs", fontsize=9, color=INK2)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    _style(ax)
    ax.yaxis.grid(False)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    return _finish(
        fig,
        ax,
        "H3 · Misreading traps (matched, pooled)",
        "filled = control member, open = trap member of the same scene. b = control right & trap wrong, c = the reverse; exact two-sided McNemar",
        any(m.mock for m in models),
        out,
        "fig_h3_matched_traps",
    )


def fig_h4(models: list[ModelResult], out: Path) -> list[Path]:
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    kinds = (
        ("I_sens", "sensitivity pairs\n(edit changes the truth)"),
        ("I_inv", "invariance pairs\n(edit preserves the truth)"),
    )
    w = 0.8 / max(1, len(models))
    for i, m in enumerate(models):
        h = m.hyp["hypotheses"]["H4"]
        for j, (k, _) in enumerate(kinds):
            v, ci = h.get(k), h.get(k + "_ci95")
            if v is None:
                continue
            x = j - 0.4 + w * (i + 0.5)
            ax.bar(x, v, width=w * 0.85, color=SERIES[i % 3], label=m.label if j == 0 else None)
            if ci:
                ax.errorbar(
                    x,
                    v,
                    yerr=[[max(0.0, v - ci[0])], [max(0.0, ci[1] - v)]],
                    color=INK,
                    capsize=3,
                    linewidth=1,
                )
            ax.annotate(
                f"{v:.0%}",
                (x, ci[1] if ci else v),
                textcoords="offset points",
                xytext=(0, 4),
                ha="center",
                fontsize=8,
                color=INK,
            )
    ax.set_xticks([0, 1], [k[1] for k in kinds], fontsize=9, color=INK)
    ax.set_ylim(0, 1)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    ax.set_ylabel("pairs with identical answers", fontsize=9, color=INK2)
    _style(ax)
    if len(models) > 1:
        ax.legend(frameon=False, fontsize=8)
    sub = "; ".join(f"{m.label}: {_role(m.hyp['hypotheses']['H4'])}" for m in models)
    return _finish(
        fig,
        ax,
        "H4 · Do answers track truth-changing edits?",
        "lower on sensitivity than invariance = model notices edits that matter · " + sub,
        any(m.mock for m in models),
        out,
        "fig_h4_counterfactual",
    )


def _acc_by(rows: list[dict[str, Any]], key: str) -> dict[Any, tuple[float, float, float]]:
    """Strict accuracy per group with a scene/pair-clustered percentile bootstrap 95% CI (2,000 resamples, seed 0).

    Tasks on one scene (and both members of a counterfactual pair) are correlated, so whole clusters
    (`metrics.cluster_id`) are resampled rather than treating rows as independent.
    """
    from visuforge.metrics import bootstrap_ci, cluster_id

    g: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        g[r.get(key)].append(r)
    out = {}
    for k, rs in sorted(g.items(), key=lambda kv: str(kv[0])):
        vals = [float(r["status"] == "ok" and bool(r.get("correct"))) for r in rs]
        ci = bootstrap_ci(vals, [cluster_id(r) for r in rs])
        if ci is not None:
            out[k] = (sum(vals) / len(vals), ci[0], ci[1])
    return out


def _dot_ci(models, out, key, name, title, sub, xlabel) -> list[Path]:
    import matplotlib.pyplot as plt

    cats = sorted({r.get(key) for m in models for r in m.img_rows if r.get(key) is not None})
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    off = 0.12 * (len(models) - 1)
    for i, m in enumerate(models):
        acc = _acc_by(m.img_rows, key)
        xs = [j - off / 2 + 0.12 * i for j, c in enumerate(cats) if c in acc]
        ys = [acc[c][0] for c in cats if c in acc]
        lo = [max(0.0, acc[c][0] - acc[c][1]) for c in cats if c in acc]
        hi = [max(0.0, acc[c][2] - acc[c][0]) for c in cats if c in acc]
        ax.errorbar(
            xs,
            ys,
            yerr=[lo, hi],
            fmt="o",
            color=SERIES[i % 3],
            markersize=6,
            capsize=3,
            linewidth=1.2,
            markeredgecolor="white",
            label=m.label,
        )
    ns = {c: sum(1 for m in models[:1] for r in m.img_rows if r.get(key) == c) for c in cats}
    ax.set_xticks(range(len(cats)), [f"{c}\nn={ns[c]}" for c in cats], fontsize=8, color=INK)
    ax.set_ylim(0, 1)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    ax.set_ylabel("accuracy, clustered 95% CI", fontsize=9, color=INK2)
    ax.set_xlabel(xlabel, fontsize=9, color=INK2)
    _style(ax)
    if len(models) > 1:
        ax.legend(frameon=False, fontsize=8)
    return _finish(fig, ax, title, sub, any(m.mock for m in models), out, name)


def fig_h1(models: list[ModelResult], out: Path) -> list[Path] | None:
    import matplotlib.pyplot as plt

    have = [m for m in models if m.txt_rows]
    if not have:
        return None
    fig, ax = plt.subplots(figsize=(6.4, 3.2))
    for i, m in enumerate(have):
        d = m.hyp["hypotheses"]["H1"].get("detail") or {}
        for j, k in enumerate(("acc_a", "acc_b")):
            if d.get(k) is None:
                continue
            x = i + (j - 0.5) * 0.35
            ax.bar(
                x,
                d[k],
                width=0.32,
                color=SERIES[i % 3],
                alpha=1.0 if j == 0 else 0.45,
                hatch=None if j == 0 else "//",
                edgecolor="white",
            )
            ax.annotate(
                f"{'image' if j == 0 else 'text only'}\n{d[k]:.0%}",
                (x, d[k]),
                textcoords="offset points",
                xytext=(0, 4),
                ha="center",
                fontsize=8,
                color=INK,
            )
    ax.set_xticks(range(len(have)), [m.label for m in have], fontsize=9, color=INK)
    ax.set_ylim(0, 1.1)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    _style(ax)
    sub = "; ".join(f"{m.label}: {_role(m.hyp['hypotheses']['H1'])}" for m in have)
    return _finish(
        fig,
        ax,
        "H1 · Does the benchmark require the image?",
        "same tasks, image vs text-only prompt · " + sub,
        any(m.mock for m in have),
        out,
        "fig_h1_text_only",
    )


def build_figures(specs: list[tuple[str, Path]], dataset: Path, out: Path) -> list[Path]:
    """specs: (label, hypotheses JSON) per model, at most three (categorical slots 1-3)."""
    import matplotlib

    matplotlib.use("Agg")
    matplotlib.rcParams.update(
        {"font.family": "DejaVu Sans", "svg.hashsalt": "visuforge", "svg.fonttype": "path"}
    )
    if len(specs) > 3:
        raise ValueError("at most three models per figure set (validated colour slots); facet instead")
    models = [load(lbl, p, dataset) for lbl, p in specs]
    out.mkdir(parents=True, exist_ok=True)
    paths = fig_h3(models, out) + fig_h4(models, out)
    paths += _dot_ci(
        models,
        out,
        "level",
        "fig_level_curve",
        "Accuracy by structural level (exploratory)",
        "all planned image rows, strict (unanswered = wrong); H2 itself is the family-standardised low (L1–2) vs high (L4–5) contrast",
        "difficulty level",
    )
    paths += _dot_ci(
        models,
        out,
        "family",
        "fig_family",
        "Accuracy by question family (exploratory)",
        "all planned image rows, strict scoring (unanswered = wrong); CI: bootstrap over scenes and pairs",
        "question family",
    )
    paths += fig_h1(models, out) or []
    return paths
