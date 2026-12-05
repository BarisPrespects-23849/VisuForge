"""Verified-findings block of the report: read from committed evidence, robust to missing optional inputs."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from visuforge.report.findings import failure_cases, findings_section

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "evidence"
pytestmark = pytest.mark.skipif(
    not (EVIDENCE / "analysis" / "gemini_light.hypotheses.json").exists(), reason="no committed analysis"
)


def _hyp():
    return json.loads((EVIDENCE / "analysis" / "gemini_light.hypotheses.json").read_text())["hypotheses"]


def test_confirmatory_cards_match_evidence(tmp_path):
    f = findings_section(EVIDENCE, tmp_path)
    assert f is not None and not f["mock"]
    cards = {c["id"]: c for c in f["confirmatory"]}
    hs = _hyp()
    assert list(cards) == ["H1", "H2", "H3", "H4"]
    for k, c in cards.items():
        assert c["tier"] == "confirmatory"
        assert c["estimate"] == hs[k]["estimate"]
        assert c["p"] == hs[k]["p"] and c["p_holm"] == hs[k]["p_holm"]
        assert c["supported"] is hs[k]["supported"]
    assert cards["H1"]["n"] == 100 and "45/100" in cards["H1"]["reading"]
    assert "L1 0.98" in cards["H2"]["reading"] and "L5 0.57" in cards["H2"]["reading"]
    assert cards["H3"]["ci95"] and cards["H4"]["ci95"]  # Newcombe CIs from the supplementary file
    assert cards["H3"]["p_holm"] < 0.05


def test_supplementary_exploratory_validation_provenance(tmp_path):
    f = findings_section(EVIDENCE, tmp_path)
    s = f["supplementary"]
    assert (
        s["h3_without_ignore_direction"]["b_control_right_trap_wrong"],
        s["h3_without_ignore_direction"]["n_groups"],
    ) == (8, 26)
    ch = s["challenge"]
    assert (ch["s1"]["correct"], ch["s1"]["n"]) == (29, 36)
    kinds = {r["reader"]: r for r in ch["readers"]}
    assert (
        kinds["per_band_orientation_oracle"]["correct"] == 32
        and kinds["per_band_orientation_oracle"]["kind"] == "oracle"
    )
    assert kinds["per_scene_best_orientation"]["correct"] == 28
    assert kinds["spatial_proximity"]["kind"] == "gated"
    assert s["h4_reference"]["simulated"]
    x = f["exploratory"]
    assert x["plant_bootstrap"]["rows"] and x["h2_singles_only"] and x["count_legend"]
    v = f["validation"]
    assert sum(r["injected"] for r in v["raster"]) == 4912 and sum(r["detected"] for r in v["raster"]) == 4911
    assert v["mutation"]["score_pct"] == 95.0
    p = f["provenance"]
    assert p["analysis_time"] == "2026-12-05T06:32:29Z" and p["git"] == "e0ae1c7"
    assert p["frozen_tag"] == "frozen-eval-2026-12-03" and p["attestation_ots_time"] == "06:31:47Z"
    assert p["attestation_anchor_time"] == "06:40:48Z" and p["attestation_anchor_block"] == 978844
    assert p["attestation_anchor_time"] > p["analysis_time"][11:]
    assert p["r1r4_identical"] == 3 and not p["r1r4_different"]


def test_models_hydrogen_deferred_and_mock_label(tmp_path):
    f = findings_section(EVIDENCE, tmp_path)
    hyd = next(m for m in f["models"] if m["model"] == "gemini-4-hydrogen")
    assert hyd["status"] == "deferred" and "pilot only" in hyd["text"]
    run = tmp_path / "run"
    run.mkdir()
    (run / "run_manifest.json").write_text(json.dumps({"model": "m", "mock": True}))
    (run / "scored.jsonl").write_text(json.dumps({"task_id": "t", "status": "ok"}) + "\n")
    f = findings_section(EVIDENCE, tmp_path / "o", [run])
    m = next(m for m in f["models"] if m["model"] == "m")
    assert m["status"] == "mock"


def test_missing_inputs_give_none_or_empty(tmp_path):
    assert findings_section(None, tmp_path) is None
    assert findings_section(tmp_path, tmp_path) is None
    assert failure_cases(tmp_path, tmp_path) == {
        "available": False,
        "reason": "evidence/analysis/failure_cases.json has not been produced yet",
    }
    # evidence without failure_cases.json: findings still build, failure view says unavailable
    ev = tmp_path / "ev"
    shutil.copytree(EVIDENCE / "analysis", ev / "analysis", ignore=shutil.ignore_patterns("failure_cases*"))
    f = findings_section(ev, tmp_path / "out")
    assert f["failure_cases"]["available"] is False and f["validation"]["raster"] == []


def test_failure_cases_tolerates_missing_fields(tmp_path):
    ev = tmp_path / "ev"
    (ev / "analysis" / "failure_cases").mkdir(parents=True)
    (ev / "analysis" / "failure_cases" / "a.png").write_bytes(b"\x89PNG")
    (ev / "analysis" / "failure_cases.json").write_text(
        json.dumps(
            {
                "examples": [
                    {"task_id": "t1", "image_copy": "analysis/failure_cases/a.png"},
                    {"task_id": "t2", "image": "nowhere/x.png"},
                    {"no_id": 1},
                ],
                "all_errors": [{"task_id": "t3"}],
                "category_counts": "bogus",
            }
        )
    )
    fc = failure_cases(ev, tmp_path / "out")
    assert fc["available"] and fc["category_counts"] == {} and len(fc["examples"]) == 2
    assert (
        fc["examples"][0]["image"] == "failure_cases/a.png"
        and (tmp_path / "out/failure_cases/a.png").exists()
    )
    assert fc["examples"][1]["image"] is None and fc["all_errors"][0]["task_id"] == "t3"
    (ev / "analysis" / "failure_cases.json").write_text("{not json")
    assert failure_cases(ev, tmp_path / "out")["available"] is False
