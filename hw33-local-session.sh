#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
target=/mnt/c/Users/Anastasis/Downloads
test -d "$target"
test -x "$HOME/.config/hybrid-worker/venv/bin/python"
# Open existing Gemini session through the Windows default URL handler.
url="${1:?Supply the existing Gemini conversation URL}"
[[ "$url" =~ ^https://gemini\.google\.com/app/[a-zA-Z0-9]+$ ]] || { echo "Invalid conversation URL" >&2; exit 1; }
(cd /mnt/c/Windows && cmd.exe /c start "" "$url") >/dev/null
timeout 420s "$HOME/.config/hybrid-worker/venv/bin/python" hw33_docs_batch.py "$target"
