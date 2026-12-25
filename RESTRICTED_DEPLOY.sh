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
# Activation remains fail-closed until a staged configuration and rollback
# transaction have been verified against the actual installed service.
if [[ "${1:-}" == --apply ]]; then
    echo 'ACTIVATION_BLOCKED: live service rollback transaction not certified' >&2
    exit 2
fi
