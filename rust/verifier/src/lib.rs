//! VisuForge independent verifier.
//!
//! Re-derives every reference answer from the dataset files (scene JSON + tasks JSONL) using only
//! the rules in `docs/semantics.md`. Shares no code with the Python pipeline. Algorithmic choices
//! deliberately differ from Solver A (networkx): reachability is an iterative DFS over a bitset,
//! bottlenecks are found by brute-force single-valve cuts (Solver A uses dominator trees), and the
//! unique-route check is a bounded explicit-stack path enumeration pruned by reverse reachability.

use serde::Deserialize;
use serde_json::Value;
use std::collections::HashMap;

// ---------------------------------------------------------------------------------------------
// Input model (unknown fields are ignored by serde's default behaviour)
// ---------------------------------------------------------------------------------------------

#[derive(Debug, Clone, Deserialize)]
pub struct RawNode {
    pub id: String,
    #[serde(rename = "type")]
    pub kind: String,
    #[serde(default)]
    pub label: Option<String>,
    #[serde(default)]
    pub state: Option<String>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct RawPipe {
    pub src: String,
    pub dst: String,
}

#[derive(Debug, Clone, Deserialize)]
pub struct RawScene {
    pub scene_id: String,
    pub nodes: Vec<RawNode>,
    pub pipes: Vec<RawPipe>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Spec {
    pub family: String,
    #[serde(default)]
    pub src: Option<String>,
    #[serde(default)]
    pub dst: Option<String>,
    #[serde(default)]
    pub gate: Option<String>,
    #[serde(default)]
    pub target: Option<String>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Task {
    pub task_id: String,
    pub scene_id: String,
    pub family: String,
    pub spec: Spec,
    pub reference: Value,
    #[serde(default)]
    pub validation: Option<Value>,
}

impl Task {
    pub fn status(&self) -> Option<&str> {
        self.validation.as_ref()?.get("status")?.as_str()
    }
}

// ---------------------------------------------------------------------------------------------
// Compact graph
// ---------------------------------------------------------------------------------------------

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Kind {
    Tank,
    Valve,
    Pump,
    Junction,
}

#[derive(Debug, Clone)]
pub struct Graph {
    pub kind: Vec<Kind>,
    /// R2: does this node pass flow in its drawn state?
    pub passes: Vec<bool>,
    /// open valve (the only candidates for a bottleneck)
    pub open_valve: Vec<bool>,
    pub label: Vec<Option<String>>,
    /// all pipe successors (deduplicated, self-loops removed); flow uses only those of passing nodes
    pub succ: Vec<Vec<usize>>,
    pub pred: Vec<Vec<usize>>,
    pub by_label: HashMap<String, usize>,
}

#[derive(Debug)]
pub struct BuildError(pub String);

impl std::fmt::Display for BuildError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(&self.0)
    }
}

impl Graph {
    pub fn from_scene(s: &RawScene) -> Result<Graph, BuildError> {
        let n = s.nodes.len();
        let mut idx: HashMap<&str, usize> = HashMap::with_capacity(n);
        let mut kind = Vec::with_capacity(n);
        let mut passes = Vec::with_capacity(n);
        let mut open_valve = Vec::with_capacity(n);
        let mut label = Vec::with_capacity(n);
        let mut by_label = HashMap::new();
        for (i, nd) in s.nodes.iter().enumerate() {
            if idx.insert(nd.id.as_str(), i).is_some() {
                return Err(BuildError(format!(
                    "{}: duplicate node id {}",
                    s.scene_id, nd.id
                )));
            }
            let st = nd.state.as_deref();
            let (k, p) = match nd.kind.as_str() {
                "tank" => (Kind::Tank, true),
                "junction" => (Kind::Junction, true),
                "valve" => (Kind::Valve, st == Some("open")),
                "pump" => (Kind::Pump, st == Some("running")),
                other => {
                    return Err(BuildError(format!(
                        "{}: unknown node type {other}",
                        s.scene_id
                    )))
                }
            };
            kind.push(k);
            passes.push(p);
            open_valve.push(k == Kind::Valve && st == Some("open"));
            if let Some(l) = &nd.label {
                if by_label.insert(l.clone(), i).is_some() {
                    return Err(BuildError(format!("{}: duplicate label {l}", s.scene_id)));
                }
            }
            label.push(nd.label.clone());
        }
        let mut succ = vec![Vec::new(); n];
        let mut pred = vec![Vec::new(); n];
        for p in &s.pipes {
            let u = *idx.get(p.src.as_str()).ok_or_else(|| {
                BuildError(format!("{}: pipe from unknown {}", s.scene_id, p.src))
            })?;
            let v = *idx
                .get(p.dst.as_str())
                .ok_or_else(|| BuildError(format!("{}: pipe to unknown {}", s.scene_id, p.dst)))?;
            if u != v && !succ[u].contains(&v) {
                succ[u].push(v);
                pred[v].push(u);
            }
        }
        Ok(Graph {
            kind,
            passes,
            open_valve,
            label,
            succ,
            pred,
            by_label,
        })
    }

    pub fn len(&self) -> usize {
        self.kind.len()
    }

    pub fn is_empty(&self) -> bool {
        self.kind.is_empty()
    }

    /// R3: set of nodes reachable from `src` along flow edges. `blocked` forces one extra node to
    /// stop passing flow (it can still be reached). Iterative DFS with an explicit stack.
    pub fn reach(&self, src: usize, blocked: Option<usize>) -> Bits {
        let mut seen = Bits::new(self.len());
        let mut stack = vec![src];
        seen.set(src);
        while let Some(u) = stack.pop() {
            if !self.passes[u] || Some(u) == blocked {
                continue;
            }
            for &v in &self.succ[u] {
                if !seen.get(v) {
                    seen.set(v);
                    stack.push(v);
                }
            }
        }
        seen
    }

    /// Nodes from which `dst` is reachable along flow edges (reverse search).
    pub fn coreach(&self, dst: usize) -> Bits {
        let mut seen = Bits::new(self.len());
        let mut stack = vec![dst];
        seen.set(dst);
        while let Some(v) = stack.pop() {
            for &u in &self.pred[v] {
                if self.passes[u] && !seen.get(u) {
                    seen.set(u);
                    stack.push(u);
                }
            }
        }
        seen
    }

    /// Enumerate simple flow paths src -> dst, stopping after `cap` paths. Returns the paths found.
    pub fn simple_paths(&self, src: usize, dst: usize, cap: usize) -> Vec<Vec<usize>> {
        let mut out = Vec::new();
        if src == dst {
            return out;
        }
        let useful = self.coreach(dst);
        if !useful.get(src) {
            return out;
        }
        let mut on_path = Bits::new(self.len());
        let mut path = vec![src];
        let mut cursor: Vec<usize> = vec![0];
        on_path.set(src);
        while let Some(&u) = path.last() {
            let i = *cursor.last().unwrap();
            let next = if self.passes[u] {
                self.succ[u].get(i).copied()
            } else {
                None
            };
            match next {
                None => {
                    on_path.clear(u);
                    path.pop();
                    cursor.pop();
                }
                Some(v) => {
                    *cursor.last_mut().unwrap() += 1;
                    if on_path.get(v) || !useful.get(v) {
                        continue;
                    }
                    if v == dst {
                        let mut p = path.clone();
                        p.push(v);
                        out.push(p);
                        if out.len() >= cap {
                            return out;
                        }
                        continue;
                    }
                    on_path.set(v);
                    path.push(v);
                    cursor.push(0);
                }
            }
        }
        out
    }

    fn tank_labels(&self, set: &Bits, exclude: usize) -> Vec<String> {
        let mut v: Vec<String> = (0..self.len())
            .filter(|&i| i != exclude && set.get(i) && self.kind[i] == Kind::Tank)
            .filter_map(|i| self.label[i].clone())
            .collect();
        v.sort();
        v
    }

    fn lookup(&self, l: &Option<String>, what: &str) -> Result<usize, String> {
        let l = l.as_ref().ok_or_else(|| format!("spec has no {what}"))?;
        self.by_label
            .get(l)
            .copied()
            .ok_or_else(|| format!("label {l} not in scene"))
    }
}

// ---------------------------------------------------------------------------------------------
// Bitset
// ---------------------------------------------------------------------------------------------

#[derive(Debug, Clone)]
pub struct Bits(Vec<u64>);

impl Bits {
    pub fn new(n: usize) -> Bits {
        Bits(vec![0; n.div_ceil(64).max(1)])
    }
    #[inline]
    pub fn get(&self, i: usize) -> bool {
        self.0[i >> 6] >> (i & 63) & 1 == 1
    }
    #[inline]
    pub fn set(&mut self, i: usize) {
        self.0[i >> 6] |= 1 << (i & 63);
    }
    #[inline]
    pub fn clear(&mut self, i: usize) {
        self.0[i >> 6] &= !(1 << (i & 63));
    }
    /// self \ other
    pub fn minus(&self, other: &Bits) -> Bits {
        Bits(self.0.iter().zip(&other.0).map(|(a, b)| a & !b).collect())
    }
}

// ---------------------------------------------------------------------------------------------
// Solver
// ---------------------------------------------------------------------------------------------

/// Answer as JSON in the dataset's canonical form; `Ok(None)` means the question is undefined
/// (not unique / no flow) for this scene.
pub fn solve(g: &Graph, spec: &Spec) -> Result<Option<Value>, String> {
    match spec.family.as_str() {
        "count" => {
            let t = spec.target.as_deref().ok_or("count without target")?;
            let n = |k: Kind, pass: Option<bool>| {
                (0..g.len())
                    .filter(|&i| g.kind[i] == k && pass.is_none_or(|p| g.passes[i] == p))
                    .count()
            };
            let c = match t {
                "closed_valves" => n(Kind::Valve, Some(false)),
                "open_valves" => n(Kind::Valve, Some(true)),
                "stopped_pumps" => n(Kind::Pump, Some(false)),
                "running_pumps" => n(Kind::Pump, Some(true)),
                "tanks" => n(Kind::Tank, None),
                "junctions" => n(Kind::Junction, None),
                other => return Err(format!("unknown count target {other}")),
            };
            Ok(Some(Value::from(c)))
        }
        "flow" => {
            let s = g.lookup(&spec.src, "src")?;
            let t = g.lookup(&spec.dst, "dst")?;
            Ok(Some(Value::Bool(g.reach(s, None).get(t))))
        }
        "reach_set" => {
            let s = g.lookup(&spec.src, "src")?;
            Ok(Some(Value::from(g.tank_labels(&g.reach(s, None), s))))
        }
        "route_gates" => {
            let s = g.lookup(&spec.src, "src")?;
            let t = g.lookup(&spec.dst, "dst")?;
            let paths = g.simple_paths(s, t, 2);
            if paths.len() != 1 {
                return Ok(None);
            }
            let gates: Vec<String> = paths[0]
                .iter()
                .filter(|&&i| matches!(g.kind[i], Kind::Valve | Kind::Pump))
                .filter_map(|&i| g.label[i].clone())
                .collect();
            Ok(Some(Value::from(gates)))
        }
        "bottleneck" => {
            let s = g.lookup(&spec.src, "src")?;
            let t = g.lookup(&spec.dst, "dst")?;
            if !g.reach(s, None).get(t) {
                return Ok(None);
            }
            // brute force: close each open valve in turn
            let cuts: Vec<usize> = (0..g.len())
                .filter(|&v| g.open_valve[v] && !g.reach(s, Some(v)).get(t))
                .collect();
            if cuts.len() != 1 {
                return Ok(None);
            }
            Ok(g.label[cuts[0]].clone().map(Value::from))
        }
        "isolation" => {
            let s = g.lookup(&spec.src, "src")?;
            let v = g.lookup(&spec.gate, "gate")?;
            let lost = g.reach(s, None).minus(&g.reach(s, Some(v)));
            Ok(Some(Value::from(g.tank_labels(&lost, s))))
        }
        other => Err(format!("unknown family {other}")),
    }
}

// ---------------------------------------------------------------------------------------------
// Dataset driver
// ---------------------------------------------------------------------------------------------

pub struct Dataset {
    pub graphs: HashMap<String, Graph>,
    pub tasks: Vec<Task>,
}

pub fn load_dataset(dir: &std::path::Path) -> Result<Dataset, String> {
    let priv_dir = dir.join("private");
    let text = std::fs::read_to_string(priv_dir.join("tasks.jsonl"))
        .map_err(|e| format!("reading tasks.jsonl: {e}"))?;
    let mut tasks = Vec::new();
    for (i, line) in text.lines().enumerate() {
        if line.trim().is_empty() {
            continue;
        }
        tasks.push(
            serde_json::from_str::<Task>(line)
                .map_err(|e| format!("tasks.jsonl:{}: {e}", i + 1))?,
        );
    }
    let mut graphs = HashMap::new();
    for t in &tasks {
        if graphs.contains_key(&t.scene_id) {
            continue;
        }
        let p = priv_dir.join("scenes").join(format!("{}.json", t.scene_id));
        let s = std::fs::read_to_string(&p).map_err(|e| format!("{}: {e}", p.display()))?;
        let raw: RawScene =
            serde_json::from_str(&s).map_err(|e| format!("{}: {e}", p.display()))?;
        if raw.scene_id != t.scene_id {
            return Err(format!("{}: scene_id mismatch", p.display()));
        }
        graphs.insert(
            t.scene_id.clone(),
            Graph::from_scene(&raw).map_err(|e| e.to_string())?,
        );
    }
    Ok(Dataset { graphs, tasks })
}

pub struct Verdict {
    pub answer: Result<Option<Value>, String>,
    pub agree: bool,
}

pub fn verify_all(ds: &Dataset) -> Vec<Verdict> {
    ds.tasks
        .iter()
        .map(|t| {
            let g = &ds.graphs[&t.scene_id];
            let answer = solve(g, &t.spec);
            let agree = match &answer {
                Ok(Some(v)) => *v == t.reference,
                Ok(None) => t.reference.is_null(),
                Err(_) => false,
            };
            Verdict { answer, agree }
        })
        .collect()
}

// ---------------------------------------------------------------------------------------------
// Unit tests on hand-built graphs
// ---------------------------------------------------------------------------------------------

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    /// nodes: (id, type, state); id doubles as label except for junctions. pipes: (src, dst).
    fn scene(nodes: &[(&str, &str, Option<&str>)], pipes: &[(&str, &str)]) -> Graph {
        let raw = RawScene {
            scene_id: "t".into(),
            nodes: nodes
                .iter()
                .map(|(id, k, st)| RawNode {
                    id: id.to_string(),
                    kind: k.to_string(),
                    label: if *k == "junction" {
                        None
                    } else {
                        Some(id.to_string())
                    },
                    state: st.map(|s| s.to_string()),
                })
                .collect(),
            pipes: pipes
                .iter()
                .map(|(a, b)| RawPipe {
                    src: a.to_string(),
                    dst: b.to_string(),
                })
                .collect(),
        };
        Graph::from_scene(&raw).unwrap()
    }

    fn spec(
        family: &str,
        src: Option<&str>,
        dst: Option<&str>,
        gate: Option<&str>,
        target: Option<&str>,
    ) -> Spec {
        let s = |x: Option<&str>| x.map(String::from);
        Spec {
            family: family.into(),
            src: s(src),
            dst: s(dst),
            gate: s(gate),
            target: s(target),
        }
    }
    fn flow(g: &Graph, a: &str, b: &str) -> Value {
        solve(g, &spec("flow", Some(a), Some(b), None, None))
            .unwrap()
            .unwrap()
    }
    fn route(g: &Graph, a: &str, b: &str) -> Option<Value> {
        solve(g, &spec("route_gates", Some(a), Some(b), None, None)).unwrap()
    }
    fn bottleneck(g: &Graph, a: &str, b: &str) -> Option<Value> {
        solve(g, &spec("bottleneck", Some(a), Some(b), None, None)).unwrap()
    }

    const T: &str = "tank";
    const V: &str = "valve";
    const P: &str = "pump";
    const OPEN: Option<&str> = Some("open");
    const CLOSED: Option<&str> = Some("closed");

    #[test]
    fn closed_valve_blocks_but_is_reachable() {
        let g = scene(
            &[("A", T, None), ("V", V, CLOSED), ("B", T, None)],
            &[("A", "V"), ("V", "B")],
        );
        assert_eq!(flow(&g, "A", "B"), json!(false));
        let r = g.reach(g.by_label["A"], None);
        assert!(
            r.get(g.by_label["V"]),
            "a blocking node can still be reached"
        );
        let g2 = scene(
            &[("A", T, None), ("V", V, OPEN), ("B", T, None)],
            &[("A", "V"), ("V", "B")],
        );
        assert_eq!(flow(&g2, "A", "B"), json!(true));
    }

    #[test]
    fn stopped_pump_blocks_running_passes() {
        let g = scene(
            &[("A", T, None), ("P", P, Some("stopped")), ("B", T, None)],
            &[("A", "P"), ("P", "B")],
        );
        assert_eq!(flow(&g, "A", "B"), json!(false));
        let g = scene(
            &[("A", T, None), ("P", P, Some("running")), ("B", T, None)],
            &[("A", "P"), ("P", "B")],
        );
        assert_eq!(flow(&g, "A", "B"), json!(true));
        assert_eq!(route(&g, "A", "B"), Some(json!(["P"])));
    }

    #[test]
    fn direction_matters() {
        let g = scene(
            &[("A", T, None), ("J", "junction", None), ("B", T, None)],
            &[("A", "J"), ("J", "B")],
        );
        assert_eq!(flow(&g, "A", "B"), json!(true));
        assert_eq!(flow(&g, "B", "A"), json!(false));
        let rs = solve(&g, &spec("reach_set", Some("B"), None, None, None)).unwrap();
        assert_eq!(rs, Some(json!([])));
    }

    #[test]
    fn cycles_terminate_and_reach_set_excludes_source() {
        // A -> X -> C -> A (cycle), C -> B; reach from A = {B, C} (X is a valve, not a tank)
        let g = scene(
            &[
                ("A", T, None),
                ("X", V, OPEN),
                ("C", T, None),
                ("B", T, None),
            ],
            &[("A", "X"), ("X", "C"), ("C", "A"), ("C", "B")],
        );
        let rs = solve(&g, &spec("reach_set", Some("A"), None, None, None)).unwrap();
        assert_eq!(rs, Some(json!(["B", "C"])));
        assert_eq!(route(&g, "A", "B"), Some(json!(["X"])));
    }

    #[test]
    fn unique_route_vs_two_routes() {
        let nodes = [
            ("A", T, None),
            ("V1", V, OPEN),
            ("V2", V, OPEN),
            ("B", T, None),
        ];
        let one = scene(&nodes, &[("A", "V1"), ("V1", "B"), ("A", "V2")]);
        assert_eq!(route(&one, "A", "B"), Some(json!(["V1"])));
        let two = scene(
            &nodes,
            &[("A", "V1"), ("V1", "B"), ("A", "V2"), ("V2", "B")],
        );
        assert_eq!(route(&two, "A", "B"), None);
        // second branch blocked by a closed valve: unique again
        let blocked = scene(
            &[
                ("A", T, None),
                ("V1", V, OPEN),
                ("V2", V, CLOSED),
                ("B", T, None),
            ],
            &[("A", "V1"), ("V1", "B"), ("A", "V2"), ("V2", "B")],
        );
        assert_eq!(route(&blocked, "A", "B"), Some(json!(["V1"])));
        // no flow at all: undefined
        assert_eq!(route(&blocked, "B", "A"), None);
    }

    #[test]
    fn route_gates_in_flow_order() {
        let g = scene(
            &[
                ("A", T, None),
                ("V9", V, OPEN),
                ("J", "junction", None),
                ("P1", P, Some("running")),
                ("B", T, None),
            ],
            &[("A", "V9"), ("V9", "J"), ("J", "P1"), ("P1", "B")],
        );
        assert_eq!(route(&g, "A", "B"), Some(json!(["V9", "P1"])));
    }

    #[test]
    fn bottleneck_uniqueness() {
        // series: A -> V1 -> V2 -> B: two cut valves -> undefined
        let series = scene(
            &[
                ("A", T, None),
                ("V1", V, OPEN),
                ("V2", V, OPEN),
                ("B", T, None),
            ],
            &[("A", "V1"), ("V1", "V2"), ("V2", "B")],
        );
        assert_eq!(bottleneck(&series, "A", "B"), None);
        // A -> V1 -> J, J -> V2 -> B, J -> V3 -> B: only V1 cuts
        let g = scene(
            &[
                ("A", T, None),
                ("V1", V, OPEN),
                ("J", "junction", None),
                ("V2", V, OPEN),
                ("V3", V, OPEN),
                ("B", T, None),
            ],
            &[
                ("A", "V1"),
                ("V1", "J"),
                ("J", "V2"),
                ("V2", "B"),
                ("J", "V3"),
                ("V3", "B"),
            ],
        );
        assert_eq!(bottleneck(&g, "A", "B"), Some(json!("V1")));
        // a running pump in series is not a candidate
        let pv = scene(
            &[
                ("A", T, None),
                ("P", P, Some("running")),
                ("V", V, OPEN),
                ("B", T, None),
            ],
            &[("A", "P"), ("P", "V"), ("V", "B")],
        );
        assert_eq!(bottleneck(&pv, "A", "B"), Some(json!("V")));
        // no flow now -> undefined
        let none = scene(
            &[("A", T, None), ("V", V, CLOSED), ("B", T, None)],
            &[("A", "V"), ("V", "B")],
        );
        assert_eq!(bottleneck(&none, "A", "B"), None);
    }

    #[test]
    fn isolation_set() {
        // A -> V -> C -> D ; A -> E ; closing V isolates C and D but not E
        let g = scene(
            &[
                ("A", T, None),
                ("V", V, OPEN),
                ("C", T, None),
                ("D", T, None),
                ("E", T, None),
            ],
            &[("A", "V"), ("V", "C"), ("C", "D"), ("A", "E")],
        );
        let iso = solve(&g, &spec("isolation", Some("A"), None, Some("V"), None)).unwrap();
        assert_eq!(iso, Some(json!(["C", "D"])));
        // D also fed via E: only C is lost
        let g2 = scene(
            &[
                ("A", T, None),
                ("V", V, OPEN),
                ("C", T, None),
                ("D", T, None),
                ("E", T, None),
            ],
            &[("A", "V"), ("V", "C"), ("C", "D"), ("A", "E"), ("E", "D")],
        );
        let iso = solve(&g2, &spec("isolation", Some("A"), None, Some("V"), None)).unwrap();
        assert_eq!(iso, Some(json!(["C"])));
    }

    #[test]
    fn counts() {
        let g = scene(
            &[
                ("A", T, None),
                ("V1", V, OPEN),
                ("V2", V, CLOSED),
                ("V3", V, CLOSED),
                ("P1", P, Some("running")),
                ("P2", P, Some("stopped")),
                ("J1", "junction", None),
            ],
            &[],
        );
        let c = |t: &str| {
            solve(&g, &spec("count", None, None, None, Some(t)))
                .unwrap()
                .unwrap()
        };
        assert_eq!(c("closed_valves"), json!(2));
        assert_eq!(c("open_valves"), json!(1));
        assert_eq!(c("stopped_pumps"), json!(1));
        assert_eq!(c("running_pumps"), json!(1));
        assert_eq!(c("tanks"), json!(1));
        assert_eq!(c("junctions"), json!(1));
    }

    #[test]
    fn unknown_label_is_an_error() {
        let g = scene(&[("A", T, None)], &[]);
        assert!(solve(&g, &spec("flow", Some("A"), Some("ZZ"), None, None)).is_err());
    }

    #[test]
    fn bitset_spans_words() {
        let mut b = Bits::new(130);
        b.set(0);
        b.set(64);
        b.set(129);
        assert!(b.get(0) && b.get(64) && b.get(129) && !b.get(63));
        b.clear(64);
        assert!(!b.get(64));
    }
}
