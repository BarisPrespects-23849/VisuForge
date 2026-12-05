# Independent adversarial audit: solvers, scene-to-image correspondence, counterfactual localisation

Date: 2026-12-03. Auditor: independent agent (read-only on src/, tests/, rust/, configs/, docs/ except this file).
Scratch scripts (reproducible): `<local-scratch-dir>`
(`geom.py`, `vert.py`, `cf.py`, `edge.py`, `blind2.py`). Run each with `uv run python <script> ...` from the repo root.

## 1. Surviving mutants (re-run: `uv run mutmut run --max-children 4`)

Re-run reproduces the evidence file exactly: 383 mutants, 363 killed, 1 timeout (`primary.x_solve__mutmut_83`, `cur = None`
→ infinite loop), 19 survived. I tried to break each equivalence claim.

| # | Mutant | Claim | Counterexample attempt | Verdict |
|---|---|---|---|---|
| 1 | `independent simple_paths__mutmut_1` default `limit=2`→`3` | only "==1 path" matters | Only caller uses the default; 3 paths and 2 paths both give `!= 1` | CONFIRMED |
| 2 | `simple_paths__mutmut_6` `< limit`→`<= limit` | same | Returns at most 3 paths; verdict depends only on `len == 1` | CONFIRMED |
| 3 | `independent x_solve__mutmut_8` `target or "XXXX"` | count always sets target | `target=None` raises `KeyError` with both `""` and `"XXXX"`: same behaviour even on bad input | CONFIRMED |
| 4–9 | `independent x__count__mutmut_6/13/20/27/34/39` middle tuple field | never read | Unpacked into `_` and discarded | CONFIRMED |
| 10 | `independent x_solve__mutmut_39` `valve and open`→`or` | only valves are `open` | The mutant also tests closed valves as cuts. Forcing an already-closed valve closed cannot change reach, and the flow pre-check has already passed. `reconstruct.py` gives state `open` only to valves | CONFIRMED |
| 11 | `independent x_solve__mutmut_75` `ValueError(None)` | message only | Unreachable: the `Family` enum is exhaustive | CONFIRMED |
| 12 | `primary x_solve__mutmut_8` `target or "XXXX"` | as #3 | as #3 | CONFIRMED |
| 13 | `primary x_solve__mutmut_16` `if q.src or True` | families reaching here always set src | Holds for generated specs. On a malformed spec (`family=flow, src=None`) both versions are silently wrong in different ways: the original gives `has_path(g, None, t)` = **True** (networkx 3.7 treats `source=None` as "any source"), and the mutant gives `scene.by_label(None)`, which **returns the first junction** (junctions have `label=None`). See finding F5 | CONFIRMED for well-formed inputs; the mutant exposed a robustness defect (F5) |
| 14, 15 | `primary x_solve__mutmut_42/43` `has_path(g, None, t)` / `(g, s, None)` | pre-check redundant | The evidence file gives the right conclusion for the wrong reason. These calls do not raise: with a `None` endpoint `has_path` always returns True, so the mutant deletes the pre-check. Without it, zero simple paths still gives `None`. With src==dst, `all_simple_paths(g,s,s)` gives `[[s]]` under nx 3.7, so the result is the same with or without the pre-check. A missing node raises earlier in `by_label` | CONFIRMED |
| 16 | `primary x_solve__mutmut_50` `islice(..., None)` | ≥2 paths same verdict | Same answer, but the mutant enumerates **every** simple path, which can take exponential time on cyclic level-5 graphs. That is a performance risk, not a correctness one | CONFIRMED (perf caveat) |
| 17 | `primary x_solve__mutmut_59` `islice(..., 3)` | as #16 | as #16 | CONFIRMED |
| 18 | `primary x_solve__mutmut_86` `VALVE and OPEN`→`or` | only valves open | The chain holds the strict dominators of t, plus s. A closed valve has no out-edges in `g`, so it cannot dominate any t≠itself. This still holds under the `crossing_as_junction` and `ignore_direction` misreadings, because `passes()` still applies. Under `ignore_state` the list is overwritten. If s were a closed valve, `has_path` would fail first | CONFIRMED |
| 19 | `primary x_solve__mutmut_126` `ValueError(None)` | message only | Unreachable | CONFIRMED |

Result: none of the 19 equivalence claims is refuted for generated inputs. The correct mechanism for #14 and #15 differs from
the stated one, and #13 led to finding F5.

## 2. Findings

### F1 (major): collinear "near-miss" pipes. Two unrelated pipes sit on the same line with a 20 px gap, and nothing checks for it
- **Evidence.** `vert.py` over 200 seeds (155 rendered, levels 1–5) found 1,666 pairs of collinear segments from distinct pipes
  that share no endpoint node. 29 have an end-to-end gap ≤ 20 px and 90 have a gap ≤ 40 px. Interior bends of one pipe come
  within 20 px of another pipe 167 times. In the shipped benchmark, **59 of 240 scenes** (`outputs/benchmark/private/scenes`)
  contain at least one such ≤20 px collinear gap (`edge.py`).
- **Concrete case (level 1, the easiest level).** `generate_scene(10034, 1)`, image at
  `.../scratchpad/audit_solvers/s10034.png`. Pipe e4 (XV-912 → TK-160) runs east along y=300 to (840,300) and then turns down.
  Pipe e5 (XV-954 → TK-486) comes down x=860 and turns east at (860,300) into TK-486. XV-912's outlet line therefore points
  straight at TK-486's inlet with a 20 px break. A reader can easily see XV-912 → TK-486. The same motif appears in level 4
  `generate_scene(13033, 4)` (`s13033.png`): XV-831's route has a vertical stub at x=1020 (y 420–440), 20 px below where the
  P-709 pipe turns at (1020,400).
- **Why the checks miss it.** `validate/geometry.py` §4 only measures parallel gaps when `ov > 0`, so end-to-end collinear gaps
  are ignored. `reconstruct._intersect` only rejects overlaps. Solver A and the Rust verifier read scene JSON, and Solver B reads
  SVG groups, so none of the three sees perceptual ambiguity.
- **Impact.** This is an untagged perceptual trap. Models (and humans) can fail for a reason that the trap taxonomy and the
  difficulty level do not record, which confounds per-level and per-trap analysis.
- **Fix.** Add a geometry rule: collinear segments of distinct pipes must have an end-to-end gap of at least about 40 px, or
  must not be collinear within 20 px of a bend. Make the A* router penalise this. Alternatively, tag such items with a
  `near_collinear` trap so the effect is measured, not hidden.

### F2 (major, validator blind spot): crossings near a junction dot are silently dropped, and pipes that pass through a foreign dot are never checked
- `reconstruct.py` (crossing loop) does `if any(math.dist(p, q) < 12 for q in junctions): continue  # shared junction endpoint`.
  A **genuine** crossing within 12 px of an unrelated dot is therefore removed from `rg.crossings`, so the
  `CROSS_CLEAR_DOT = 30` rule in `geometry.py` §5 never sees it. The rule only works for the 12–30 px band, and the most
  dangerous case (a crossing that looks like a junction) is exempt.
  Repro (`blind2.py`): inject a dot 9 px from crossing (460,200) in seed 14008/L5. The crossing count drops from 4 to 3 and
  `check_svg` reports no crossing or junction issue. In a real pipeline run the correspondence check would flag the extra
  junction here, but a generator bug that puts the dot in the Scene too would get through.
- `geometry.py` §3 builds `symbol_boxes` only from non-junction nodes. A pipe whose interior runs **through** a foreign junction
  dot is never flagged, and `_attach` only looks at pipe endpoints. A human would read that as connected.
- Empirically the generator currently keeps clear of both: the minimum crossing-to-dot distance is 60 px and the minimum
  pipe-interior-to-foreign-dot distance is 40 px (`geom.py`, 155 scenes). So this is a latent gap that the fault matrix should
  cover.
- **Fix.** Exempt a crossing only when the dot is an endpoint of **both** segments' pipes. Add junction dots to the §3
  "passes through symbol" check, or add a dedicated rule that pipe interiors stay at least 20 px from foreign dots. Add both
  cases to `validate/faults.py`.

### F3 (major, independence): the three answer engines share the same blind side, and no engine reads the PNG
- Solver A reads the Scene. The Rust verifier reads the **same scene JSON** (`rust/verifier/src/lib.rs` `RawScene`); it uses
  different algorithms but the same input. Solver B reads the SVG and binds each label to its symbol **by SVG group
  membership**, not by position. Topology, label binding and pipe identity therefore come from the generator's own structure
  in all three.
- As a result, any rendering that is *structurally* correct but *visually* misleading (F1, F2, or a label placed nearer a
  foreign symbol) makes A, B and Rust all agree on the scene's answer, while the PNG suggests another one. On the
  agreement check itself, I found **0 A/B disagreements over every candidate question of 155 scenes** (`geom.py`).
- The PNG check (`validate/pixels.py`) samples pixels at expected positions. It confirms things are present, but it does not
  rule out ambiguity.
- I found no input where A and B agree on a semantically wrong answer *relative to the scene*. The shared modules are
  `questions.QuestionSpec`, `canonical` and `Family`, all plain data with no logic.
- **Fix.** Accept this as a known limitation and say so in docs. Or strengthen B so it binds labels by nearest symbol (with a
  margin check), not by `<g>`, and add perceptual-margin rules (F1, F2) to `geometry.py`.

### F4 (minor): the counterfactual localisation check is a bounding-box containment, and for `remove_pipe` it is very loose
- `counterfactual.mutate` uses region = route bbox ± 12 px for `remove_pipe`, and `_inside(diff_bbox, region)` is a bbox-in-bbox
  test. Over the 60 benchmark pairs (`cf.py outputs/benchmark`), the drawn pixels of the removed pipe plus its arrowhead
  (stroke ± 3 px) cover a median of **14.4 %** of the region (minimum **8.8 %**, largest region 47,775 px²). Any unintended
  change inside that bbox would pass, for example a junction dot, another pipe's arrowhead or a label. For `toggle_gate` the
  figure is 60.5 % and for `reverse_pipe` it is 48.6 %.
- Measured outcome: in all 60 pairs (18 remove, 23 toggle, 19 reverse) the changed-pixel mask (|Δlum| > 0.08) lies
  **entirely** inside the mutated element's own stroke and arrow mask. No pair had zero difference, and no pixels changed
  outside the expected region. The current outputs are correct; the check is simply weaker than it looks.
- **Fix.** Replace the bbox test with a mask test: rasterise only the mutated element (from base and variant) and dilate it by
  about 3 px. Require `diff & ~mask == 0` and `diff.sum() > 0`.

### F5 (minor, robustness): malformed specs are answered silently
- `Scene.by_label(None)` returns the first **junction** (junctions have `label=None`), not an error.
- `primary.solve(flow, src=None)` returns `True`, because `nx.has_path(g, None, t)` is always True.
- Solver B returns `False`, not an error, for an unknown `dst` label (`q.dst in reach`).
- `validate/dataset.py` checks for missing labels with `if x and x not in visible`, which skips `None`.
- For src==dst, Solver A gives flow=True and bottleneck=None, but Solver B gives flow=False on acyclic graphs and
  bottleneck=XV-1 on a cycle (`edge.py`). Per R3, A is right here and B is wrong. `tasks.py` excludes `a == b`, so the
  current data is unaffected.
- **Fix.** Add a pydantic model validator on `QuestionSpec` (required fields per family, and src≠dst). Make `by_label`
  reject `None`. Have B raise on unknown labels.

### F6 (minor): arrowhead and label clearances are adequate but not validated
Measured empirical minima over 155 scenes (`geom.py`; full distributions in `geom200.json`):

| Metric | min | p1 | p5 | median | Validator threshold |
|---|---|---|---|---|---|
| label box → foreign *flow* symbol, minus own gap | 34.2 px | – | – | – | none (overlap only) |
| label box → foreign symbol incl. instruments | 5 px (TK-544 vs FI-277, L5 seed 14008: label nearer the instrument than its own tank, −4 px) | 35 | 61 | 89 | none |
| label box → foreign pipe | 19 | 45 | 84 | 300 | 2 px (`< 2`) |
| arrowhead box → junction dot | 7 (own dot) | 25 | 47 | 321 | none (placement uses tip Manhattan ≥ 30) |
| arrowhead box → foreign pipe | 12 | 30 | 52 | 277 | none |
| arrowhead box → crossing | 14 | 14 | 32 | 317 | none (tip-only rule) |
| pipe interior → foreign dot centre | 40 | 72 | 158 | 369 | none (F2) |
| pipe → foreign symbol box | 22 | 58 | 108 | 349 | 0 (pass-through only) |
| pipe end → foreign pipe (false T) | 34.4 | 62 | 121 | 335 | none |
| parallel gap (overlapping) | 20 | 40 | 40 | 280 | 16 |
| crossing → bend | 28.3 | 40 | 40 | 40 | 18 |
| crossing → dot | 60 | 60 | 60 | 108 | 30 (but see F2) |
| signal-line end → pipe | 22.8 | 22.8 | 22.8 | 307 | none |

Labels never get closer to a foreign *flow* symbol than to their own (worst margin 34 px), so wrong label binding on flow
components is unlikely. The 2 px label-to-pipe threshold in `geometry.py` is far below the observed minimum of 19 px and would
not catch a regression. Raise it to about 12 px. The arrowhead rule checks only the tip, so the arrow body can sit 14 px from
a crossing (`s14008.png`, arrow on the x=460 pipe just below crossing (460,200)).
**Fix:** encode these minima as validator thresholds, with about 25 % headroom.

### F7 (minor, outside the main scope): generation rejection biases levels 4 and 5
Of 40 seeds per level: L1 0, L2 0, L3 5, L4 15, L5 **25** rejected. Reasons: `too many components` (L5), `column too
crowded`, `cannot route`, and one `RenderError: no arrow placement`. Accepted level-5 scenes are therefore a filtered subset,
skewed towards smaller or more routable graphs. This may compress the measured difficulty gap between L4 and L5. Report
acceptance rates in `run_stats.json` and check that `RenderError` is caught like `GenerationError` wherever seeds are retried.

## 3. Visual review notes (levels 4–5 PNGs)
- `s14008.png` (L5): the dense crossing cluster at (880–920, 460–520) has two crossings 40 px apart plus a junction 60 px
  away. It is legitimate but very hard to read. The pattern of a pipe leaving a junction "backwards" and crossing its own
  feeder appears in both (460,200) and (500,120) and recurs in `s13033.png` at (740,240). The TK-544 label sits between its
  tank and the FI-277 instrument.
- `s13033.png` (L4): the near-collinear stub at x=1020 (F1), and a crossing at (1020,620) next to the P-756 → dot route.
- `s10034.png` (L1): the F1 near-miss, in the easiest tier.

## Summary

| ID | Severity | Area | Finding | Recommended fix |
|---|---|---|---|---|
| M | – | Mutants | All 19 survivors confirmed equivalent for generated inputs. The mechanism for #14 and #15 is mis-stated (`has_path(None)` returns True, it does not raise) | Correct the evidence text |
| F1 | major | Rendering | Unrelated collinear pipes with a 20 px end gap (59/240 benchmark scenes, including L1) read as connected; not validated | Add a collinear end-gap rule ≥ 40 px or a `near_collinear` trap tag |
| F2 | major | Validator | A crossing < 12 px from a dot is silently dropped, and pipe-through-foreign-dot is unchecked | Narrow the exemption, add a dot clearance rule and fault cases |
| F3 | major | Independence | A, B and Rust share the structural input (scene JSON, or SVG grouping), and none reads perception; 0 A/B disagreements | Document the limitation; bind labels by position in B; add perceptual-margin rules |
| F4 | minor | Counterfactual | bbox-in-bbox localisation; for remove_pipe own pixels are only 8.8–14 % of the region. All 60 pairs pass a strict mask test | Use a mask-based localisation check |
| F5 | minor | Robustness | `by_label(None)` returns a junction; A flow(src=None) is True; B src==dst differs from R3 | QuestionSpec per-family validator; raise on None or unknown |
| F6 | minor | Validator | Thresholds (label-pipe 2 px, arrow tip only) are far below the observed minima | Codify the observed minima as thresholds |
| F7 | minor | Generation | Level-5 rejection rate 62.5 % (25/40) biases difficulty | Report acceptance rates; review caps |
