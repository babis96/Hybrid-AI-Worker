#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -m unittest -v test_hw35_docs_batch
for f in hw35_bridge/*.js; do node --check "$f"; done
target=/mnt/c/Users/Anastasis/Downloads/HybridWorkerBridge
test -d "$target"
cp hw35_bridge/* "$target/"
echo 'HW35 installed. Reload extension and arm on Gemini conversation.'
timeout 960s "$HOME/.config/hybrid-worker/venv/bin/python" hw35_docs_batch.py /mnt/c/Users/Anastasis/Downloads
