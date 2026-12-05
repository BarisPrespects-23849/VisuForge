#!/usr/bin/env bash
# Analysis at the cutoff (docs/methodology.md 11b.1). Written and committed BEFORE any test-split result was examined.
# For each model: check that its runs share the frozen settings hash, then run the frozen confirmatory analysis,
# the supplementary analysis, the figures and the dashboard. It makes no API calls and does not change any run.
#
# Usage: scripts/cutoff_analysis.sh [OUT=outputs/analysis]
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=${1:-outputs/analysis}
DS=outputs/benchmark
RUNS=${RUNS:-outputs/runs/test}            # overridable only for offline rehearsal
FREEZE_DIR=${FREEZE_DIR:-evidence/freeze}
mkdir -p "$OUT"
STAMP=$(date -u +%FT%TZ)
echo "cutoff analysis at $STAMP, git $(git rev-parse --short HEAD)" | tee "$OUT/ANALYSIS_LOG.txt"

specs=()
runs_for_report=()
for model_dir in "$RUNS"/*/; do
  prov=$(basename "$model_dir")
  freeze=$(ls "$FREEZE_DIR"/"${prov}"__*.json 2>/dev/null | head -1 || true)
  [ -n "$freeze" ] || { echo "skip $prov: no freeze record" | tee -a "$OUT/ANALYSIS_LOG.txt"; continue; }
  img=(); txt=""
  for d in "$model_dir"step*/; do
    [ -f "$d/run_manifest.json" ] || continue
    case "$d" in *text_only*) txt="$d" ;; *) img+=("$d") ;; esac
  done
  [ ${#img[@]} -gt 0 ] || { echo "skip $prov: no image runs" | tee -a "$OUT/ANALYSIS_LOG.txt"; continue; }

  # every run must carry the frozen settings hash (audit finding 3: merge_runs does not check it)
  if ! uv run python - "$freeze" "${img[@]}" ${txt:+"$txt"} <<'EOF' >>"$OUT/ANALYSIS_LOG.txt" 2>&1
import hashlib, json, re, sys
fz = json.load(open(sys.argv[1]))
want = fz["settings_sha256"]
for d in sys.argv[2:]:
    m = json.load(open(f"{d}/run_manifest.json"))
    if m.get("settings_sha256") != want or m["model"] != fz["model"] or m.get("prompt_sha256") != fz["prompt_sha256"]:
        sys.exit(f"REFUSE: {d} settings/model differ from freeze record {sys.argv[1]}")
    # planned task list must be exactly the pre-registered subset (catches a run shrunk by --limit)
    subset = re.sub(r"^step\d+_(image|text_only)_", "", d.rstrip("/").split("/")[-1])
    ref = (fz.get("subset_id_hashes") or {}).get(subset)
    ids = m.get("task_ids") or []
    got = hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()
    if ref is None or got != ref["sha256"] or len(ids) != ref["n"]:
        sys.exit(f"REFUSE: {d} plans {len(ids)} tasks, not the pre-registered subset {subset!r}")
print(f"settings and subset checks ok: {len(sys.argv) - 2} runs match {want[:12]}")
EOF
  then
    echo "REFUSED $prov: a run does not match its freeze record (see log); model not analysed" | tee -a "$OUT/ANALYSIS_LOG.txt"
    continue
  fi

  args=(); for d in "${img[@]}"; do args+=(--run "$d"); done
  uv run visuforge eval hypotheses --dataset "$DS" "${args[@]}" ${txt:+--text-run "$txt"} \
    --out "$OUT/${prov}.hypotheses.json" | tee -a "$OUT/ANALYSIS_LOG.txt"
  uv run python scripts/supplementary_analysis.py --dataset "$DS" "${args[@]}" ${txt:+--text-run "$txt"} \
    --out "$OUT/${prov}.supplementary.json" > /dev/null
  specs+=(--hypotheses "$OUT/${prov}.hypotheses.json" --label "$(python3 -c "import json;print(json.load(open('$freeze'))['model'])")")
  runs_for_report+=("${args[@]}")
done

# Supplementary: Directional Shortcut Challenge (methodology section 14; added 2026-12-04 before any result was
# examined). Each run must match its own challenge freeze record (settings, model, prompt, subset 'all').
SUPP=${SUPP:-outputs/runs/supp}
CH_DS=${CH_DS:-outputs/challenge_direction}
CH_FREEZE_DIR=${CH_FREEZE_DIR:-evidence/freeze/challenge_direction}
challenge_args=()
for ch in "$SUPP"/*/challenge_direction_image/; do
  [ -f "$ch/run_manifest.json" ] || continue
  prov=$(basename "$(dirname "$ch")")
  cfz=$(ls "$CH_FREEZE_DIR"/"${prov}"__*.json 2>/dev/null | head -1 || true)
  [ -n "$cfz" ] || { echo "skip challenge $prov: no freeze record" | tee -a "$OUT/ANALYSIS_LOG.txt"; continue; }
  if uv run python - "$cfz" "$ch" <<'EOF2' >>"$OUT/ANALYSIS_LOG.txt" 2>&1
import hashlib, json, sys
fz = json.load(open(sys.argv[1])); d = sys.argv[2]
m = json.load(open(f"{d}/run_manifest.json"))
if m.get("settings_sha256") != fz["settings_sha256"] or m["model"] != fz["model"] or m.get("prompt_sha256") != fz["prompt_sha256"]:
    sys.exit(f"REFUSE: {d} differs from challenge freeze record {sys.argv[1]}")
ids = m.get("task_ids") or []
ref = fz["subset_id_hashes"]["all"]
if hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest() != ref["sha256"] or len(ids) != ref["n"]:
    sys.exit(f"REFUSE: {d} plans {len(ids)} tasks, not the frozen challenge subset")
print(f"challenge checks ok: {d}")
EOF2
  then
    uv run python scripts/challenge_analysis.py "$ch" --dataset "$CH_DS" --out "$OUT/${prov}.challenge.json" > /dev/null
    echo "challenge analysis: $OUT/${prov}.challenge.json" | tee -a "$OUT/ANALYSIS_LOG.txt"
    challenge_args+=(--challenge-run "$ch")
  else
    echo "REFUSED challenge $prov (see log)" | tee -a "$OUT/ANALYSIS_LOG.txt"
  fi
done

if [ ${#specs[@]} -gt 0 ]; then
  uv run visuforge report figures --dataset "$DS" "${specs[@]}" --out "$OUT/figures" | tee -a "$OUT/ANALYSIS_LOG.txt"
  hyps=(); for f in "$OUT"/*.hypotheses.json; do hyps+=(--hypotheses "$f"); done
  uv run visuforge report build --dataset "$DS" "${runs_for_report[@]}" "${hyps[@]}" --evidence evidence ${challenge_args[@]+"${challenge_args[@]}"} \
    --out "$OUT/report" | tee -a "$OUT/ANALYSIS_LOG.txt"
fi
echo "done; nothing above is changed after this point (post-cutoff runs are analysed separately)" | tee -a "$OUT/ANALYSIS_LOG.txt"
