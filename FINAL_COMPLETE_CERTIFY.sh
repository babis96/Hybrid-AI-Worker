#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
test "$(git branch --show-current)" = recovery/hw-5ecc585
py="$HOME/.config/hybrid-worker/venv/bin/python"
test -x "$py"
"$py" -m unittest discover -q
bash -n FINAL002_DEPLOY.sh
"$py" final_complete_gate.py
