# Failure analysis scripts (exploratory)

These regenerate `evidence/analysis/failure_cases.json` and `evidence/analysis/failure_cases/*.png`. The written
analysis is `docs/failure-analysis.md`.

**Exploratory.** The categories, priority order, extra checks (isolation gate-downstream, drawn connection,
single-gate flip, reasoning-state regex) and the selection rule were designed after the `gemini_light` outputs had
been read. Nothing here is confirmatory, and nothing changes the frozen cutoff results in
`evidence/analysis/gemini_light.*.json`.

Run from the repository root (needs `outputs/benchmark`, `outputs/challenge_direction`, `outputs/dev` and the
`gemini_light` run directories):

    scripts/failure_analysis/run.sh

| Step | Script | Output (in `outputs/failure_analysis_work/`, gitignored, unless noted) |
|---|---|---|
| 1 | `fa.py` | `fa_raw.json`: final rows (last line per task, checked against `scored.jsonl`), operator, combination and reader answers |
| 2 | `categorise.py` | `fa_cat.json`: primary categories, "consistent with" tags, counterfactual pairs |
| 3 | `stage3.py` | `fa_final.json`: single-gate flips, single-arrow reversals, drawn-connection check, reasoning-state regex |
| 4 | `select_examples.py` | `selection.json`: pre-stated rules R1–R3 with the human-audit exclusion (`_audit.py`) |
| 5 | `build.py` | `evidence/analysis/failure_cases.json` and the example PNGs (the directory is rebuilt). Withheld rows are redacted |
| – | `md_examples.py` | `examples_section.md`: the §9 examples section of the doc |

`visual_notes.json` holds the hand-written visual note and the reasoning quote for each selected example; `build.py`
asserts that each quote occurs in the model's response. `_audit.py` reads only the `scene_id` column of the blind
audit key; it never reads or writes the key's references. Output is deterministic: two consecutive runs gave a
byte-identical `failure_cases.json`.
