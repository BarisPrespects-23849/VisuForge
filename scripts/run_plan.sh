#!/usr/bin/env bash
# Pre-registered test-split run plan (docs/methodology.md section 11a), one model, steps in the fixed order.
# Each step is one resumable run directory; re-running this script resumes where the last session stopped.
# Stops at the first step that does not finish (quota stop, consecutive 5xx), so later steps never start early.
#
# Usage: scripts/run_plan.sh PROVIDER OUT_ROOT [LAST_STEP]
#   e.g. scripts/run_plan.sh gemini_light outputs/runs/test/gemini_light 5
set -euo pipefail
PROVIDER=$1
ROOT=$2
case "$ROOT" in /*) ;; *) ROOT="$PWD/$ROOT" ;; esac  # OUT_ROOT stays relative to the caller's cwd
cd "$(dirname "$0")/.."  # DS, the relative cache_dir in the config and .env resolve against the repo root (R6)
LAST=${3:-5}
CFG=${CFG:-configs/eval.gemini.toml}  # override only for offline mock rehearsal
DS=outputs/benchmark
STEPS=("image tierA_matched" "image tierA_pairs" "text_only textB" "image textB" "image levels")

mkdir -p "$ROOT"
for i in $(seq 1 "$LAST"); do
  read -r cond subset <<<"${STEPS[$((i - 1))]}"
  dir="$ROOT/step${i}_${cond}_${subset}"
  echo "== step $i: $cond x $subset -> $dir ($(date -u +%FT%TZ))"
  set +e
  uv run visuforge eval run --dataset "$DS" --config "$CFG" --provider "$PROVIDER" \
    --condition "$cond" --subset "$subset" --out "$dir" 2>&1 | tee -a "$dir.log" | tail -3
  rc=${PIPESTATUS[0]}
  set -e
  # The eval exits 0 on a quota or 5xx stop, so rc != 0 is a crash or a configuration error (R6).
  if [ "$rc" -ne 0 ] || [ ! -f "$dir/run_manifest.json" ]; then
    echo "STOP at step $i: eval exited $rc (not a quota stop); see $dir.log"
    exit 2
  fi
  finished=$(python3 -c "
import json,sys
m=json.load(open('$dir/run_manifest.json'))
s=(m.get('sessions') or [{}])[-1]
print('stopped' if s.get('stopped') else 'ok')
")
  # Statuses only: reads responses.jsonl + the planned task ids, never private/, writes nothing (R8).
  done_rows=$(uv run python -c "
import json, sys
from pathlib import Path
from visuforge.evaluate.scoring import latest_responses
d = Path(sys.argv[1])
ids = json.loads((d / 'run_manifest.json').read_text())['task_ids']
last = latest_responses(d) if (d / 'responses.jsonl').exists() else {}
print(sum(last.get(t, {}).get('status') in ('ok', 'invalid', 'truncated', 'refusal') for t in ids), len(ids))
" "$dir")
  echo "   session: $finished; terminal rows: $done_rows"
  read -r term total <<<"$done_rows"
  if [ "$finished" != ok ] || [ "$term" != "$total" ]; then
    echo "STOP at step $i (incomplete); re-run this script later to resume."
    exit 3
  fi
done
echo "plan steps 1..$LAST complete"
