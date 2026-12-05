"""Human-audit scorer on SIMULATED reviewer sheets (built from the key inside a temp dir; never real returns).

Also checks the audit packets: no answers in the reviewer files, and packet v2 is disjoint from every scene listed in
evidence/human_audit_v2_exclusions.txt (scenes shown in published material). Tests that need a key skip when it is
absent (Docker image, public snapshot); they read the key only to build simulated sheets and to assert.
"""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
KEYDIR = ROOT / "evidence/AUDITOR_DO_NOT_OPEN"
PACKETS = {
    "v1": (KEYDIR / "human_audit_key.csv", ROOT / "evidence/human_audit_packet"),
    "v2": (KEYDIR / "human_audit_key_v2.csv", ROOT / "evidence/human_audit_packet_v2"),
}
V2_PACKET = PACKETS["v2"][1]
V2_ZIP = ROOT / "evidence/human_audit_packet_v2.zip"
EXCLUSIONS = ROOT / "evidence/human_audit_v2_exclusions.txt"


def _need(version: str, key: bool = True) -> tuple[Path, Path]:
    # evidence/ is excluded from the Docker build context (.dockerignore); the key is excluded from the public snapshot.
    k, packet = PACKETS[version]
    if not (packet / "audit_sheet.csv").exists() or (key and not k.exists()):
        pytest.skip(f"audit key or packet {version} not present (Docker image or public snapshot)")
    return k, packet


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fmt(ref: str) -> str:
    v = json.loads(ref)
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, list):
        return ", ".join(v) or "none"
    return str(v)


def _sheet(key_path: Path, sheet_path: Path, path: Path, wrong: set[str]) -> None:
    key = {r["audit_id"]: r for r in csv.DictReader(key_path.open())}
    rows = list(csv.DictReader(sheet_path.open()))
    for r in rows:
        ref = _fmt(key[r["audit_id"]]["reference"])
        r["auditor_answer"] = ("TK-999" if ref == "none" else "garbled?") if r["audit_id"] in wrong else ref
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_scorer_kappa_and_adjudication(tmp_path, version):
    key, packet = _need(version)
    sheet = packet / "audit_sheet.csv"
    _sheet(key, sheet, tmp_path / "audit_sheet_AA.csv", {"A03", "A07"})
    _sheet(key, sheet, tmp_path / "audit_sheet_BB.csv", {"A07", "A11", "A20"})
    out = tmp_path / "res.json"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/score_audit.py"),
            "--key",
            str(key),
            "--out",
            str(out),
            str(tmp_path / "audit_sheet_AA.csv"),
            str(tmp_path / "audit_sheet_BB.csv"),
        ],
        check=True,
        capture_output=True,
    )
    d = json.loads(out.read_text())
    assert d["n_items"] == 40
    assert d["reviewers"]["AA"]["correct"] == 38 and d["reviewers"]["BB"]["correct"] == 37
    # hand computation: po = 37/40, pe = (38*37 + 2*3)/1600 -> kappa = (0.925 - 0.8825) / 0.1175
    assert abs(d["pairwise"][0]["correctness_kappa"] - (0.925 - 0.8825) / 0.1175) < 1e-9
    assert len(d["disagreements_with_reference"]) == 4


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_packet_holds_no_answers(version):
    _, packet = _need(version, key=False)
    sheet = list(csv.DictReader((packet / "audit_sheet.csv").open()))
    assert all(not (r["auditor_answer"] + r["confidence_1to3"] + r["notes"]).strip() for r in sheet)
    assert not any("reference" in k or "task_id" in k or "scene_id" in k for k in sheet[0])
    assert sorted(r["audit_id"] for r in sheet) == [f"A{i:02d}" for i in range(1, 41)]
    assert not [p for p in packet.rglob("*") if "key" in p.name.lower()]


def test_v2_packet_is_only_images_sheet_instructions_and_matches_zip():
    _, packet = _need("v2", key=False)
    files = sorted(p.relative_to(packet).as_posix() for p in packet.rglob("*") if p.is_file())
    assert files == ["INSTRUCTIONS.md", "audit_sheet.csv"] + [f"images/A{i:02d}.png" for i in range(1, 41)]
    text = (packet / "INSTRUCTIONS.md").read_text() + (packet / "audit_sheet.csv").read_text()
    assert not re.findall(r"(?:sc|t|pr|mg)_[0-9a-f]{12}|[0-9a-f]{16}", text)  # no dataset ids or image names
    for token in ("task_id", "scene_id", "AUDITOR_DO_NOT_OPEN", "Reference:"):
        assert token not in text
    assert "do NOT" in text and "audit_sheet_v2_" in text  # blindness rules and return instructions
    with zipfile.ZipFile(V2_ZIP) as z:
        names = sorted(z.namelist())
        assert names == sorted(f"human_audit_packet_v2/{f}" for f in files)
        for f in files:
            assert z.read(f"human_audit_packet_v2/{f}") == (packet / f).read_bytes()


def test_v2_images_not_in_published_examples():
    _, packet = _need("v2", key=False)

    def sha(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()

    v2 = {sha(p) for p in (packet / "images").glob("*.png")}
    assert len(v2) == 40
    assert not v2 & {sha(p) for p in (ROOT / "examples/images").glob("*.png")}


def test_v2_key_disjoint_from_exclusions():
    key, _ = _need("v2")
    excluded = {
        line.split()[0]
        for line in EXCLUSIONS.read_text().splitlines()
        if line.strip() and not line.startswith("#")
    }
    assert excluded  # 23 scenes at the time of writing (docs/human-audit.md)
    rows = list(csv.DictReader(key.open()))
    assert len(rows) == 40 and len({r["scene_id"] for r in rows}) == 40
    assert not {r["scene_id"] for r in rows} & excluded


def _rec(task, scene, image, pair=None, match=None, level=2):
    return {
        "task_id": task,
        "scene_id": scene,
        "image": f"images/{image}.png",
        "pair": pair,
        "match": match,
        "level": level,
        "family": "flow",
        "validation": {"status": "accepted"},
    }


def test_exclusion_resolution_expands_ids_and_pair_partners(tmp_path):
    sheet = _load_script("make_audit_sheet")
    pair = {"pair_id": "pr_000000000001", "kind": "sensitivity", "role": "base"}
    recs = [
        _rec("t_000000000001", "sc_00000000000a", "aaaaaaaaaaaaaaaa", pair=pair),
        _rec("t_000000000002", "sc_00000000000b", "bbbbbbbbbbbbbbbb", pair={**pair, "role": "variant"}),
        _rec("t_000000000003", "sc_00000000000c", "cccccccccccccccc"),
        _rec(
            "t_000000000004",
            "sc_00000000000d",
            "dddddddddddddddd",
            match={"group_id": "mg_000000000001", "role": "trap"},
        ),
        _rec("t_000000000005", "sc_00000000000e", "eeeeeeeeeeeeeeee"),
    ]
    f = tmp_path / "x.txt"
    f.write_text("# comment\nt_000000000001\tsome source\ncccccccccccccccc.png\nmg_000000000001\n\n")
    assert sheet.load_exclusions(f, recs) == {
        "sc_00000000000a",
        "sc_00000000000b",
        "sc_00000000000c",
        "sc_00000000000d",
    }
    f.write_text("sc_ffffffffffff\n")
    with pytest.raises(SystemExit):  # an id that does not resolve is an error, never silently ignored
        sheet.load_exclusions(f, recs)


def test_dashboard_specimen_matches_report_builder():
    packet = _load_script("make_audit_packet")
    from visuforge.report.builder import _matched_groups

    recs = [
        _rec("t_1", "sc_z", "1", match={"group_id": "mg_b", "role": "trap", "operator": "ignore_state"}),
        _rec("t_2", "sc_z", "1", match={"group_id": "mg_b", "role": "control", "operator": "ignore_state"}),
        _rec("t_3", "sc_y", "2", match={"group_id": "mg_a", "role": "trap", "operator": "ignore_state"}),
        _rec("t_4", "sc_y", "2", match={"group_id": "mg_a", "role": "control", "operator": "ignore_state"}),
        _rec("t_5", "sc_x", "3", match={"group_id": "mg_0", "role": "trap", "operator": "proximity"}),
        _rec(
            "t_6", "sc_w", "4", match={"group_id": "mg_c", "role": "trap", "operator": "crossing_as_junction"}
        ),
        _rec(
            "t_7",
            "sc_w",
            "4",
            match={"group_id": "mg_c", "role": "control", "operator": "crossing_as_junction"},
        ),
    ]
    groups, _ = _matched_groups(recs)
    assert packet.dashboard_specimen(recs) == (groups[0]["scene"], groups[0]["group_id"]) == ("sc_w", "mg_c")
