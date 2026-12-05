#!/usr/bin/env bash
# ADR-011 post-cutoff check: score the collected runs with the FROZEN implementation and with the R1-R4 fixes
# (branch fix/reliability-r1-r4) and compare per-task scores and H1-H4 outputs. Run it only AFTER
# scripts/cutoff_analysis.sh. It works on copies of the run directories (originals are never written) and makes
# no API calls. Exit 0 = identical (merge allowed per ADR-011); exit 1 = discrepancy (stop and escalate).
#
# Usage: scripts/compare_r1r4.sh [OUT=outputs/analysis/r1r4_compare]
#   OLD=<commit with frozen code, default HEAD>  NEW=<default fix/reliability-r1-r4>
#   RUNS=<default outputs/runs/test>  SUPP=<default outputs/runs/supp>
set -euo pipefail
cd "$(dirname "$0")/.."
REPO=$(pwd)
OUT=${1:-outputs/analysis/r1r4_compare}
OLD=${OLD:-$(git rev-parse HEAD)}
NEW=${NEW:-fix/reliability-r1-r4}
RUNS=${RUNS:-outputs/runs/test}
SUPP=${SUPP:-outputs/runs/supp}
DS=outputs/benchmark
CH_DS=outputs/challenge_direction
FREEZE=${FREEZE:-evidence/freeze/gemini_light__gemini-3.5-flash-lite.json}
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
TMP=$(mktemp -d)
cleanup() {
  git worktree remove --force "$TMP/old" >/dev/null 2>&1 || true
  git worktree remove --force "$TMP/new" >/dev/null 2>&1 || true
  rm -rf "$TMP"
}
trap cleanup EXIT
git worktree add --detach -q "$TMP/old" "$OLD"
git worktree add --detach -q "$TMP/new" "$NEW"
echo "OLD $(git rev-parse --short "$OLD")  NEW $(git rev-parse --short "$NEW")" | tee "$OUT/COMPARE_LOG.txt"

# the OLD side must be the frozen implementation
python3 - "$TMP/old" "$FREEZE" <<'EOF' | tee -a "$OUT/COMPARE_LOG.txt"
import hashlib, json, sys
root, fz = sys.argv[1], json.load(open(sys.argv[2]))["code_sha256"]
bad = [k for k, v in fz.items() if hashlib.sha256(open(f"{root}/src/visuforge/{k}", "rb").read()).hexdigest() != v]
if bad:
    sys.exit(f"REFUSE: OLD is not the frozen implementation: {bad}")
print(f"OLD matches the freeze record ({len(fz)} files)")
EOF

dump() {  # side, code root: copy runs, then score + hypotheses with that code
  local side=$1 root=$2 copy="$TMP/runs_$1"
  mkdir -p "$copy"
  cp -R "$RUNS" "$copy/test"
  [ -d "$SUPP" ] && cp -R "$SUPP" "$copy/supp"
  for model_dir in "$copy"/test/*/; do
    local prov img=() txt=""
    prov=$(basename "$model_dir")
    for d in "$model_dir"step*/; do
      case "$d" in *text_only*) txt="$d" ;; *) img+=("$d") ;; esac
    done
    PYTHONPATH="$root/src" uv run --project "$REPO" python - "$root" "$DS" "$OUT/$side.$prov.scored.json" "${img[@]}" ${txt:+"$txt"} <<'EOF'
import json, sys
from pathlib import Path
import visuforge
root, ds, out, dirs = sys.argv[1], Path(sys.argv[2]), sys.argv[3], sys.argv[4:]
assert str(Path(visuforge.__file__).resolve()).startswith(str(Path(root).resolve())), visuforge.__file__
from visuforge.evaluate.scoring import score_run
res = {}
for d in dirs:
    rows = score_run(Path(d), ds)
    res[Path(d).name] = sorted(
        ({k: r.get(k) for k in ("task_id", "status", "correct", "jaccard", "hallucinated_labels")} for r in rows),
        key=lambda r: r["task_id"])
Path(out).write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
EOF
    local args=()
    for d in "${img[@]}"; do args+=(--run "$d"); done
    PYTHONPATH="$root/src" uv run --project "$REPO" python -c \
      "import sys; from visuforge.cli import app; sys.argv=['visuforge']+sys.argv[1:]; app()" \
      eval hypotheses --dataset "$DS" "${args[@]}" ${txt:+--text-run "$txt"} --out "$OUT/$side.$prov.hypotheses.json" >/dev/null
  done
  for ch in "$copy"/supp/*/challenge_direction_image/; do
    [ -d "$ch" ] || continue
    local prov
    prov=$(basename "$(dirname "$ch")")
    PYTHONPATH="$root/src" uv run --project "$REPO" python - "$CH_DS" "$OUT/$side.$prov.challenge_scored.json" "$ch" <<'EOF'
import json, sys
from pathlib import Path
from visuforge.evaluate.scoring import score_run
rows = score_run(Path(sys.argv[3]), Path(sys.argv[1]))
out = sorted(({k: r.get(k) for k in ("task_id", "status", "correct")} for r in rows), key=lambda r: r["task_id"])
Path(sys.argv[2]).write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
EOF
  done
}
dump old "$TMP/old"
dump new "$TMP/new"

status=0
for f in "$OUT"/old.*.json; do
  g="$OUT/new.${f##*/old.}"
  if python3 - "$f" "$g" <<'EOF'
import json, sys
def norm(o):  # drop volatile provenance fields (timestamps, paths, git sha) before comparing
    if isinstance(o, dict):
        return {k: norm(v) for k, v in o.items() if k not in ("generated_at", "timestamp", "git_sha", "run_dirs", "paths")}
    if isinstance(o, list):
        return [norm(v) for v in o]
    if isinstance(o, str):  # each side scores its own copy of the runs
        return o.replace("/runs_old/", "/runs_X/").replace("/runs_new/", "/runs_X/")
    return o
a, b = (norm(json.load(open(p))) for p in sys.argv[1:3])
sys.exit(0 if a == b else 1)
EOF
  then echo "IDENTICAL ${f##*/old.}" | tee -a "$OUT/COMPARE_LOG.txt"
  else echo "DIFFERENT ${f##*/old.}  (stop and escalate; ADR-011)" | tee -a "$OUT/COMPARE_LOG.txt"; status=1
  fi
done
exit $status
