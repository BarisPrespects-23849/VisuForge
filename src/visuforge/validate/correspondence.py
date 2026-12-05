"""Scene <-> rendered-graph correspondence: the drawing must encode exactly the logical scene."""

from __future__ import annotations

import math

from visuforge.reconstruct import ReconGraph
from visuforge.scene import Scene


def check_correspondence(scene: Scene, rg: ReconGraph) -> list[str]:
    issues: list[str] = []
    sn = {scene.key(n): (n.type.value, n.state.value if n.state else None) for n in scene.nodes}
    rn = {k: (v.kind, v.state) for k, v in rg.nodes.items()}
    for k in sorted(set(sn) | set(rn)):
        if k not in rn:
            issues.append(f"scene node {k} not visible in render")
        elif k not in sn:
            issues.append(f"render shows unknown node {k}")
        elif sn[k] != rn[k]:
            issues.append(f"node {k}: scene {sn[k]} vs render {rn[k]}")
    se = {(scene.key(scene.node(p.src)), scene.key(scene.node(p.dst))) for p in scene.pipes}
    for e in sorted(se - rg.edges):
        issues.append(f"scene pipe {e} not drawn (or drawn reversed)")
    for e in sorted(rg.edges - se):
        issues.append(f"render pipe {e} not in scene")
    sc = sorted(scene.crossings, key=lambda c: c.at)
    rc = sorted(rg.crossings)
    if len(sc) != len(rc) or any(math.dist(a.at, b) > 1 for a, b in zip(sc, rc, strict=False)):
        issues.append(f"crossings: scene {len(sc)} vs render {len(rc)}")
    labels = {d.label for d in scene.distractors}
    if labels != set(rg.instruments):
        issues.append("instrument distractors differ between scene and render")
    return issues
