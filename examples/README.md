# Examples

A small curated sample copied unchanged from the test split (`outputs/benchmark`, `configs/benchmark.toml`,
public_tasks hash `58f1ff00062a56a6…`): 16 tasks on 6 images, about 0.65 MB. The selection is deterministic.
It takes every task on the scenes of two matched groups (`mg_9f108591a550`, `mg_5bf3f9a7dc3b`), the first flow
`toggle_gate` sensitivity pair and the first flow `restyle` invariance pair by `pair_id`. It was chosen from design
metadata, not from answers.

```
examples/
  images/<pixsha16>.png     the PNGs a model sees (identical to the benchmark files)
  public_tasks.jsonl        what a model receives: task_id, image, question, answer_format
  private_tasks.jsonl       full TaskRecords: reference, traps, misread_answers, match, pair, validation
  scenes/<scene_id>.json    logical scenes (never shown to models)
```

Every task is `accepted`: Solver A (scene) and Solver B (SVG reconstruction) agree, labels are visible, and the
render passed all checks. The Rust verifier agrees on all 498 benchmark tasks.

## Matched trap–control group, `ignore_state` (level 2, `c1b65b883853d56c.png`)

Both questions are on the same image. The trap's tags are exactly the control's tags plus `ignore_state`.

| Role | Task | Question (abridged) | Reference | Under `ignore_state` | Tags |
|---|---|---|---|---|---|
| trap | `t_14dbe82d2d66` | Close XV-418: which tanks fed from TK-247 lose supply? | `["TK-281"]` | `["TK-281","TK-541"]` | ignore_state |
| control | `t_1121901c55fc` | Close XV-759: which tanks fed from TK-247 lose supply? | `["TK-191"]` | `["TK-191"]` (unchanged) | – |

Trace (checked against the image and the stored answers by the AI documentation agent; a spot check, not a human
audit). From TK-247, material passes the running pump P-274 to a junction. The upper branch goes through XV-418
(open) to a second junction. One pipe leads on through the running pump P-948 to TK-281. The other leads through
P-410, which is **stopped** (circle with an X), to TK-541. TK-541 therefore receives nothing now, and closing XV-418
cuts off only TK-281. A reader who ignores the stopped pump believes TK-541 is currently fed and also lists it.
The lower branch goes through XV-759 (open). After it, one path is blocked by the closed XV-340 (solid bow-tie) and
the other passes XV-669 (open) to TK-191. Closing XV-759 cuts off TK-191 whether or not states are read, so the
control's answer does not change under the misreading. The lower branch also contains a crossing without a dot
(near XV-759), which is not a connection.

The same image carries four more single tasks: a flow trap (`t_c1ff48fad9fa`, TK-247 → TK-541, reference **no**;
`ignore_state` gives yes), a route (`t_5d32d5cb4749`, TK-247 → TK-191: `P-274, XV-759, XV-669`), a bottleneck
(`t_3c41a14fb2ed`, TK-247 → TK-281: `XV-418`) and a count (`t_784aae6289bf`, open valves: 3).

## Matched trap–control group, `crossing_as_junction` (level 5, `8ef293b727626065.png`)

| Role | Task | Question (abridged) | Reference | Under `crossing_as_junction` | Tags |
|---|---|---|---|---|---|
| trap | `t_4f724b5e9f2c` | Released from TK-302, which tanks can it reach? | `["TK-267","TK-814"]` | `["TK-267","TK-419","TK-814"]` | crossing_as_junction |
| control | `t_a6720bcfa392` | Released from TK-966, which tanks can it reach? | `["TK-508"]` | `["TK-508"]` (unchanged) | – |

Reading an unconnected crossing as a joint would let material from TK-302 reach TK-419 as well. The values come from
the stored `misread_answers`; this level-5 image was not traced by hand. The image also carries an isolation task
with the same trap (`t_a74e72ac8d0b`), a route (`t_ef9656d97c6d`: `XV-388, P-260`), a bottleneck
(`t_1f4193d85ce5`: `XV-388`) and a count (`t_8cbf03c16fc8`, junction dots: 6). The dashed lines to the circles
`LI-901` and `PI-313` are signal lines to instruments, not pipes.

## Counterfactual pairs

| Pair | Kind / mutation | Base task → answer | Variant task → answer | What changed |
|---|---|---|---|---|
| `pr_44dd89e12a17` | sensitivity / `toggle_gate` | `t_3d012cc0b4df` (`6eb8df30e6c43f82.png`) → **no** | `t_bc67c0724b19` (`a5ef4270de089e33.png`) → **yes** | valve XV-200 closed → open. Pixel-difference bbox (344,352)–(376,368) lies inside the expected region (338,336)–(382,384) |
| `pr_2d647a14ab5e` | invariance / `restyle` | `t_d1599e4618eb` (`e05c128bf388e69b.png`) → yes | `t_439f0325625c` (`048fe70d29f222fe.png`) → yes | same geometry, `warm` palette instead of `default` |

Both pairs are level-2/3 flow questions with identical wording within the pair (TK-189 → TK-520 and
TK-329 → TK-456). The sensitivity base is also an `ignore_state` trap: ignoring the closed XV-200 gives **yes**,
which is the variant's true answer. A model that ignores valve states answers both members `yes` and gets the
base wrong. This is the "identical answers on a sensitivity pair" pattern that hypothesis H4 counts
(`docs/methodology.md`).

## Reproduce

```bash
uv run visuforge generate --config configs/benchmark.toml --out outputs/benchmark --force
# every file here equals the file with the same name under outputs/benchmark/{public,private}
```

On macOS the copies are byte-identical. On Linux the PNG bytes differ (different zlib build) while the decoded
pixels, and therefore the file names and `image_sha256`, are the same (ADR-007).
