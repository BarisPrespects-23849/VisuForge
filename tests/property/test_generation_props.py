"""Property-based tests over random seeds and levels."""

from __future__ import annotations

import re

import pytest
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st

from visuforge.dataset import render_and_validate
from visuforge.generate import GenerationError, generate_scene
from visuforge.questions import ANSWER_TYPE, Family, canonical
from visuforge.reconstruct import reconstruct_svg
from visuforge.render.primitives import RenderError
from visuforge.solvers import independent
from visuforge.tasks import enumerate_candidates

ALL = list(Family)


def _scene(seed, level):
    try:
        return generate_scene(seed, level)
    except GenerationError:
        return None


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(seed=st.integers(0, 2**62), level=st.integers(1, 5))
def test_render_valid_and_solvers_agree(seed, level):
    scene = _scene(seed, level)
    if scene is None:
        return
    try:
        r = render_and_validate(scene)
    except RenderError:
        return
    if r.issues:
        # the pipeline rejects (and logs) such scenes; the rejection *rate* is bounded by a separate test
        return
    rg = reconstruct_svg(r.svg)
    for c in enumerate_candidates(scene, ALL):
        b = independent.solve(rg, c.spec)
        b = canonical(b, ANSWER_TYPE[c.spec.family]) if b is not None else None
        assert b == c.answer, (c.spec, c.answer, b)


@settings(max_examples=15, deadline=None)
@given(seed=st.integers(0, 2**62), level=st.integers(1, 5))
@example(
    seed=4353020084174877027, level=4
)  # scene the renderer rejects ("no arrow placement"); ~1 in 700 draws
def test_generation_is_deterministic(seed, level):
    a, b = _scene(seed, level), _scene(seed, level)
    if a is None:
        assert b is None
        return
    assert a.model_dump_json() == b.model_dump_json()
    try:
        ra = render_and_validate(a)
    except RenderError as e:  # a rejected scene (the pipeline logs and skips it) must be rejected identically
        with pytest.raises(RenderError, match=f"^{re.escape(str(e))}$"):
            render_and_validate(b)
        return
    rb = render_and_validate(b)
    assert ra.svg == rb.svg
    assert ra.png == rb.png


@settings(max_examples=20, deadline=None)
@given(seed=st.integers(0, 2**62), level=st.integers(1, 5))
def test_scene_invariants(seed, level):
    s = _scene(seed, level)
    if s is None:
        return
    for n in s.nodes:
        if n.type.value == "junction":
            deg = sum(1 for p in s.pipes if n.id in (p.src, p.dst))
            assert 3 <= deg <= 4
        elif n.type.value in ("valve", "pump"):
            assert sum(1 for p in s.pipes if p.dst == n.id) <= 1
            assert sum(1 for p in s.pipes if p.src == n.id) <= 1


def test_render_rejection_rate_is_low():
    """Validator rejections of generated scenes must stay rare (they are logged, not hidden)."""
    made = rejected = 0
    for seed in range(60):
        for level in (1, 3, 5):
            scene = _scene(10_000 + seed, level)
            if scene is None:
                continue
            try:
                r = render_and_validate(scene)
            except RenderError:
                rejected += 1
                continue
            made += 1
            rejected += bool(r.issues)
    assert made > 100
    assert rejected / (made + rejected) < 0.05
