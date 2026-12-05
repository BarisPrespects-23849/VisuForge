"""Compare reproduced analysis JSON with evidence/analysis/. Only run-directory paths may differ."""

import json
import sys
from pathlib import Path

PATH_KEYS = {"runs", "run_dir"}


def strip(o):
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if k not in PATH_KEYS}
    return [strip(v) for v in o] if isinstance(o, list) else o


ref, new = Path("evidence/analysis"), Path(sys.argv[1])
bad = 0
for name in ("hypotheses", "supplementary", "challenge"):
    f = f"gemini_light.{name}.json"
    same = strip(json.loads((ref / f).read_text())) == strip(json.loads((new / f).read_text()))
    print(f"{'MATCH' if same else 'DIFFERENT'}  {f}")
    bad += not same
sys.exit(1 if bad else 0)
