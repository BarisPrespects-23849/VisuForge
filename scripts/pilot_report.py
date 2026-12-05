"""Dev-pilot infrastructure check (never a finding): parsing, scoring audit, latency, tokens, quota events.

Usage: uv run python scripts/pilot_report.py outputs/dev RUN_DIR [RUN_DIR ...] > evidence/pilot_report.md

For every scored row the table shows the tail of the raw reply, the parsed value and the reference, so a human can
check that the parser and scorer agree with a reading of the reply (scoring audit).
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from visuforge.evaluate.scoring import score_run


def pct(xs: list[float], q: float) -> str:
    return f"{np.percentile(xs, q):.1f}" if xs else "-"


def report(dataset: Path, run: Path) -> str:
    man = json.loads((run / "run_manifest.json").read_text())
    rows = score_run(run, dataset)
    st = Counter(r["status"] for r in rows)
    ok = [r for r in rows if r["status"] == "ok"]
    lat = [r["latency_s"] for r in rows if r.get("latency_s") is not None and r["status"] == "ok"]
    tin = [r["input_tokens"] for r in rows if r.get("input_tokens")]
    tout = [r["output_tokens"] for r in rows if r.get("output_tokens")]
    raw_thoughts = []
    for r in ok:
        p = run / "raw" / f"{r['task_id']}.json"
        if p.exists():
            u = json.loads(p.read_text()).get("usageMetadata", {})
            raw_thoughts.append(u.get("thoughtsTokenCount") or 0)
    out = [
        f"## {man['provider']} / {man['model']} / {man['condition']} (`{run}`)",
        "",
        f"- planned {len(rows)}; statuses {dict(sorted(st.items()))}",
        f"- sessions: {json.dumps([{k: s.get(k) for k in ('provider_calls', 'written', 'stopped')} for s in man['sessions']])}",
        f"- parse rate among answered rows: {len(ok)}/{sum(st[s] for s in ('ok', 'invalid', 'truncated', 'refusal'))}",
        f"- truncated: {st.get('truncated', 0)} (gate: 0)",
        f"- latency s (ok rows): p50 {pct(lat, 50)}, p95 {pct(lat, 95)}, max {max(lat) if lat else '-'}",
        f"- input tokens: mean {np.mean(tin):.0f}" if tin else "- input tokens: -",
        f"- output tokens incl. thinking: mean {np.mean(tout):.0f}, max {max(tout)}"
        if tout
        else "- output: -",
        f"- thinking tokens (ok rows): mean {np.mean(raw_thoughts):.0f}, max {max(raw_thoughts)}"
        if raw_thoughts
        else "- thinking tokens: -",
        f"- dev accuracy (infrastructure check only, NOT a result): {sum(r['correct'] for r in rows)}/{len(rows)}",
        "",
        "| task | family | status | reply tail | parsed | reference | correct |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        tail = (r.get("raw_text") or r.get("error") or "").strip().splitlines()[-1:] or [""]
        cell = tail[0].replace("|", "\\|")[:70]
        out.append(
            f"| {r['task_id']} | {r['family']} | {r['status']} | {cell} | {json.dumps(r.get('parsed'))} | "
            f"{json.dumps(r['reference'])} | {r['correct']} |"
        )
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    ds = Path(sys.argv[1])
    print("# Dev pilot report (dev split; infrastructure check, never reported as results)\n")
    for rd in sys.argv[2:]:
        print(report(ds, Path(rd)))
