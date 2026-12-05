#!/bin/sh
# `test` runs the suite; a few helper executables are run directly
# (e.g. `docker run --rm visuforge:rust visuforge-verify /app/outputs/demo/dataset`);
# anything else is passed to the visuforge CLI (`demo`, `generate ...`, `eval ...`).
set -e
case "$1" in
  test)
    shift
    exec pytest -q "$@"
    ;;
  sh|bash|python|pytest|visuforge|visuforge-verify)
    exec "$@"
    ;;
esac
exec visuforge "$@"
