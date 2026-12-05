# Final judge review (skeptical, scored), 2026-12-04

Reviewer: an AI agent (Claude, the same model family that built the project) acting as a technically experienced
Track 2 judge. "Independent" here means a separate context with no edit rights. It does not mean an independent
person. The repository was read-only for this review, except for this file. All commands ran in a scratch clone
(`<local-scratch-dir>`, HEAD `28fe62e`). I did not open
`outputs/runs/test/**`, `outputs/runs/pilot3/**`, `outputs/analysis/**`, `evidence/AUDITOR_DO_NOT_OPEN` or `.env`.
I made no model API calls and no commits.

Labels: **CONFIRMED** means I reproduced it with a command or read it at the cited line. **SUSPECTED** means it
rests on reasoning or on a source I could not fetch.

## 0. What I executed (judge path, fresh clone, macOS arm64, Docker 29.6.1)

| Command | Result | Matches docs? |
|---|---|---|
| `uv sync --extra report` | 0.8 s | yes |
| `uv run visuforge demo` | exit 0, 58 s; 73 tasks, `ok=True checks=648`, 21/21 faults, MOCK eval, report | yes |
| `uv run pytest -q -rs` | **250 passed, 4 skipped, 4 xfailed** (155 s); the skips need gitignored `outputs/benchmark` and a mock rehearsal run | **no**: JUDGES.md:21 and :62 and README.md:210 say 254 passed |
| `docker build -t vf-judge .`, `--target with-rust` | pass (cached layers) | yes |
| `docker run --rm --network none vf-judge test` | **245 passed, 9 skipped, 4 xfailed** (2 min 38 s) | **no**: README.md:89–90 and JUDGES.md:32 say 211 passed, 4 skipped |
| `docker run --rm --network none -v …:/app/outputs vf-judge demo` | exit 0, 95 s; the four manifest hashes are **identical** to the host demo | yes |
| `vf-judge:rust visuforge-verify` on the demo and on the benchmark | 73/73 and 498/498 agree, 0 undefined | yes |
| `cargo test --release --locked` | 11 unit + 3 integration tests pass | yes |
| `ruff check` / `ruff format --check` | clean | yes |
| benchmark regenerate (106 s) → compare with `evidence/benchmark_manifest.json` | all four hashes identical | yes |
| `visuforge validate outputs/benchmark` | exit 0 | yes |
| `visuforge shortcuts run outputs/benchmark --out …` (the JUDGES.md:63 command) | `layout_prior` 421/439 reproduced; **`majority`/`question_only` columns differ** from `evidence/shortcut_baselines_benchmark.md` (for example count 16/59 vs 8/59), because a fresh clone has no `outputs/dev` and the tool falls back to in-sample fitting | **no**: README "matched line for line" holds only with `outputs/dev` present |
| challenge generate → `scripts/challenge_gate.py` → `validate` | hashes `dfd035ba…`, `c75dfd54…` as documented; GATE PASS (gated 0.47–0.58); validate exit 0 | yes |
| `visuforge validate /nonexistent`, `faults /nonexistent` | exit 1 / exit 1 (faults prints a raw traceback) | known |
| Dashboard (demo and benchmark builds with `--challenge --baselines`), headless Chromium 1440×900 and 390×844 | renders, 0 console or page errors; MOCK labelled on every view | yes |
| Frozen-file SHA-256s in `evidence/freeze/*.json` vs HEAD | 7/7 match | yes |
| Citations [10] VisionGraph, [11] Tunnel Vision, [13] Stürmer et al. DSAA 2025 | checked on arXiv: titles, authors, venues and the stated construction details are correct | yes |
| Citation [14] PIDQA (MDPI) | publisher returned HTTP 403; **not verified** | – |

Engineering reproducibility is real. Every pipeline claim I re-ran held, apart from the documentation drift noted
above.

## 1. Scored rubric estimate

Weights are from the public event page (`docs/compliance.md:28`). The participant guide
(`~/Downloads/Innodata AI Hackathon - Participant Submission Process and Guidelines.pdf`) names three overlapping
criteria (Implementation & Repeatability; Validity & Validation Evidence; Task Quality & Novelty) and says judges
run submissions in a standardised Docker environment. I map those three onto the five weighted criteria below.

| Criterion (weight) | Score /10 | Justification |
|---|---|---|
| Working Implementation / Implementation & Repeatability (25%) | **8.5** | One-command offline demo. The Docker image builds and runs with `--network none`. Benchmark hashes are byte-identical on regeneration and host = container. The Rust image works, and 250+ tests pass. Deductions: test counts in judge docs do not match a fresh clone (§2 item 3). There is no remote, so CI has never run (JUDGES.md:82). Four known runner defects are pinned as xfail. Linux hosts need `--user`. I did not re-run the linux/amd64 build; I rely on `evidence/docker/cross_platform_hashes.txt`. |
| Accuracy & Validation / Validity (25%) | **7.0** | Strong on reference correctness. Solver B rebuilds the graph from plain SVG geometry: I checked the emitted SVGs carry no ids, classes or data attributes. A, B and Rust agree 498/498, and the fault matrix and mutation testing are in place. Weak on everything after the SVG: the PNG that models see is verified only by pixel probes, and reversed arrows, missing pipes and swapped labels pass (limitations.md:141, open). The human audit has not been done, and its key is committed. The "independent" audits are the same model family. There is no model-side validity evidence yet: H1 (does the image matter) is pending. |
| Meaningful Variation (20%) | **6.0** | Five structural levels, six families, three misreading operators, matched groups and counterfactual pairs are real design variation. But: one drawing style and canvas; template wording (limitations.md:20–21); three palettes, of which two appear only in 15 restyle variants (limitations.md:13–14); 60 independent plants behind 498 tasks; and **all 12 L1 scenes share one topology** (limitations.md:139, M4). Variation in visual appearance, which is what a vision benchmark mostly needs, is minimal. |
| Originality & Engineering (15%) | **8.0** | Re-deriving each answer from the rendered SVG behind a test-enforced import wall is distinctive. So are operator-defined traps that predict the exact wrong answer, and, above all, the benchmark auditing itself for shortcuts, with a gated challenge set. Engineering quality is high. Deduction: the core skill (connectivity and crossings on rendered graphs) is well covered by VisionGraph, BlindTest and Tunnel Vision, and FlowVQA-style flowchart QA is not discussed (SUSPECTED omission). |
| Practical Impact & Clarity (15%) | **4.5** | No findings about any model yet. The deliverable for this track is "findings on model strengths and weaknesses" (guide). There is no walkthrough video (required by the guide). The documentation is large and full of process jargon (§3). The industrial framing is "rule-following on P&ID-style schematics" and is honestly scoped, but a P&ID engineer would see few of their real tasks (§2 item 4). The dashboard is polished but, by default, shows only MOCK series. |
| **Weighted total** | **≈ 7.0 / 10** | (8.5×.25 + 7.0×.25 + 6.0×.20 + 8.0×.15 + 4.5×.15 = 7.05) |

Sensitivity: if no model results and no video are submitted, Impact drops to about 3 and Validity to about 6.5, for
a total of about 6.6. If a clear one-page findings section on flash-lite plus a video is submitted, Impact rises to
about 6.5, for a total of about 7.4–7.6.

## 2. Top 10 remaining weaknesses, ranked by expected score impact

### 1. No model findings: the Track 2 deliverable is missing so far. CONFIRMED
- Evidence: every result cell is PENDING (technical-report.md:254–275; README.md:204 "(pending…)"; JUDGES.md:8).
  The guide's Track 2 deliverable is "pipeline, task outputs, and **findings on model strengths and weaknesses**".
  The public page asks for "A testing framework that **reveals** where multimodal AI succeeds or struggles". The
  analysis cutoff is 2026-12-05 and the deadline is 2026-12-06 23:59 IST (compliance.md:25), which leaves about one
  day to turn results into findings.
- Impact: hits Impact & Clarity, Validity (H1, the validity check, is unknown) and Variation (no evidence that the
  levels change difficulty). This is the largest single risk.
- Fix: run `scripts/cutoff_analysis.sh` on the cutoff date as planned. Then write a **one-page "Findings" section**
  at the top of README and technical report: H1–H4 verdicts with coverage, three to five worked failure examples
  from the dashboard's failure view (image, question, model answer, which misreading operator it matches), and
  per-family and per-level accuracy. If coverage is partial, say so in the first line. Effort: 4–6 h on 12-05/06.

### 2. The walkthrough video is required by the participant guide, but is unrecorded and marked "low/optional". CONFIRMED
- Evidence: guide, "Submission Deliverables": "**Walkthrough Demo:** A video demonstration showing the pipeline
  operating end-to-end". The repository says: compliance.md:60–62 ("treated as optional"), compliance.md:10 ("does
  not mention a video"), submission-checklist.md:85 ("low (not on the public page)"), tracker.md:179 ("not
  recorded"), demo-script.md:3 ("Optional"). compliance.md:70–75 says the participant guide is "not in the
  repository". The PDF is now in `~/Downloads` (file time 4 Dec 17:21, after HEAD `28fe62e` at 17:18), so the
  compliance analysis is out of date.
- Also from the guide, not mapped anywhere: "Validation Evidence: … execution metrics, failure cases, and
  **documented manual fixes**", and "Technical Explanation: … **reused components, model choices**, task variation
  strategies".
- Fix: record a 4–5 minute screen capture following `docs/demo-script.md`: Docker build, the offline demo, the
  dashboard's matched-trap and counterfactual views, the shortcut gate, and the findings page. Add a
  "Participant guide → artifact" table to compliance.md with the five deliverables, including where manual fixes
  are documented (tracker/limitations) and where model choices are stated (ADR-009). Effort: 2–3 h.

### 3. Judge-facing numbers are stale or contradictory; the judge's first command gives a different count. CONFIRMED
- Fresh-clone host pytest gives 250 passed and 4 skipped. JUDGES.md:21 and :62 and README.md:210 claim 254
  passed. The 4 extra tests need the gitignored `outputs/benchmark` and a mock rehearsal run, which only the
  author's checkout has.
- Docker gives 245 passed and 9 skipped. README.md:89–90 and JUDGES.md:32 say 211 passed and 4 skipped (at
  `f548378`).
- compliance.md:52 says "202 passing tests". The same 202 appears at tracker.md:45, validation.md:162,
  requirements-traceability.md:31, submission-checklist.md:36 and :48, and evidence/README.md:28. tracker.md:3
  says "Last updated: 2026-12-03 … HEAD `4867388`".
- JUDGES.md:14–15 says "Every command here was run from a fresh `git clone` … at `4c85949`". That is 14 commits
  before HEAD.
- limitations.md:146 and submission-checklist.md:83 say validation.md "still says 9 of 40". It does not:
  validation.md:213–214 says 40 of 40. The note about the staleness is itself stale.
- Fix: one table of verified counts (host fresh clone, Docker), generated by a script that writes
  `evidence/test_counts.txt`. Have every doc point to it instead of repeating numbers. Remove the commit-pinned
  prose from JUDGES.md. Effort: 45 min.

### 4. Industrial relevance is thin; a P&ID engineer would not recognise most of the tasks. CONFIRMED (content) / SUSPECTED (judge reaction)
- Evidence: semantics.md R2 treats a **stopped pump as a flow barrier**. No real isolation plan relies on that
  (limitations.md:145, m5). There are no check valves, line numbers, off-page connectors, spec breaks, reducers,
  multi-sheet drawings or ISA tag logic (`XV` means an actuated on/off valve and is used for every valve). The
  `isolation` family asks "which tanks lose supply if V closes". That is impact analysis, not the engineering
  task of choosing the valve set (double block-and-bleed, vents and drains) that isolates a piece of equipment.
  problem.md:10–11 still lists "Maintenance isolation planning … Which valve must be closed to isolate a section".
  No family asks that.
- Impact: Practical Impact (15%). Judges who know P&IDs will discount the framing. Judges who don't will not miss
  it.
- Fix (docs only, frozen data unchanged): in problem.md, replace the isolation-planning bullet with "impact of
  closing one valve". Add a five-row "what real P&ID reading needs that this does not test" table, and state the
  digitisation use case (P&ID → graph, the main industrial use of VLMs here) as the most direct application. For
  the finale, add a "find the isolation valve set for equipment X" family: it is cheap to solve with the existing
  graph code. Effort: 30 min (docs); 4–6 h (new family, post-deadline).

### 5. Verification ends at the SVG: the PNG is not truly verified, the human audit is not done, and its key is public. CONFIRMED
- Evidence: limitations.md:61–69 (shared structural input; none of the three engines reads the PNG) and :141 (M3:
  a reversed arrowhead, a missing pipe and swapped labels injected into the PNG pass every validator; **open**).
  The 21-fault matrix injects PNG faults only where probes exist (judge-audit M3). The human audit has not been
  performed, and its answer key is committed (limitations.md:83–88; JUDGES.md:78–79). Solver B also shares the
  `QuestionSpec`/`Answer` types and canonicalisation with Solver A (`solvers/independent.py:11` imports
  `visuforge.questions`). The reconstructor binds labels to symbols through SVG `<g>` grouping
  (`reconstruct.py:105–108`, `rect`+`text` group = tank and its label), not through geometry, so label proximity ambiguity is invisible to it. Rust reads
  the same scene JSON as Solver A (README.md:62–63 "third implementation", which is fair but is not a third
  input).
- Impact: "independently verified answers" is the challenge's core phrase. A sceptical judge will notice that the
  artefact shown to models is the one artefact nobody checks end to end.
- Fix (not frozen): add PNG probes for arrowhead orientation (compare triangle tip and base luminance along the
  pipe), pipe presence (sample along each SVG segment) and label presence (template-match the rendered glyph
  bitmaps). Add the three judge-audit faults to `validate/faults.py`, making 24/24. Run the 40-item human audit
  with one person who has not seen the repository, even if only partly; a 2-person, 40-item agreement is worth
  more than any further automated check. Effort: probes 3–4 h; human audit 1–2 h of someone else's time.

### 6. The Directional Shortcut Challenge is too small and too clustered for its S1 test, and its null is too weak. CONFIRMED (design) / SUSPECTED (inference consequences)
- Evidence: 40 tasks on 20 images from 12 seeds. **4 main scenes carry 24 of the 40 tasks**
  (configs/challenge_direction.toml:16; the dashboard shows 6 tasks per main scene). The 16 reverse-query items
  are 8 bands × {A→B, B→A}. S1 is a one-sided exact binomial test of 36 items against 0.5
  (methodology.md:566–569). That assumes independent items, but items are clustered within 4 images and within
  bands, so the variance under a model with image-level errors is larger than binomial. The best gated reader
  already scores 21/36 (0.58), so "above 0.5" at 24/36 is three items above a spatial-proximity heuristic. A
  reader that reads **one arrowhead per subsystem** scores 32/36 (gate output `per_band_orientation_oracle 0.8889`;
  technical-report.md:209–211). S1 therefore cannot separate "reads arrowheads" from "reads one arrowhead and
  assumes the rest". Only the 4 `reverse_pipe` pairs (8 items) can, and S2 is descriptive only. The gate is
  in-sample for one realisation (limitations.md:177–178).
- Fix: keep S1 as frozen. In the write-up, also report (a) an image-cluster bootstrap interval, (b) the difference
  from the best gated reader (21/36) rather than from 0.5, and (c) the 4 `reverse_pipe` pairs as the only
  arrowhead-specific evidence, all labelled post-hoc. Do not use the words "beats shortcuts" unless S1 clears
  0.89-reader territory on the reverse_pipe pairs. For the finale: 20+ main scenes, 16+ reverse_pipe pairs, and a
  held-out gate realisation. Effort: 1 h (write-up); 2 h (bigger v2 set, post-deadline).

### 7. Model coverage: realistically one "lite" model at submission. CONFIRMED
- Evidence: technical-report.md:245–246 lists `gemini-3.5-flash-lite` (tier A+B) and `gemini-4-hydrogen` (tier
  A). methodology.md:362–364 states that hydrogen's 20 requests/day cannot finish tier A before the finale, let
  alone by 12-06. The hydrogen dev pilot returned 1 ok row out of 27 (`evidence/pilot_report.md`: 5 `api_error`,
  21 `missing`). CLAUDE.md:4 says "frontier-model evaluation". The flash-lite dev pilot scored 22/27, so H3 on 37
  groups may see very few discordant pairs (it needs a gap of about 21–35 points, limitations.md:34).
- Impact: with one small model and no cross-model contrast, "where multimodal AI succeeds or struggles" becomes "where
  one model struggles". That is fine if stated, and weak if dressed up.
- Fix: remove hydrogen from the §6 tables, or mark it "not run by submission". Name the single model in the first
  line of the findings. Ask the participant to approve a small paid budget (a few USD) for one frontier model on
  tier A (254 requests). That would be the single largest Impact gain available, and it needs explicit user
  approval under CLAUDE.md. Effort: 15 min (docs); 1–2 h (one paid tier A run, if approved).

### 8. Documentation volume and internal process jargon bury the result. CONFIRMED
- Evidence: 22 docs, about 3,760 lines. README, JUDGES, technical report and methodology alone are about 14,300
  words. README opens with three status paragraphs, one of which reports an audit failure (README.md:16–28),
  before it shows a single image. The text is full of internal references: "§11b.3 item 9", "erratum 14.2",
  "coordinator", "workstream", "WS5-R2", commit hashes in running prose. The technical report's Abstract is
  "PENDING" (technical-report.md:11). Two demo scripts exist (demo-3min.md, demo-script.md).
- Fix: README top should be one example image, a three-line "what it finds" box (filled after the cutoff), the
  one-command demo, and a link to JUDGES.md. Move the audit trail and amendment history into
  `docs/audit/README.md`. Cut the technical report to "brief technical explanation" length (the official wording)
  and push the tables into appendices. Effort: 1.5–2 h.

### 9. Pre-registration timing is only as credible as local git timestamps. CONFIRMED (facts) / SUSPECTED (judge reaction)
- Evidence: `git remote -v` is empty (JUDGES.md:82). All 47 commits fall between 2026-12-03 13:30 and 2026-12-04
  17:18 IST, and author date equals committer date throughout. The first commit (`705758e`) already holds 39 files
  and 4,706 lines. The pre-registration was written at `4867388` (12-03 18:38), the freeze at `ae2f078` (21:30),
  test requests followed, then amendments 11b.1 and 11b.2 (`37c1131`/`ccdb7db`, 23:15–23:25, with step-1 status
  counts known) and 11b.3 (`f548378`, 12-04 13:04, after about 16 h of collection). The amendments are disclosed
  and nothing frozen changed: I verified 7/7 frozen file hashes at HEAD. But a judge cannot verify any of these
  times independently, and `scored.jsonl` files already sit in the test run directories (limitations.md:170, R8),
  so blinding rests on trust.
- Fix: before results are examined, publish SHA-256 sums of `docs/methodology.md` and `evidence/freeze/**` to an
  external timestamp (OpenTimestamps, a public gist, or an email to the organisers' support address). Say in
  JUDGES.md, in one sentence, that the timeline is self-attested. Effort: 15 min (requires the participant).

### 10. Evidence index gaps and a re-check that does not reproduce its evidence. CONFIRMED
- Evidence: JUDGES.md:47 says `evidence/README.md` gives "the command behind every evidence file", but
  `grep -i shortcut evidence/README.md` returns nothing. The shortcut and challenge evidence files are not listed.
  JUDGES.md:63's re-check command, run in a fresh clone, produces different `majority`/`question_only` numbers
  (in-sample fallback, labelled as such in the output) because `outputs/dev` does not exist. The demo dashboard,
  which is the one judges open, shows "Supplementary … Not included in this build" and has no Shortcut-baselines
  view, so §4a, the most original contribution, is invisible on the default path.
- Fix: list both commands in evidence/README.md. Change JUDGES.md:63 to generate `configs/dev.toml` first, or pass
  `--majority-from`. Have `visuforge demo` (or a `visuforge demo --full`) run the challenge build, the gate and the
  baselines, and pass `--challenge --baselines` to the report. Effort: 1 h.

Not in the top 10 but real: R1–R4 runner defects (deferred, xfail-pinned); frozen parser mis-scorings (m1);
`crossing_as_junction` operator not faithful for multiply-crossed pipes (m2); legend scope in count questions
(M2); H4 largely implied by item accuracy (M1); `visuforge faults` prints a raw traceback on a bad path; the
Docker image is 601 MB.

## 3. What would confuse or irritate a time-pressed judge in the first 10 minutes

1. **Opening with a confession.** README.md:24–28 tells the judge, before any picture, that an audit found the
   benchmark's direction items can be passed by an arrow-blind reader. Stating it is honest and good science, but
   it frames the project as flawed before showing its strengths. Move it below the example and the findings.
2. **"Model results: pending" everywhere** (README.md:18–20 and :204; JUDGES.md:8; technical report Abstract).
   A judge's first question, "so how do models do?", has no answer.
3. **The counts the judge sees do not match the docs** (250 vs 254; 245 / 9 skipped vs 211 / 4 skipped). This is a
   small thing that damages trust in every other number.
4. **The dashboard opens on MOCK data under a "CONFIRMATORY · PRE-REGISTERED" banner.** The Results view shows
   two MOCK series at 23.3% beneath "Only this tier carries verdicts" (screenshot). It is labelled correctly, but a
   skimming judge sees confirmatory branding on fake numbers. Hide the confirmatory badge when no real series is
   loaded.
5. **Jargon density:** "§11b.3 item 2", "erratum 14.2 (7 of 16)", "tier A+B", "textB", "WS5-R1", "coordinator",
   "freeze record", "terminal rows". A judge has to read methodology.md to parse README.md.
6. **Event naming:** CLAUDE.md and the docs say "Innodata Frontier AI Hackathon 2026, Track 2", while the official
   page says "Innodata AI Hackathon, Challenge 02" (compliance.md:66–67). compliance.md:14–16 also admits that an
   earlier version checked the wrong event, which a judge may read as carelessness.
7. **No remote and no CI run** (JUDGES.md:82). If the submission is an archive, fine. If a repo link is expected,
   it does not exist yet (submission-checklist.md:76, blocker).
8. **macOS-isms:** `open outputs/demo/report/index.html`, and Docker-written files owned by root on Linux unless
   `--user` is added (noted, but easy to miss).
9. **Two demo documents, 22 docs, six "start here"-style pointers** (README tour, JUDGES, submission checklist,
   compliance, traceability, technical report).

## 4. Claims that are overstated or unsupported

| Claim (location) | Problem | Status |
|---|---|---|
| "two independent solvers" / "independently verified answers" (README.md:6, :45–50; CLAUDE.md:4) | Independent in code and input format (SVG vs scene). Not independent in semantics, in the question spec (`independent.py:11`), or in label binding (SVG grouping). None of the three reads the PNG models see. The caveat is in limitations.md, but the headline is unqualified. | CONFIRMED |
| "Rust verifier: a third implementation … re-derives every reference" (README.md:62–63) | It reads the same scene JSON as Solver A, and it does not re-derive misread answers or trap tags (judge-audit m2). It guards against implementation bugs, not input errors. | CONFIRMED |
| "Three independent audits" (technical-report.md:133; README.md:259) | Every audit was done by an agent of the same model family that wrote the code (disclosure.md:5–13). That is useful, but "independent" suggests independent people. | CONFIRMED |
| "The Directional Shortcut Challenge defeats those readers" (JUDGES.md:64) | True only for the gated arrow-ignoring readers on one in-sample realisation. A one-arrow-per-subsystem reader scores 0.89. "Defeats shortcuts" needs that qualifier. | CONFIRMED |
| "Every command here was run from a fresh `git clone` … at `4c85949`" (JUDGES.md:14–15) | 14 commits before HEAD. Counts have changed since (see §2 item 3). | CONFIRMED |
| "the baselines table matched `evidence/…` line for line" (README.md:154–155) | Only when `outputs/dev` exists. In a fresh clone, 7 rows differ. | CONFIRMED |
| "Meaningful Variation: … three palettes, any seed" (compliance.md:54) | Two palettes appear only in 15 restyle variants. "Any seed" is possible but not evidenced as variation: 60 plants, and L1 is a single topology. | CONFIRMED |
| "frontier-model evaluation" (CLAUDE.md:4); "evaluates multimodal models" (README.md:6) | One free-tier "lite" model is realistic by submission; hydrogen cannot finish (methodology.md:362–364). | CONFIRMED |
| "Maintenance isolation planning" as an application (problem.md:10–11) | No family asks which valves isolate a section. R2's stopped-pump-as-barrier contradicts isolation practice. | CONFIRMED |
| "Solver mutation score 95.0%" (README.md:61, :219; JUDGES.md:61) | Measured at `cc8b5da`, before the audit-driven solver and validator changes; not re-run. Covers solvers only. | CONFIRMED (stated in limitations.md:80–82, not next to the headline) |
| "Frozen before any test-split request" (methodology.md header) | True by the git record, which only the author holds. Amendments 11b.1–11b.3 came after collection began (disclosed). It cannot be verified externally. | CONFIRMED facts; credibility SUSPECTED |
| compliance.md: video "optional"; participant guide "not in the repository" (compliance.md:60–62, :70–75) | The participant guide lists the walkthrough video as a required deliverable. | CONFIRMED |
| Related work "checked against its primary source" (related-work.md:3) | I confirmed [10], [11] and [13]. [14] PIDQA could not be fetched (403). FlowVQA (flowchart QA), named in the earlier judge audit M7, is still not discussed. | CONFIRMED / SUSPECTED |

## 5. What is genuinely strong (for calibration, not praise)

- Determinism and Docker reproducibility hold under a cold, fresh-clone run, including `--network none` and
  host/container hash identity.
- Solver B works from plain SVG geometry with no semantic attributes in the file, behind an AST-enforced import
  wall (`tests/unit/test_independence.py`).
- The shortcut audit (§4a) and its quantitative, reproducible baselines (`layout_prior` 421/439 reproduced
  exactly) are the most competitively differentiating element. Most benchmark entries will not audit themselves.
- Frozen-file hashes match HEAD. Known defects are pinned by strict-xfail tests rather than hidden.
