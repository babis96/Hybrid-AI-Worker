@echo off
wsl.exe -- bash -lc "cd \"$HOME/hybrid-worker-local/engine\" && timeout 130s python3 hw33_batch.py \"$(wslpath '%USERPROFILE%')/Downloads\""
set RC=%errorlevel%
echo Exit code: %RC%
pause
exit /b %RC%
