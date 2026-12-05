#!/usr/bin/env bash
# Build the final static dashboard from committed evidence + the collected run outputs. Makes no API calls and
# changes no run. Same `visuforge report build` invocation as scripts/cutoff_analysis.sh.
#
# Usage: scripts/build_dashboard.sh [OUT=outputs/dashboard]
# Inputs (override with env vars): DS=outputs/benchmark, RUNS=outputs/runs/test/gemini_light,
#   CH_RUN=outputs/runs/supp/gemini_light/challenge_direction_image, EVIDENCE=evidence
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=${1:-outputs/dashboard}
DS=${DS:-outputs/benchmark}
RUNS=${RUNS:-outputs/runs/test/gemini_light}
CH_RUN=${CH_RUN:-outputs/runs/supp/gemini_light/challenge_direction_image}
EVIDENCE=${EVIDENCE:-evidence}
ANALYSIS="$EVIDENCE/analysis"

[ -f "$DS/private/tasks.jsonl" ] || { echo "missing dataset $DS (run: uv run visuforge generate ...)" >&2; exit 1; }
hyps=("$ANALYSIS"/*.hypotheses.json)
[ -f "${hyps[0]}" ] || { echo "missing $ANALYSIS/*.hypotheses.json" >&2; exit 1; }

run_args=()
for d in "$RUNS"/step*/; do
  [ -f "$d/run_manifest.json" ] && run_args+=(--run "${d%/}")
done
[ ${#run_args[@]} -gt 0 ] || { echo "no run directories under $RUNS" >&2; exit 1; }
hyp_args=(); for f in "${hyps[@]}"; do hyp_args+=(--hypotheses "$f"); done
ch_args=()
[ -f "$CH_RUN/run_manifest.json" ] && ch_args=(--challenge-run "$CH_RUN") \
  || echo "note: no challenge run at $CH_RUN; challenge model slots will show 'pending'" >&2

# failure_cases.json (and its images under analysis/failure_cases/) is read from $EVIDENCE when present;
# the dashboard shows a 'not yet available' state otherwise. The builder copies the evidence images and figures.
if [ -f "$ANALYSIS/failure_cases.json" ]; then echo "failure cases: found"; else echo "failure cases: not present (view will say so)"; fi

uv run visuforge report build --dataset "$DS" "${run_args[@]}" "${hyp_args[@]}" --evidence "$EVIDENCE" \
  ${ch_args[@]+"${ch_args[@]}"} --out "$OUT"

echo
echo "Open: file://$(cd "$OUT" && pwd)/index.html"
