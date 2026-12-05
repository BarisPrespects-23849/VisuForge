# Publication: sanitized submission snapshot

**Update (2026-12-05): the sanitized snapshot is published at github.com/BarisPrespects-23849/VisuForge. The
development repository is not published. The text below is the earlier record.**

**Status (2026-12-04): snapshot built and verified locally. Nothing has been published.** No remote exists, nothing
was pushed, and the development repository's history was not rewritten. Publishing is a user-only step (last
section).

## Why a snapshot instead of the existing history

The development repository has never had a remote. Its history contains the blind human-audit answer key
(`evidence/AUDITOR_DO_NOT_OPEN/human_audit_key.csv`, added in `7411502`, changed in `a8d4b83` and `09d614e`; an
older key `evidence/human_audit_key.csv` is also in history). Pushing that history would hand the key to anyone,
auditors included. Rewriting history (`filter-branch`, `filter-repo`) would invalidate the commit ids that the
docs, evidence logs and the pre-registration freeze record cite as provenance.

So the development repository stays private and untouched, and a fresh repository is published instead:
`git archive HEAD`, minus excluded paths, in a new directory outside the repo, with one commit and no remote.
Commit ids cited in docs and evidence remain valid references into the private history; the snapshot's
`SNAPSHOT.md` says so and names the source commit.

## Command

```bash
scripts/make_submission_snapshot.sh                       # -> ../VisuForge-submission (refuses if it exists)
scripts/make_submission_snapshot.sh --force               # replace a previous snapshot made by this script
scripts/make_submission_snapshot.sh /some/other/dir       # different destination (must be outside the repo)
SNAPSHOT_AUTHOR_NAME="..." SNAPSHOT_AUTHOR_EMAIL="...@users.noreply.github.com" scripts/make_submission_snapshot.sh --force
```

Run it after the final commit: the archive is of `HEAD`, and uncommitted changes are not included (the script
warns when tracked files are dirty). It is deterministic: same `HEAD`, same identity -> same snapshot commit id
(author and committer dates are copied from the source commit).

What it does:

1. `git archive HEAD | tar -x` into the destination (only tracked files at `HEAD`).
2. Removes `evidence/AUDITOR_DO_NOT_OPEN/`.
3. Replaces local scratch paths (`/private/tmp/claude-<uid>/...` -> `<local-scratch-dir>`), the checkout path
   (-> `<repo>`) and the home directory (-> `~`) in text files, evidence logs included (default since
   2026-12-04, per the participant). Every changed file is listed in `SNAPSHOT.md`. Only the published copies are
   changed: the originals stay byte-identical in the private repository. `SCRUB_EVIDENCE=0` leaves evidence logs
   unscrubbed, and the remaining local paths are then listed in `SNAPSHOT.md`.
4. Fails closed if: the key directory or any `human_audit_key*` file is present; a `.env*` (other than
   `.env.example`), `*.pem`, `*.key`, `id_rsa*` or `*.p12` file is present; any file matches Google `AIza…`,
   `sk-…`, `ghp_…`, `github_pat_…`, Slack `xox?-…`, AWS `AKIA…`, Hugging Face `hf_…` or a PEM private-key header;
   `.env.example` has a non-empty value.
5. Writes `SNAPSHOT.md` (provenance, exclusions, path handling) and `MANIFEST.sha256` (every file except itself;
   check with `shasum -a 256 -c MANIFEST.sha256`).
6. `git init -b main`, one commit, verifies there is no remote.

## What is excluded and why

| Path | Why | Where it lives |
|---|---|---|
| `evidence/AUDITOR_DO_NOT_OPEN/` (key + its README) | the audit must stay blind | private development repo, `evidence/AUDITOR_DO_NOT_OPEN/human_audit_key.csv` (tracked there; also in its history). The audit coordinator scores returns from that checkout (`docs/human-audit.md`, coordinator checklist step 3) |
| `outputs/` (incl. `outputs/runs/**`, `outputs/analysis/**`, scratch `_*` dirs) | git-ignored, never tracked; regenerable (`docs/JUDGES.md`). Raw eval runs are not published; the cutoff outputs (2026-12-05) are copied unchanged to `evidence/analysis/` | local only |
| `mutants/` (4.2 MB), `rust/verifier/target/` (47 MB), `.venv`, caches | git-ignored build/tool output | local only |
| `.env` | git-ignored secret file; never opened or copied | local only |
| `.claude/` (agent worktrees) | not tracked | local only |

Kept: all of `evidence/` except the key directory (judges need it: manifests, validation reports, Docker logs,
the blind packet `evidence/human_audit_packet/`), `docs/`, `examples/` (references are public by design),
`assets/`, `configs/`, `src/`, `tests/`, `rust/verifier/` sources, `scripts/`, `CLAUDE.md`, `.env.example`
(empty values).

## Security scan (2026-12-04, source `28fe62e`)

Scanned: working tree, all 47 commits of history (`git log -p --all`), `evidence/`, `docs/`, `examples/`,
`outputs/{benchmark,challenge_direction,sample,demo}`. The key file was located by path, size and git presence
only; its contents were not opened. `.env` was not opened.

| Category | Development repo | Snapshot |
|---|---|---|
| API keys / tokens (Google, OpenAI/Anthropic `sk-`, GitHub, Slack, AWS, HF, PEM), tree and history | 0 | 0 |
| Generic `key/token/secret/password = <16+ chars>` assignments in history | 0 | 0 |
| `.env` files | `.env` exists, untracked, git-ignored, never in history; `.env.example` tracked with empty values | `.env.example` only |
| Absolute local paths | 19 lines in 4 tracked files (`docs/audit/solvers-and-rendering.md`; `evidence/docker_info.txt` 16, `evidence/pytest.log` 1, `evidence/docker/04b_host_vs_container.log` 1); 19 added lines in history; 2 files in `outputs/demo` (not published) | 18 lines in the 3 evidence logs (home-dir/scratch paths showing the local account name); doc path scrubbed |
| Email addresses in content | 1: the hackathon's public support address in `docs/compliance.md` | same |
| Personal names in content | 0 (LICENSE: "VisuForge contributors") | 0 |
| Git author identity | 47 commits: 34 by a personal name, 13 by "VisuForge Dev", all with one personal Gmail address | 1 commit, same identity as the source repo (configured email; name from HEAD's author because `user.name` is unset) |
| Human-audit key | tracked + in history (3 commits) | absent from tree and history |

### Can the audit key be reconstructed from published files? Partly, yes.

No published file stores the key or maps sheet row ids (`A01`…`A40`) to task ids or answers: the packet sheet has
40 rows with blank `auditor_answer` and `notes`, and no tracked text file contains the packet images' SHA-256.
But:

1. **3 of 40 audit items are in `examples/`.** `examples/images/{6eb8df30e6c43f82,c1b65b883853d56c,8ef293b727626065}.png`
   are byte-identical to packet images `A03`, `A09`, `A29`, and `examples/public_tasks.jsonl` has a task with the
   identical question on each; `examples/private_tasks.jsonl` (and the tables in `examples/README.md`) give their
   references. An auditor who reads `examples/` sees 3 answers.
2. **All 40 are reconstructible by regeneration.** All 40 packet PNGs are byte-identical to PNGs in the
   regenerated `outputs/benchmark` (deterministic from the public code and config). Matching by image hash plus
   question text recovers every reference. This is inherent to a reproducible open benchmark.

Consequence: blindness depends on auditors receiving only the zipped packet and not using the repository (as
`docs/human-audit.md` and the packet's `INSTRUCTIONS.md` already require). Removing the key from the public snapshot
stops casual exposure, not a determined auditor.

**Resolved for point 1 (2026-12-04): packet v2.** `evidence/human_audit_packet_v2/` (and `.zip`) is drawn with seed
20261204. It excludes the 23 scenes that appear with ids, images or answers anywhere in published material
(`evidence/human_audit_v2_exclusions.txt`, produced by `scripts/make_audit_packet.py --scan-exposed`), and 0 of
its images match `examples/` or the figure sources. Point 2 is inherent, and so is
`evidence/shortcut_baselines_benchmark.json`, which lists every benchmark reference by task id; both need
regeneration plus matching to use. Packet v1 is superseded (`SUPERSEDED.md`). The snapshot script checks that
packet v2 holds only images, the blank sheet and instructions, and fails closed otherwise. Plan: run the audit
before publication.

## Verification of the snapshot (2026-12-04, source `28fe62e`, snapshot commit `c0928e4`)

The checks below ran on the snapshot of `28fe62e`. The snapshot on disk was then rebuilt from `58e9b08`
(two documentation/evidence commits later; snapshot commit `c946799`): its safety checks and secret scan passed
and the same `HEAD` gives the same snapshot commit id on a second run. The coordinator re-runs the script after the
final commit; re-run at least `uv run pytest -q` and `docker run --rm --network none <img> test` on that snapshot.
The test counts below are dated to that snapshot; current measured counts per environment are in
`docs/test-counts.md`.

| Check | Result |
|---|---|
| `shasum -a 256 -c MANIFEST.sha256` | OK, 279 files |
| `uv sync --extra report` | OK |
| `uv run pytest -q -rs` | 248 passed, 6 skipped, 4 xfailed (R1–R4). Skips: 2 `test_score_audit` (key absent), 3 `test_shortcuts` (`outputs/benchmark` not yet generated), 1 `test_supplementary_11b3` (mock rehearsal run absent). After regenerating the benchmark the 3 shortcut tests pass |
| `uv run visuforge generate --config configs/benchmark.toml --out outputs/benchmark --force` | 105 s; all four hashes (`images`, `private_tasks`, `public_tasks`, `scenes`) equal `evidence/benchmark_manifest.json`; public `58f1ff00062a56a6` |
| `uv run visuforge validate outputs/benchmark` | exit 0, `ok: true`, 0 issues |
| `cargo build --release --locked`, `cargo test --release --locked` (rust/verifier) | OK; 11 unit + 3 integration tests pass |
| `visuforge-verify outputs/benchmark` | 498 agree, 0 disagree, 0 undefined, 0 errors |
| `docker build -t visuforge-submission:snap .` | OK |
| `docker run --rm --network none visuforge-submission:snap test` | 245 passed, 9 skipped, 4 xfailed (`evidence/` and `outputs/` are not in the image) |
| `docker run --rm --network none -v <dir>:/app/outputs visuforge-submission:snap demo` | exit 0; `73 tasks, 10 pairs, scenes 30`, `ok=True checks=648`, `detected 21/21 injected faults`, MOCK evaluation (infrastructure only), report written |
| Secret scan re-run on snapshot (tree + its 1-commit history) | 0 secrets, 0 key files, 1 commit, no remote, `.env.example` only |

**Honesty note on the skip:** `test_score_audit.py` skips with the reason `evidence/ not present (Docker image)`.
In the snapshot `evidence/` is present and only the key is missing, so the reason text is inaccurate there (the
skip itself is correct: the scorer test needs the key). Suggested reason: `audit key or packet not present
(Docker image or public snapshot)`. `SNAPSHOT.md` documents the skip.

Size: about 9.7 MB of files (280 including `SNAPSHOT.md` and `MANIFEST.sha256`) plus a 6.8 MB `.git`, 16 MB in
total before any `uv sync`/build output.

## Residual risks

- **Git author identity (decided 2026-12-04).** Build the snapshot with the participant's GitHub noreply identity
  (the numeric-id form `<id>+<login>@users.noreply.github.com`, read from the signed-in `gh` account), not the
  personal Gmail address. Check that "Keep my email addresses private" is enabled in the GitHub email settings.
  Without that setting, GitHub still accepts the push, but the noreply address isn't enforced for web edits.
- **Local account name in evidence logs.** Resolved 2026-12-04: evidence logs are scrubbed in the published copy
  (5 files; listed in `SNAPSHOT.md`). A scan for the home-directory name, the personal name and the Gmail address
  finds 0 matches in the snapshot's files and its commit metadata.
- **The key remains in the private repo's tracked files and history.** Never push that repository or add a remote
  to it; share it only with the audit coordinator. Anyone with that repo can read the key.
- **Audit reconstructible from public data by regeneration** (inherent; v2 removes the direct `examples/` leak). See above.
- **Docs that describe the key as "committed to git"** (`docs/limitations.md`, `docs/JUDGES.md`,
  `evidence/README.md`, `evidence/AUDITOR_DO_NOT_OPEN/README.md`) are accurate for the private repo but not for the
  public snapshot. `SNAPSHOT.md` states the exclusion; the coordinator may want to reword those lines.
- **Snapshot is of `HEAD`.** Uncommitted work by concurrent agents is not included; re-run after the final commit.
- **Commit ids in docs** point into the private history and cannot be resolved in the public repo.

## Publishing (USER ONLY; requires the user's explicit authorization)

Agents must not run these. They create a remote and upload the snapshot.

```bash
# 0. In the development repo, after the final commit:
cd ~/Desktop/VisuForge && scripts/make_submission_snapshot.sh --force
#    with the noreply identity (decided 2026-12-04; get <id> and <login> from `gh api user --jq '"\(.id) \(.login)"'`):
#    SNAPSHOT_AUTHOR_NAME="<login>" SNAPSHOT_AUTHOR_EMAIL="<id>+<login>@users.noreply.github.com" \
#      scripts/make_submission_snapshot.sh --force

# 1. Review what will be public.
cd ~/Desktop/VisuForge-submission
cat SNAPSHOT.md && git log --stat | head -50 && shasum -a 256 -c MANIFEST.sha256 --quiet && echo OK
test ! -e evidence/AUDITOR_DO_NOT_OPEN && echo "key absent"

# 2. Create an EMPTY repository on the hosting site (no README/licence/.gitignore), e.g. with the GitHub CLI:
gh repo create <owner>/VisuForge --public --source . --remote origin   # or create it in the web UI and:
# git remote add origin git@github.com:<owner>/VisuForge.git

# 3. Push the single commit.
git push -u origin main
```

Never add a remote to, or push, `~/Desktop/VisuForge` (the private development repo). If a fix is needed after
publishing, commit it in the development repo, re-run the script, and either push a new snapshot to a fresh
repository or apply the change as a normal commit in the published repository.
