"""Transactional, local operator controls. No credentials or executable input."""
import hashlib
import json
import re
import sqlite3
import time
from contextlib import closing
from worker_insights import annotate_queue, retry_state

FIXED = ("gemini", "gemini-3.1-flash-lite")
ACTIONS = frozenset(("dispatch.pause", "dispatch.resume", "self.pause", "self.resume",
                     "limit.set", "model.disable", "model.enable", "provider.disable", "provider.enable", "task.cancel",
                     "task.restore", "task.retry", "task.priority", "catalog.request",
                     "catalog.withdraw"))


class ControlError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class ModelDisabled(RuntimeError):
    pass


def connect(path, mode):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=" + mode, uri=True,
                         timeout=5, isolation_level=None)
    db.execute("PRAGMA busy_timeout=5000")
    return db


def initialize(path):
    # The worker owns migrations. The dashboard never creates tables.
    with closing(connect(path, "rw")) as db:
        db.execute("BEGIN IMMEDIATE")
        for sql in (
            "CREATE TABLE IF NOT EXISTS operator_state (id INTEGER PRIMARY KEY CHECK(id=1), "
            "revision INTEGER NOT NULL, dispatch_paused INTEGER NOT NULL, self_paused INTEGER NOT NULL, "
            "self_limit INTEGER NOT NULL)",
            "INSERT OR IGNORE INTO operator_state VALUES(1,0,0,0,0)",
            "CREATE TABLE IF NOT EXISTS operator_models (provider TEXT NOT NULL, model TEXT NOT NULL, "
            "PRIMARY KEY(provider,model))",
            "CREATE TABLE IF NOT EXISTS operator_providers (provider TEXT PRIMARY KEY)",
            "CREATE TABLE IF NOT EXISTS operator_audit (request_id TEXT PRIMARY KEY, digest TEXT NOT NULL, "
            "revision INTEGER NOT NULL, action TEXT NOT NULL, target TEXT, value INTEGER, created REAL NOT NULL)",
            "CREATE TABLE IF NOT EXISTS operator_requests (id TEXT PRIMARY KEY, state TEXT NOT NULL, created REAL NOT NULL)",
            "CREATE TABLE IF NOT EXISTS operator_retries (id TEXT PRIMARY KEY, count INTEGER NOT NULL, "
            "previous_result TEXT NOT NULL)",
            "CREATE TABLE IF NOT EXISTS operator_retry_history (id TEXT NOT NULL, attempt INTEGER NOT NULL, "
            "previous_result TEXT NOT NULL, created REAL NOT NULL, PRIMARY KEY(id,attempt))",
            "CREATE TABLE IF NOT EXISTS operator_priorities (id TEXT PRIMARY KEY, priority INTEGER NOT NULL)",
        ):
            db.execute(sql)
        db.commit()


def state_in(db):
    row = db.execute("SELECT revision,dispatch_paused,self_paused,self_limit FROM operator_state WHERE id=1").fetchone()
    if not row:
        raise RuntimeError("operator state unavailable")
    return dict(revision=row[0], dispatch_paused=bool(row[1]), self_paused=bool(row[2]), self_limit=row[3])


def allowed_in(db, provider, model):
    return not (db.execute("SELECT 1 FROM operator_providers WHERE provider=?", (provider,)).fetchone()
                or db.execute("SELECT 1 FROM operator_models WHERE provider=? AND model=?",
                              (provider, model)).fetchone())


def allowed(path, provider, model):
    with closing(connect(path, "ro")) as db:
        return allowed_in(db, provider, model)


def require_model(path, provider, model):
    if path is not None and not allowed(path, provider, model):
        raise ModelDisabled("model disabled by operator")


def claim_allowed(db, payload, self_limit=None):
    state = state_in(db)
    if state["dispatch_paused"] or (payload.get("self_task") and state["self_paused"]):
        return False
    if payload.get("lane") == "free-api" and not payload.get("self_task"):
        return allowed_in(db, *FIXED)
    return True


def effective_limit(db, maximum):
    configured = state_in(db)["self_limit"]
    return min(maximum, configured) if configured else maximum


def priority_order_sql():
    return "COALESCE((SELECT priority FROM operator_priorities WHERE id=backlog.id),backlog.priority) DESC,backlog.id"


def snapshot(path):
    from worker_diagnostics import result_code
    with closing(connect(path, "ro")) as db:
        db.execute("BEGIN")
        state = state_in(db)
        state["disabled_providers"] = [r[0] for r in db.execute("SELECT provider FROM operator_providers ORDER BY provider")]
        state["disabled_models"] = [list(r) for r in db.execute("SELECT provider,model FROM operator_models ORDER BY provider,model")]
        state["tasks"] = []
        for id, raw, priority, status, deps, result in db.execute(
                "SELECT id,payload,priority,state,deps,result FROM backlog ORDER BY priority DESC,id"):
            if not isinstance(id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", id):
                continue
            payload = json.loads(raw)
            override = db.execute("SELECT priority FROM operator_priorities WHERE id=?", (id,)).fetchone()
            retry = db.execute("SELECT count FROM operator_retries WHERE id=?", (id,)).fetchone()
            task = dict(id=id, state=status, lane=payload.get("lane"),
                self_task=bool(payload.get("self_task")), priority=override[0] if override else priority,
                dependencies=[d for d in json.loads(deps) if isinstance(d, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", d)], retries=retry[0] if retry else 0)
            if status in ("FAIL", "INTERRUPTED"):
                task["failure"] = result_code(result)
                try:
                    receipt = json.loads(result) if result else {}
                    if status == "FAIL" and isinstance(receipt, dict) and receipt.get("commit"):
                        task["recovery_required"] = True
                except (TypeError, ValueError):
                    pass
            if status == "FAIL" and task["self_task"]:
                task["retry_state"] = retry_state(id, status, payload, result, task["retries"])
            state["tasks"].append(task)
        state["requests"] = dict(db.execute("SELECT id,state FROM operator_requests"))
        state["audit"] = [dict(revision=r, action=a, target=t, value=v, created=ts)
            for r, a, t, v, ts in db.execute(
                "SELECT revision,action,target,value,created FROM operator_audit ORDER BY revision DESC LIMIT 50")]
        db.rollback()
        return annotate_queue(state, FIXED)


def apply(path, request, models, catalog, maximum=1, self_enabled=False, retry_guard=None):
    """Apply only bounded operations against current state, with replay protection."""
    if type(request) is not dict or set(request) != {"request_id", "revision", "action", "target", "value"}:
        raise ControlError("Μη έγκυρο αίτημα.")
    rid, rev, action, target, value = (request[k] for k in ("request_id", "revision", "action", "target", "value"))
    if (not isinstance(rid, str) or not re.fullmatch(r"[a-f0-9]{32}", rid)
            or type(rev) is not int or rev < 0 or not isinstance(action, str) or action not in ACTIONS):
        raise ControlError("Μη έγκυρο αίτημα.")
    if action.startswith("model."):
        if (type(target) is not list or len(target) != 2 or not all(isinstance(x, str) for x in target)
                or tuple(target) not in models or value is not None):
            raise ControlError("Το μοντέλο δεν είναι εγκεκριμένο.")
        target = json.dumps(target, separators=(",", ":"))
    elif action.startswith("provider."):
        if (not isinstance(target, str) or target not in {p for p, _ in models} or value is not None):
            raise ControlError("Ο πάροχος δεν είναι εγκεκριμένος.")
    elif action.startswith(("task.", "catalog.")):
        if not isinstance(target, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", target):
            raise ControlError("Μη έγκυρη εργασία.")
        if action == "task.priority":
            if type(value) is not int or not 0 <= value <= 100:
                raise ControlError("Η προτεραιότητα πρέπει να είναι 0–100.")
        elif value is not None:
            raise ControlError("Μη έγκυρη τιμή.")
        if action == "catalog.request" and (not self_enabled or target not in catalog):
            raise ControlError("Η εργασία δεν υπάρχει στον εγκεκριμένο κατάλογο.")
    else:
        if target is not None:
            raise ControlError("Μη έγκυρος στόχος.")
        if action == "limit.set":
            if not self_enabled or type(value) is not int or not 1 <= value <= maximum:
                raise ControlError("Το όριο υπερβαίνει τη ρύθμιση του worker.")
        elif value is not None:
            raise ControlError("Μη έγκυρη τιμή.")
        if action.startswith("self.") and not self_enabled:
            raise ControlError("Η αυτοανάπτυξη δεν είναι ενεργοποιημένη στη ρύθμιση.")
    digest = hashlib.sha256(json.dumps(request, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    with closing(connect(path, "rw")) as db:
        db.execute("BEGIN IMMEDIATE")
        try:
            previous = db.execute("SELECT digest,revision FROM operator_audit WHERE request_id=?", (rid,)).fetchone()
            if previous:
                if previous[0] != digest:
                    raise ControlError("Το αναγνωριστικό χρησιμοποιήθηκε ξανά.", 409)
                db.rollback()
                return {"revision": previous[1], "replayed": True}
            state = state_in(db)
            if state["revision"] != rev:
                raise ControlError("Η κατάσταση άλλαξε. Ανανέωσε και δοκίμασε ξανά.", 409)
            if action in ("dispatch.pause", "dispatch.resume", "self.pause", "self.resume"):
                column = "dispatch_paused" if action.startswith("dispatch.") else "self_paused"
                db.execute("UPDATE operator_state SET " + column + "=? WHERE id=1", (int(action.endswith(".pause")),))
            elif action == "limit.set":
                db.execute("UPDATE operator_state SET self_limit=? WHERE id=1", (value,))
            elif action.startswith("model."):
                provider, model = json.loads(target)
                if action == "model.disable":
                    db.execute("INSERT OR IGNORE INTO operator_models VALUES(?,?)", (provider, model))
                else:
                    db.execute("DELETE FROM operator_models WHERE provider=? AND model=?", (provider, model))
            elif action.startswith("provider."):
                if action == "provider.disable":
                    db.execute("INSERT OR IGNORE INTO operator_providers VALUES(?)", (target,))
                else:
                    db.execute("DELETE FROM operator_providers WHERE provider=?", (target,))
            elif action.startswith("task."):
                row = db.execute("SELECT state,payload,result FROM backlog WHERE id=?", (target,)).fetchone()
                if not row:
                    raise ControlError("Η εργασία δεν βρέθηκε.", 404)
                status, raw, result = row
                payload = json.loads(raw)
                if action == "task.cancel" and status == "PENDING":
                    db.execute("UPDATE backlog SET state='CANCELLED',token=NULL WHERE id=?", (target,))
                elif action == "task.restore" and status == "CANCELLED":
                    db.execute("UPDATE backlog SET state='PENDING',token=NULL WHERE id=?", (target,))
                elif action == "task.priority" and status == "PENDING":
                    db.execute("INSERT OR REPLACE INTO operator_priorities VALUES(?,?)", (target, value))
                elif action == "task.retry" and status == "FAIL" and payload.get("self_task") == target:
                    count = db.execute("SELECT count FROM operator_retries WHERE id=?", (target,)).fetchone()
                    retries = count[0] if count else 0
                    decision = retry_state(target, status, payload, result, retries)
                    if decision == "exhausted":
                        raise ControlError("Το όριο επαναλήψεων εξαντλήθηκε.", 409)
                    if decision != "check_ref" or retry_guard is None or not retry_guard(target, payload):
                        raise ControlError("Η εργασία χρειάζεται έλεγχο του τοπικού Git πριν την επανάληψη.", 409)
                    attempt = retries + 1
                    db.execute("INSERT INTO operator_retry_history VALUES(?,?,?,?)", (target, attempt, result, time.time()))
                    db.execute("INSERT INTO operator_retries VALUES(?,1,?) ON CONFLICT(id) DO UPDATE SET "
                               "count=count+1,previous_result=excluded.previous_result", (target, result))
                    db.execute("UPDATE backlog SET state='PENDING',token=NULL,result=NULL WHERE id=?", (target,))
                else:
                    raise ControlError("Η ενέργεια δεν επιτρέπεται στην τρέχουσα κατάσταση.", 409)
            elif action.startswith("catalog."):
                if action == "catalog.request":
                    if (db.execute("SELECT 1 FROM backlog WHERE id=?", (target,)).fetchone()
                            or db.execute("SELECT 1 FROM operator_requests WHERE id=? AND state='WAITING'", (target,)).fetchone()):
                        raise ControlError("Η εργασία υπάρχει ήδη στην ουρά.", 409)
                    db.execute("INSERT OR REPLACE INTO operator_requests VALUES(?,'WAITING',?)", (target, time.time()))
                else:
                    if not db.execute("UPDATE operator_requests SET state='WITHDRAWN' WHERE id=? AND state='WAITING'",
                                      (target,)).rowcount:
                        raise ControlError("Δεν υπάρχει αίτημα σε αναμονή.", 409)
            new_revision = rev + 1
            db.execute("UPDATE operator_state SET revision=? WHERE id=1", (new_revision,))
            db.execute("INSERT INTO operator_audit VALUES(?,?,?,?,?,?,?)",
                       (rid, digest, new_revision, action, target, value, time.time()))
            db.commit()
            return {"revision": new_revision, "replayed": False}
        except Exception:
            db.rollback()
            raise


def pending_requests(path):
    with closing(connect(path, "ro")) as db:
        return [r[0] for r in db.execute("SELECT id FROM operator_requests WHERE state='WAITING' ORDER BY created,id")]


def settle_requests(path, catalog):
    with closing(connect(path, "rw")) as db:
        db.execute("BEGIN IMMEDIATE")
        for (id,) in db.execute("SELECT id FROM operator_requests WHERE state='WAITING'").fetchall():
            if db.execute("SELECT 1 FROM backlog WHERE id=?", (id,)).fetchone():
                db.execute("UPDATE operator_requests SET state='QUEUED' WHERE id=?", (id,))
            elif id not in catalog:
                db.execute("UPDATE operator_requests SET state='UNAVAILABLE' WHERE id=?", (id,))
        db.commit()


def local_catalog(cfg):
    """Read the installed, validated catalog without fetching or updating refs."""
    if cfg.get("self_development_enabled") is not True:
        return {}
    import self_development as sd
    root, base = sd.config(cfg)
    ref = sd.git(root, "rev-parse", "--verify", sd.CATALOG_REF, check=False)
    commit = sd.oid(ref.stdout.decode().strip()) if ref.returncode == 0 else base
    sd.validate_catalog_ref(root, base, commit)
    return {t["id"]: {"objective": t["objective"], "depends": t["depends"]}
            for t in sd.reviewed_specs(root, commit, cfg)}


def model_set(p, cfg):
    from multi_models import load
    from oauth_transport import private_read
    result = {(m["provider"], m["model"]) for m in load(p, cfg)}
    if not (p / "multi-models.json").exists():
        from provider_dispatch import eligible, attestations
        a = attestations(p)
        for provider in eligible(p, cfg):
            if provider != "gemini":
                result.add((provider, a[provider]["model"]))
    if cfg.get("free_only") is True and cfg.get("billing_disabled_confirmed") is True:
        try:
            if private_read(p / "gemini.key").strip():
                result.add(FIXED)
        except OSError:
            pass
    return result


def retry_safe(cfg, task_id, payload):
    """Refuse a replay if the development ref moved since the failed claim."""
    import self_development as sd
    if cfg.get("self_development_enabled") is not True:
        return False
    root, base = sd.config(cfg)
    try:
        parent = sd.oid(payload["parent"])
        current = sd.git(root, "rev-parse", "--verify", sd.BRANCH, check=False)
        return (payload.get("self_task") == task_id and current.returncode == 0
                and sd.oid(current.stdout.decode().strip()) == parent
                and sd.git(root, "merge-base", "--is-ancestor", base, parent, check=False).returncode == 0)
    except (KeyError, ValueError, OSError):
        return False
