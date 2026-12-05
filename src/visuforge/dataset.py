"""Dataset build: generate -> render -> validate -> select tasks -> verify -> export.

Output layout (see docs/dataset.md):
  <out>/public/tasks.jsonl          model-facing inputs only (task_id, image, question, answer_format)
  <out>/public/images/<sha>.png     opaque, metadata-free PNGs
  <out>/private/tasks.jsonl         full TaskRecord (reference answers, provenance, validation)
  <out>/private/scenes/<id>.json    structured scenes
  <out>/private/svg/<id>.svg        vector renders (used for reconstruction; never sent to models)
  <out>/manifest.json               config, versions, counts, rejections, file hashes
  <out>/validation_report.json      every check, every rejection and quarantine with reasons
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import time
import tomllib
from collections import Counter
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from visuforge.generate import GenerationError, derive_seed, generate_scene
from visuforge.questions import ANSWER_TYPE, AnswerType, Family, QuestionSpec, canonical, render_question
from visuforge.render.primitives import RenderError, build_display_list
from visuforge.render.raster import pixel_sha256, png_bytes, rasterize
from visuforge.render.svg import to_svg
from visuforge.scene import GENERATOR_VERSION, SCHEMA_VERSION, Scene
from visuforge.solvers import independent
from visuforge.tasks import Balancer, Candidate, select_tasks
from visuforge.validate.correspondence import check_correspondence
from visuforge.validate.geometry import check_svg
from visuforge.validate.pixels import check_png

ANSWER_FORMAT = {
    AnswerType.BOOL: "yes or no",
    AnswerType.INT: "a single integer",
    AnswerType.LABEL: "a single component label, e.g. XV-123",
    AnswerType.LABEL_SET: "a comma-separated list of labels, or none",
    AnswerType.LABEL_SEQ: "a comma-separated list of labels in order, or none",
}


class PairInfo(BaseModel):
    pair_id: str
    role: str  # base | variant
    kind: str  # sensitivity | invariance
    mutation: str
    mutation_target: str | None = None


class MatchInfo(BaseModel):
    """Within-scene matched trap-control pair for one misreading operator (docs/methodology.md, H3)."""

    group_id: str
    operator: str
    role: str  # trap | control


class TaskRecord(BaseModel):
    schema_version: str = SCHEMA_VERSION
    task_id: str
    scene_id: str
    split: str
    seed: int
    level: int
    family: Family
    answer_type: AnswerType
    question: str
    spec: QuestionSpec
    reference: Any
    accepted: list[Any] = Field(default_factory=list)
    traps: list[str] = Field(default_factory=list)
    misread_answers: dict[str, Any] = Field(default_factory=dict)
    image: str
    image_sha256: str
    difficulty: dict[str, Any]
    pair: PairInfo | None = None
    match: MatchInfo | None = None
    derivation: dict[str, Any] = Field(default_factory=dict)
    validation: dict[str, Any] = Field(default_factory=dict)
    generator_version: str = GENERATOR_VERSION


class PublicTask(BaseModel):
    task_id: str
    image: str
    question: str
    answer_format: str


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def task_id(scene_id: str, spec: QuestionSpec, salt: str = "") -> str:
    return "t_" + sha256(f"{scene_id}|{spec.model_dump_json()}|{salt}".encode())[:12]


def git_sha() -> str | None:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
            cwd=Path(__file__).parent,
        ).stdout.strip()
    except Exception:
        return None


class RenderedScene(BaseModel):
    scene: Scene
    svg: str
    png: bytes
    png_sha256: str
    issues: list[str]


def render_and_validate(scene: Scene) -> RenderedScene:
    dl = build_display_list(scene)
    svg = to_svg(dl)
    png = png_bytes(rasterize(dl))
    issues, rg = check_svg(svg)
    if rg is not None:
        issues += check_correspondence(scene, rg)
        issues += check_png(png, rg, scene.render.canvas)
    return RenderedScene(scene=scene, svg=svg, png=png, png_sha256=pixel_sha256(png), issues=issues)


def verify_task(r: RenderedScene, spec: QuestionSpec, reference: Any) -> dict[str, Any]:
    """Independent verification: Solver B on the graph reconstructed from the emitted SVG."""
    from visuforge.reconstruct import reconstruct_svg

    atype = ANSWER_TYPE[spec.family]
    rg = reconstruct_svg(r.svg)
    b = independent.solve(rg, spec)
    b = canonical(b, atype) if b is not None else None
    missing = [x for x in (spec.src, spec.dst, spec.gate) if x and x not in rg.nodes]
    return {
        "solver_b": b,
        "agree": b == reference,
        "labels_visible": not missing,
        "status": "accepted" if (b == reference and not missing) else "quarantined",
    }


def _jsonable(v: Any) -> Any:
    if isinstance(v, tuple):
        return list(v)
    return v


def make_record(
    r: RenderedScene,
    c: Candidate,
    split: str,
    image_rel: str,
    pair: PairInfo | None = None,
    extra_derivation: dict[str, Any] | None = None,
) -> TaskRecord:
    spec = c.spec
    ver = verify_task(r, spec, c.answer)
    return TaskRecord(
        task_id=task_id(r.scene.scene_id, spec),
        scene_id=r.scene.scene_id,
        split=split,
        seed=r.scene.seed,
        level=r.scene.difficulty.level if r.scene.difficulty else 0,
        family=spec.family,
        answer_type=ANSWER_TYPE[spec.family],
        question=render_question(spec),
        spec=spec,
        reference=_jsonable(c.answer),
        traps=c.traps,
        misread_answers={k: _jsonable(v) for k, v in c.misread_answers.items()},
        image=image_rel,
        image_sha256=r.png_sha256,
        difficulty=r.scene.difficulty.model_dump() if r.scene.difficulty else {},
        pair=pair,
        match=MatchInfo(**c.match) if c.match else None,
        derivation={
            "solver_a": "networkx/scene",
            "solver_b": "warshall/svg-reconstruction",
            "solver_b_answer": _jsonable(ver["solver_b"]),
            **(extra_derivation or {}),
        },
        validation={
            "render_issues": r.issues,
            **{k: v for k, v in ver.items() if k != "solver_b"},
            "status": "accepted" if (ver["status"] == "accepted" and not r.issues) else "quarantined",
        },
    )


def load_config(path: Path) -> dict[str, Any]:
    with open(path, "rb") as f:
        return tomllib.load(f)


class DatasetWriter:
    def __init__(self, out: Path):
        self.out = out
        for d in ("public/images", "private/scenes", "private/svg"):
            (out / d).mkdir(parents=True, exist_ok=True)
        self.records: list[TaskRecord] = []
        self.scenes: dict[str, RenderedScene] = {}

    def add_scene(self, r: RenderedScene) -> str:
        rel = f"images/{r.png_sha256[:16]}.png"
        if r.scene.scene_id not in self.scenes:
            self.scenes[r.scene.scene_id] = r
            (self.out / "public" / rel).write_bytes(r.png)
            (self.out / "private/scenes" / f"{r.scene.scene_id}.json").write_text(
                r.scene.model_dump_json(indent=1) + "\n"
            )
            (self.out / "private/svg" / f"{r.scene.scene_id}.svg").write_text(r.svg)
        return rel

    def finish(self, manifest_extra: dict[str, Any], report: dict[str, Any]) -> dict[str, Any]:
        self.records.sort(key=lambda t: t.task_id)
        ids = [t.task_id for t in self.records]
        if len(ids) != len(set(ids)):
            raise RuntimeError("duplicate task ids")
        accepted = [t for t in self.records if t.validation["status"] == "accepted"]
        priv = "".join(t.model_dump_json() + "\n" for t in self.records)
        pub = "".join(
            PublicTask(
                task_id=t.task_id,
                image=t.image,
                question=t.question,
                answer_format=ANSWER_FORMAT[t.answer_type],
            ).model_dump_json()
            + "\n"
            for t in accepted
        )
        (self.out / "private/tasks.jsonl").write_text(priv)
        (self.out / "public/tasks.jsonl").write_text(pub)
        manifest = {
            "schema_version": SCHEMA_VERSION,
            "generator_version": GENERATOR_VERSION,
            "git_sha": git_sha(),
            "python": platform.python_version(),
            **manifest_extra,
            "counts": {
                "scenes": len(self.scenes),
                "tasks_total": len(self.records),
                "tasks_accepted": len(accepted),
                "tasks_quarantined": len(self.records) - len(accepted),
                "by_family": dict(sorted(Counter(t.family.value for t in accepted).items())),
                "by_level": dict(sorted(Counter(str(t.level) for t in accepted).items())),
                "with_traps": sum(1 for t in accepted if t.traps),
                "matched_groups": dict(
                    sorted(
                        Counter(
                            t.match.operator for t in accepted if t.match and t.match.role == "trap"
                        ).items()
                    )
                ),
                "pairs": len({t.pair.pair_id for t in accepted if t.pair}),
            },
            "hashes": {
                "public_tasks": sha256(pub.encode()),
                "private_tasks": sha256(priv.encode()),
                "images": sha256("".join(sorted(r.png_sha256 for r in self.scenes.values())).encode()),
                "scenes": sha256("".join(sorted(self.scenes)).encode()),
            },
        }
        (self.out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        (self.out / "validation_report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
        return manifest


def build_dataset(cfg: dict[str, Any], out: Path, progress=None) -> dict[str, Any]:
    # opt-in Directional Shortcut Challenge (ADR-010); frozen configs have no such section
    if "challenge" in cfg:
        return build_challenge(cfg, out, progress)
    t0 = time.perf_counter()
    ds = cfg["dataset"]
    split = ds.get("split", "dev")
    master = int(ds["master_seed"])
    families = [Family(f) for f in cfg["tasks"]["families"]]
    per_scene = int(cfg["tasks"].get("per_scene", 3))
    w = DatasetWriter(out)
    balancer = Balancer()
    rejections: Counter[str] = Counter()
    rejected_scenes: list[dict[str, Any]] = []
    quarantined: list[dict[str, Any]] = []
    for lv in cfg["levels"]:
        level, n_scenes = int(lv["level"]), int(lv["scenes"])
        made, attempt = 0, 0
        max_attempts = n_scenes * 20
        while made < n_scenes and attempt < max_attempts:
            seed = derive_seed(master, split, level, attempt)
            attempt += 1
            try:
                scene = generate_scene(seed, level)
                r = render_and_validate(scene)
            except (GenerationError, RenderError) as e:
                rejections[type(e).__name__ + ": " + str(e).split(":")[0][:40]] += 1
                continue
            if r.issues:
                rejections["render_validation"] += 1
                rejected_scenes.append({"seed": seed, "level": level, "issues": r.issues})
                continue
            chosen = select_tasks(
                scene,
                families,
                per_scene,
                balancer,
                matched_slot=bool(cfg["tasks"].get("matched_slot", False)),
            )
            if not chosen:
                rejections["no_valid_questions"] += 1
                continue
            rel = w.add_scene(r)
            for c in chosen:
                rec = make_record(r, c, split, rel)
                w.records.append(rec)
                if rec.validation["status"] != "accepted":
                    quarantined.append({"task_id": rec.task_id, "validation": rec.validation})
            made += 1
            if progress:
                progress(level, made, n_scenes)
        if made < n_scenes:
            rejections[f"level_{level}_shortfall"] += n_scenes - made
    gen_s = time.perf_counter() - t0
    if cfg.get("counterfactual", {}).get("enabled"):
        from visuforge.counterfactual import add_pairs

        add_pairs(w, cfg["counterfactual"], split, rejections, quarantined)
    report = {
        "scene_rejections": dict(sorted(rejections.items())),
        "rejected_scene_examples": rejected_scenes[:50],
        "quarantined_tasks": quarantined,
        "solver_agreement": {
            "checked": len(w.records),
            "agree": sum(1 for t in w.records if t.validation.get("agree")),
        },
    }
    manifest = w.finish(
        {
            "split": split,
            "master_seed": master,
            "config": cfg,
            "config_sha256": sha256(json.dumps(cfg, sort_keys=True).encode()),
            "scene_rejections": dict(sorted(rejections.items())),
            "seed_derivation": "derive_seed(master_seed, split, level, attempt) = sha256 -> 63-bit int",
        },
        report,
    )
    # timing is non-deterministic, so it lives outside the hashed manifest
    stats = {
        "generation_and_validation_s": round(gen_s, 3),
        "total_s": round(time.perf_counter() - t0, 3),
        "scenes": manifest["counts"]["scenes"],
        "tasks": manifest["counts"]["tasks_total"],
    }
    (out / "run_stats.json").write_text(json.dumps(stats, indent=2) + "\n")
    return manifest


# --------------------------------------------------------------------------- Directional Shortcut Challenge (ADR-010)
def build_challenge(cfg: dict[str, Any], out: Path, progress=None) -> dict[str, Any]:
    """Build the supplementary Directional Shortcut Challenge set (docs/challenge-direction.md).

    Main scenes come from ``[challenge] main_plans``; reverse-arrow sensitivity pairs and re-orientation invariance
    pairs from ``[[challenge.sensitivity]]`` / ``[[challenge.invariance]]``. Same writer, validators, Solver B check
    and manifest as the benchmark."""
    from visuforge.counterfactual import add_challenge_pairs
    from visuforge.generate import generate_challenge_scene
    from visuforge.tasks import ChallengeBalance, select_challenge_tasks

    t0 = time.perf_counter()
    ds = cfg["dataset"]
    split = ds.get("split", "challenge")
    master = int(ds["master_seed"])
    ch = cfg["challenge"]
    max_cross = int(ch.get("max_crossings", 0))
    w = DatasetWriter(out)
    bal = ChallengeBalance()
    rejections: Counter[str] = Counter()
    rejected_scenes: list[dict[str, Any]] = []
    quarantined: list[dict[str, Any]] = []
    plans = list(ch.get("main_plans", []))
    for i, plan in enumerate(plans):
        made = False
        for attempt in range(int(ch.get("max_attempts", 40))):
            seed = derive_seed(master, split, "challenge-main", i, attempt)
            try:
                scene = generate_challenge_scene(seed, plan, max_crossings=max_cross)
                r = render_and_validate(scene)
            except (GenerationError, RenderError) as e:
                rejections[type(e).__name__ + ": " + str(e).split(":")[0][:40]] += 1
                continue
            if r.issues:
                rejections["render_validation"] += 1
                rejected_scenes.append({"seed": seed, "plan": plan, "issues": r.issues})
                continue
            chosen = select_challenge_tasks(scene, bal)
            if not chosen:
                rejections["no_reverse_pair_in_some_band"] += 1
                continue
            rel = w.add_scene(r)
            for c, meta in chosen:
                rec = make_record(r, c, split, rel, extra_derivation={"challenge": {"plan": plan, **meta}})
                w.records.append(rec)
                if rec.validation["status"] != "accepted":
                    quarantined.append({"task_id": rec.task_id, "validation": rec.validation})
            made = True
            if progress:
                progress(2, i + 1, len(plans))
            break
        if not made:
            rejections[f"main_plan_{i}_shortfall"] += 1
    add_challenge_pairs(w, ch, master, split, rejections, quarantined)
    report = {
        "scene_rejections": dict(sorted(rejections.items())),
        "rejected_scene_examples": rejected_scenes[:50],
        "quarantined_tasks": quarantined,
        "solver_agreement": {
            "checked": len(w.records),
            "agree": sum(1 for t in w.records if t.validation.get("agree")),
        },
    }
    manifest = w.finish(
        {
            "split": split,
            "master_seed": master,
            "config": cfg,
            "config_sha256": sha256(json.dumps(cfg, sort_keys=True).encode()),
            "scene_rejections": dict(sorted(rejections.items())),
            "seed_derivation": "derive_seed(master_seed, split, 'challenge-main'|'challenge-sens'|'challenge-inv', "
            "index, attempt) = sha256 -> 63-bit int",
            "challenge": {
                "name": "VisuForge Directional Shortcut Challenge",
                "version": str(ch.get("version", "1")),
                "question_template": "c1",
                "role": "audit-driven supplementary (methodology 11b.3 item 5); never pooled with the benchmark",
            },
        },
        report,
    )
    stats = {
        "total_s": round(time.perf_counter() - t0, 3),
        "scenes": manifest["counts"]["scenes"],
        "tasks": manifest["counts"]["tasks_total"],
    }
    (out / "run_stats.json").write_text(json.dumps(stats, indent=2) + "\n")
    return manifest
