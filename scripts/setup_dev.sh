#!/usr/bin/env bash
# Creates .venv with everything needed to run, test and lint the app. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt -r requirements-dev.txt
echo "Ready. Tests: .venv/bin/python -m pytest -n auto tests. Demo: .venv/bin/python scripts/demo.py"
