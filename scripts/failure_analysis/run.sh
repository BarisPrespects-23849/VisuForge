#!/usr/bin/env bash
# Regenerate evidence/analysis/failure_cases.json and evidence/analysis/failure_cases/*.png (exploratory analysis).
# Intermediate files go to outputs/failure_analysis_work/ (gitignored). Run from anywhere inside the repo.
set -euo pipefail
cd "$(dirname "$0")/../.."
for s in fa categorise stage3 select_examples build; do
  uv run python "scripts/failure_analysis/$s.py"
done
uv run python scripts/failure_analysis/md_examples.py > outputs/failure_analysis_work/examples_section.md
echo "examples section for docs/failure-analysis.md §9: outputs/failure_analysis_work/examples_section.md"
