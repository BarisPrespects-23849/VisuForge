"""Score collected responses against private references (the only module that reads private/)."""

from __future__ import annotations

import json
import warnings
from pathlib import Path
from typing import Any

from visuforge.dataset import TaskRecord
from visuforge.evaluate.parse import canonical_reference, is_correct, jaccard, predicted_labels


def load_private(dataset: Path) -> dict[str, TaskRecord]:
    recs = {}
    for line in (dataset / "private/tasks.jsonl").read_text().splitlines():
        if line.strip():
            r = TaskRecord.model_validate_json(line)
            recs[r.task_id] = r
    return recs


def scene_labels(dataset: Path, scene_id: str, _cache: dict[str, set[str]] | None = None) -> set[str]:
    if _cache is not None and scene_id in _cache:
        return _cache[scene_id]
    d = json.loads((dataset / "private/scenes" / f"{scene_id}.json").read_text())
    labs = {n["label"] for n in d.get("nodes", []) if n.get("label")}
    labs |= {x["label"] for x in d.get("distractors", []) if x.get("label")}
    if _cache is not None:
        _cache[scene_id] = labs
    return labs


def latest_responses(run_dir: Path) -> dict[str, dict[str, Any]]:
    """Last row per task_id from the append-only responses.jsonl.

    A torn final line (no trailing newline and not valid JSON: the writer was killed mid-append) is skipped with a
    warning; that task scores from its earlier rows or as ``missing``. Any other unparseable line raises.
    """
    text = (run_dir / "responses.jsonl").read_text()
    lines = text.splitlines()
    out: dict[str, dict[str, Any]] = {}
    for i, line in enumerate(lines):
        if line.strip():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                if i == len(lines) - 1 and not text.endswith("\n"):
                    warnings.warn(f"{run_dir}/responses.jsonl: skipped torn final line", stacklevel=2)
                    break
                raise
            out[r["task_id"]] = r
    return out


def score_run(run_dir: Path, dataset: Path) -> list[dict[str, Any]]:
    """Write <run_dir>/scored.jsonl (one row per planned task, sorted by task_id) and return the rows.

    Planned tasks with no response get status ``missing`` and count as wrong.
    """
    manifest = json.loads((run_dir / "run_manifest.json").read_text())
    resp = latest_responses(run_dir)
    priv = load_private(dataset)
    planned = sorted(set(manifest.get("task_ids") or resp))
    labels_cache: dict[str, set[str]] = {}
    rows = []
    for tid in planned:
        rec = priv.get(tid)
        if rec is None:
            raise ValueError(f"task {tid} not found in {dataset}/private/tasks.jsonl (wrong dataset?)")
        atype = rec.answer_type.value
        r = resp.get(tid) or {
            "task_id": tid,
            "status": "missing",
            "parsed": None,
            "provider": manifest.get("provider"),
            "model": manifest.get("model"),
            "condition": manifest.get("condition"),
            "mock": manifest.get("mock", False),
        }
        ref = canonical_reference(rec.reference, atype)
        ok = r["status"] == "ok"
        parsed = r.get("parsed")
        row = dict(r)
        row.update(
            {
                "correct": bool(ok and is_correct(parsed, rec.reference, atype, rec.accepted)),
                "reference": ref,
                "family": rec.family.value,
                "level": rec.level,
                "traps": list(rec.traps),
                "pair": rec.pair.model_dump() if rec.pair else None,
                "match": rec.match.model_dump() if rec.match else None,
                "answer_type": atype,
                "scene_id": rec.scene_id,
                "hallucinated_labels": None,
                "jaccard": None,
                "mock": bool(r.get("mock", manifest.get("mock", False))),
            }
        )
        if ok and atype in ("label", "label_set", "label_seq"):
            known = scene_labels(dataset, rec.scene_id, labels_cache)
            row["hallucinated_labels"] = sorted({x for x in predicted_labels(parsed) if x not in known})
        if ok and atype == "label_set":
            row["jaccard"] = jaccard(predicted_labels(parsed), ref)
        rows.append(row)
    with open(run_dir / "scored.jsonl", "w") as f:
        for row in rows:
            f.write(json.dumps(row, sort_keys=True) + "\n")
    return rows


def load_scored(run_dir: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in (run_dir / "scored.jsonl").read_text().splitlines() if x.strip()]
