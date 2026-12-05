# Superseded: do not send this packet

This is human-audit packet **v1** (seed 2026, drawn 2026-12-03). It is kept unchanged for history only and was
never sent to a reviewer.

It is compromised for a blind audit: images `A03`, `A09` and `A29` are byte-identical to images in `examples/`,
whose reference answers are published in `examples/private_tasks.jsonl` and `examples/README.md`.

Use packet **v2** instead: `evidence/human_audit_packet_v2/` (or `evidence/human_audit_packet_v2.zip`). It excludes
every scene that appears in published material. See `docs/human-audit.md`.
