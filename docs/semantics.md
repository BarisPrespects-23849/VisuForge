# VisuForge diagram semantics (v1.0)

This is the logical model every reference answer follows. It is a simplified *logical* model drawn in the style of
process-flow and P&ID diagrams. It is **not** a hydraulic simulation and **not** an engineering or safety tool.

## Components
| Type | Drawn as | States | Passes flow? |
|---|---|---|---|
| Tank | rounded rectangle + label `TK-###` | — | always |
| Valve | bow-tie (two triangles meeting at a point) + label `XV-###` | open = outlined, closed = solid fill | only when **open** |
| Pump | circle + label `P-###` | running = filled triangle inside, stopped = X inside | only when **running** |
| Junction | small filled dot, unlabeled | — | always |
| Instrument (distractor) | circle with tag `PI/FI/LI/TI-###`, dashed signal line | — | not part of the flow network |

State is encoded by **shape and fill**, never by colour alone. Every image carries a legend restating these rules.
Label numbers are random three-digit tags and carry no information about order or topology.

## Rules
- **R1 Pipe.** A solid line is a directed pipe from one component to another. Its single arrowhead gives the flow direction.
  Flow follows the arrow only. Dashed lines are signal lines and never carry flow.
- **R2 Passability.** Tanks and junctions always pass flow. A valve passes flow only when open; a pump only when running.
  A blocking component can still be *reached*, but flow does not continue past it.
- **R3 Flow(A → B).** Material can flow from A to B iff there is a directed path A = n0 → n1 → … → nk = B where every
  node n0 … n(k-1) passes flow. Graph form: delete the outgoing pipes of every blocking node; B is reachable from A.
- **R4 Junction.** A filled dot joins every pipe that ends at it. Direction still applies to each pipe.
- **R5 Crossing.** Two pipes crossing at right angles **without a dot** are not connected.
  Enforced in drawing: crossings are perpendicular, straight for both pipes, at least 18 px from any bend or pipe end, at
  least 30 px from any dot, away from symbols and from other crossings. A pipe never ends on another pipe without a dot,
  and pipes never overlap along a line.
- **R6 Cycles** may exist (level 4 and above). Reachability is computed over sets. Route questions are asked only when
  exactly one simple route exists.
- **R7 Disconnected parts** exchange no flow.
- **R8 Out of scope.** Pressure, capacity, gravity, backflow and timing. Pumps add no rule beyond R2.

## Question families and answer definitions
| Family | Question (template) | Answer |
|---|---|---|
| `count` | How many {valves are closed / valves are open / pumps are stopped / pumps are running / tanks are shown / junction dots are shown}? | integer |
| `flow` | Can material flow from A to B? | yes / no (R3) |
| `reach_set` | Material is released from A. Which other tanks can it reach? | set of tank labels reachable from A, excluding A; may be empty |
| `route_gates` | There is exactly one route from A to B. List, in flow order, the valves and pumps on it. | ordered list of the gates on the unique simple flowing path (asked only if exactly one exists) |
| `bottleneck` | Exactly one open valve, if closed, would stop all flow from A to B. Which? | the unique open valve V such that A→B flows now and does not flow with V closed (asked only if unique) |
| `isolation` | Suppose open valve V were closed. Which tanks that currently receive material from A would no longer receive any? | set of tanks in reach(A) \ reach(A with V closed), excluding A; may be empty |

Canonical forms: `bool`, `int`, label string, label sets sorted ascending, label sequences in flow order.

## Misreading operators (trap tagging)
A task is a *trap* for operator M if the answer computed under M differs from the true answer:
- `crossing_as_junction`: for every crossing of pipes u→v and x→y, add u→y and x→v.
- `ignore_direction`: every pipe also runs backwards.
- `ignore_state`: every valve and pump passes flow.
Two descriptive tags are also used: `proximity` (flow = no, but the two tanks are drawn within 260 px of each other) and
`disconnected` (the endpoints are in different drawn subsystems).
