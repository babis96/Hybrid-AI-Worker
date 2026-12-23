#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
target=/mnt/c/Users/Anastasis/Downloads
test -d "$target"
test -x "$HOME/.config/hybrid-worker/venv/bin/python"
# Open existing Gemini session through the Windows default URL handler.
cmd.exe /c start "" "https://gemini.google.com/" >/dev/null
timeout 420s "$HOME/.config/hybrid-worker/venv/bin/python" hw33_docs_batch.py "$target"
