#!/usr/bin/env python3
"""Assemble a self-contained blind human-audit packet (images + sheet + instructions).

Runs make_audit_sheet.py's deterministic sampler, then copies each sampled PNG to
<packet>/images/<audit_id>.png (names carry no answer information) and rewrites the sheet to point there.
The answer key stays in evidence/AUDITOR_DO_NOT_OPEN/ and is NOT copied into the packet.

Usage (packet v1, superseded; kept for history):
  uv run python scripts/make_audit_packet.py outputs/benchmark --packet evidence/human_audit_packet --force

Packet v2 (current; see docs/human-audit.md):
  uv run python scripts/make_audit_packet.py outputs/benchmark --scan-exposed evidence/human_audit_v2_exclusions.txt
  uv run python scripts/make_audit_packet.py outputs/benchmark --packet evidence/human_audit_packet_v2 \\
      --key evidence/AUDITOR_DO_NOT_OPEN/human_audit_key_v2.csv --seed 20261204 --instructions v2 \\
      --exclude-from evidence/human_audit_v2_exclusions.txt --zip evidence/human_audit_packet_v2.zip

--scan-exposed OUT lists every benchmark scene whose image, ids or question text appear in material that would be
published (tracked and untracked-but-not-ignored files of the repository, minus the answer-key directory, the audit
packets themselves and the exclusion list), plus the scene a dashboard built on the benchmark shows as its "trap
task, up close" specimen, plus the counterfactual-pair partners of all of those. Files that enumerate most of the
benchmark (bulk files) cannot be excluded scene by scene; they are named in the header of OUT.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

INSTRUCTIONS = """# VisuForge blind audit — instructions for reviewers

Thank you for helping. You will answer {n} questions about synthetic process-flow diagrams, using ONLY the image.

1. Work alone. Do not discuss items with other reviewers until everyone has submitted.
2. Open `images/<audit_id>.png` for each row of `audit_sheet.csv` (rows are in random order).
3. Read the legend at the bottom of each image. The rules are:
   - Solid lines are pipes; the arrowhead shows the only direction material can flow.
   - A filled dot joins pipes. Pipes that cross WITHOUT a dot are NOT connected.
   - A closed valve (solid bow-tie) or a stopped pump (circle with an X) blocks flow; open valves (outlined bow-tie),
     running pumps (circle with a triangle), tanks and dots let flow pass.
   - Dashed lines are signal lines, not pipes.
4. Write your answer in `auditor_answer` using the requested format (yes/no, an integer, a label such as XV-123,
   or a comma-separated list of labels, or `none`).
5. Rate `confidence_1to3` (1 = guessing, 3 = certain). Use `notes` for anything ambiguous or unreadable in the
   image — these notes are the most valuable part of the audit.
6. Record the minutes you spent in total at the top of your email; do not use any AI tool or software help.
7. Return the file renamed `audit_sheet_<your-initials>.csv`.

You will not be shown the reference answers until all reviewers have submitted.
"""

INSTRUCTIONS_V2 = """# VisuForge blind audit, packet v2 — instructions for reviewers

Thank you for helping. You will answer {n} questions about synthetic process-flow diagrams, using ONLY the
images in this packet. The packet holds three things: this file, `audit_sheet.csv` and the folder `images/`.
It contains no answers.

## Before you start: keep the audit blind

The diagrams are produced by public code, and some project material shows answers. Until you have returned your
sheet, do NOT:

- open the VisuForge repository, its website or code-hosting page, its `examples/`, `docs/`, figures, paper,
  slides or dashboard;
- run any VisuForge code, or any program that analyses the images;
- use an AI assistant or chatbot in any way, or ask another person.

An ordinary image viewer with zoom is fine. If you have already seen VisuForge material, say so in your email
(what, roughly); your answers are still useful and will be reported separately.

## How to answer

1. Work alone. Do not discuss items with other reviewers until everyone has submitted.
2. For each row of `audit_sheet.csv` (rows are in random order), open the image named in the `image` column,
   e.g. `images/A01.png`, and read the `question` and `answer_format`.
3. Each image has a legend at the bottom. These are the rules, word for word the same text an AI model
   receives with every question:

{rules}

4. Write your answer in `auditor_answer` in the requested format: `yes`/`no`, an integer, one label such as
   `XV-123`, a comma-separated list of labels such as `TK-101, TK-202`, or `none` for an empty list.
5. Rate `confidence_1to3` (1 = guessing, 2 = fairly sure, 3 = certain). Use `notes` for anything ambiguous or hard
   to read in the image or the question. These notes are the most valuable part of the audit.
6. Do not change the `audit_id`, `image`, `question` or `answer_format` columns, and do not add, remove or
   reorder rows.

## Time

Expect roughly 1 to 2 hours for all {n} items (a planning estimate, not a measurement: about 1.5 to 3 minutes per
item; the larger diagrams take longer). You may split the work into several sessions. Keep a note of the total
minutes you spent.

## Returning the sheet

1. Save the sheet as CSV (UTF-8). If you edit it in a spreadsheet program, use "Save as CSV", not .xlsx.
2. Rename it `audit_sheet_v2_<your-initials>.csv` (for example `audit_sheet_v2_AB.csv`).
3. Reply to the email that brought you this packet, attach the file, and write in the email body:
   - the total minutes you spent;
   - whether you have worked with P&IDs or process-flow diagrams before (yes/no);
   - whether you had seen any VisuForge material before or during the audit (yes/no; if yes, what).
   Your name is not needed in the sheet.

You will not be shown the reference answers until all reviewers have submitted.
"""

ID_RE = re.compile(r"(?:sc|t|pr|mg)_[0-9a-f]{12}|[0-9a-f]{64}|[0-9a-f]{16}")


def _load_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


def _candidate_files(repo: Path, skip: list[str]) -> list[str]:
    """Tracked files plus untracked, non-ignored files: everything a snapshot of the next commit could contain."""
    out = subprocess.run(
        ["git", "-C", str(repo), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        check=True,
        capture_output=True,
    ).stdout.decode()
    files = sorted({f for f in out.split("\0") if f})
    return [f for f in files if (repo / f).is_file() and not any(f == s or f.startswith(s) for s in skip)]


def dashboard_specimen(records: list[dict]) -> tuple[str, str] | None:
    """(scene_id, group_id) of the trap the dashboard shows as "A trap task, up close" when built on this dataset.

    Mirrors report/builder.py _matched_groups (complete groups, sorted by (operator, group_id)) and app.js
    specimen() (MG[0].trap).
    """
    by_gid: dict[str, dict[str, list[dict]]] = {}
    for r in records:
        m = r.get("match") or {}
        if m.get("group_id"):
            by_gid.setdefault(m["group_id"], {}).setdefault(m.get("role", "?"), []).append(r)
    groups = []
    for gid, roles in by_gid.items():
        if roles.get("trap") and roles.get("control"):
            trap = sorted(roles["trap"], key=lambda r: r["task_id"])[0]
            groups.append((str(trap["match"].get("operator")), gid, trap["scene_id"]))
    if not groups:
        return None
    _, gid, sid = sorted(groups)[0]
    return sid, gid


def scan_exposed(dataset: Path, repo: Path, skip: list[str], bulk_fraction: float = 0.5) -> tuple[dict, list]:
    """scene_id -> sorted sources, and the bulk files (path, n_scenes) that were not used for exclusion."""
    records = _load_jsonl(dataset / "private" / "tasks.jsonl")
    pub = {t["task_id"]: t for t in _load_jsonl(dataset / "public" / "tasks.jsonl")}
    token_scenes: dict[str, set[str]] = {}
    question_scenes: dict[str, set[str]] = {}
    pair_scenes: dict[str, set[str]] = {}
    for r in records:
        sid = r["scene_id"]
        pair_id = (r.get("pair") or {}).get("pair_id")
        group_id = (r.get("match") or {}).get("group_id")
        for tok in (sid, r["task_id"], Path(r["image"]).stem, r.get("image_sha256"), pair_id, group_id):
            if tok:
                token_scenes.setdefault(tok, set()).add(sid)
        if pair_id:
            pair_scenes.setdefault(pair_id, set()).add(sid)
        q = (pub.get(r["task_id"]) or {}).get("question")
        if q:
            question_scenes.setdefault(q, set()).add(sid)
    unique_questions = {q: next(iter(s)) for q, s in question_scenes.items() if len(s) == 1}
    png_scene: dict[str, str] = {}
    for r in records:
        p = dataset / "public" / r["image"]
        png_scene.setdefault(hashlib.sha256(p.read_bytes()).hexdigest(), r["scene_id"])
    n_scenes = len({r["scene_id"] for r in records})

    exposed: dict[str, set[str]] = {}
    bulk: list[tuple[str, int]] = []
    for rel in _candidate_files(repo, skip):
        data = (repo / rel).read_bytes()
        hits: set[str] = set()
        if rel.lower().endswith(".png"):
            sid = png_scene.get(hashlib.sha256(data).hexdigest())
            if sid:
                hits.add(sid)
        else:
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                continue
            for tok in set(ID_RE.findall(text)):
                hits |= token_scenes.get(tok, set())
            for q, sid in unique_questions.items():
                if q in text:
                    hits.add(sid)
        if len(hits) >= bulk_fraction * n_scenes:
            bulk.append((rel, len(hits)))
            continue
        for sid in hits:
            exposed.setdefault(sid, set()).add(rel)
    spec = dashboard_specimen(records)
    if spec:
        exposed.setdefault(spec[0], set()).add(f"dashboard specimen on a benchmark build ({spec[1]} trap)")
    scene_pairs: dict[str, set[str]] = {}
    for pair_id, sids in pair_scenes.items():
        for sid in sids:
            scene_pairs.setdefault(sid, set()).add(pair_id)
    for sid in sorted(exposed):
        for pair_id in sorted(scene_pairs.get(sid, ())):
            for partner in sorted(pair_scenes[pair_id] - {sid}):
                exposed.setdefault(partner, set()).add(f"pair partner of {sid} ({pair_id})")
    return {k: sorted(v) for k, v in sorted(exposed.items())}, sorted(bulk)


def write_exclusions(out: Path, dataset: Path, exposed: dict, bulk: list, skip: list[str]) -> None:
    manifest = json.loads((dataset / "manifest.json").read_text())
    pub_hash = (manifest.get("hashes") or {}).get("public_tasks", "?")
    lines = [
        "# Scenes excluded from the human-audit packet v2: image, ids or question text appear in material that",
        "# would be published, or the scene is the benchmark dashboard specimen, or a counterfactual partner of one.",
        "# Written by: uv run python scripts/make_audit_packet.py outputs/benchmark --scan-exposed <this file>",
        f"# Dataset: {dataset.name}, public_tasks {pub_hash[:16]}. Scanned: tracked + untracked non-ignored files,",
        f"# skipping {', '.join(skip)}.",
        "# Bulk files (enumerate most of the benchmark; cannot be excluded scene by scene; linking their task ids to",
        "# an image or question needs the regenerated dataset, i.e. running the code):",
    ]
    lines += [f"#   {rel}: {n} scenes" for rel, n in bulk] or ["#   none"]
    lines.append(f"# {len(exposed)} scenes. Format: scene_id<TAB>sources")
    lines += [f"{sid}\t{'; '.join(src)}" for sid, src in exposed.items()]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n")


def write_zip(packet: Path, zip_path: Path) -> int:
    """Deterministic zip of INSTRUCTIONS.md, audit_sheet.csv and images/*.png, under one top-level folder."""
    members = [packet / "INSTRUCTIONS.md", packet / "audit_sheet.csv"] + sorted(
        (packet / "images").glob("*.png")
    )
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in members:
            info = zipfile.ZipInfo(
                f"{packet.name}/{p.relative_to(packet).as_posix()}", date_time=(1980, 1, 1, 0, 0, 0)
            )
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, p.read_bytes())
    return len(members)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset", type=Path)
    ap.add_argument("--packet", type=Path, default=Path("evidence/human_audit_packet"))
    ap.add_argument("--key", type=Path, default=Path("evidence/AUDITOR_DO_NOT_OPEN/human_audit_key.csv"))
    ap.add_argument("--per-level", type=int, default=8)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--exclude-from", type=Path, help="exclusion list (passed to make_audit_sheet.py)")
    ap.add_argument("--instructions", choices=["v1", "v2"], default="v1")
    ap.add_argument("--zip", type=Path, help="also write a deterministic zip of the packet here")
    ap.add_argument("--force", action="store_true", help="overwrite an existing answer key")
    ap.add_argument("--scan-exposed", type=Path, help="write the exposed-scene list here and exit")
    a = ap.parse_args()

    if a.scan_exposed:
        repo = Path(__file__).resolve().parents[1]
        skip = [
            "evidence/AUDITOR_DO_NOT_OPEN/",
            "evidence/human_audit_packet/",
            "evidence/human_audit_packet_v2/",
            "evidence/human_audit_packet_v2.zip",
            "evidence/human_audit_v2_exclusions.txt",
            "outputs/",
        ]
        extra = []  # a list written elsewhere inside the repo must not feed back into the scan either
        try:
            extra.append(a.scan_exposed.resolve().relative_to(repo).as_posix())
        except ValueError:
            pass
        exposed, bulk = scan_exposed(a.dataset, repo, skip + extra)
        write_exclusions(a.scan_exposed, a.dataset, exposed, bulk, skip)
        print(
            f"exposed scenes: {len(exposed)} -> {a.scan_exposed}; bulk files not used: {[b[0] for b in bulk]}"
        )
        return

    if a.key.exists() and not a.force:
        raise SystemExit(
            f"{a.key} exists; pass --force to overwrite it (check you are not replacing another key)"
        )
    tmp = a.packet / "_raw_sheet.csv"
    a.packet.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        str(Path(__file__).with_name("make_audit_sheet.py")),
        str(a.dataset),
        "--sheet",
        str(tmp),
        "--key",
        str(a.key),
        "--per-level",
        str(a.per_level),
        "--seed",
        str(a.seed),
    ]
    if a.exclude_from:
        cmd += ["--exclude-from", str(a.exclude_from)]
    subprocess.run(cmd, check=True)
    img_dir = a.packet / "images"
    if img_dir.exists():
        shutil.rmtree(img_dir)
    img_dir.mkdir()
    rows = list(csv.DictReader(tmp.open()))
    for r in rows:
        src = Path(r["image"])
        if not src.exists():
            src = a.dataset / "public" / Path(r["image"]).name if not src.is_absolute() else src
            if not src.exists():
                src = a.dataset / "public" / "images" / Path(r["image"]).name
        shutil.copyfile(src, img_dir / f"{r['audit_id']}.png")
        r["image"] = f"images/{r['audit_id']}.png"
    with (a.packet / "audit_sheet.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    tmp.unlink()
    if a.instructions == "v2":
        from visuforge.evaluate.prompt import SYSTEM  # the exact rules text a model receives

        rules = "\n".join(f"   > {line}" if line else "   >" for line in SYSTEM.splitlines())
        text = INSTRUCTIONS_V2.format(n=len(rows), rules=rules)
    else:
        text = INSTRUCTIONS.format(n=len(rows))
    (a.packet / "INSTRUCTIONS.md").write_text(text)
    print(f"packet: {a.packet} ({len(rows)} items); key: {a.key} (keep away from reviewers)")
    if a.zip:
        n = write_zip(a.packet, a.zip)
        print(f"zip: {a.zip} ({n} files: instructions, sheet, images)")


if __name__ == "__main__":
    main()
