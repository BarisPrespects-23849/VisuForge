#!/usr/bin/env bash
# Cross-platform determinism check with full provenance: generate the benchmark on the host and inside the Linux
# Docker image from the same commit, and compare the four manifest hashes (images = decoded-pixel hash, ADR-007).
# Writes evidence/docker/cross_platform_hashes.txt (overwrites) with commands, platforms, git SHA and full hashes.
#
# Usage: scripts/cross_platform_check.sh [PLATFORM ...]     default: the Docker host's native platform
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=evidence/docker/cross_platform_hashes.txt
WORK=$(mktemp -d)
SHA=$(git rev-parse HEAD)
if [ -n "$(git status --porcelain -- src configs pyproject.toml uv.lock Dockerfile)" ]; then
  echo "refusing: uncommitted changes under src/, configs/, Dockerfile or lock files" >&2
  exit 2
fi
PLATFORMS=("$@")

{
  echo "# cross-platform determinism check, $(date -u +%FT%TZ), git $SHA"
  echo "# host: $(uname -srm), $(uv run python -c 'import platform;print(platform.python_version())') ($(uv run python -c 'import sys;print(sys.platform)'))"
  echo "\$ uv run visuforge generate --config configs/benchmark.toml --out $WORK/host --force"
} > "$OUT"
uv run visuforge generate --config configs/benchmark.toml --out "$WORK/host" --force > "$WORK/host.log" 2>&1

hashes() { python3 -c "import json,sys;h=json.load(open(sys.argv[1]))['hashes'];print(' '.join(f'{k}={h[k]}' for k in sorted(h)))" "$1"; }
echo "host        $(hashes "$WORK/host/manifest.json")" >> "$OUT"

[ ${#PLATFORMS[@]} -gt 0 ] || PLATFORMS=("")
status=0
for plat in "${PLATFORMS[@]}"; do
  tag=visuforge:xplat-${SHA:0:8}${plat:+-${plat//\//-}}
  echo "\$ docker build ${plat:+--platform $plat }-t $tag ." >> "$OUT"
  docker build ${plat:+--platform "$plat"} -t "$tag" . > "$WORK/build.log" 2>&1
  name=${plat:-native}
  mkdir -p "$WORK/c_${name//\//-}"
  echo "\$ docker run --rm ${plat:+--platform $plat }-v <tmp>:/app/outputs $tag generate --config configs/benchmark.toml --out outputs/bench --force" >> "$OUT"
  docker run --rm ${plat:+--platform "$plat"} -v "$WORK/c_${name//\//-}:/app/outputs" "$tag" \
    generate --config configs/benchmark.toml --out outputs/bench --force > "$WORK/run.log" 2>&1
  arch=$(docker run --rm ${plat:+--platform "$plat"} --entrypoint uname "$tag" -srm)
  line=$(hashes "$WORK/c_${name//\//-}/bench/manifest.json")
  echo "container   [$arch] $line" >> "$OUT"
  if [ "$line" = "$(hashes "$WORK/host/manifest.json")" ]; then echo "result      MATCH (all four hashes)" >> "$OUT"
  else echo "result      DIFFER" >> "$OUT"; status=1; fi
done
cat "$OUT"
exit $status
