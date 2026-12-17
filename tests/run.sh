#!/usr/bin/env bash
# Suite entry point for the lyra lyrics scripts. CI discovers every
# tests/run.sh and executes it; this file knows how to run its siblings.
# PYTHON picks the interpreter (default python3); a missing one is a failure.
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
python=${PYTHON:-python3}
command -v "$python" >/dev/null 2>&1 || { printf 'FAIL: %s not found\n' "$python" >&2; exit 1; }

export PYTHONDONTWRITEBYTECODE=1
"$python" -m unittest discover -s "$here" -p 'test_*.py' -v
