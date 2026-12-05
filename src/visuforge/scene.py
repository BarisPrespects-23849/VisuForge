"""Scene schema and formal semantics (docs/semantics.md is the human-readable version).

This module is the single source of truth for the logical model. Both solvers implement
these rules independently; neither imports the other.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "1.0"
GENERATOR_VERSION = "0.1.0"

Point = tuple[int, int]


ORIENTATIONS = ("E", "W", "N", "S")


class NodeType(StrEnum):
    TANK = "tank"
    VALVE = "valve"
    PUMP = "pump"
    JUNCTION = "junction"


class State(StrEnum):
    OPEN = "open"
    CLOSED = "closed"
    RUNNING = "running"
    STOPPED = "stopped"


GATE_STATES: dict[NodeType, tuple[State, State]] = {
    # (passing state, blocking state)
    NodeType.VALVE: (State.OPEN, State.CLOSED),
    NodeType.PUMP: (State.RUNNING, State.STOPPED),
}


class Node(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    type: NodeType
    label: str | None = None  # junctions are unlabeled
    state: State | None = None  # only valves/pumps carry a state
    pos: Point = (0, 0)  # symbol centre, pixels
    # Directional Shortcut Challenge only (ADR-010): flow direction *through* the symbol (E/W/N/S), i.e. the side of
    # its outlet port. None = the frozen convention (inlet west, outlet east). Omitted from JSON when None, so scenes
    # that do not use it serialise (and hash) exactly as before.
    orient: str | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def _check(self) -> Node:
        if self.type in GATE_STATES:
            if self.state not in GATE_STATES[self.type]:
                raise ValueError(f"{self.id}: invalid state {self.state} for {self.type}")
        elif self.state is not None:
            raise ValueError(f"{self.id}: {self.type} cannot carry a state")
        if self.type == NodeType.JUNCTION and self.label is not None:
            raise ValueError("junctions are unlabeled")
        if self.type != NodeType.JUNCTION and not self.label:
            raise ValueError(f"{self.id}: component requires a label")
        if self.orient is not None and self.orient not in ORIENTATIONS:
            raise ValueError(f"{self.id}: invalid orientation {self.orient}")
        return self


def passes_flow(node: Node) -> bool:
    """R2: tanks and junctions always pass flow; gates pass only in their passing state."""
    if node.type in GATE_STATES:
        return node.state == GATE_STATES[node.type][0]
    return True


class Pipe(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    src: str
    dst: str
    route: list[Point] = Field(default_factory=list)  # orthogonal polyline src-port -> dst-port


class Crossing(BaseModel):
    model_config = ConfigDict(frozen=True)

    pipes: tuple[str, str]
    at: Point


class Distractor(BaseModel):
    """Instrument bubble with a dashed signal line. Never a pipe; never part of the flow graph."""

    model_config = ConfigDict(frozen=True)

    id: str
    label: str
    pos: Point
    signal_to: Point | None = None  # end of the dashed signal line


class Mutation(BaseModel):
    kind: str
    target: str
    parent_scene_id: str


class RenderConfig(BaseModel):
    canvas: tuple[int, int] = (1280, 960)
    legend_height: int = 120
    grid: int = 20
    label_px: int = 18
    style: str = "default"


class Difficulty(BaseModel):
    level: int
    n_components: int
    n_pipes: int
    n_gates: int
    n_blocking: int
    n_junctions: int
    n_crossings: int
    n_distractors: int
    has_cycle: bool
    max_depth: int


class Scene(BaseModel):
    schema_version: str = SCHEMA_VERSION
    generator_version: str = GENERATOR_VERSION
    scene_id: str
    seed: int
    layout_seed: int
    nodes: list[Node]
    pipes: list[Pipe]
    crossings: list[Crossing] = Field(default_factory=list)
    distractors: list[Distractor] = Field(default_factory=list)
    render: RenderConfig = Field(default_factory=RenderConfig)
    difficulty: Difficulty | None = None
    mutation: Mutation | None = None
    # explicit arrowhead placement (pipe id -> centre x, centre y, direction E/W/N/S); None = computed by renderer.
    # Frozen for counterfactual variants so only the mutated element changes pixels.
    arrows: dict[str, tuple[float, float, str]] | None = None
    # Directional Shortcut Challenge only (ADR-010): human-readable layout plan, e.g. "dual:E/out|W/in".
    # Omitted from JSON when None (frozen scenes are unchanged).
    layout_plan: str | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def _integrity(self) -> Scene:
        ids = [n.id for n in self.nodes]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate node ids")
        labels = [n.label for n in self.nodes if n.label] + [d.label for d in self.distractors]
        if len(labels) != len(set(labels)):
            raise ValueError("duplicate labels")
        idset = set(ids)
        pids = [p.id for p in self.pipes]
        if len(pids) != len(set(pids)):
            raise ValueError("duplicate pipe ids")
        for p in self.pipes:
            if p.src not in idset or p.dst not in idset or p.src == p.dst:
                raise ValueError(f"pipe {p.id} has invalid endpoints")
        return self

    # convenience -----------------------------------------------------------
    def node(self, node_id: str) -> Node:
        for n in self.nodes:
            if n.id == node_id:
                return n
        raise KeyError(node_id)

    def by_label(self, label: str) -> Node:
        if not label:
            raise KeyError(label)
        for n in self.nodes:
            if n.label == label:
                return n
        raise KeyError(label)

    def tanks(self) -> list[Node]:
        return [n for n in self.nodes if n.type == NodeType.TANK]

    def gates(self) -> list[Node]:
        return [n for n in self.nodes if n.type in GATE_STATES]

    def key(self, node: Node) -> str:
        """Render-observable identity: label, or junction position."""
        return node.label if node.label else f"J@{node.pos[0]},{node.pos[1]}"
