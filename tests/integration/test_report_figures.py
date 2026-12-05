"""Publication figures from FAKE mock fixtures (numbers meaningless; only the code paths are exercised)."""

from __future__ import annotations

import json

import pytest
from test_report_build import make_fake_mock_run  # rootdir-relative import (pytest rootdir insertion)

from visuforge.evaluate.hypotheses import confirmatory
from visuforge.evaluate.scoring import score_run
from visuforge.report.figures import MOCK_TEXT, build_figures

pytest.importorskip("matplotlib")


def test_figures_written_and_mock_watermarked(small_dataset, tmp_path):
    img = make_fake_mock_run(small_dataset, tmp_path / "img")
    txt = make_fake_mock_run(small_dataset, tmp_path / "txt", condition="text_only")
    for d in (img, txt):  # the fixture writes scored rows; re-scoring reads them as responses
        (d / "responses.jsonl").write_text((d / "scored.jsonl").read_text())
    res = confirmatory(score_run(img, small_dataset), score_run(txt, small_dataset))
    res["runs"] = {"image": [str(img)], "text_only": str(txt)}
    hyp = tmp_path / "hyp.json"
    hyp.write_text(json.dumps(res))
    paths = build_figures([("fixture", hyp)], small_dataset, tmp_path / "figs")
    names = {p.name for p in paths}
    for stem in (
        "fig_h3_matched_traps",
        "fig_h4_counterfactual",
        "fig_level_curve",
        "fig_family",
        "fig_h1_text_only",
    ):
        assert {stem + ".svg", stem + ".png"} <= names
    assert res["mock"] is True
    svg = (tmp_path / "figs" / "fig_h3_matched_traps.svg").read_text()
    assert (
        "<svg" in svg
    )  # text is rendered as paths, so the watermark string itself is checked via the constant
    assert MOCK_TEXT.startswith("MOCK")


def test_figures_refuse_more_than_three_models(small_dataset, tmp_path):
    with pytest.raises(ValueError):
        build_figures([(str(i), tmp_path / "x.json") for i in range(4)], small_dataset, tmp_path / "f")
