@echo off
wsl.exe -- bash -lc "cd \"$HOME/hybrid-worker-local/engine\" && timeout 420s \"$HOME/.config/hybrid-worker/venv/bin/python\" hw33_docs_batch.py \"$(wslpath '%USERPROFILE%')/Downloads\""
set RC=%errorlevel%
echo Exit code: %RC%
pause
exit /b %RC%
