# Submission snapshot

This repository is a single-commit snapshot of the VisuForge development repository at source commit
`c8b0371a9ddf` (2026-12-05T17:40:25+05:30). Commit ids cited in the docs and evidence logs refer to that private development
history; they are provenance, not commits of this repository.

Made by `scripts/make_submission_snapshot.sh` (see `docs/publication.md`).

## Excluded

- `evidence/AUDITOR_DO_NOT_OPEN/`: the blind human-audit answer key. It is withheld so the audit can stay
  blind; the audit coordinator keeps it in the private development repository. Docs that name this path
  describe the coordinator's copy. `tests/unit/test_score_audit.py` skips without it.
- Published, by design: `evidence/human_audit_packet_v2/` and its zip (images, blank sheet, instructions;
  no answers). The human audit has NOT been performed. `evidence/human_audit_packet/` is the superseded v1.
- Everything git-ignored in the development repo (`outputs/`, `mutants/`, `.env`, caches, `rust/verifier/target/`):
  never tracked, so never archived. `outputs/` is regenerable with the commands in `docs/JUDGES.md`.

## Local paths

Replaced in the files below (only provenance text): local scratch directories -> `<local-scratch-dir>`,
the repo checkout path -> `<repo>`, the home directory -> `~`. Nothing else was changed.

- `docs/audit/final-judge-review-2026-12-04.md`
- `docs/audit/solvers-and-rendering.md`
- `evidence/docker/04b_host_vs_container.log`
- `evidence/docker_info.txt`

No absolute local paths remain.

## Integrity

`MANIFEST.sha256` lists every file in this snapshot except itself (`shasum -a 256 -c MANIFEST.sha256`).
