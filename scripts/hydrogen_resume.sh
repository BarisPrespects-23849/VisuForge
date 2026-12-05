#!/usr/bin/env bash
# Resume gemini-4-hydrogen (provider gemini_strong) after its free-tier daily quota resets (20 requests/day,
# resets at midnight US Pacific). Idempotent: run it once per day; each run does the next allowed thing only.
#
#   Stage 1  dev pilot (methodology 11a deviation): first 10 pilot tasks in task-id order, frozen settings, own
#            run directory. Gate: 10/10 status ok (parsed), 0 truncated. Unanswered rows resume next day.
#   Stage 2  freeze record (`visuforge eval freeze`, tier A). Written once, then this script STOPS: the record
#            must be appended to docs/methodology.md section 12 and committed before any test request.
#   Stage 3  test split: scripts/run_plan.sh gemini_strong ... 2 (steps 1-2 = tier A: H3, then H4), only if the
#            freeze record is committed (clean in git). Stops on the quota and resumes on the next call.
#
# Never retries in a loop: a quota stop ends the run; re-run the script after the next reset.
set -euo pipefail
cd "$(dirname "$0")/.."
PROVIDER=gemini_strong
MODEL=gemini-4-hydrogen
CFG=configs/eval.gemini.toml
PILOT=outputs/runs/pilot3/strong_image
FREEZE=evidence/freeze/${PROVIDER}__${MODEL}.json
TEST_ROOT=outputs/runs/test/$PROVIDER

gate() {  # prints "pass" / "fail <reason>" / "incomplete <n_terminal>/<n>"
  uv run python - "$PILOT" <<'EOF'
import sys
from collections import Counter
from pathlib import Path
from visuforge.evaluate.scoring import score_run
rows = score_run(Path(sys.argv[1]), Path("outputs/dev"))
st = Counter(r["status"] for r in rows)
terminal = sum(st[s] for s in ("ok", "invalid", "truncated", "refusal"))
if st["truncated"] or st["invalid"] or st["refusal"]:
    print(f"fail {dict(st)}")
elif terminal < len(rows):
    print(f"incomplete {terminal}/{len(rows)} {dict(st)}")
else:
    print("pass")
EOF
}

if [ ! -f "$FREEZE" ]; then
  echo "== stage 1: pilot ($PILOT, 10 tasks)"
  mkdir -p "$(dirname "$PILOT")"  # tee needs the log's directory on a fresh clone
  uv run visuforge eval run --dataset outputs/dev --config "$CFG" --provider "$PROVIDER" --subset pilot \
    --condition image --limit 10 --out "$PILOT" 2>&1 | tee -a "$PILOT.log" | tail -4 || true
  g=$(gate); echo "   gate: $g"
  case "$g" in
    pass) ;;
    incomplete*) echo "STOP: pilot incomplete (quota). Re-run after the next reset."; exit 3 ;;
    *) echo "STOP: pilot gate FAILED. Do not freeze; settings need review (methodology section 5 step 1)."; exit 4 ;;
  esac
  echo "== stage 2: freeze (tier A)"
  uv run visuforge eval freeze --dataset outputs/benchmark --config "$CFG" --provider "$PROVIDER" --tier A \
    --plan image:tierA_matched --plan image:tierA_pairs \
    --data-use "gemini free tier: prompts/responses may be used by Google (ADR-009)"
  echo "STOP: append $FREEZE to docs/methodology.md section 12 and commit it, then re-run this script."
  exit 0
fi

# Freeze gate (R7): the record must be tracked AND clean (an ignored or untracked file is not a commit), and
# methodology section 12 must actually contain it (its settings hash).
if ! git ls-files --error-unmatch -- "$FREEZE" >/dev/null 2>&1 \
  || [ -n "$(git status --porcelain --ignored -- "$FREEZE" docs/methodology.md)" ]; then
  echo "STOP: $FREEZE or docs/methodology.md is untracked or has uncommitted changes; commit the freeze record first."
  exit 5
fi
sha=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["settings_sha256"])' "$FREEZE")
if ! grep -q "$sha" docs/methodology.md; then
  echo "STOP: docs/methodology.md (section 12) does not contain the freeze record $FREEZE (settings_sha256 $sha)."
  exit 5
fi
echo "== stage 3: test split, tier A (steps 1-2)"
exec scripts/run_plan.sh "$PROVIDER" "$TEST_ROOT" 2
