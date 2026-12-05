# Pre-analysis attestation

`evidence/attestation/pre-analysis-attestation.json` is written by `scripts/make_attestation.py`. It was generated
on 2026-12-04, before any test-split or challenge model answer, score or analysis output had been examined. It
records:

- SHA-256 hashes of the methodology, both freeze records, the evaluation configs, the dataset manifests, the
  analysis scripts and the 7 frozen evaluation files, each with its last commit;
- the dataset manifest hashes for the benchmark and the challenge set;
- the analysis protocol identifiers (§3, §11a, §11b.1–3, §12, §14, ADR-011);
- the git chronology;
- run metadata only: model, settings hash, planned task count, first and last session times. No responses.

It refuses to run if any attested file has uncommitted changes. It also checks that the frozen code still matches
the freeze record (`true` at generation).

## What a timestamp does and does not prove

An external timestamp proves that this exact file existed no later than the timestamp. That is before the
analysis, if it is stamped before the cutoff analysis runs. It does **not** prove that the methodology existed
before the evaluation requests made on 2026-12-03 and 2026-12-04. Those requests came earlier, and their order
relative to the protocol rests only on local git commit times and run manifests, which the project controls. We
state this rather than imply otherwise.

## Chronology (local git and run-manifest times, UTC; IST = UTC+5:30)

| Time (UTC) | Event | Source |
|---|---|---|
| 2026-12-03 15:57:27 | Frozen evaluation files last changed (unchanged since) | `09d614e` |
| 2026-12-03 16:00:07 | Freeze record, Flash-Lite, tier A+B | `ae2f078` |
| 2026-12-03 16:00:12 | First Flash-Lite test-split request session (step 1) | run manifest `started` |
| 2026-12-03 17:25 | Supplementary analysis script, addendum v2.2 (analysis outside the frozen code) | `6b42ef5` |
| 2026-12-03 17:45 | §11b.1 analysis cutoff 2026-12-05 | `37c1131` |
| 2026-12-03 17:49–17:55 | Cutoff script; §11b.2 paired CIs (supplementary only) | `6fcb051`, `ccdb7db` |
| 2026-12-04 07:34 | §11b.3 narrowed ignore_direction reading, sensitivity analysis | `f548378` |
| 2026-12-04 07:44 | Shortcut baselines (deterministic; no model output used) | `5dce4c1` |
| 2026-12-04 08:01 | §14 challenge protocol; challenge freeze record | `3297f68`, `d7f3911` |
| 2026-12-04 12:17 | §14.3 exploratory additions (cluster bootstrap) | `6c89caa` |
| 2026-12-04 12:26–12:34 | Challenge requests (40 tasks) | run manifest |
| 2026-12-04 12:26 | Flash-Lite plan steps 1–5 finished (last sessions) | run manifests |
| 2026-12-04 17:31 | §14.4: cutoff script also runs the challenge analysis | `cda0521` |
| 2026-12-04 | Attestation generated; commit in the JSON (`git_head`) | this file |

Every amendment from §11b.1 onward was committed after the first Flash-Lite requests. They were all committed
before any result was examined. None of them changes the frozen evaluation code, prompts, settings or the
pre-registered H1–H4 analysis: the freeze-record hashes still match. They add a cutoff rule, supplementary or
exploratory analyses, and a separately frozen challenge protocol. The challenge protocol was frozen before its
own requests.

## How to timestamp it (participant only; one external action)

Only the file's SHA-256 leaves the machine. Its content is not uploaded. Do it **before** running
`scripts/cutoff_analysis.sh`.

```bash
cd ~/Desktop/VisuForge
shasum -a 256 evidence/attestation/pre-analysis-attestation.json     # the hash being attested

# Option A (recommended): OpenTimestamps, free, anchored in the Bitcoin blockchain via public calendars.
uvx --from opentimestamps-client ots stamp evidence/attestation/pre-analysis-attestation.json
#   -> writes pre-analysis-attestation.json.ots; commit it. After a few hours, complete and check it:
uvx --from opentimestamps-client ots upgrade evidence/attestation/pre-analysis-attestation.json.ots
uvx --from opentimestamps-client ots verify  evidence/attestation/pre-analysis-attestation.json.ots

# Option B (simplest, weaker): email the hash line to the hackathon organisers, or to yourself at a
#   third-party mail provider, and keep the received message. Its server timestamp is the evidence.
```

Option A sends only the hash to the OpenTimestamps calendar servers. Option B reveals the hash, and your address,
to the recipient. Neither publishes the repository.

## Timestamp record

- 2026-12-05T06:31:47Z: `evidence/attestation/pre-analysis-attestation.json` (SHA-256
  `7ed3df705cf4afce1f266ef5a6a008315911cff8dadda128ad9c06c09fb9c761`) submitted to the public OpenTimestamps
  calendars; proof `evidence/attestation/pre-analysis-attestation.json.ots` (pending Bitcoin confirmation; complete
  later with `ots upgrade`). All 23 attested files were re-hashed first and matched. This was done before
  `scripts/cutoff_analysis.sh` ran and before any test-split or challenge result was examined. As stated above, it
  proves only that the file existed by this time, not that it existed before the 2026-12-03/04 requests.
- If `ots` reports `CERTIFICATE_VERIFY_FAILED` (uv-managed Python without system CAs), prefix the command with
  `SSL_CERT_FILE=$(uvx --with certifi --from opentimestamps-client python -c "import certifi;print(certifi.where())")`.

## Upgrade status (2026-12-05T12:08Z): complete, with a limit on what it proves

`ots upgrade` reported `Success! Timestamp complete`. The proof carries three Bitcoin attestations; each merkle root
in the proof equals the block's merkle root as served by blockstream.info (`ots verify` itself needs a local Bitcoin
node and was not run).

| Block | Block header time (UTC) |
|---|---|
| 978844 | 2026-12-05T06:40:48 |
| 978849 | 2026-12-05T07:22:44 |
| 978871 | 2026-12-05T10:53:51 |

**Correction.** The earliest block is dated 8 minutes **after** the cutoff analysis began (06:32:29Z). The blockchain
proof therefore shows only that the attestation existed by about 06:40:48Z (Bitcoin header times are themselves
approximate). It does **not** independently prove that it existed before the analysis ran or before results were
examined. The 06:31:47Z submission time and the order "stamp, commit, then analyse" rest on local records (command
log and git commit `e0ae1c7`), which the project controls. Earlier wording "timestamped 06:31:47Z" means
*submitted* at that time. The dashboard's provenance row shows the submission time and the later
Bitcoin anchoring time separately, and states that the proof does not independently establish pre-analysis
registration.
