"""Read-only admission diagnostics for the installed Hybrid Worker."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys
from unittest.mock import patch


def inspect(runtime, folder):
    sys.path.insert(0, str(runtime))
    import self_development as sd
    original_git = sd.git
    def read_only_git(root, *args, **kwargs):
        if not args or args[0] not in ("rev-parse", "merge-base", "ls-tree", "cat-file", "diff"):
            raise ValueError("probe git scope")
        kwargs["extra_env"] = dict(kwargs.get("extra_env") or {},
                                   GIT_NO_LAZY_FETCH="1", GIT_OPTIONAL_LOCKS="0")
        return original_git(root, *args, **kwargs)
    with patch.object(sd, "git", read_only_git):
        return inspect_local(folder, sd)


def inspect_local(folder, sd):
    from oauth_transport import private_read
    from provider_dispatch import eligible
    import worker_diagnostics

    cfg = json.loads(private_read(folder / "service-config.json"))
    dbpath = folder / "service-backlog.db"
    uri = dbpath.resolve(strict=True).as_uri() + "?mode=ro"

    class ReadOnlyQueue:
        def __init__(self):
            self.proposed = []
        def connect(self):
            return sqlite3.connect(uri, uri=True, timeout=10)
        def add_task(self, task_id, row, **kwargs):
            self.proposed.append(task_id)

    print("free_only:", cfg.get("free_only") is True)
    print("self_enabled:", cfg.get("self_development_enabled") is True)
    with closing(sqlite3.connect(uri, uri=True, timeout=10)) as db:
        db.execute("PRAGMA query_only=ON")
        operator = db.execute("SELECT dispatch_paused,self_paused,self_limit FROM operator_state WHERE id=1").fetchone()
        print("operator [dispatch_paused,self_paused,limit]:", operator)
        rows = db.execute("SELECT id,state,result FROM backlog WHERE id IN "
                          "('HW-SD-010','HW-SD-011','HW-SD-012','HW-SD-013',"
                          "'HW-SD-014','HW-SD-015','HW-SD-016','HW-SD-017') ORDER BY id").fetchall()
        for task, state, raw in rows:
            result = json.loads(raw) if raw else {}
            detail = {"state": state}
            if state == "FAIL":
                detail["category"] = worker_diagnostics.result_code(result)
            if state == "PASS":
                commit = result.get("commit", "")
                detail["commit"] = commit if re.fullmatch(r"[a-f0-9]{40}", str(commit)) else "missing"
            for stage in ("baseline", "candidate", "regression"):
                evidence = result.get(stage)
                if isinstance(evidence, dict):
                    detail[stage] = {k: evidence.get(k) for k in ("status", "executed", "exit_code")
                                     if k in evidence}
            print(task, json.dumps(detail, sort_keys=True))
        commits = set()
        for (raw,) in db.execute("SELECT result FROM backlog WHERE id LIKE 'HW-SD-%' AND state='PASS'"):
            if raw:
                commit = json.loads(raw).get("commit")
                if isinstance(commit, str) and re.fullmatch(r"[a-f0-9]{40}", commit):
                    commits.add(commit)

    providers = eligible(folder, cfg)
    print("locally_registered_free_models:", len(providers))
    if not cfg.get("self_development_enabled"):
        return
    root, base = sd.config(cfg)
    def ref(name):
        r = sd.git(root, "rev-parse", "--verify", name, check=False)
        return sd.oid(r.stdout.decode().strip()) if r.returncode == 0 else None
    head, catalog = ref(sd.BRANCH), ref(sd.CATALOG_REF)
    print("feature_ref:", head or "missing")
    print("feature_matches_pass_receipt:", head in commits if head else False)
    print("catalog_ref:", catalog or "missing")
    if not head or not catalog:
        print("admission_simulation: skipped, missing ref")
        return
    if sd.git(root, "merge-base", "--is-ancestor", base, head, check=False).returncode:
        print("admission_simulation: skipped, ancestry mismatch")
        return
    sd.validate_catalog_ref(root, base, catalog)
    specs = sd.reviewed_specs(root, catalog, cfg)
    print("validated_catalog_tasks:", len(specs))
    if operator and (operator[0] or operator[1]):
        print("admission_simulation: skipped, operator paused")
        return
    queue = ReadOnlyQueue()
    with patch.object(sd, "ref_head", return_value=head), patch.object(sd, "sync_catalog", return_value=catalog):
        sd.admit(queue, folder, cfg)
    print("admission_simulation_only:", queue.proposed or "none")


def main():
    try:
        inspect(Path(sys.argv[1]).resolve(strict=True), Path.home() / ".config/hybrid-worker")
    except Exception as exc:
        known = {"unreconciled self-development branch", "catalog ancestry", "catalog changed non-catalog files",
                 "catalog is append-only", "installed catalog contract changed", "design binding changed",
                 "catalog binding changed", "missing design contract pin", "design contract changed"}
        message = str(exc) if isinstance(exc, ValueError) and str(exc) in known else ""
        print("probe_error:", type(exc).__name__, message)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
