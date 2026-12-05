# Future evaluation (finalist stage)

Status as of 2026-12-05. This is a plan, not a result. Nothing here has been run, and no claim is made about how
any model will perform.

## Where things stand

- Primary evidence for the initial submission: the frozen `gemini-3.5-flash-lite` evaluation (604 terminal test
  rows, all ok) and the separately frozen Directional Shortcut Challenge (40 rows, all ok).
- **Limitation:** the confirmatory findings (H1-H4) rest on one fully evaluated model. They say nothing about
  whether the same pattern holds for other models.
- `gemini-4-hydrogen` is deferred to the finalist stage, when organizer credits for finalists are available. Its
  10-task dev pilot (9/10 ok, 1 `api_error` after retries, HTTP 503) is an infrastructure check only. No freeze
  record exists and no test-split request was made. The integration, configs, checkpoints, raw responses and logs
  are preserved.
- No paid API calls have been made. None will be made without explicit approval.

## Candidate models

- Stronger Gemini models, including the `gemini-4-hydrogen` tier (tiers A and B).
- GPT-family multimodal models.
- Claude-family multimodal models.
- Other multimodal models, including the open-weight options listed under "Cross-provider options" in
  `docs/tracker.md`.

The final list depends on the credits and quotas available at that stage.

## Procedure for each new model

1. **Pilot** (`docs/methodology.md` §11a): a small dev-split run that checks the integration, parsing and
   retry behaviour. Pilot output is never reported as a benchmark result.
2. **Freeze record** (§12): model identifier, configuration and hashes recorded before any test-split request.
3. **Same frozen prompt and scoring** as the existing evaluation. No prompt or parser changes per model.
4. **Holm correction per model** over that model's confirmatory family, as in the existing pre-registration.
5. **Cross-model comparisons are exploratory.** The confirmatory claims stay per model.
6. **Challenge set** (§14): run the Directional Shortcut Challenge under its own protocol and freeze.

## Budget estimate

Before any run, use `visuforge eval estimate` (and `visuforge eval run --dry-run`, which makes no calls) to count
requests per condition and project the cost from the provider's published prices. Requests are counted per task and
condition: H3 74, H4 180, H1 image 100, H1 question-only 100, H2 150, plus 40 for the challenge set. Approval is
requested with that estimate before spending.

## What would change the conclusions

- A different model showing a different pattern on the confirmatory hypotheses would show that the current
  findings are model-specific.
- The same pattern across several models would support, but not prove, a general claim. Cross-model comparisons
  remain exploratory.
- Failures concentrated in tasks that the shortcut baselines or the challenge set flag would change the
  interpretation of what the tasks measure.
- A human audit, if performed (packet prepared, not performed), could change the confidence in the reference
  answers.
