# Hackathon compliance check

**Source:** the official event page, https://hack2skill.com/event/innodata (Innodata, on Hack2skill). It was
rendered with headless Chrome on 2026-12-03 because the page needs JavaScript. Quotes below are verbatim.

**Re-check 2026-12-04.** A plain web fetch of the page returns only the title "Hack2skill" (the content is
rendered by JavaScript). The page was rendered again with headless Chrome (`--dump-dom`) on 2026-12-04. Every
quote in "Official facts" below is still on the page, unchanged. The page links no participant guide, rules
PDF, problem-statement document or submission template (the only document link is the generic terms page,
https://hack2skill.com/legacy/tnc). The page does not mention a video, slide deck, GitHub repository, Docker,
mutation testing or a page limit. A web search on 2026-12-04 found no public participant guide for this event.
Anything beyond the page's text comes from the participant guide or the Participant Dashboard (both below).

**Participant guide (added 2026-12-04).** The participant supplied the organizer document "Innodata AI Hackathon —
Participant Guide & Technical Specifications" (PDF, 4 pages, file name "Innodata AI Hackathon - Participant
Submission Process and Guidelines.pdf"; no version or date printed on it). It was read in full on 2026-12-04. It is
an organizer document and is **not copied into this repository**; short verbatim quotes are given below with
their page. Where this file says "guide p. N", it means that PDF.

**Participant dashboard (added 2026-12-04).** Facts marked "per participant dashboard" were **reported by the
participant on 2026-12-04**; the dashboard needs a login and was not seen by any agent.

A first version of this file (2026-12-03) was checked against a different event by mistake: a one-day New York
hackathon run by Innodata on 14 November 2026. Nothing from that event applies to this project, and its
requirements, dates and rules have been removed.

## Official facts

| Item | Official text |
|---|---|
| Name | "Innodata AI Hackathon" ("Innodata AI Hackathon 2026 · New Delhi Finale") |
| Format | "Hybrid"; the build phase is virtual, and the "Grand Finale — New Delhi" is "20 December 2026" |
| Team | "solo or teams of up to 4"; "aged 18 and above from across India" |
| Timeline (deadline time superseded, see discrepancy 1) | Registrations open "10 November 2026"; problem-statement explainer "19 November 2026"; "Registration & Submission Deadline … 6 December 2026 · 11:59 PM IST"; "Evaluation & Shortlisting … 7–14 December 2026"; "Finalist Mentor Connect … 15 December 2026"; finale "20 December 2026" |
| Challenge | "Challenge 02 · Visual Task Factory: Develop a system that generates visual tasks and verifies how accurately AI understands images." Full statement (expanded on the page): "AI models can describe pictures, read charts, and answer visual questions — but how accurately do they understand what they're seeing? Create a system that generates visual tasks and uses independently verified answers to evaluate AI models." Example: "Generate a bar chart with known values, ask an AI model to identify the tallest bar, and automatically verify whether its answer is correct." Build: "A pipeline that generates synthetic images and visual questions." "Verified answers to evaluate model responses." "A testing framework that reveals where multimodal AI succeeds or struggles." |
| What to submit | "a working AI solution for your chosen challenge, along with source code, setup instructions, sample outputs, validation evidence, and a brief technical explanation via your Participant Dashboard" |
| Evaluation criteria | Working Implementation **25%**; Accuracy & Validation **25%**; Meaningful Variation **20%**; Originality & Engineering **15%**; Practical Impact & Clarity **15%** |
| Credits | "Learn from industry experts, earn AI credits"; FAQ: "Finalists receive AI model credits, live expert sessions, and hands-on mentorship" |
| Finale | "Finalists also receive AI model credits, live expert sessions, hands-on mentorship, and a showcase slot at the Grand Finale in New Delhi"; FAQ: "shortlisted teams showcase their solutions to industry experts" |
| Prize pool | ₹10,00,000 (₹5 lakh / ₹3 lakh / ₹2 lakh) |
| Contact | support+innodata@hack2skill.com |


## Facts from the participant guide (organizer PDF, read 2026-12-04)

Short verbatim quotes; page numbers refer to the 4-page PDF.

| Item | Guide text | Applies to Track 2? |
|---|---|---|
| Track 2 objective | "Participants select their own image family and define a visual problem with practical impact." (p. 1) | yes |
| Track 2 deliverables | "Participants submit their pipeline, task outputs, and findings on model strengths and weaknesses." (p. 1) | yes |
| Five deliverables, both tracks | "Both tracks must submit a complete project package consisting of five key components" (p. 3): Runnable Source Code ("Clean repository containing complete setup and execution instructions"); Sample Outputs ("… or generated tasks and model evaluation findings for Track 2"); Validation Evidence ("Test logs, execution metrics, failure cases, and documented manual fixes. Mutation testing … is strongly recommended"); Technical Explanation ("design decisions, core assumptions, reused components, model choices, and task variation strategies"); Walkthrough Demo ("A video demonstration showing the pipeline operating end-to-end") | yes, all five |
| Judging | "Judges will execute submissions in a standardized Docker environment. Automated pipeline reliability takes precedence over manual output corrections." (p. 3); "Validity & Validation Evidence: Measured by strict adherence to the validation matrix and test suite integrity."; "Task Quality & Novelty: … feature realisticness, requirement clarity, and meaningful task variation." | yes (the "validation matrix" the guide defines is Harbor nop/oracle, a Track 1 item; see discrepancy 8) |
| Team | "Teams of 1 to 4 individuals are allowed, and solo participants are accepted." (p. 4) | yes |
| Security scope | out of scope: "tasks that create or exploit vulnerabilities, malicious code, or tests requiring external network access or real credentials" (p. 4) | read as applying to both tracks; VisuForge's tests and demo run with `--network none` and need no keys |
| Tools and models | "Participants may use any coding agents or models for Track 1 pipelines, provided all tools and models are declared in the technical documentation." (p. 4) | worded for Track 1; VisuForge declares everything anyway (`docs/disclosure.md`) |
| Model API access | "Maintained within event usage limits with keys kept in environment variables." (p. 2, Track 1 environment list) | followed anyway (keys only via environment; `.env` git-ignored) |
| Finale | "Finalist teams will present live on December 20." (p. 4) | yes |
| Starter repositories (pallets/click, colinhacks/zod, open-source-parsers/jsoncpp), commit selection and `base_commit`, Harbor 0.25.x, task package layout (`instruction.md`, `solution/`, `tests/` with `fail_to_pass.json`/`pass_to_pass.json`, `environment/`, `task.toml`), nop/oracle checks and reward rule, "5 distinct, substantively different tasks", feature-not-bug-fix scope | pp. 1–3, every one introduced as "Track 1" | **no** (Track 1 only) |

The guide gives **no length** for the video, **no submission format** (link, archive, upload) and **no deadline**.

## Facts from the participant dashboard (reported by the participant on 2026-12-04)

| Item | As reported |
|---|---|
| Deadline | 6 December 2026, **11:55 PM IST** |
| Repositories and Harbor | the dashboard mentions "compulsory repositories" and Harbor v0.25.x (resolved by written organizer confirmation of 2026-12-05: Track 1 only; see discrepancy 2) |
| Submission form | the Hack2skill dashboard is the official submission form; it is **not available to the agents** and has not been checked against this repository |

## Submission items → VisuForge

| Required item | Source | Where | Status |
|---|---|---|---|
| Working solution, source code, setup instructions | page; guide p. 3 "Runnable Source Code" | `src/`, `rust/`, `Dockerfile`, `uv.lock`, `README.md` Quickstart and Docker sections, `docs/JUDGES.md` | met (content); **publishing the repository is participant-only** (no remote exists) |
| Sample outputs: generated tasks | page; guide p. 3 | `examples/` (16 tasks, 6 images); full benchmark and challenge set regenerate deterministically (hashes in `evidence/`) | met |
| Sample outputs: model evaluation findings | guide p. 1, p. 3 | `docs/technical-report.md` §6–7, `docs/methodology.md` §13, `evidence/analysis/`, `docs/failure-analysis.md`, `docs/results-template.md` | **present** (one model, `gemini-3.5-flash-lite`; analysed 2026-12-05; H3/H4 marginal) |
| Validation evidence | page; guide p. 3 | `evidence/` (index `evidence/README.md`), `docs/validation.md`; manual interventions: `docs/technical-report.md` §10c | met for the pipeline; model failure cases present (`docs/failure-analysis.md`, exploratory; `docs/requirements-traceability.md` B9) |
| Technical explanation | page ("brief technical explanation"); guide p. 3 | `docs/technical-report.md` (§10 covers the guide's five named topics) | met; finalised 2026-12-05 |
| Walkthrough demo video | guide p. 3 ("Both tracks must submit") | script `docs/demo-script.md` | **required; NOT yet recorded (planned 2026-12-06); participant-only blocker** |
| Official submission form | Hack2skill participant dashboard (the official submission form; distinct from the VisuForge product dashboard). The four-page participant PDF is a technical guide, not a fillable template | — | **participant-only: fill and submit; not seen by agents** |
| Submitted "via your Participant Dashboard" | page | hack2skill.com dashboard (login) | **participant-only** |

The full requirement → artifact → status matrix is `docs/requirements-traceability.md`; the final checklist is
`docs/submission-checklist.md`; the judge quick-start is `docs/JUDGES.md`.

## Deliverable status (2026-12-05; the submission is not complete)

| Deliverable | Status |
|---|---|
| 1. Runnable source code | present |
| 2. Sample outputs | present |
| 3. Validation evidence | present |
| 4. Technical documentation | being finalised on 2026-12-05 |
| 5. Walkthrough video | **NOT yet recorded** (planned for 2026-12-06) |
| Human audit (internal methodological enhancement, not a mandatory deliverable) | packet prepared; **NOT performed** |

Primary model evidence for the initial submission: the completed, frozen `gemini-3.5-flash-lite` evaluation (604
terminal test rows: H3 74, H4 180, H1 image 100, H1 question-only 100, H2 150; all final rows ok, 0 non-terminal)
and the separately frozen Directional Shortcut Challenge (40 rows, all ok). **Limitation: the confirmatory findings
rest on one fully evaluated model.**

`gemini-4-hydrogen` is **deferred to the finalist stage** (organizer credits for finalists). Status: a 10-task dev
pilot, 9/10 ok, 1 task ended `api_error` (HTTP 503) after retries; no Hydrogen freeze record exists; no Hydrogen
test-split request was ever made; the queued retry was a session-only waiter that no longer exists (no process to
stop). Integration, configs, checkpoints, raw responses and logs are preserved. Pilot results are infrastructure
checks only, never benchmark results. No paid API calls were made. Plan: `docs/future-evaluation.md`.

## Evaluation criteria → strongest evidence

| Criterion (weight) | Evidence a judge can check |
|---|---|
| Working Implementation (25%); guide: Implementation & Repeatability | one-command offline demo; Docker build and run verified (`evidence/docker/`, `docs/submission-checklist.md` §4); test suite passes on the host, in a fresh clone and in Docker, counts and skips per environment in `docs/test-counts.md`; no hand-edited outputs (`docs/technical-report.md` §10c) |
| Accuracy & Validation (25%); guide: Validity & Validation Evidence | two solvers with different inputs, scene and drawn SVG (498/498 agree; they share the semantics, and neither reads the PNG, which is checked only by pixel probes), Rust re-check on the scene (498/498), 21/21 injected faults detected, 95.0% solver mutation score (measured at `cc8b5da`, before later solver changes; not re-run), shortcut audit (`docs/technical-report.md` §4a); blind human audit packet ready, audit not performed |
| Meaningful Variation (20%); guide: Task Quality & Novelty | five structural levels, six question families, three misreading operators, 37 matched trap–control groups, 60 sensitivity + 30 invariance counterfactual pairs; supplementary direction challenge (40 tasks); new splits from any seed (dev and test splits generated). Limits: one drawing style and canvas; all base images use the `default` palette and the other two palettes appear only in 15 `restyle` variants; 60 main scenes behind 498 tasks; all 12 L1 main scenes share one topology (`docs/limitations.md`) |
| Originality & Engineering (15%) | independence by different input (SVG reconstruction), computed trap taxonomy, pre-registration with per-model hash freeze, cross-platform pixel-identical output |
| Practical Impact & Clarity (15%) | rule-following on simplified P&ID-style schematics (connectivity, direction, valve and pump state, impact of closing one valve); not isolation planning; gaps and future path in `docs/problem.md`; dashboard; technical report; demo |

## Discrepancies (documented; discrepancy 2 resolved 2026-12-05, the others open)

1. **Deadline time.** The public page says "6 December 2026 · 11:59 PM IST". The dashboard says **11:55 PM IST**
   (per participant dashboard, reported by the participant on 2026-12-04). The guide gives no deadline.
   **Recommendation: treat 6 December 2026, 11:55 PM IST as the deadline**, and aim to finish well before it
   (upload and video processing can be slow near a deadline).
2. **Harbor, starter repositories, `task.toml`, nop/oracle. RESOLVED by written organizer confirmation
   (2026-12-05).** The dashboard mentioned compulsory repositories and Harbor v0.25.x (reported by the participant
   on 2026-12-04), while the guide introduces each of these as Track 1 items (pp. 1-3). Hack2skill support confirmed
   in writing on 2026-12-05 that the designated starter repositories (pallets/click, colinhacks/zod, jsoncpp) and
   Harbor v0.25.x apply to Track 1 (Coding Task Factory) only. Track 2 participants are not bound by them and may
   choose their own image family, visual problem and generation/evaluation pipeline; an independently developed
   pipeline is permitted provided it meets the Track 2 objectives and the overall deliverables. The mandatory
   deliverables were reiterated: (1) runnable source code, (2) sample outputs, (3) validation evidence,
   (4) technical documentation, (5) end-to-end walkthrough demonstration (video). **Decision: the Track 2
   architecture stands** (VisuForge's own dataset format, `visuforge validate`, fault matrix, Docker image). No
   Harbor wrapper is needed. The confirmation is recorded here by substance only; the correspondence is not
   reproduced.
3. **Walkthrough video: now required.** The public page does not mention a video. The guide (p. 3) lists
   "Walkthrough Demo: A video demonstration showing the pipeline operating end-to-end" among the five components
   that "Both tracks must submit". The guide applies: the video is **required**. Only the participant can record and
   upload it. No length is given; `docs/demo-script.md` targets 5 minutes. (Earlier versions of this file treated
   the video as optional; superseded.)
4. **Official submission form.** The Hack2skill dashboard is the official submission form (distinct from the
   VisuForge product dashboard). The four-page participant PDF is a technical guide, not a fillable template. The
   form is not available to the agents; its fields may ask for things this repository presents differently.
   Pending: the participant fills it from `docs/submission-checklist.md` and notes any field that has no artifact.
5. **Tool and model declaration.** The guide's sentence is worded for "Track 1 pipelines" (p. 4). VisuForge
   declares all AI tools and evaluated models regardless (`docs/disclosure.md`, `docs/technical-report.md` §10d).
6. **AI credits.** The overview says participants "earn AI credits". The FAQ gives model credits to *finalists*.
   The guide says keys must stay "within event usage limits" (Track 1 list) but does not mention credits. All
   evaluation so far uses the Gemini free tier.
7. **Event name.** The project docs once said "Innodata Frontier AI Hackathon 2026", "Track 2". The page says
   "Innodata AI Hackathon" and "Challenge 02"; the guide says "Track 2: Visual Problem & Model Evaluation". All
   refer to the same challenge; submission text uses the official names.
8. **Validation matrix.** The guide's judging criterion "strict adherence to the validation matrix" refers to the
   Harbor nop/oracle matrix it defines for Track 1. For Track 2 the closest analogue is the reference-verification
   matrix (`visuforge validate`: 15 checks re-derived from files) and the fault-injection matrix (21/21). Stated as
   our reading, not as an organizer ruling.
9. **Brief vs guide.** Earlier rows of `docs/requirements-traceability.md` (Docker environment, mutation testing,
   execution metrics, documented manual fixes, model choices) were paraphrased from a brief given to the team. The
   guide now supplies the source text for all of them except "trade-offs", which the guide does not ask for.
10. **Submission format.** The page says only "via your Participant Dashboard"; the guide says "complete project
    package" and "Clean repository". Whether a public repository link, an uploaded archive or a video link is
    asked for is visible only in the dashboard and its template. The repository has no remote (`git remote -v` is
    empty), so a link cannot be given until the participant creates one.
11. **Finale showcase.** The guide says finalists "present live on December 20". Format and length are not stated;
    `docs/demo-3min.md` is prepared for a three-minute slot.
