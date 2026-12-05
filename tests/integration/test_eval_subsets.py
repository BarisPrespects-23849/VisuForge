"""Evaluation subsets are deterministic and never split matched groups or counterfactual pairs."""

from __future__ import annotations

import json

import pytest

from visuforge.evaluate.subsets import SUBSETS, select_task_ids


@pytest.mark.parametrize("subset", SUBSETS)
def test_subsets_keep_groups_whole_and_are_deterministic(small_dataset, subset):
    ids = set(select_task_ids(small_dataset, subset, seed=3))
    assert ids == set(select_task_ids(small_dataset, subset, seed=3))
    recs = [json.loads(x) for x in (small_dataset / "private/tasks.jsonl").read_text().splitlines()]
    groups: dict[str, set[str]] = {}
    for r in recs:
        for key, gid in (("match", "group_id"), ("pair", "pair_id")):
            if r.get(key):
                groups.setdefault(r[key][gid], set()).add(r["task_id"])
    for members in groups.values():
        assert members <= ids or not (members & ids), "a group/pair was split"


def test_tier_a_contains_all_design_units(small_dataset):
    recs = [json.loads(x) for x in (small_dataset / "private/tasks.jsonl").read_text().splitlines()]
    want = {r["task_id"] for r in recs if r.get("match") or r.get("pair")}
    assert set(select_task_ids(small_dataset, "tierA")) == want


def test_tier_a_halves_partition_tier_a_and_tier_ab_is_the_union(small_dataset):
    m = set(select_task_ids(small_dataset, "tierA_matched"))
    p = set(select_task_ids(small_dataset, "tierA_pairs"))
    assert not (m & p) and (m | p) == set(select_task_ids(small_dataset, "tierA"))
    union = set().union(*(select_task_ids(small_dataset, s) for s in ("tierA", "textB", "levels")))
    assert set(select_task_ids(small_dataset, "tierAB")) == union
