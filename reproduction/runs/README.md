# Collected evaluation runs (`gemini-3.5-flash-lite`)

The five pre-registered test runs and the Directional Shortcut Challenge run behind `evidence/analysis/`. Real
API responses, not mock. Rebuild the statistics and dashboard with `scripts/reproduce_results.sh` (no API key).

Public copy made by `scripts/export_public_runs.py`. `responses.jsonl` and `scored.jsonl` are byte-identical to
the originals. `run_manifest.json` has the dataset path made relative. `raw/*.json` have `responseId` and
`thoughtSignature` removed. `ORIGINALS.sha256` lists the private originals; `SHA256SUMS` lists these files.
Pilot runs and the response cache are not included. Responses are subject to the provider's terms (ADR-009b).

`reproduction/frozen_code/` holds `runner.py` and `scoring.py` as frozen (tag `frozen-eval-2026-12-03`), whose
SHA-256 match `evidence/freeze/*.json`.
