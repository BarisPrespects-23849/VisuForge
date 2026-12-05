# Human audit

**Status: NOT PERFORMED.** No reviewer has received a packet and no human answers have been collected. Nothing in
this repository is a human audit result. The current packet is **v2** (`evidence/human_audit_packet_v2/`, zip
`evidence/human_audit_packet_v2.zip`, drawn 2026-12-04). Packet v1 (`evidence/human_audit_packet/`) is superseded and
must not be sent (see "Why packet v2" below).

**Recommendation: run the audit before the repository is published.** Packet v2 contains no answers and may be
published, but once the code, docs and examples are public anyone can regenerate the images and their references,
so blindness then rests entirely on the reviewers' honesty (see "What blindness depends on").

## Purpose

The automated checks show that reference answers agree with what was *drawn* (Solver B reads the SVG; pixel
probes check the PNG). A blind human audit checks the remaining question: can a careful person, looking only at
the PNG and the question, reach the same answer? Disagreements point to images that are ambiguous to people, to
wording problems, or to reference errors.

## Why packet v2

A publication audit (2026-12-04, `docs/publication.md`) found packet v1 compromised for a blind audit: its images
`A03`, `A09` and `A29` are byte-identical to images in `examples/`, whose references are printed in
`examples/private_tasks.jsonl` and `examples/README.md`. The paper figures also show benchmark test images
(`docs/figures/fig2_levels`, `fig3_crossing_junction`, `fig4_counterfactual`; the latter two with references), and
several docs and evidence files name individual benchmark tasks or scenes.

Packet v2 is redrawn with the same sampling design but **excludes every scene that appears in published material**.
v1 is kept unchanged for history, with `evidence/human_audit_packet/SUPERSEDED.md`; it was never sent. Its key
(`evidence/AUDITOR_DO_NOT_OPEN/human_audit_key.csv`) stays in place for the same reason.

### Exclusion list (`evidence/human_audit_v2_exclusions.txt`, 23 scenes)

Written by `uv run python scripts/make_audit_packet.py outputs/benchmark --scan-exposed evidence/human_audit_v2_exclusions.txt`
(reproducible: the same command gives the same file). The scan reads every tracked file plus untracked, non-ignored
files (everything the next commit and the submission snapshot could contain), except the answer-key directory, the
two packets and the list itself. A benchmark scene is excluded when any of these appears:

- its scene id, any of its task ids, its pair id or matched-group id, its image name (`<16 hex>.png`) or image
  SHA-256 (catches `examples/`, figure SVGs, which print their source image names, docs and evidence logs);
- a PNG byte-identical to its image (catches `examples/images/`);
- the exact text of a question that occurs on that scene only;
- it is the "A trap task, up close" specimen that the dashboard shows when built on the benchmark (first complete
  matched group by `(operator, group_id)`, mirroring `report/builder.py` and `app.js`; checked against the builder in
  `tests/unit/test_score_audit.py`);
- it is the counterfactual-pair partner of an excluded scene (the two drawings differ in one element, and an
  invariance pair has the same answer).

Result (benchmark public_tasks `58f1ff00…`): 23 scenes.

| Source | Scenes |
|---|---|
| `examples/` (images, public/private tasks, scenes, README) | 6: the two matched-group scenes and both members of the two curated pairs |
| `docs/figures/fig2_levels.svg` (one image per level) | 5 (one per level) |
| `docs/figures/fig3_crossing_junction.svg`, `fig4_counterfactual.svg`, `scripts/paper_figures.py`, `docs/technical-report.md`, `docs/JUDGES.md`, `docs/demo-3min.md`, `docs/demo-script.md`, `docs/publication.md` | 3, all already in `examples/` |
| `docs/audit/judge-audit-2026-12-04.md`, `docs/limitations.md` | 4 |
| `docs/dataset.md`, `evidence/fault_matrix.json` (example issues name tasks, scenes and one pair) | 5 |
| dashboard specimen on a benchmark build (`mg_188aac37bf28` trap) | 1 |
| counterfactual-pair partners not otherwise listed | 2 |

`examples/` and the figures account for 11 scenes; the full per-scene source list is in the file.

**Not excludable scene by scene: `evidence/shortcut_baselines_benchmark.json`.** Its `per_task` section lists every
one of the 498 benchmark task ids with its `reference` (and each shortcut reader's prediction). It covers all 240
scenes, so the scan reports it as a bulk file instead of excluding everything. It does not contain images or question
text: linking a packet item to a task id requires regenerating the benchmark (running the code), which already
reveals every reference. It therefore adds no exposure beyond regeneration, but it is a second reason why a reviewer
must not use the repository.

### What blindness depends on

All 40 v2 images are byte-identical to images that `uv run visuforge generate --config configs/benchmark.toml`
regenerates from the public code (checked: 40/40 match `outputs/benchmark/public/images`). That is inherent to a
reproducible procedural benchmark and cannot be removed by sampling. Packet v2 removes the *casual* paths (a reviewer
who glances at `examples/`, the figures or the docs sees none of the 40 diagrams); it does not stop a reviewer who
regenerates the dataset or reads the shortcut-baseline file with the regenerated task list. Blindness therefore
depends on each reviewer receiving **only the zip** and not consulting the repository, its docs or examples, nor
running the code, until the sheet is returned. The v2 `INSTRUCTIONS.md` states this, and reviewers are asked to
declare any prior exposure.

## Protocol

1. **Sample.** 8 tasks per difficulty level, 40 in total, from the test split (`outputs/benchmark`), drawn
   deterministically by `scripts/make_audit_sheet.py` (called by `scripts/make_audit_packet.py`), after dropping the
   excluded scenes. **v2 seed: 20261204** (v1 used 2026). Within each level the pool is sorted by task id and
   shuffled with `random.Random(f"{seed}|level|{level}")`; at most one task per scene and per counterfactual pair, so
   no diagram is seen twice and no item can be inferred from its pair partner. Sheet order is shuffled
   (`random.Random(f"{seed}|order")`) so position says nothing about level or family.
2. **Blind answering.** Each reviewer gets only `evidence/human_audit_packet_v2.zip` (instructions, sheet, 40 renamed
   PNGs). The sheet has `audit_id` (`A01`…`A40`), the image path, the question and the answer format, nothing else:
   no reference, task or scene id, family, level, trap tags or pair information. The instructions repeat, word for
   word, the rules text a model receives (`evaluate/prompt.py` `SYSTEM`, prompt `p1.0`), so reviewers and models have
   the same information. Reviewers fill `auditor_answer`, `confidence_1to3` (1 = guess, 3 = certain) and `notes`.
3. **Comparison afterwards.** Only after all sheets are in, score them against
   `evidence/AUDITOR_DO_NOT_OPEN/human_audit_key_v2.csv` with `scripts/score_audit.py`, which uses the same
   normalisation as model scoring (`evaluate/parse.py`: `normalise`, `is_correct`).
4. **Adjudication.** For each disagreement, re-inspect the image and record one of: auditor error, ambiguous
   image, ambiguous wording, reference error. A reference error is a defect: it is logged in `docs/tracker.md`
   with the task id, and the generator or validator is fixed rather than the record edited by hand.
5. **Multiple auditors.** Each auditor works independently on the same sheet. Report percent agreement between
   auditors and Cohen's kappa (two auditors; for yes/no and integer answers, kappa over exact-match categories;
   for list answers, kappa over correct/incorrect against the key), plus each auditor's agreement with the
   reference; Fleiss' kappa on correctness for 3+ auditors.
6. **Reporting.** Agreement with the reference with a Wilson 95% interval (n = 40 per auditor), the
   disagreement categories, and time spent. Record auditor background (P&ID experience yes/no) and any declared
   prior exposure to VisuForge material, without names. Reviewers who declare prior exposure are reported
   separately.

**AI-assisted review is not a human audit.** If a model or an AI agent answers the sheet, it is reported
separately as "AI-assisted review" and never counted toward these numbers.

## Packet v2: commands, files, composition

```bash
# 1. exclusion list from the published material (reproducible)
uv run python scripts/make_audit_packet.py outputs/benchmark --scan-exposed evidence/human_audit_v2_exclusions.txt
# 2. packet, key and zip (refuses to overwrite an existing key without --force)
uv run python scripts/make_audit_packet.py outputs/benchmark --packet evidence/human_audit_packet_v2 \
    --key evidence/AUDITOR_DO_NOT_OPEN/human_audit_key_v2.csv --seed 20261204 --instructions v2 \
    --exclude-from evidence/human_audit_v2_exclusions.txt --zip evidence/human_audit_packet_v2.zip
```

Both steps are deterministic: a second run gives a byte-identical exclusion list, packet directory and zip (checked
2026-12-04). Regenerating v1 with its original command (seed 2026, no exclusions) still reproduces the v1 packet
byte for byte; it now needs `--force` because its key exists.

| File | For whom | Contents |
|---|---|---|
| `evidence/human_audit_packet_v2.zip` | reviewers (send this only) | `human_audit_packet_v2/` with `INSTRUCTIONS.md`, `audit_sheet.csv`, `images/A01.png`…`A40.png`; nothing else |
| `evidence/human_audit_packet_v2/INSTRUCTIONS.md` | reviewers | blindness rules (no repository, docs, examples, code, AI), the model's rules text, answer formats, time estimate (1–2 h, not measured), how to return the sheet |
| `evidence/human_audit_packet_v2/audit_sheet.csv` | reviewers (answer template) | 40 rows `audit_id, image, question, answer_format, auditor_answer, confidence_1to3, notes`; answer columns blank |
| `evidence/human_audit_packet_v2/images/A01.png … A40.png` | reviewers | the 40 benchmark PNGs, renamed so names carry no information |
| `evidence/human_audit_v2_exclusions.txt` | coordinator, judges | the 23 excluded scenes and where each appears; no answers |
| `evidence/AUDITOR_DO_NOT_OPEN/human_audit_key_v2.csv` | coordinator only | `audit_id, task_id, scene_id, level, family, answer_type, reference, traps, pair_kind` (41 lines incl. header) |
| `scripts/score_audit.py` | coordinator | accuracy (by level), blank vs unparseable answers, pairwise agreement and Cohen's kappa, Fleiss' kappa (3+), items for adjudication |

Sample composition (design strata as printed by the sampler when the packet was drawn; no answers): 40 tasks on 40
distinct scenes; 8 per level; families reach_set 12, isolation 11, flow 10, count 4, route_gates 3, bottleneck 0
(the benchmark has only 7 bottleneck tasks; none was drawn); 24 carry a trap tag; 4 are matched-group members;
15 from sensitivity pairs and 8 from invariance pairs (one member each), 17 from no pair.

Checks run on 2026-12-04 (`tests/unit/test_score_audit.py` repeats them when the files are present):

- the v2 key has 40 rows; overlap of its task and scene ids with the exclusion list: 0 (checked by a script that
  prints only the overlap count; the key's contents were not displayed);
- SHA-256 of the 40 v2 PNGs vs `examples/images/*.png`: 0 matches; vs the 8 benchmark source images named in
  `docs/figures/*.svg`: 0; vs the images of all 23 excluded scenes: 0;
- the sheet has blank answer, confidence and notes columns, no reference/task/scene column, and no dataset id or
  image name in the sheet or instructions; the zip holds exactly the 42 packet files, byte-identical to the folder;
- 11 of the 40 v2 images also occur in the superseded v1 packet (which has no answers either; L1 has only 12 scenes,
  11 after exclusion, so overlap there is unavoidable).

## Coordinator checklist

1. Send each reviewer **only** `evidence/human_audit_packet_v2.zip`. Never the repository, the v1 packet,
   `examples/`, `docs/`, or `AUDITOR_DO_NOT_OPEN/`. Ideally run the audit before the repository is published.
2. Record each reviewer's background (P&ID experience yes/no) and declared prior exposure, without names. Reviewers
   return `audit_sheet_v2_<initials>.csv` by replying to the email, with their total minutes.
3. Put returns in `evidence/human_audit_returns/` and score them (the scorer matches rows by `audit_id`, so never
   score a v1 sheet with the v2 key or vice versa):
   `uv run python scripts/score_audit.py --key evidence/AUDITOR_DO_NOT_OPEN/human_audit_key_v2.csv --out evidence/human_audit_results.json evidence/human_audit_returns/audit_sheet_v2_*.csv`
4. Adjudicate each listed item (protocol step 4) and record the category in this file. Reveal references to
   reviewers only after all sheets are in.
5. Report under "Results" below: per-reviewer agreement with the reference with a Wilson 95% interval, kappa,
   adjudication categories, time spent.

The scorer is tested on simulated sheets built inside a temp directory for both keys
(`tests/unit/test_score_audit.py`, kappa checked by hand; skipped when a key is absent, e.g. in the public snapshot or
the Docker image). That is code testing, not an audit. `--out` is required, so a test can never write into
`evidence/`.

## Publication

- `evidence/AUDITOR_DO_NOT_OPEN/` (both keys) is excluded from the public snapshot by
  `scripts/make_submission_snapshot.sh`, which also fails closed on any `human_audit_key*` file (`docs/publication.md`).
- Packet v2 (folder and zip) and the exclusion list contain no answers and may be published. Publishing them before
  the audit is done weakens blindness only in the sense above (a reviewer could find the repository); running the
  audit first is recommended.
- The superseded v1 packet also contains no answers; three of its items are in `examples/`.

## Results

**Not yet performed by humans** (as of 2026-12-05; packet v2 is prepared; failure-case examples in `docs/failure-analysis.md` withhold its scenes and their pair partners). No AI-generated answers are, or will be, reported as human audit results.

**Blindness and the local dashboard (2026-12-05).** The full-benchmark dashboard (`scripts/build_dashboard.sh`,
header "Judge · contains references") shows every reference and model answer, including tasks on packet scenes.
It must not be shown to a human auditor before the audit is complete. Published failure-case examples
(`evidence/analysis/failure_cases.json`, `docs/failure-analysis.md`) withhold packet scenes and their pair partners.
