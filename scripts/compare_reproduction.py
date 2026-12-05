"""Compare reproduced analysis JSON with evidence/analysis/.

Run-directory paths are ignored. Counts, verdicts, strings and structure must be equal. Floats may differ by at
most 1e-12 relative (summation order differs between platforms in the 16th digit); such values are counted.
"""

import json
import math
import sys
from pathlib import Path

PATH_KEYS = {"runs", "run_dir"}
REL_TOL = 1e-12
rounded: list[str] = []


def strip(o):
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if k not in PATH_KEYS}
    return [strip(v) for v in o] if isinstance(o, list) else o


def differences(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            yield from differences(a.get(k), b.get(k), f"{path}.{k}")
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            yield from differences(x, y, f"{path}[{i}]")
    elif isinstance(a, float) and isinstance(b, float) and a != b and math.isclose(a, b, rel_tol=REL_TOL):
        rounded.append(path)
    elif a != b:
        yield f"{path}: committed {a!r} reproduced {b!r}"


ref, new = Path("evidence/analysis"), Path(sys.argv[1])
bad = 0
for name in ("hypotheses", "supplementary", "challenge"):
    f = f"gemini_light.{name}.json"
    rounded.clear()
    found = list(
        differences(strip(json.loads((ref / f).read_text())), strip(json.loads((new / f).read_text())))
    )
    note = f"  ({len(rounded)} floats equal within {REL_TOL:g} relative)" if rounded else ""
    print(f"{'DIFFERENT' if found else 'MATCH'}  {f}{note}")
    for line in found:
        print("   ", line)
    bad += bool(found)
sys.exit(1 if bad else 0)
