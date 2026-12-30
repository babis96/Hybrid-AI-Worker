"""Requeue only the three evidenced failures after checking the local Git history."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import time

import self_development as sd
from self_baseline_repair import TARGETS
from self_promotion import resolve_parent

REASONS = {
    "HW-SD-011": "expected baseline failure not demonstrated",
    "HW-SD-012": "expected baseline failure not demonstrated",
    "HW-SD-014": "candidate tests failed",
}


def requeue(dbpath, cfg):
    root, base = sd.config(cfg)
    with closing(sqlite3.connect(dbpath.resolve().as_uri() + "?mode=rw", uri=True,
                                 timeout=10, isolation_level=None)) as db:
        db.execute("BEGIN IMMEDIATE")
        try:
            if db.execute("SELECT 1 FROM backlog WHERE state IN ('RUNNING','INTERRUPTED') LIMIT 1").fetchone():
                raise ValueError("worker busy")
            ref = sd.git(root, "rev-parse", "--verify", sd.BRANCH, check=False)
            if ref.returncode:
                raise ValueError("missing development ref")
            head = sd.oid(ref.stdout.decode().strip())
            passed = [json.loads(r[0]) for r in db.execute(
                "SELECT result FROM backlog WHERE id LIKE 'HW-SD-%' AND state='PASS'")]
            if not any(r.get("commit") == head for r in passed):
                raise ValueError("unreconciled development ref")
            if sd.git(root, "merge-base", "--is-ancestor", base, head, check=False).returncode:
                raise ValueError("development ancestry")
            ready = []
            for task, (target, _, _) in TARGETS.items():
                record = db.execute("SELECT state,payload,result FROM backlog WHERE id=?", (task,)).fetchone()
                if not record:
                    raise ValueError("missing recovery task")
                state, raw, result = record
                history = db.execute("SELECT MAX(attempt) FROM self_repair_history WHERE id=?", (task,)).fetchone()[0]
                if state == "PASS":
                    continue
                if state == "PENDING" and history == 1:
                    continue
                if state != "FAIL" or history is not None:
                    raise ValueError("unexpected recovery state")
                evidence = json.loads(result)
                if evidence.get("status") != "FAIL" or evidence.get("commit") or evidence.get("reason") != REASONS[task]:
                    raise ValueError("unexpected failure receipt")
                if task == "HW-SD-014":
                    candidate = evidence.get("candidate", {})
                    if candidate.get("status") != "FAIL" or candidate.get("executed") != 0:
                        raise ValueError("unexpected candidate receipt")
                row = json.loads(raw)
                cat, parent = sd.oid(row["catalog_commit"]), sd.oid(row["parent"])
                sd.validate_catalog_ref(root, base, cat)
                specs = sd.reviewed_specs(root, cat, cfg)
                spec = next(t for t in specs if t["id"] == task)
                expected = {"lane": "free-api", "repository": sd.REPOSITORY, "files": [target],
                            "self_task": task, "parent": parent, "catalog_commit": cat}
                if row != expected or spec["file"] != target:
                    raise ValueError("unexpected task scope")
                earlier = specs[:specs.index(spec)]
                scope = [target, spec["test"]] + [s["test"] for s in earlier if s["file"] == target]
                scope += [module + ".py" for file, module, _ in TARGETS.values() if file == target]
                if resolve_parent(root, base, parent, scope) != head:
                    raise ValueError("development ref changed")
                ready.append((task, result))
            for task, result in ready:
                db.execute("INSERT INTO self_repair_history VALUES(?,?,?)", (task, 1, result))
                changed = db.execute("UPDATE backlog SET state='PENDING',token=NULL,result=NULL "
                                     "WHERE id=? AND state='FAIL'", (task,)).rowcount
                if changed != 1:
                    raise ValueError("task changed")
            db.commit()
            return [task for task, _ in ready]
        except Exception:
            db.rollback()
            raise


def main():
    from oauth_transport import private_read
    folder = Path.home() / ".config/hybrid-worker"
    cfg = json.loads(private_read(folder / "service-config.json"))
    if cfg.get("free_only") is not True or cfg.get("billing_disabled_confirmed") is not True:
        raise ValueError("free-only configuration required")
    print("Guarded recovery queued:", ", ".join(requeue(folder / "service-backlog.db", cfg)) or "none")


if __name__ == "__main__":
    main()
