# Shortcut baselines (EXPLORATORY)

> EXPLORATORY: deterministic shortcut baselines (methodology 11b.3 item 3). Idealised readers run on the scene files; dataset properties, NOT model results. Agreement with a model is behavioural agreement only.

- Dataset: `outputs/dev` (split `dev`), 137 tasks on 56 scenes; private tasks sha256 `7ace27714742e299…`.
- `majority` / `question_only` fitted on `outputs/dev (default)` (split `dev`): majority and question_only are fitted on this dataset and applied unchanged; IN-SAMPLE (fitted on the scored references): optimistic.
- Legend classes found in the SVGs: ['closed_valves,open_valves,stopped_pumps,running_pumps,tanks,junctions'].
- Cells: correct / applicable (accuracy). N/A = baseline not defined for those tasks.
- Definitions: see the module docstring of `src/visuforge/shortcuts/baselines.py` and `definitions` in the JSON.

### Overall

| group | layout_prior | ltr_ignore_closed | undirected | spatial_proximity | majority | question_only | legend_inclusive |
|---|---|---|---|---|---|---|---|
| all tasks | 115/118 (0.97) | 53/118 (0.45) | 102/118 (0.86) | 53/118 (0.45) | 62/137 (0.45) | 65/135 (0.48) | 0/19 (0.00) |
| graph families | 115/118 (0.97) | 53/118 (0.45) | 102/118 (0.86) | 53/118 (0.45) | 57/118 (0.48) | 54/116 (0.47) | N/A |

### By family

| group | layout_prior | ltr_ignore_closed | undirected | spatial_proximity | majority | question_only | legend_inclusive |
|---|---|---|---|---|---|---|---|
| bottleneck | 2/2 (1.00) | 1/2 (0.50) | 2/2 (1.00) | 1/2 (0.50) | 1/2 (0.50) | N/A | N/A |
| count | N/A | N/A | N/A | N/A | 5/19 (0.26) | 11/19 (0.58) | 0/19 (0.00) |
| flow | 34/35 (0.97) | 20/35 (0.57) | 32/35 (0.91) | 20/35 (0.57) | 22/35 (0.63) | 22/35 (0.63) | N/A |
| isolation | 38/39 (0.97) | 17/39 (0.44) | 33/39 (0.85) | 21/39 (0.54) | 24/39 (0.62) | 24/39 (0.62) | N/A |
| reach_set | 27/28 (0.96) | 6/28 (0.21) | 21/28 (0.75) | 9/28 (0.32) | 8/28 (0.29) | 8/28 (0.29) | N/A |
| route_gates | 14/14 (1.00) | 9/14 (0.64) | 14/14 (1.00) | 2/14 (0.14) | 2/14 (0.14) | 0/14 (0.00) | N/A |

### By level

| group | layout_prior | ltr_ignore_closed | undirected | spatial_proximity | majority | question_only | legend_inclusive |
|---|---|---|---|---|---|---|---|
| 1 | 13/13 (1.00) | 7/13 (0.54) | 13/13 (1.00) | 8/13 (0.62) | 5/16 (0.31) | 6/16 (0.38) | 0/3 (0.00) |
| 2 | 23/24 (0.96) | 10/24 (0.42) | 23/24 (0.96) | 12/24 (0.50) | 8/28 (0.29) | 9/28 (0.32) | 0/4 (0.00) |
| 3 | 34/35 (0.97) | 12/35 (0.34) | 34/35 (0.97) | 15/35 (0.43) | 21/39 (0.54) | 19/38 (0.50) | 0/4 (0.00) |
| 4 | 22/22 (1.00) | 9/22 (0.41) | 13/22 (0.59) | 7/22 (0.32) | 11/26 (0.42) | 14/25 (0.56) | 0/4 (0.00) |
| 5 | 23/24 (0.96) | 15/24 (0.62) | 19/24 (0.79) | 11/24 (0.46) | 17/28 (0.61) | 17/28 (0.61) | 0/4 (0.00) |

### By trap tag (tasks may carry several tags)

| group | layout_prior | ltr_ignore_closed | undirected | spatial_proximity | majority | question_only | legend_inclusive |
|---|---|---|---|---|---|---|---|
| crossing_as_junction | 7/8 (0.88) | 1/8 (0.12) | 6/8 (0.75) | 3/8 (0.38) | 4/8 (0.50) | 4/8 (0.50) | N/A |
| disconnected | 4/4 (1.00) | 4/4 (1.00) | 4/4 (1.00) | 4/4 (1.00) | 4/4 (1.00) | 4/4 (1.00) | N/A |
| ignore_direction | 13/16 (0.81) | 4/16 (0.25) | 0/16 (0.00) | 5/16 (0.31) | 11/16 (0.69) | 11/16 (0.69) | N/A |
| ignore_state | 56/57 (0.98) | 0/57 (0.00) | 47/57 (0.82) | 30/57 (0.53) | 35/57 (0.61) | 35/57 (0.61) | N/A |
| untagged | 51/51 (1.00) | 45/51 (0.88) | 51/51 (1.00) | 15/51 (0.29) | 19/70 (0.27) | 22/68 (0.32) | 0/19 (0.00) |

### Direction-sensitive graph tasks (tag ignore_direction)

| group | layout_prior | ltr_ignore_closed | undirected | spatial_proximity | majority | question_only | legend_inclusive |
|---|---|---|---|---|---|---|---|
| direction_sensitive | 13/16 (0.81) | 4/16 (0.25) | 0/16 (0.00) | 5/16 (0.31) | 11/16 (0.69) | 11/16 (0.69) | N/A |
| not | 102/102 (1.00) | 49/102 (0.48) | 102/102 (1.00) | 48/102 (0.47) | 46/102 (0.45) | 43/100 (0.43) | N/A |

### Graph tasks by whether the scene draws a non-eastward pipe

| group | layout_prior | ltr_ignore_closed | undirected | spatial_proximity | majority | question_only | legend_inclusive |
|---|---|---|---|---|---|---|---|
| no | 83/83 (1.00) | 36/83 (0.43) | 83/83 (1.00) | 39/83 (0.47) | 35/83 (0.42) | 32/81 (0.40) | N/A |
| yes | 32/35 (0.91) | 17/35 (0.49) | 19/35 (0.54) | 14/35 (0.40) | 22/35 (0.63) | 22/35 (0.63) | N/A |

### Count tasks by target

| group | layout_prior | ltr_ignore_closed | undirected | spatial_proximity | majority | question_only | legend_inclusive |
|---|---|---|---|---|---|---|---|
| closed_valves | N/A | N/A | N/A | N/A | 2/4 (0.50) | 2/4 (0.50) | 0/4 (0.00) |
| junctions | N/A | N/A | N/A | N/A | 0/5 (0.00) | 2/5 (0.40) | 0/5 (0.00) |
| open_valves | N/A | N/A | N/A | N/A | 3/6 (0.50) | 3/6 (0.50) | 0/6 (0.00) |
| running_pumps | N/A | N/A | N/A | N/A | 0/1 (0.00) | 1/1 (1.00) | 0/1 (0.00) |
| stopped_pumps | N/A | N/A | N/A | N/A | 0/1 (0.00) | 1/1 (1.00) | 0/1 (0.00) |
| tanks | N/A | N/A | N/A | N/A | 0/2 (0.00) | 2/2 (1.00) | 0/2 (0.00) |

### Matched groups (10 complete)

b = control right & trap wrong, c = trap right & control wrong (what the reader would contribute to the H3 McNemar test). Members = trap + control.

| subset | baseline | members correct | both correct / groups | b | c |
|---|---|---|---|---|---|
| all (10 groups) | layout_prior | 20/20 | 10/10 | 0 | 0 |
| all (10 groups) | ltr_ignore_closed | 11/20 | 3/10 | 5 | 0 |
| all (10 groups) | undirected | 17/20 | 7/10 | 3 | 0 |
| all (10 groups) | spatial_proximity | 12/20 | 4/10 | 3 | 1 |
| all (10 groups) | majority | 17/20 | 8/10 | 1 | 0 |
| all (10 groups) | question_only | 17/20 | 8/10 | 1 | 0 |
| ignore_direction (3 groups) | layout_prior | 6/6 | 3/3 | 0 | 0 |
| ignore_direction (3 groups) | ltr_ignore_closed | 4/6 | 2/3 | 0 | 0 |
| ignore_direction (3 groups) | undirected | 3/6 | 0/3 | 3 | 0 |
| ignore_direction (3 groups) | spatial_proximity | 4/6 | 1/3 | 1 | 1 |
| ignore_direction (3 groups) | majority | 6/6 | 3/3 | 0 | 0 |
| ignore_direction (3 groups) | question_only | 6/6 | 3/3 | 0 | 0 |
| other operators (7 groups) | layout_prior | 14/14 | 7/7 | 0 | 0 |
| other operators (7 groups) | ltr_ignore_closed | 7/14 | 1/7 | 5 | 0 |
| other operators (7 groups) | undirected | 14/14 | 7/7 | 0 | 0 |
| other operators (7 groups) | spatial_proximity | 8/14 | 3/7 | 2 | 0 |
| other operators (7 groups) | majority | 11/14 | 5/7 | 1 | 0 |
| other operators (7 groups) | question_only | 11/14 | 5/7 | 1 | 0 |
| op=crossing_as_junction (2 groups) | layout_prior | 4/4 | 2/2 | 0 | 0 |
| op=crossing_as_junction (2 groups) | ltr_ignore_closed | 2/4 | 1/2 | 0 | 0 |
| op=crossing_as_junction (2 groups) | undirected | 4/4 | 2/2 | 0 | 0 |
| op=crossing_as_junction (2 groups) | spatial_proximity | 4/4 | 2/2 | 0 | 0 |
| op=crossing_as_junction (2 groups) | majority | 4/4 | 2/2 | 0 | 0 |
| op=crossing_as_junction (2 groups) | question_only | 4/4 | 2/2 | 0 | 0 |
| op=ignore_direction (3 groups) | layout_prior | 6/6 | 3/3 | 0 | 0 |
| op=ignore_direction (3 groups) | ltr_ignore_closed | 4/6 | 2/3 | 0 | 0 |
| op=ignore_direction (3 groups) | undirected | 3/6 | 0/3 | 3 | 0 |
| op=ignore_direction (3 groups) | spatial_proximity | 4/6 | 1/3 | 1 | 1 |
| op=ignore_direction (3 groups) | majority | 6/6 | 3/3 | 0 | 0 |
| op=ignore_direction (3 groups) | question_only | 6/6 | 3/3 | 0 | 0 |
| op=ignore_state (5 groups) | layout_prior | 10/10 | 5/5 | 0 | 0 |
| op=ignore_state (5 groups) | ltr_ignore_closed | 5/10 | 0/5 | 5 | 0 |
| op=ignore_state (5 groups) | undirected | 10/10 | 5/5 | 0 | 0 |
| op=ignore_state (5 groups) | spatial_proximity | 4/10 | 1/5 | 2 | 0 |
| op=ignore_state (5 groups) | majority | 7/10 | 3/5 | 1 | 0 |
| op=ignore_state (5 groups) | question_only | 7/10 | 3/5 | 1 | 0 |

### Counterfactual pairs

| pair kind | baseline | member acc | both correct | identical answers |
|---|---|---|---|---|
| invariance (6) | layout_prior | 1.00 | 6/6 | 6/6 |
| invariance (6) | ltr_ignore_closed | 0.17 | 1/6 | 6/6 |
| invariance (6) | undirected | 1.00 | 6/6 | 6/6 |
| invariance (6) | spatial_proximity | 0.67 | 4/6 | 5/6 |
| invariance (6) | majority | 0.67 | 4/6 | 6/6 |
| invariance (6) | question_only | 0.50 | 3/6 | 6/6 |
| invariance/relayout (3) | layout_prior | 1.00 | 3/3 | 3/3 |
| invariance/relayout (3) | ltr_ignore_closed | 0.00 | 0/3 | 3/3 |
| invariance/relayout (3) | undirected | 1.00 | 3/3 | 3/3 |
| invariance/relayout (3) | spatial_proximity | 0.67 | 2/3 | 2/3 |
| invariance/relayout (3) | majority | 0.67 | 2/3 | 3/3 |
| invariance/relayout (3) | question_only | 0.67 | 2/3 | 3/3 |
| invariance/restyle (3) | layout_prior | 1.00 | 3/3 | 3/3 |
| invariance/restyle (3) | ltr_ignore_closed | 0.33 | 1/3 | 3/3 |
| invariance/restyle (3) | undirected | 1.00 | 3/3 | 3/3 |
| invariance/restyle (3) | spatial_proximity | 0.67 | 2/3 | 3/3 |
| invariance/restyle (3) | majority | 0.67 | 2/3 | 3/3 |
| invariance/restyle (3) | question_only | 0.33 | 1/3 | 3/3 |
| sensitivity (12) | layout_prior | 0.88 | 9/12 | 3/12 |
| sensitivity (12) | ltr_ignore_closed | 0.50 | 3/12 | 9/12 |
| sensitivity (12) | undirected | 0.83 | 8/12 | 4/12 |
| sensitivity (12) | spatial_proximity | 0.50 | 1/12 | 9/12 |
| sensitivity (12) | majority | 0.46 | 0/12 | 12/12 |
| sensitivity (12) | question_only | 0.46 | 0/12 | 12/12 |
| sensitivity/remove_pipe (3) | layout_prior | 1.00 | 3/3 | 0/3 |
| sensitivity/remove_pipe (3) | ltr_ignore_closed | 1.00 | 3/3 | 0/3 |
| sensitivity/remove_pipe (3) | undirected | 1.00 | 3/3 | 0/3 |
| sensitivity/remove_pipe (3) | spatial_proximity | 0.50 | 0/3 | 3/3 |
| sensitivity/remove_pipe (3) | majority | 0.50 | 0/3 | 3/3 |
| sensitivity/remove_pipe (3) | question_only | 0.50 | 0/3 | 3/3 |
| sensitivity/reverse_pipe (3) | layout_prior | 0.50 | 0/3 | 3/3 |
| sensitivity/reverse_pipe (3) | ltr_ignore_closed | 0.33 | 0/3 | 3/3 |
| sensitivity/reverse_pipe (3) | undirected | 0.50 | 0/3 | 3/3 |
| sensitivity/reverse_pipe (3) | spatial_proximity | 0.33 | 0/3 | 3/3 |
| sensitivity/reverse_pipe (3) | majority | 0.50 | 0/3 | 3/3 |
| sensitivity/reverse_pipe (3) | question_only | 0.50 | 0/3 | 3/3 |
| sensitivity/toggle_gate (6) | layout_prior | 1.00 | 6/6 | 0/6 |
| sensitivity/toggle_gate (6) | ltr_ignore_closed | 0.33 | 0/6 | 6/6 |
| sensitivity/toggle_gate (6) | undirected | 0.92 | 5/6 | 1/6 |
| sensitivity/toggle_gate (6) | spatial_proximity | 0.58 | 1/6 | 3/6 |
| sensitivity/toggle_gate (6) | majority | 0.42 | 0/6 | 6/6 |
| sensitivity/toggle_gate (6) | question_only | 0.42 | 0/6 | 6/6 |

Per-task predictions and per-group results are in the JSON (`per_task`, `matched_groups.per_group`).
