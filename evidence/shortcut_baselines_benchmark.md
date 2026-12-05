# Shortcut baselines (EXPLORATORY)

> EXPLORATORY: deterministic shortcut baselines (methodology 11b.3 item 3). Idealised readers run on the scene files; dataset properties, NOT model results. Agreement with a model is behavioural agreement only.

- Dataset: `outputs/benchmark` (split `test`), 498 tasks on 240 scenes; private tasks sha256 `e6ceb5c4a63c1f91…`.
- `majority` / `question_only` fitted on `outputs/dev (default)` (split `dev`): majority and question_only are fitted on this dataset and applied unchanged; out-of-sample.
- Legend classes found in the SVGs: ['closed_valves,open_valves,stopped_pumps,running_pumps,tanks,junctions'].
- Cells: correct / applicable (accuracy). N/A = baseline not defined for those tasks.
- Definitions: see the module docstring of `src/visuforge/shortcuts/baselines.py` and `definitions` in the JSON.

### Overall

| group | layout_prior | ltr_ignore_closed | undirected | spatial_proximity | majority | question_only | legend_inclusive |
|---|---|---|---|---|---|---|---|
| all tasks | 421/439 (0.96) | 195/439 (0.44) | 373/439 (0.85) | 236/439 (0.54) | 187/498 (0.38) | 200/491 (0.41) | 0/59 (0.00) |
| graph families | 421/439 (0.96) | 195/439 (0.44) | 373/439 (0.85) | 236/439 (0.54) | 179/439 (0.41) | 179/432 (0.41) | N/A |

### By family

| group | layout_prior | ltr_ignore_closed | undirected | spatial_proximity | majority | question_only | legend_inclusive |
|---|---|---|---|---|---|---|---|
| bottleneck | 7/7 (1.00) | 6/7 (0.86) | 6/7 (0.86) | 3/7 (0.43) | 0/7 (0.00) | N/A | N/A |
| count | N/A | N/A | N/A | N/A | 8/59 (0.14) | 21/59 (0.36) | 0/59 (0.00) |
| flow | 116/124 (0.94) | 60/124 (0.48) | 104/124 (0.84) | 87/124 (0.70) | 68/124 (0.55) | 68/124 (0.55) | N/A |
| isolation | 126/131 (0.96) | 62/131 (0.47) | 114/131 (0.87) | 68/131 (0.52) | 60/131 (0.46) | 60/131 (0.46) | N/A |
| reach_set | 129/134 (0.96) | 26/134 (0.19) | 109/134 (0.81) | 67/134 (0.50) | 51/134 (0.38) | 51/134 (0.38) | N/A |
| route_gates | 43/43 (1.00) | 41/43 (0.95) | 40/43 (0.93) | 11/43 (0.26) | 0/43 (0.00) | 0/43 (0.00) | N/A |

### By level

| group | layout_prior | ltr_ignore_closed | undirected | spatial_proximity | majority | question_only | legend_inclusive |
|---|---|---|---|---|---|---|---|
| 1 | 45/45 (1.00) | 22/45 (0.49) | 45/45 (1.00) | 27/45 (0.60) | 13/56 (0.23) | 16/56 (0.29) | 0/11 (0.00) |
| 2 | 105/110 (0.95) | 43/110 (0.39) | 105/110 (0.95) | 58/110 (0.53) | 37/122 (0.30) | 42/121 (0.35) | 0/12 (0.00) |
| 3 | 102/108 (0.94) | 39/108 (0.36) | 92/108 (0.85) | 64/108 (0.59) | 61/120 (0.51) | 61/120 (0.51) | 0/12 (0.00) |
| 4 | 89/93 (0.96) | 37/93 (0.40) | 58/93 (0.62) | 50/93 (0.54) | 49/105 (0.47) | 54/104 (0.52) | 0/12 (0.00) |
| 5 | 80/83 (0.96) | 54/83 (0.65) | 73/83 (0.88) | 37/83 (0.45) | 27/95 (0.28) | 27/90 (0.30) | 0/12 (0.00) |

### By trap tag (tasks may carry several tags)

| group | layout_prior | ltr_ignore_closed | undirected | spatial_proximity | majority | question_only | legend_inclusive |
|---|---|---|---|---|---|---|---|
| crossing_as_junction | 27/28 (0.96) | 6/28 (0.21) | 25/28 (0.89) | 10/28 (0.36) | 7/28 (0.25) | 7/28 (0.25) | N/A |
| disconnected | 3/3 (1.00) | 3/3 (1.00) | 3/3 (1.00) | 2/3 (0.67) | 3/3 (1.00) | 3/3 (1.00) | N/A |
| ignore_direction | 44/62 (0.71) | 7/62 (0.11) | 0/62 (0.00) | 36/62 (0.58) | 44/62 (0.71) | 44/62 (0.71) | N/A |
| ignore_state | 223/228 (0.98) | 0/228 (0.00) | 186/228 (0.82) | 134/228 (0.59) | 131/228 (0.57) | 131/228 (0.57) | N/A |
| untagged | 183/183 (1.00) | 180/183 (0.98) | 179/183 (0.98) | 90/183 (0.49) | 37/242 (0.15) | 50/235 (0.21) | 0/59 (0.00) |

### Direction-sensitive graph tasks (tag ignore_direction)

| group | layout_prior | ltr_ignore_closed | undirected | spatial_proximity | majority | question_only | legend_inclusive |
|---|---|---|---|---|---|---|---|
| direction_sensitive | 44/62 (0.71) | 7/62 (0.11) | 0/62 (0.00) | 36/62 (0.58) | 44/62 (0.71) | 44/62 (0.71) | N/A |
| not | 377/377 (1.00) | 188/377 (0.50) | 373/377 (0.99) | 200/377 (0.53) | 135/377 (0.36) | 135/370 (0.36) | N/A |

### Graph tasks by whether the scene draws a non-eastward pipe

| group | layout_prior | ltr_ignore_closed | undirected | spatial_proximity | majority | question_only | legend_inclusive |
|---|---|---|---|---|---|---|---|
| no | 285/285 (1.00) | 125/285 (0.44) | 275/285 (0.96) | 163/285 (0.57) | 112/285 (0.39) | 112/283 (0.40) | N/A |
| yes | 136/154 (0.88) | 70/154 (0.45) | 98/154 (0.64) | 73/154 (0.47) | 67/154 (0.44) | 67/149 (0.45) | N/A |

### Count tasks by target

| group | layout_prior | ltr_ignore_closed | undirected | spatial_proximity | majority | question_only | legend_inclusive |
|---|---|---|---|---|---|---|---|
| closed_valves | N/A | N/A | N/A | N/A | 3/12 (0.25) | 3/12 (0.25) | 0/12 (0.00) |
| junctions | N/A | N/A | N/A | N/A | 0/8 (0.00) | 1/8 (0.12) | 0/8 (0.00) |
| open_valves | N/A | N/A | N/A | N/A | 1/14 (0.07) | 1/14 (0.07) | 0/14 (0.00) |
| running_pumps | N/A | N/A | N/A | N/A | 3/7 (0.43) | 3/7 (0.43) | 0/7 (0.00) |
| stopped_pumps | N/A | N/A | N/A | N/A | 1/9 (0.11) | 8/9 (0.89) | 0/9 (0.00) |
| tanks | N/A | N/A | N/A | N/A | 0/9 (0.00) | 5/9 (0.56) | 0/9 (0.00) |

### Matched groups (37 complete)

b = control right & trap wrong, c = trap right & control wrong (what the reader would contribute to the H3 McNemar test). Members = trap + control.

| subset | baseline | members correct | both correct / groups | b | c |
|---|---|---|---|---|---|
| all (37 groups) | layout_prior | 74/74 | 37/37 | 0 | 0 |
| all (37 groups) | ltr_ignore_closed | 29/74 | 6/37 | 17 | 0 |
| all (37 groups) | undirected | 61/74 | 25/37 | 11 | 0 |
| all (37 groups) | spatial_proximity | 40/74 | 16/37 | 5 | 3 |
| all (37 groups) | majority | 34/74 | 13/37 | 5 | 3 |
| all (37 groups) | question_only | 34/74 | 13/37 | 5 | 3 |
| ignore_direction (11 groups) | layout_prior | 22/22 | 11/11 | 0 | 0 |
| ignore_direction (11 groups) | ltr_ignore_closed | 6/22 | 3/11 | 0 | 0 |
| ignore_direction (11 groups) | undirected | 11/22 | 0/11 | 11 | 0 |
| ignore_direction (11 groups) | spatial_proximity | 16/22 | 7/11 | 1 | 1 |
| ignore_direction (11 groups) | majority | 19/22 | 8/11 | 2 | 1 |
| ignore_direction (11 groups) | question_only | 19/22 | 8/11 | 2 | 1 |
| other operators (26 groups) | layout_prior | 52/52 | 26/26 | 0 | 0 |
| other operators (26 groups) | ltr_ignore_closed | 23/52 | 3/26 | 17 | 0 |
| other operators (26 groups) | undirected | 50/52 | 25/26 | 0 | 0 |
| other operators (26 groups) | spatial_proximity | 24/52 | 9/26 | 4 | 2 |
| other operators (26 groups) | majority | 15/52 | 5/26 | 3 | 2 |
| other operators (26 groups) | question_only | 15/52 | 5/26 | 3 | 2 |
| op=crossing_as_junction (9 groups) | layout_prior | 18/18 | 9/9 | 0 | 0 |
| op=crossing_as_junction (9 groups) | ltr_ignore_closed | 6/18 | 3/9 | 0 | 0 |
| op=crossing_as_junction (9 groups) | undirected | 16/18 | 8/9 | 0 | 0 |
| op=crossing_as_junction (9 groups) | spatial_proximity | 10/18 | 4/9 | 2 | 0 |
| op=crossing_as_junction (9 groups) | majority | 9/18 | 3/9 | 3 | 0 |
| op=crossing_as_junction (9 groups) | question_only | 9/18 | 3/9 | 3 | 0 |
| op=ignore_direction (11 groups) | layout_prior | 22/22 | 11/11 | 0 | 0 |
| op=ignore_direction (11 groups) | ltr_ignore_closed | 6/22 | 3/11 | 0 | 0 |
| op=ignore_direction (11 groups) | undirected | 11/22 | 0/11 | 11 | 0 |
| op=ignore_direction (11 groups) | spatial_proximity | 16/22 | 7/11 | 1 | 1 |
| op=ignore_direction (11 groups) | majority | 19/22 | 8/11 | 2 | 1 |
| op=ignore_direction (11 groups) | question_only | 19/22 | 8/11 | 2 | 1 |
| op=ignore_state (17 groups) | layout_prior | 34/34 | 17/17 | 0 | 0 |
| op=ignore_state (17 groups) | ltr_ignore_closed | 17/34 | 0/17 | 17 | 0 |
| op=ignore_state (17 groups) | undirected | 34/34 | 17/17 | 0 | 0 |
| op=ignore_state (17 groups) | spatial_proximity | 14/34 | 5/17 | 2 | 2 |
| op=ignore_state (17 groups) | majority | 6/34 | 2/17 | 0 | 2 |
| op=ignore_state (17 groups) | question_only | 6/34 | 2/17 | 0 | 2 |

### Counterfactual pairs

| pair kind | baseline | member acc | both correct | identical answers |
|---|---|---|---|---|
| invariance (30) | layout_prior | 1.00 | 30/30 | 30/30 |
| invariance (30) | ltr_ignore_closed | 0.17 | 5/30 | 30/30 |
| invariance (30) | undirected | 0.93 | 28/30 | 30/30 |
| invariance (30) | spatial_proximity | 0.57 | 16/30 | 25/30 |
| invariance (30) | majority | 0.47 | 14/30 | 30/30 |
| invariance (30) | question_only | 0.47 | 14/30 | 30/30 |
| invariance/relayout (15) | layout_prior | 1.00 | 15/15 | 15/15 |
| invariance/relayout (15) | ltr_ignore_closed | 0.13 | 2/15 | 15/15 |
| invariance/relayout (15) | undirected | 0.93 | 14/15 | 15/15 |
| invariance/relayout (15) | spatial_proximity | 0.40 | 5/15 | 10/15 |
| invariance/relayout (15) | majority | 0.47 | 7/15 | 15/15 |
| invariance/relayout (15) | question_only | 0.47 | 7/15 | 15/15 |
| invariance/restyle (15) | layout_prior | 1.00 | 15/15 | 15/15 |
| invariance/restyle (15) | ltr_ignore_closed | 0.20 | 3/15 | 15/15 |
| invariance/restyle (15) | undirected | 0.93 | 14/15 | 15/15 |
| invariance/restyle (15) | spatial_proximity | 0.73 | 11/15 | 15/15 |
| invariance/restyle (15) | majority | 0.47 | 7/15 | 15/15 |
| invariance/restyle (15) | question_only | 0.47 | 7/15 | 15/15 |
| sensitivity (60) | layout_prior | 0.85 | 42/60 | 18/60 |
| sensitivity (60) | ltr_ignore_closed | 0.47 | 11/60 | 44/60 |
| sensitivity (60) | undirected | 0.75 | 31/60 | 24/60 |
| sensitivity (60) | spatial_proximity | 0.52 | 6/60 | 48/60 |
| sensitivity (60) | majority | 0.48 | 0/60 | 60/60 |
| sensitivity (60) | question_only | 0.48 | 0/60 | 60/60 |
| sensitivity/remove_pipe (17) | layout_prior | 1.00 | 17/17 | 0/17 |
| sensitivity/remove_pipe (17) | ltr_ignore_closed | 0.79 | 11/17 | 1/17 |
| sensitivity/remove_pipe (17) | undirected | 0.82 | 11/17 | 3/17 |
| sensitivity/remove_pipe (17) | spatial_proximity | 0.50 | 0/17 | 17/17 |
| sensitivity/remove_pipe (17) | majority | 0.50 | 0/17 | 17/17 |
| sensitivity/remove_pipe (17) | question_only | 0.50 | 0/17 | 17/17 |
| sensitivity/reverse_pipe (18) | layout_prior | 0.50 | 0/18 | 18/18 |
| sensitivity/reverse_pipe (18) | ltr_ignore_closed | 0.28 | 0/18 | 18/18 |
| sensitivity/reverse_pipe (18) | undirected | 0.50 | 0/18 | 18/18 |
| sensitivity/reverse_pipe (18) | spatial_proximity | 0.39 | 0/18 | 18/18 |
| sensitivity/reverse_pipe (18) | majority | 0.47 | 0/18 | 18/18 |
| sensitivity/reverse_pipe (18) | question_only | 0.47 | 0/18 | 18/18 |
| sensitivity/toggle_gate (25) | layout_prior | 1.00 | 25/25 | 0/25 |
| sensitivity/toggle_gate (25) | ltr_ignore_closed | 0.40 | 0/25 | 25/25 |
| sensitivity/toggle_gate (25) | undirected | 0.88 | 20/25 | 3/25 |
| sensitivity/toggle_gate (25) | spatial_proximity | 0.62 | 6/25 | 13/25 |
| sensitivity/toggle_gate (25) | majority | 0.48 | 0/25 | 25/25 |
| sensitivity/toggle_gate (25) | question_only | 0.48 | 0/25 | 25/25 |

Per-task predictions and per-group results are in the JSON (`per_task`, `matched_groups.per_group`).
