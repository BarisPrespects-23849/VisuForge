"""Pre-analysis attestation (participant decision 2026-12-04).

Writes a compact, hashable record of what the confirmatory analysis will use, before any model result is
examined. It reads only committed files, dataset manifests and run *manifests* (model, settings hash, start and
finish times). It never reads responses, answers or scores. Timestamp the printed SHA-256 externally (see
docs/attestation.md). The timestamp proves only that this file existed at that time. It does not prove that the
methodology existed before the evaluation requests made earlier; the chronology below states those dates from
local git and run metadata.

Usage: uv run python scripts/make_attestation.py [--out evidence/attestation]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FROZEN = [
    f"src/visuforge/evaluate/{m}.py"
    for m in ("hypotheses", "parse", "prompt", "runner", "scoring", "subsets")
]
FROZEN.append("src/visuforge/metrics.py")
HASHED = [
    "docs/methodology.md",
    "docs/challenge-direction.md",
    "configs/eval.gemini.toml",
    "configs/benchmark.toml",
    "configs/challenge_direction.toml",
    "evidence/freeze/gemini_light__gemini-3.5-flash-lite.json",
    "evidence/freeze/challenge_direction/gemini_light__gemini-3.5-flash-lite.json",
    "evidence/benchmark_manifest.json",
    "evidence/challenge_direction/manifest.json",
    "evidence/shortcut_baselines_benchmark.json",
    "evidence/challenge_direction/gate.json",
    "scripts/cutoff_analysis.sh",
    "scripts/supplementary_analysis.py",
    "scripts/challenge_analysis.py",
    "scripts/challenge_gate.py",
    "scripts/compare_r1r4.sh",
    *FROZEN,
]
PROTOCOL = [
    ("§3", "confirmatory hypotheses H1-H4 (tier A, frozen analysis in evaluate/hypotheses.py)"),
    ("§11a", "pre-registered run plan and retry protocol"),
    ("§11b.1", "analysis cutoff 2026-12-05 (IST); post-cutoff results reported separately"),
    ("§11b.2", "supplementary paired CIs (Newcombe); no change to frozen code"),
    ("§11b.3", "narrowed ignore_direction reading; shortcut baselines exploratory; sensitivity analysis"),
    ("§12", "freeze records (settings, prompt, subset and code hashes)"),
    ("§14 / 14.1-14.4", "Directional Shortcut Challenge: S1 confirmatory-in-supplement, S2 descriptive"),
    ("ADR-011", "R1-R4 fixes held on branch; analysis on frozen code; compare_r1r4.sh before any merge"),
]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def first_commit(path: str) -> str:
    out = git("log", "--diff-filter=A", "--format=%h %cI", "--", path).splitlines()
    return out[-1] if out else "untracked"


def run_meta() -> list[dict]:
    rows = []
    for base in ("outputs/runs/test", "outputs/runs/supp"):
        for m in sorted((ROOT / base).glob("*/*/run_manifest.json")):
            j = json.loads(m.read_text())
            rows.append(
                {
                    "run": str(m.parent.relative_to(ROOT)),
                    "model": j.get("model"),
                    "settings_sha256": j.get("settings_sha256"),
                    "n_tasks_planned": len(j.get("task_ids") or []),
                    "first_request_session": j.get("started"),
                    "last_session_end": j.get("finished"),
                }
            )
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "evidence/attestation")
    a = ap.parse_args()
    dirty = git("status", "--porcelain", "--", *HASHED)
    if dirty:
        raise SystemExit(f"refuse: attested files have uncommitted changes:\n{dirty}")
    head = git("rev-parse", "HEAD")
    files = {
        p: {"sha256": sha(ROOT / p), "last_commit": git("log", "-1", "--format=%h %cI", "--", p)}
        for p in HASHED
    }
    fz = json.loads((ROOT / "evidence/freeze/gemini_light__gemini-3.5-flash-lite.json").read_text())
    frozen_ok = all(sha(ROOT / "src/visuforge" / k) == v for k, v in fz["code_sha256"].items())
    datasets = {
        "benchmark": json.loads((ROOT / "evidence/benchmark_manifest.json").read_text())["hashes"],
        "challenge_direction": json.loads((ROOT / "evidence/challenge_direction/manifest.json").read_text())[
            "hashes"
        ],
    }
    chron = {
        "frozen implementation first committed (freeze record, main)": first_commit(
            "evidence/freeze/gemini_light__gemini-3.5-flash-lite.json"
        ),
        "frozen evaluation files last changed": git("log", "-1", "--format=%h %cI", "--", *FROZEN),
        "challenge protocol §14 committed": git("log", "-1", "--format=%h %cI", "3297f68"),
        "challenge freeze record committed": first_commit(
            "evidence/freeze/challenge_direction/gemini_light__gemini-3.5-flash-lite.json"
        ),
        "methodology last changed": git("log", "-1", "--format=%h %cI", "--", "docs/methodology.md"),
        "attestation generated at commit": head,
    }
    rec = {
        "attestation": "VisuForge pre-analysis attestation",
        "statement": (
            "Generated before any test-split or challenge model answer, score or analysis output was examined. "
            "It covers the files below at the stated commit. An external timestamp of this file proves only that "
            "it existed at that time, not that the methodology predates the earlier evaluation requests; "
            "for those, the chronology relies on local git and run-manifest times."
        ),
        "git_head": head,
        "frozen_code_matches_freeze_record": frozen_ok,
        "files": files,
        "dataset_manifest_hashes": datasets,
        "analysis_protocol": [{"id": i, "scope": s} for i, s in PROTOCOL],
        "chronology_git": chron,
        "runs_metadata_only": run_meta(),
    }
    a.out.mkdir(parents=True, exist_ok=True)
    j = a.out / "pre-analysis-attestation.json"
    j.write_text(json.dumps(rec, indent=2, sort_keys=True) + "\n")
    print(f"wrote {j.relative_to(ROOT)}\nsha256 {sha(j)}")


if __name__ == "__main__":
    main()
