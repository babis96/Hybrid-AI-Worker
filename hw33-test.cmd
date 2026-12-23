@echo off
wsl.exe -- bash -lc "cd \"$HOME/hybrid-worker-local/engine\" && timeout 120s python3 hw33_synthetic_cli.py"
exit /b %errorlevel%
