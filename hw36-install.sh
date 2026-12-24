#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -m unittest -v test_hw36_adapter test_hw36_commit
for f in hw36_bridge/*.js; do node --check "$f"; done
root="$HOME/hybrid-worker-local/qa-private"
base=a93e10f9fb6cc7de15c367dc1a19120f0a1d40fa
test "$(git -C "$root" rev-parse HEAD)" = "$base"
git -C "$root" show-ref --verify --quiet refs/heads/implementation/hw036-scheduled-pilot || git -C "$root" branch implementation/hw036-scheduled-pilot "$base"
target=/mnt/c/Users/Anastasis/Downloads/HybridWorkerBridge
test -d "$target"
cp hw36_bridge/* "$target/"
echo 'Reload extension and arm private HW36 in Gemini.'
timeout 960s "$HOME/.config/hybrid-worker/venv/bin/python" hw36_consumer.py
