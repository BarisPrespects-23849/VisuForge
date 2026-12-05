"""Overview research story inputs: verification numbers copied from evidence files and the limitations index.

The evidence files written here are FAKE, test-only fixtures; the assertions check that numbers are copied verbatim
and that absent or malformed files give ``None`` instead of a number.
"""

from __future__ import annotations

import json
from pathlib import Path

from visuforge.report import build_report, load_data_js
from visuforge.report.builder import _evidence, _verification
from visuforge.report.extras import ANALYSIS_CUTOFF, CHALLENGE_PENDING, limitations_section

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "visuforge" / "report" / "static"


def _fake_evidence(d: Path) -> Path:
    d.mkdir(parents=True)
    (d / "rust_verify_summary.json").write_text(
        json.dumps({"agree": 7, "tasks": 9, "disagree": 2, "undefined": 0, "errors": 0})
    )
    (d / "challenge_direction").mkdir()
    (d / "challenge_direction" / "rust_verify.json").write_text(json.dumps({"agree": 3, "tasks": 3}))
    (d / "fault_matrix.json").write_text(json.dumps({"faults_total": 5, "faults_detected": 4}))
    (d / "docker").mkdir()
    (d / "docker" / "cross_platform_hashes.txt").write_text(
        "# header\ncontainer   [Linux 1.0 aarch64] images=a\nresult      MATCH (all four hashes)\n"
        "container   [Linux 1.0 x86_64] images=b\nresult      MISMATCH images\n"
    )
    return d


def test_verification_copies_evidence_numbers(tmp_path):
    v = _verification(_evidence(_fake_evidence(tmp_path / "ev")))
    assert v["rust"] == {
        "source": "rust_verify_summary.json",
        "agree": 7,
        "tasks": 9,
        "disagree": 2,
        "undefined": 0,
        "errors": 0,
        "scenes": None,
    }
    assert v["rust_challenge"]["agree"] == 3 and v["rust_challenge"]["tasks"] == 3
    assert v["faults"] == {"source": "fault_matrix.json", "detected": 4, "total": 5}
    xp = v["cross_platform"]
    assert xp["checks"] == 2 and xp["match"] == 1  # a MISMATCH line is not a match
    assert xp["platforms"] == ["Linux 1.0 aarch64", "Linux 1.0 x86_64"]


def test_verification_absent_or_malformed_is_none(tmp_path):
    assert _verification([]) == {"rust": None, "rust_challenge": None, "faults": None, "cross_platform": None}
    d = tmp_path / "ev"
    d.mkdir()
    (d / "rust_verify_summary.json").write_text(json.dumps({"agree": "498"}))  # not an int: never shown
    assert _verification(_evidence(d))["rust"] is None


def test_limitations_index(tmp_path):
    md = tmp_path / "limitations.md"
    md.write_text(
        "# Limitations\n\n## Findings\n\n### Benchmark validity\n\n| ID | Finding | Status |\n|---|---|---|\n"
        "| C1 | **Layout prior.** 97% of pipes. | **mitigated by §11b.3** (narrowed) |\n"
        "| m3 | PNG check misses chunks. More text. | **open** |\n\n### Other\n\n- a bullet, not a table\n"
    )
    li = limitations_section(md)
    assert li["source"] == "limitations.md"
    (sec,) = li["sections"]
    assert sec["title"] == "Benchmark validity"
    assert sec["items"] == [
        {"id": "C1", "title": "Layout prior", "status": "mitigated by §11b.3"},
        {"id": "m3", "title": "PNG check misses chunks", "status": "open"},
    ]
    assert limitations_section(tmp_path / "missing.md") is None


def test_repo_limitations_parse():
    li = limitations_section(ROOT / "docs" / "limitations.md")
    if li is None:  # docs/ may be absent in a slim checkout
        return
    ids = [x["id"] for s in li["sections"] for x in s["items"]]
    assert ids and len(ids) == len(set(ids))


def test_build_carries_story_inputs(small_dataset, tmp_path):
    ev = _fake_evidence(tmp_path / "ev")
    md = tmp_path / "limitations.md"
    md.write_text("### X\n\n| ID | Finding | Status |\n|---|---|---|\n| R1 | **No lock.** | **deferred** |\n")
    out = tmp_path / "report"
    build_report(small_dataset, [], out, evidence_dir=ev, limitations_file=md)
    data = load_data_js(out / "data.js")
    assert data["verification"]["rust"]["agree"] == 7
    assert data["limitations"]["sections"][0]["items"][0]["id"] == "R1"
    assert data["analysis_cutoff"] == ANALYSIS_CUTOFF and ANALYSIS_CUTOFF in CHALLENGE_PENDING
    assert "storyPanel" in (out / "index.html").read_text()


def test_build_without_story_inputs(small_dataset, tmp_path):
    out = tmp_path / "report"
    build_report(small_dataset, [], out)
    data = load_data_js(out / "data.js")
    assert data["limitations"] is None
    assert data["verification"] == {
        "rust": None,
        "rust_challenge": None,
        "faults": None,
        "cross_platform": None,
    }


def test_story_has_nine_steps_in_order():
    js = (STATIC / "app.js").read_text()
    body = js[js.index("function storyPanel()") : js.index("var CROSS_EV")]
    titles = [
        "Generate the benchmark",
        "Verify every answer independently",
        "counterfactual pairs",
        "Discover a directional layout shortcut",
        "deterministic shortcut baselines",
        "Directional Shortcut Challenge",
        "three evidence tiers",
        "Report model performance",
        "State the limits",
    ]
    pos = [body.index(t) for t in titles]
    assert pos == sorted(pos)
