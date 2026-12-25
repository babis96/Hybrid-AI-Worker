#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
test "$(git branch --show-current)" = recovery/hw-5ecc585
test -z "$(git status --porcelain --untracked-files=no)"
root="$HOME/.config/hybrid-worker"
py="$root/venv/bin/python"
unit=hybrid-worker.service
base="$HOME/.local/share/hybrid-worker-restricted"
mkdir -p "$base"
exec 9>"$base/deploy.lock"
flock -n 9
"$py" -m unittest discover -q
"$py" - <<'PY'
from restricted_python_runner import evaluate,PATH
from pathlib import Path
raw=Path(PATH).read_bytes()
r=evaluate({PATH:raw},{PATH:raw})
assert len(r['checks'])==17
assert [k for k,v in r['checks'].items() if v['status']=='FAIL']==['15','16','17']
PY
"$py" restricted_first_task.py
echo 'Certification and task preview complete. No service changes made.'
[[ "${1:-}" == --apply ]] || exit 0
# No work is admitted until the new service is healthy.
test -t 0
test "$(systemctl --user show "$unit" -p ActiveState --value)" = active
test "$(loginctl show-user "$USER" -p Linger --value)" = yes
sha=$(git rev-parse HEAD)
release="$base/$sha"
test ! -e "$release"
mkdir "$release"
git archive "$sha" | tar -x -C "$release"
drop="$HOME/.config/systemd/user/$unit.d"
mkdir -p "$drop"
override="$drop/95-restricted.conf"
test ! -L "$override"
backup=$(mktemp -d "$base/backup-XXXXXXXX")
cp -p "$root/service-config.json" "$backup/config.json"
if [[ -f "$override" ]]; then cp -p "$override" "$backup/override.conf"; fi
test ! -e "$root/maintenance.lock"
test ! -L "$root/maintenance.lock"
test -f "$root/approved-inbox/HW-PROD-003.json"
rollback() {
    rc=$?
    trap - EXIT INT TERM
    if (( rc != 0 )); then
        systemctl --user stop "$unit" || { echo 'ROLLBACK STOP FAILED'; exit 3; }
        flock -u 8 2>/dev/null || true
        if [[ -f "$backup/override.conf" ]]; then cp -p "$backup/override.conf" "$override"; else rm -f "$override"; fi
        cp -p "$backup/config.json" "$root/service-config.json.rollback"
        mv -T "$root/service-config.json.rollback" "$root/service-config.json"
        systemctl --user daemon-reload
        systemctl --user start "$unit" || { echo 'ROLLBACK START FAILED'; exit 3; }
        systemctl --user is-active --quiet "$unit" || exit 3
        echo 'ROLLBACK: previous code and configuration restored; quota ledger retained'
    fi
    exit "$rc"
}
trap rollback EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
systemctl --user stop "$unit"
test "$(systemctl --user show "$unit" -p MainPID --value)" = 0
exec 8>>"$root/service.lock"
flock -n 8
"$py" - "$root" "$backup" "$PWD" <<'PY'
import sys,sqlite3,json
from pathlib import Path
from contextlib import closing
from restricted_api import validate,DISABLED,REPO
from oauth_transport import private_read,private_write
from release_transaction import schema
root,backup,repo=map(Path,sys.argv[1:])
for name in ('ledger.db','service-backlog.db'):
    with closing(sqlite3.connect((root/name).as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect(backup/name)) as dst: src.backup(dst)
    assert schema(root/name)==schema(backup/name)
with closing(sqlite3.connect((root/'service-backlog.db').as_uri()+'?mode=ro',uri=True)) as c:
    if c.execute("SELECT COUNT(*) FROM backlog WHERE state IN ('PENDING','RUNNING','INTERRUPTED') AND NOT (id='HW-PROD-002' AND state='INTERRUPTED') AND NOT (id='HW-PROD-003' AND state='PENDING')").fetchone()[0]: raise ValueError('nonterminal queue requires reconciliation')
cfg=json.loads(private_read(root/'service-config.json'))
assert cfg.get('free_only') is True and cfg.get('billing_disabled_confirmed') is True
cfg.update({k:False for k in DISABLED})
cfg.update(restricted_api_only=True,repositories={REPO:str(repo)},tasks=[],master_backlog_repositories=[],daily_limit=min(450,cfg.get('daily_limit',2)))
validate(cfg)
from restricted_api import admit
for f in (root/'approved-inbox').glob('*.json'):
    row=json.loads(private_read(f))
    try: admit(row)
    except (ValueError,KeyError,TypeError): continue
    with closing(sqlite3.connect((root/'service-backlog.db').as_uri()+'?mode=ro',uri=True)) as c:
        state=c.execute('SELECT state FROM backlog WHERE id=?',(row['task']['task_id'],)).fetchone()
    if row['task']['task_id']=='HW-PROD-002' and state==('INTERRUPTED',): continue
    if row['task']['task_id']=='HW-PROD-003' and state==('PENDING',): continue
    if state is None or state[0] not in ('PASS','FAIL'): raise ValueError('unexpected eligible inbox task')
# Check startup schema changes on copies, never on live databases.
from parallel_backlog import ParallelBacklog
from live_attempt_gate import Attempts
from ledger import Ledger
from release_transaction import isolated_check
def probe(copy):
    ParallelBacklog(copy/'service-backlog.db')
    Attempts(copy/'ledger.db')
    Ledger(copy/'ledger.db').recover_abandoned()
isolated_check(root,probe,allow_startup_additions=True)
assert (root/'token.json').is_file()
from pending_api_doc import PENDING
assert json.loads(private_read(root/'docs.json'))['pending']==PENDING
cfg['pending_api_doc_enabled']=True
private_write(root/'service-config.json',json.dumps(cfg))
queue=ParallelBacklog(root/'service-backlog.db')
with closing(queue.connect()) as c:
    old=c.execute('SELECT state FROM backlog WHERE id=?',('HW-PROD-002',)).fetchone()
if old==('INTERRUPTED',): queue.reconcile_restricted('HW-PROD-002')
PY
before=$("$py" -c 'from systemd_upgrade import sequence; from oauth_transport import private_dir; print(sequence(private_dir()))')
printf '[Service]\nExecStart=\nExecStart="%s" -u "%s/orchestrator_service.py"\nWorkingDirectory=%s\nRestart=always\nRestartSec=5\n' "$py" "$release" "$release" > "$override.tmp"
mv -T "$override.tmp" "$override"
systemctl --user daemon-reload
flock -u 8
systemctl --user start "$unit"
"$py" - "$before" <<'PY'
import sys
from systemd_upgrade import health,Systemd
from oauth_transport import private_dir
assert health(private_dir(),Systemd(),int(sys.argv[1]))
PY
trap - EXIT INT TERM
echo "RESTRICTED_SERVICE_ACTIVE $sha"
echo 'EXISTING_APPROVAL_RETAINED; DOC_POLL_ENABLED'
"$py" -u - <<'PY'
import sqlite3,time
from contextlib import closing
from oauth_transport import private_dir
p=private_dir()
with closing(sqlite3.connect((p/'service-backlog.db').as_uri()+'?mode=ro',uri=True)) as c:
    for _ in range(120):
        row=c.execute("SELECT state FROM backlog WHERE id=?",('HW-PROD-003',)).fetchone()
        print(time.strftime('%H:%M:%S'),row,flush=True)
        if row and row[0] in ('PASS','FAIL','INTERRUPTED'):
            f=p/'HW-PROD-003.service-result.json'
            print(f.read_text() if f.exists() else 'NO_RECEIPT')
            raise SystemExit(0 if row[0]=='PASS' and f.exists() else 1)
        time.sleep(5)
raise SystemExit('RESULT_PENDING: observation timeout; service remains active')
PY
