#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
node --test browser_bridge/*.test.cjs
python3 -m unittest -v test_hw33_docs_batch
target=/mnt/c/Users/Anastasis/Downloads/HybridWorkerBridge
test -d "$target"
cp browser_bridge/* "$target/"
cp hw33-arm.ps1 /mnt/c/Users/Anastasis/Downloads/
timeout 420s "$HOME/.config/hybrid-worker/venv/bin/python" hw33_docs_batch.py /mnt/c/Users/Anastasis/Downloads
echo "INSTALL AND REPLAY VERIFIED"
