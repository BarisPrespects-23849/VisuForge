# Directional Shortcut Challenge samples (supplementary)

4 tasks on 4 images, copied unchanged from `outputs/challenge_direction` (40 tasks). Selection rule:
for each pair kind, both members of the first pair by kind and pair id. `public_tasks.jsonl` and `images/` are
what a model sees; `private_tasks.jsonl` holds the references. Rebuild the full set with
`uv run visuforge generate --config configs/challenge_direction.toml --out outputs/challenge_direction --force`.
