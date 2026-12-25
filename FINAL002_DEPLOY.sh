#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
test "$(git branch --show-current)" = recovery/hw-5ecc585
test -z "$(git status --porcelain --untracked-files=no)"
if test "${1:-}" = --upgrade; then
    # The existing production gate must pass first.
    "$HOME/.config/hybrid-worker/venv/bin/python" final_complete_gate.py
    # Until an isolated candidate probe is independently certified,
    # do not switch a running production release.
    echo "UPGRADE_BLOCKED: isolated candidate certification required" >&2
    exit 2
fi
test "${1:-}" = --apply
# Refuse production activation until all mandatory certification gates pass.
"$HOME/.config/hybrid-worker/venv/bin/python" final_complete_gate.py
root="$HOME/.config/hybrid-worker"
unit=hybrid-worker.service
test "$(systemctl --user show "$unit" -p LoadState --value)" = loaded
test "$(systemctl --user show "$unit" -p ActiveState --value)" = active
test "$(loginctl show-user "$USER" -p Linger --value)" = yes
venv="$root/venv/bin/python"
test -x "$venv"
"$venv" -c 'import googleapiclient.discovery, google_auth_oauthlib.flow'
"$venv" final002_health.py
"$venv" -m unittest discover -q
base="$HOME/.local/share/hybrid-worker-releases"
mkdir -p "$base"
exec 9>"$base/deploy.lock"
flock -n 9
sha=$(git rev-parse HEAD)
release="$base/$sha"
test ! -e "$release"
mkdir "$release"
git archive "$sha" | tar -x -C "$release"
drop="$HOME/.config/systemd/user/$unit.d"
mkdir -p "$drop"
override="$drop/90-final002.conf"
test ! -e "$override"
pointer="$base/current"
test ! -e "$pointer"
test ! -L "$pointer"
oldpid=$(systemctl --user show "$unit" -p MainPID --value)
test "$oldpid" -gt 0
rollback() {
    rc=$?
    trap - EXIT
    if test "$rc" -ne 0; then
        systemctl --user stop "$unit" || exit 1
        flock -u 8 || true
        rm -f "$override" "$pointer"
        systemctl --user daemon-reload
        systemctl --user restart "$unit" || true
        echo 'DEPLOY_FAILED: code override removed; ledger retained' >&2
    fi
    exit "$rc"
}
trap rollback EXIT
systemctl --user stop "$unit"
test "$(systemctl --user show "$unit" -p MainPID --value)" = 0
exec 8>>"$root/service.lock"
flock -n 8
python3 - "$root" "$base" <<'PY'
import sqlite3,sys,time
from pathlib import Path
from contextlib import closing
root,base=map(Path,sys.argv[1:])
backup=base/('backup-'+str(time.time_ns()))
backup.mkdir(mode=0o700)
for name in ('ledger.db','service-backlog.db'):
    with closing(sqlite3.connect((root/name).as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect(backup/name)) as dst:
        src.backup(dst)
        if dst.execute('PRAGMA quick_check').fetchone()!=('ok',): raise ValueError('backup integrity')
print('SQLite backup:',backup)
PY
before=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["latest"]["seq"])' "$root/WORKER_STATUS.json")
"$venv" -c 'from pathlib import Path; from release_transaction import switch; import sys; switch(Path(sys.argv[1]),Path(sys.argv[2]))' "$pointer" "$release"
printf '[Service]\nExecStart=\nExecStart="%s" -u "%s/orchestrator_service.py"\nWorkingDirectory=%s\nRestart=always\nRestartSec=5\nNoNewPrivileges=yes\n' "$venv" "$pointer" "$pointer" > "$override.tmp"
mv -T "$override.tmp" "$override"
systemctl --user daemon-reload
flock -u 8
systemctl --user start "$unit"
for i in $(seq 1 30); do
    if systemctl --user is-active --quiet "$unit" && python3 final002_health.py > "$base/health.json" && python3 -c 'import json,sys; assert json.load(open(sys.argv[1]))["seq"]>int(sys.argv[2])' "$base/health.json" "$before"; then
        systemctl --user enable "$unit"
        trap - EXIT
        echo "DEPLOY_HEALTH_PASS $sha"
        exit 0
    fi
    sleep 2
done
exit 1
