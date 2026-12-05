"""Human-audit blindness (pre-stated exclusion rule).

Withheld scenes = every scene_id in the blind human-audit key (packet v2; only its scene_id column is read; no
other column is read or written) plus the counterfactual pair partner of any such scene (a pair's two images
differ by one edit, so showing the partner would show the audit image). Tasks on withheld scenes are never selected
as examples, and their rows in failure_cases.json keep only non-identifying, non-answer fields.
"""

from __future__ import annotations

import csv
import json

from _paths import ROOT

KEY = ROOT / "evidence/AUDITOR_DO_NOT_OPEN/human_audit_key_v2.csv"
WITHHELD_NOTE = "human-audit packet scene (audit not yet performed)"


def withheld_scenes() -> set[str]:
    if not KEY.exists():  # the public snapshot excludes the private key; failure_cases.json is committed instead
        raise SystemExit(f"{KEY} not found: the audit key is private, so failure_cases.json cannot be rebuilt here")
    with KEY.open(newline="") as f:
        packet = {row["scene_id"] for row in csv.DictReader(f)}
    pair_scenes: dict[str, set[str]] = {}
    for line in (ROOT / "outputs/benchmark/private/tasks.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        t = json.loads(line)
        if t.get("pair"):
            pair_scenes.setdefault(t["pair"]["pair_id"], set()).add(t["scene_id"])
    out = set(packet)
    for scenes in pair_scenes.values():
        if scenes & packet:
            out |= scenes
    return out
