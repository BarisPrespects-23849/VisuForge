#!/usr/bin/env bash
# Build a sanitized, single-commit submission snapshot of this repository OUTSIDE the repo.
#
#   scripts/make_submission_snapshot.sh [DEST] [--force]
#
# DEST defaults to <parent of repo>/VisuForge-submission. The original repository is never modified:
# no history rewrite, no commit, no remote. The snapshot is `git archive HEAD` (tracked files at HEAD only;
# uncommitted changes are NOT included), minus the excluded paths below, with local scratch paths scrubbed
# from docs (each substitution is listed in SNAPSHOT.md), a MANIFEST.sha256 of every file, and a NEW git repo
# with exactly one commit and no remote. Publishing it is a separate, manual step (docs/publication.md).
#
# Env:
#   SCRUB_EVIDENCE=0   leave evidence/ logs byte-identical (default 1 since 2026-12-04, per the participant:
#                      published copies have home-directory paths replaced; originals stay unchanged in the private
#                      repository; every scrubbed file is listed in SNAPSHOT.md)
#   SNAPSHOT_AUTHOR_NAME, SNAPSHOT_AUTHOR_EMAIL   identity for the single commit (default: this repo's
#                      configured identity, else the author of HEAD)
set -euo pipefail

FORCE=0
DEST=""
for a in "$@"; do
  case "$a" in
    --force) FORCE=1 ;;
    -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
    *) DEST="$a" ;;
  esac
done

SRC="$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
DEST="${DEST:-$(dirname "$SRC")/VisuForge-submission}"
SCRUB_EVIDENCE="${SCRUB_EVIDENCE:-1}"

# Paths removed from the archive (relative to repo root).
EXCLUDES=(
  "evidence/AUDITOR_DO_NOT_OPEN"   # blind human-audit answer key: stays only in the private repo
)

die() { echo "ERROR: $*" >&2; exit 1; }

# --- guard rails -------------------------------------------------------------------------------------------
case "$(cd "$(dirname "$DEST")" 2>/dev/null && pwd)/$(basename "$DEST")/" in
  "$SRC"/*) die "DEST must be outside the repository ($DEST)";;
esac
if [ -e "$DEST" ]; then
  [ "$FORCE" = 1 ] || die "$DEST exists; pass --force to replace it"
  [ -f "$DEST/SNAPSHOT.md" ] || die "$DEST exists but is not a snapshot made by this script; refusing to delete it"
  rm -rf "$DEST"
fi

REV="$(git -C "$SRC" rev-parse HEAD)"
SHORT="${REV:0:12}"
REV_DATE="$(git -C "$SRC" log -1 --format=%cI HEAD)"
if [ -n "$(git -C "$SRC" status --porcelain --untracked-files=no)" ]; then
  echo "WARNING: tracked files have uncommitted changes; they are NOT in the snapshot (archive of HEAD $SHORT)." >&2
fi

# Identity for the new commit: the source repo's configured identity, falling back to HEAD's author
# (user.name may be unset, in which case git derived it from the OS account).
# SNAPSHOT_AUTHOR_NAME / SNAPSHOT_AUTHOR_EMAIL override both (e.g. a GitHub noreply address).
NAME="${SNAPSHOT_AUTHOR_NAME:-$(git -C "$SRC" config user.name || true)}"
NAME="${NAME:-$(git -C "$SRC" log -1 --format=%an HEAD)}"
EMAIL="${SNAPSHOT_AUTHOR_EMAIL:-$(git -C "$SRC" config user.email || true)}"
EMAIL="${EMAIL:-$(git -C "$SRC" log -1 --format=%ae HEAD)}"

# --- export ------------------------------------------------------------------------------------------------
mkdir -p "$DEST"
git -C "$SRC" archive --format=tar HEAD | tar -x -C "$DEST"
for p in "${EXCLUDES[@]}"; do rm -rf "${DEST:?}/$p"; done

# --- scrub local scratch / home paths (docs and code only; evidence only with SCRUB_EVIDENCE=1) --------------
HOME_PREFIX="$HOME"                                   # e.g. /Users/<account>
HOME_DASHED="$(printf '%s' "$HOME" | tr '/' '-')"     # e.g. -Users-<account> (Claude scratch dir naming)
SCRUB_LOG="$(mktemp)"; trap 'rm -f "$SCRUB_LOG" "$SCRUB_LOG.manifest"' EXIT
scrub_file() {  # $1 = path relative to DEST
  local f="$DEST/$1" before after
  before="$(shasum -a 256 "$f" | cut -d' ' -f1)"
  HP="$HOME_PREFIX" HD="$HOME_DASHED" perl -pi -e '
    s{/private/tmp/claude-\d+/[^\s`'"'"'")\]]*}{<local-scratch-dir>}g;
    s{\Q$ENV{HP}\E/Desktop/VisuForge}{<repo>}g;
    s{\Q$ENV{HP}\E}{~}g;
    s{\Q$ENV{HD}\E}{-home}g;
  ' "$f"
  after="$(shasum -a 256 "$f" | cut -d' ' -f1)"
  [ "$before" = "$after" ] || echo "$1" >> "$SCRUB_LOG"
}
PATH_RE='/private/tmp/claude-[0-9]+/|'"$HOME_PREFIX"'(/|$)'
while IFS= read -r rel; do
  case "$rel" in
    evidence/*) [ "$SCRUB_EVIDENCE" = 1 ] && scrub_file "$rel" ;;
    *) scrub_file "$rel" ;;
  esac
done < <(cd "$DEST" && grep -rlIE "$PATH_RE" . | sed 's|^\./||' | LC_ALL=C sort)
REMAINING="$(cd "$DEST" && grep -rnIE "$PATH_RE" . | sed 's|^\./||' | cut -d: -f1,2 | LC_ALL=C sort || true)"

# --- safety checks (fail closed) ---------------------------------------------------------------------------
[ ! -e "$DEST/evidence/AUDITOR_DO_NOT_OPEN" ] || die "audit key directory still present"
[ -z "$(find "$DEST" -name 'human_audit_key*' -print -quit)" ] || die "an audit key file is present"
BAD_FILES="$(cd "$DEST" && find . \( -name '.env' -o -name '.env.*' -o -name '*.pem' -o -name '*.key' \
  -o -name 'id_rsa*' -o -name '*.p12' \) ! -name '.env.example' -print)"
[ -z "$BAD_FILES" ] || die "secret-like files present: $BAD_FILES"
SECRET_RE='AIza[0-9A-Za-z_-]{35}|sk-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,}|xox[bap]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|hf_[A-Za-z0-9]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----'
HITS="$(cd "$DEST" && grep -rlIE "$SECRET_RE" . || true)"
[ -z "$HITS" ] || die "secret-like strings in: $HITS (values not printed)"
if grep -qE '^[A-Z_]*(KEY|TOKEN)=.+' "$DEST/.env.example" 2>/dev/null; then die ".env.example has a non-empty value"; fi
# the blind-audit packet v2 must hold only images, the blank sheet and instructions (no answers, no ids)
PKT="$DEST/evidence/human_audit_packet_v2"; PKT_RE='^(INSTRUCTIONS\.md|audit_sheet\.csv|images/A[0-9]{2}\.png)$'
if [ -d "$PKT" ]; then
  EXTRA="$(cd "$PKT" && find . -type f | sed 's|^\./||' | grep -vE "$PKT_RE" || true)"
  [ -z "$EXTRA" ] || die "unexpected files in audit packet v2: $EXTRA"
  python3 - "$PKT/audit_sheet.csv" <<'PY' || die "audit sheet v2 has answers or id/reference columns"
import csv, sys
rows = list(csv.DictReader(open(sys.argv[1])))
assert rows and not any(k in rows[0] for k in ("reference", "task_id", "scene_id"))
assert all(not (r["auditor_answer"] + r["confidence_1to3"] + r["notes"]).strip() for r in rows)
PY
fi
Z="$DEST/evidence/human_audit_packet_v2.zip"
if [ -f "$Z" ]; then
  BAD="$(unzip -Z1 "$Z" | grep -v '/$' | sed 's|^human_audit_packet_v2/||' | grep -vE "$PKT_RE" || true)"
  [ -z "$BAD" ] || die "unexpected entries in audit zip: $BAD"
fi

# --- SNAPSHOT.md -------------------------------------------------------------------------------------------
{
  echo "# Submission snapshot"
  echo
  echo "This repository is a single-commit snapshot of the VisuForge development repository at source commit"
  echo "\`$SHORT\` ($REV_DATE). Commit ids cited in the docs and evidence logs refer to that private development"
  echo "history; they are provenance, not commits of this repository."
  echo
  echo "Made by \`scripts/make_submission_snapshot.sh\` (see \`docs/publication.md\`)."
  echo
  echo "## Excluded"
  echo
  echo "- \`evidence/AUDITOR_DO_NOT_OPEN/\`: the blind human-audit answer key. It is withheld so the audit can stay"
  echo "  blind; the audit coordinator keeps it in the private development repository. Docs that name this path"
  echo "  describe the coordinator's copy. \`tests/unit/test_score_audit.py\` skips without it."
  echo "- Published, by design: \`evidence/human_audit_packet_v2/\` and its zip (images, blank sheet, instructions;"
  echo "  no answers). The human audit has NOT been performed. \`evidence/human_audit_packet/\` is the superseded v1."
  echo "- Everything git-ignored in the development repo (\`outputs/\`, \`mutants/\`, \`.env\`, caches, \`rust/verifier/target/\`):"
  echo "  never tracked, so never archived. \`outputs/\` is regenerable with the commands in \`docs/JUDGES.md\`."
  echo
  echo "## Local paths"
  echo
  if [ -s "$SCRUB_LOG" ]; then
    echo "Replaced in the files below (only provenance text): local scratch directories -> \`<local-scratch-dir>\`,"
    echo "the repo checkout path -> \`<repo>\`, the home directory -> \`~\`. Nothing else was changed."
    echo
    sed 's/^/- `/; s/$/`/' "$SCRUB_LOG"
  else
    echo "No file needed scrubbing."
  fi
  echo
  if [ -n "$REMAINING" ]; then
    echo "Left unchanged, because they are recorded tool output (evidence logs are kept byte-identical):"
    echo
    printf '%s\n' "$REMAINING" | awk -F: '{c[$1]++} END {for (f in c) print f, c[f]}' | LC_ALL=C sort \
      | sed -E 's/^([^ ]+) ([0-9]+)$/- `\1` (\2 lines)/'
  else
    echo "No absolute local paths remain."
  fi
  echo
  echo "## Integrity"
  echo
  echo "\`MANIFEST.sha256\` lists every file in this snapshot except itself (\`shasum -a 256 -c MANIFEST.sha256\`)."
} > "$DEST/SNAPSHOT.md"

( cd "$DEST" && find . -type f ! -path './.git/*' ! -name MANIFEST.sha256 | sed 's|^\./||' | LC_ALL=C sort \
    | while IFS= read -r f; do shasum -a 256 "$f"; done ) > "$SCRUB_LOG.manifest"
mv "$SCRUB_LOG.manifest" "$DEST/MANIFEST.sha256"

# --- new git repository, one commit, no remote -------------------------------------------------------------
(
  cd "$DEST"
  git init -q -b main
  git add -A
  GIT_AUTHOR_NAME="$NAME" GIT_AUTHOR_EMAIL="$EMAIL" GIT_COMMITTER_NAME="$NAME" GIT_COMMITTER_EMAIL="$EMAIL" \
  GIT_AUTHOR_DATE="$REV_DATE" GIT_COMMITTER_DATE="$REV_DATE" \
    git -c commit.gpgsign=false commit -q -m "VisuForge submission snapshot (source $SHORT)" \
      -m "Single-commit snapshot of the development repository; see SNAPSHOT.md." \
      -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
  [ -z "$(git remote)" ] || die "snapshot repo unexpectedly has a remote"
)

NFILES="$(wc -l < "$DEST/MANIFEST.sha256" | tr -d ' ')"
echo "snapshot: $DEST"
echo "source:   $REV"
echo "commit:   $(git -C "$DEST" rev-parse HEAD) by $NAME <$EMAIL>"
echo "files:    $NFILES (+ MANIFEST.sha256)"
echo "size:     $(du -sh "$DEST" | cut -f1) (working tree + .git)"
echo "scrubbed: $(wc -l < "$SCRUB_LOG" | tr -d ' ') file(s); unscrubbed local-path lines: $(printf '%s' "$REMAINING" | grep -c . || true)"
