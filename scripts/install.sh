#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv
.venv/bin/python -m pip install .
umask 077
mkdir -p workspace/inbox
for f in examples/*; do
  cp -n -- "$f" workspace/inbox/ || test -f "workspace/inbox/${f##*/}"
done
.venv/bin/python scripts/smoke.py
