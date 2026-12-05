#!/usr/bin/env bash
# Reproduce the reported statistics and rebuild the real-results dashboard from a fresh clone.
# No API key, no model requests. Writes only under outputs/.
set -euo pipefail
cd "$(dirname "$0")/.."
uv sync --frozen --extra report
(cd reproduction/runs && shasum -a 256 -c SHA256SUMS --quiet)
uv run visuforge generate --config configs/benchmark.toml --out outputs/benchmark --force >/dev/null
uv run visuforge generate --config configs/challenge_direction.toml --out outputs/challenge_direction --force >/dev/null
uv run python - <<'PY'
import json
fz = json.load(open("evidence/freeze/gemini_light__gemini-3.5-flash-lite.json"))
for ds, want in (("benchmark", fz["benchmark_hashes"]),
                 ("challenge_direction", json.load(open("evidence/challenge_direction/manifest.json"))["hashes"])):
    got = json.load(open(f"outputs/{ds}/manifest.json"))["hashes"]
    assert all(got[k] == v for k, v in want.items() if k in got) and set(got) & set(want), (ds, got, want)
    print(f"MATCH  {ds} dataset hashes")
PY
uv run visuforge validate outputs/benchmark >/dev/null
uv run visuforge validate outputs/challenge_direction >/dev/null
rm -rf outputs/repro && mkdir -p outputs/repro
cp -R reproduction/runs outputs/repro/runs          # work on a copy; committed files are never written
RUNS=outputs/repro/runs/test SUPP=outputs/repro/runs/supp scripts/cutoff_analysis.sh outputs/repro/analysis
uv run python scripts/compare_reproduction.py outputs/repro/analysis
RUNS=outputs/repro/runs/test/gemini_light CH_RUN=outputs/repro/runs/supp/gemini_light/challenge_direction_image \
  scripts/build_dashboard.sh outputs/dashboard
