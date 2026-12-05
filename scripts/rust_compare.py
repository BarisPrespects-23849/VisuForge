#!/usr/bin/env python3
"""Compare the Rust verifier with Python Solver A on the same dataset (stdlib only).

Usage:
    python3 scripts/rust_compare.py outputs/sample [outputs/bench ...] [--repeat N] [--build]

For each dataset it
  1. runs `visuforge-verify <dataset> --repeat N` (release build) and reads its JSON summary;
  2. runs Solver A (visuforge.solvers.primary.solve) in a `uv run python` subprocess over the same
     tasks, N times, timing only the solve loop (scene parsing is timed separately), and checks
     Solver A's answers against the stored references;
  3. measures end-to-end wall time of each process (includes interpreter / process start-up);
  4. checks that Rust's per-task answers equal the stored references (from --out verdicts).
Prints a JSON report. Numbers are measurements of this run on this machine; nothing is estimated.
"""

from __future__ import annotations

import json
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CRATE = ROOT / "rust" / "verifier"
BIN = CRATE / "target" / "release" / "visuforge-verify"

PY_BENCH = r"""
import json, sys, time
from pathlib import Path
from visuforge.scene import Scene
from visuforge.questions import QuestionSpec, ANSWER_TYPE, canonical
from visuforge.solvers.primary import solve

root = Path(sys.argv[1]); repeat = int(sys.argv[2])
t0 = time.perf_counter()
tasks = [json.loads(l) for l in (root / "private/tasks.jsonl").read_text().splitlines() if l.strip()]
scenes = {}
for t in tasks:
    sid = t["scene_id"]
    if sid not in scenes:
        scenes[sid] = Scene.model_validate_json((root / "private/scenes" / f"{sid}.json").read_text())
specs = [QuestionSpec.model_validate(t["spec"]) for t in tasks]
load_ms = (time.perf_counter() - t0) * 1e3

def jsonable(v):
    return list(v) if isinstance(v, tuple) else v

t1 = time.perf_counter()
for _ in range(repeat):
    answers = [solve(scenes[t["scene_id"]], q) for t, q in zip(tasks, specs)]
elapsed_ms = (time.perf_counter() - t1) * 1e3
agree = 0
for t, q, a in zip(tasks, specs, answers):
    a = jsonable(canonical(a, ANSWER_TYPE[q.family])) if a is not None else None
    agree += a == t["reference"]
n = len(tasks)
print(json.dumps({"tasks": n, "agree": agree, "disagree": n - agree, "repeat": repeat,
                  "load_ms": round(load_ms, 3), "elapsed_ms": round(elapsed_ms, 3),
                  "tasks_per_sec": round(n * repeat / (elapsed_ms / 1e3)) if elapsed_ms else 0}))
"""


def run(cmd: list[str]) -> tuple[dict, float, int]:
    t0 = time.perf_counter()
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    wall = (time.perf_counter() - t0) * 1e3
    lines = [ln for ln in p.stdout.splitlines() if ln.startswith("{")]
    if not lines:
        sys.stderr.write(p.stdout + p.stderr)
        raise SystemExit(f"no JSON summary from {cmd[0]} (exit {p.returncode})")
    return json.loads(lines[-1]), round(wall, 1), p.returncode


def main() -> int:
    args = sys.argv[1:]
    repeat = 1
    if "--repeat" in args:
        i = args.index("--repeat")
        repeat = int(args[i + 1])
        del args[i : i + 2]
    if "--build" in args or not BIN.exists():
        args = [a for a in args if a != "--build"]
        subprocess.run(["cargo", "build", "--release", "--locked"], cwd=CRATE, check=True)
    datasets = args or ["outputs/sample"]
    report = {
        "machine": f"{platform.platform()} / {platform.machine()} / python {platform.python_version()}",
        "date": time.strftime("%Y-%m-%d"),
        "repeat": repeat,
        "results": [],
    }
    ok = True
    for ds in datasets:
        with tempfile.TemporaryDirectory() as tmp:
            verdicts = Path(tmp) / "verdicts.jsonl"
            rust1, rust_wall, rc = run([str(BIN), ds, "--out", str(verdicts)])
            recs = [json.loads(ln) for ln in verdicts.read_text().splitlines()]
        per_family: dict[str, list[int]] = {}
        for r in recs:
            f = per_family.setdefault(r["family"], [0, 0])
            f[0] += 1
            f[1] += r["rust_answer"] == r["reference"]
        rust_n, _, _ = run([str(BIN), ds, "--repeat", str(repeat)])
        py_n, py_wall, _ = run(["uv", "run", "python", "-c", PY_BENCH, ds, str(repeat)])
        speedup = round(rust_n["tasks_per_sec"] / py_n["tasks_per_sec"], 1) if py_n["tasks_per_sec"] else None
        report["results"].append(
            {
                "dataset": ds,
                "tasks": rust1["tasks"],
                "scenes": rust1["scenes"],
                "rust_agree": rust1["agree"],
                "rust_disagree": rust1["disagree"],
                "rust_exit_code": rc,
                "per_family_agree": {k: f"{v[1]}/{v[0]}" for k, v in sorted(per_family.items())},
                "solver_a_agree": py_n["agree"],
                "rust_solve_ms": rust_n["elapsed_ms"],
                "rust_load_ms": rust_n["load_ms"],
                "rust_tasks_per_sec": rust_n["tasks_per_sec"],
                "rust_process_wall_ms_repeat1": rust_wall,
                "python_solve_ms": py_n["elapsed_ms"],
                "python_load_ms": py_n["load_ms"],
                "python_tasks_per_sec": py_n["tasks_per_sec"],
                "python_process_wall_ms_repeatN_incl_uv": py_wall,
                "solve_speedup_x": speedup,
            }
        )
        ok &= rc == 0 and py_n["disagree"] == 0
    print(json.dumps(report, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
