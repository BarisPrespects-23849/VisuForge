"""Release tool: copy the collected flash-lite runs into reproduction/runs/ for public reproduction.

Run in the private development checkout only. Originals are read, never written. Sanitization:
run_manifest.json `dataset` absolute path -> repository-relative; raw/*.json lose `responseId` and
`thoughtSignature` (opaque provider-side tokens that nothing reads). responses.jsonl and scored.jsonl are
copied byte for byte. ORIGINALS.sha256 records the private originals' hashes.
"""

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC, OUT = ROOT / "outputs/runs", ROOT / "reproduction/runs"
TAG = "frozen-eval-2026-12-03"
DROP = {"responseId", "thoughtSignature"}


def strip(o):
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if k not in DROP}
    return [strip(v) for v in o] if isinstance(o, list) else o


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


runs = sorted(p for p in SRC.glob("test/gemini_light/step*") if p.is_dir())
runs.append(SRC / "supp/gemini_light/challenge_direction_image")
shutil.rmtree(OUT, ignore_errors=True)
originals = []
for run in runs:
    dst = OUT / run.relative_to(SRC)
    (dst / "raw").mkdir(parents=True)
    for f in sorted([*run.glob("*.json*"), *run.glob("raw/*.json")]):
        rel = f.relative_to(SRC)
        originals.append(f"{sha(f)}  {rel}")
        if f.parent.name == "raw":
            (OUT / rel).write_text(json.dumps(strip(json.loads(f.read_text())), sort_keys=True) + "\n")
        elif f.name == "run_manifest.json":
            m = json.loads(f.read_text())
            m["dataset"] = (
                str(Path(m["dataset"]).relative_to(ROOT))
                if Path(m["dataset"]).is_absolute()
                else m["dataset"]
            )
            (OUT / rel).write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")
        else:
            shutil.copyfile(f, OUT / rel)
(OUT / "ORIGINALS.sha256").write_text("\n".join(originals) + "\n")

frozen = ROOT / "reproduction/frozen_code"
frozen.mkdir(parents=True, exist_ok=True)
for name in ("runner.py", "scoring.py"):  # the only frozen files changed since the cutoff (ADR-011)
    blob = subprocess.check_output(["git", "show", f"{TAG}:src/visuforge/evaluate/{name}"], cwd=ROOT)
    (frozen / f"{name}.txt").write_bytes(blob)

(OUT / "README.md").write_text(
    """# Collected evaluation runs (`gemini-3.5-flash-lite`)

The five pre-registered test runs and the Directional Shortcut Challenge run behind `evidence/analysis/`. Real
API responses, not mock. Rebuild the statistics and dashboard with `scripts/reproduce_results.sh` (no API key).

Public copy made by `scripts/export_public_runs.py`. `responses.jsonl` and `scored.jsonl` are byte-identical to
the originals. `run_manifest.json` has the dataset path made relative. `raw/*.json` have `responseId` and
`thoughtSignature` removed. `ORIGINALS.sha256` lists the private originals; `SHA256SUMS` lists these files.
Pilot runs and the response cache are not included. Responses are subject to the provider's terms (ADR-009b).

`reproduction/frozen_code/` holds `runner.py` and `scoring.py` as frozen (tag `frozen-eval-2026-12-03`), whose
SHA-256 match `evidence/freeze/*.json`.
"""
)
files = sorted(p for p in OUT.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
(OUT / "SHA256SUMS").write_text("".join(f"{sha(p)}  {p.relative_to(OUT)}\n" for p in files))
for name in ("runner.py", "scoring.py"):
    for fz in ROOT.glob("evidence/freeze/**/*.json"):
        assert json.loads(fz.read_text())["code_sha256"][f"evaluate/{name}"] == sha(frozen / f"{name}.txt"), (
            fz,
            name,
        )
print(f"{len(runs)} runs, {len(files)} files; frozen code matches freeze records")
