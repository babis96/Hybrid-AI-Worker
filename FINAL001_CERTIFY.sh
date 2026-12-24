#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
test "$(git branch --show-current)" = recovery/hw-5ecc585
test -z "$(git status --porcelain --untracked-files=no)"
test -n "${1:-}"
python3 -m unittest discover -v
python3 live_reuse_transaction.py --confirmation "$1"
python3 live_reuse_crash.py --confirmation "$1"
python3 final_endurance.py --seconds "${2:-60}"
printf 'FINAL001_TEST_GATE_PASS commit=%s\n' "$(git rev-parse HEAD)"
printf 'Production deployment remains gated; no active service or ledger modified.\n'
