"""Durable quota backoff for self-development without replaying reservations."""
import json
import secrets
import time
import worker_control as control
from contextlib import closing
from parallel_backlog import ParallelBacklog, LANES
from self_promotion import parallelism


class SelfQueue(ParallelBacklog):
    def __init__(self, path, self_parallelism=1):
        self.self_parallelism = parallelism(self_parallelism)
        super().__init__(path)
        with closing(self.connect()) as c:
            c.execute("CREATE TABLE IF NOT EXISTS self_backoff "
                      "(id TEXT PRIMARY KEY, attempts INTEGER NOT NULL, not_before REAL NOT NULL, reason TEXT NOT NULL)")
            c.execute("CREATE TABLE IF NOT EXISTS self_repair_history "
                      "(id TEXT NOT NULL, attempt INTEGER NOT NULL, previous_result TEXT NOT NULL, "
                      "PRIMARY KEY(id,attempt))")

    def self_repair_attempt(self, task_id):
        with closing(self.connect()) as c:
            row = c.execute("SELECT MAX(attempt) FROM self_repair_history WHERE id=?", (task_id,)).fetchone()
            return row[0] or 0

    def self_attempt(self, task_id):
        with closing(self.connect()) as c:
            row = c.execute("SELECT attempts FROM self_backoff WHERE id=?", (task_id,)).fetchone()
            with_retry = c.execute("SELECT count FROM operator_retries WHERE id=?", (task_id,)).fetchone()
            backoff = row[0] if row else 0
            if not 0 <= backoff < 100000000:
                raise ValueError("self attempt exhausted")
            return backoff + (with_retry[0] * 100000000 if with_retry else 0)

    def self_waiting(self):
        with closing(self.connect()) as c:
            return c.execute("SELECT s.id,s.reason FROM self_backoff s JOIN backlog b ON b.id=s.id "
                             "WHERE b.state='PENDING' ORDER BY s.id").fetchall()

    def finish(self, task_id, token, result):
        if result.get("status") != "DEFERRED":
            return super().finish(task_id, token, result)
        if not task_id.startswith("HW-SD-") or result.get("reason") not in ("capacity", "provider"):
            raise ValueError("invalid deferral")
        with closing(self.connect()) as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT attempts FROM self_backoff WHERE id=?", (task_id,)).fetchone()
            attempt = (row[0] if row else 0) + 1
            delay = min(21600, 900 * (2 ** min(attempt - 1, 5)))
            changed = c.execute("UPDATE backlog SET state='PENDING',token=NULL,result=NULL "
                                "WHERE id=? AND token=? AND state='RUNNING'", (task_id, token)).rowcount
            if not changed:
                c.rollback()
                return False
            c.execute("INSERT OR REPLACE INTO self_backoff VALUES (?,?,?,?)",
                      (task_id, attempt, time.time() + delay, result["reason"]))
            c.commit()
            return True

    def claim_lane(self, lane):
        if lane not in LANES:
            raise ValueError("lane")
        with closing(self.connect()) as c:
            c.execute("BEGIN IMMEDIATE")
            entries = c.execute(
                "SELECT state,payload FROM backlog WHERE state IN ('RUNNING','INTERRUPTED')").fetchall()
            active = [json.loads(r[1]) for r in entries]
            if any(state == "INTERRUPTED" and json.loads(raw).get("lane") == lane
                   for state, raw in entries):
                return None
            in_lane = [a for a in active if a.get("lane") == lane]
            limit = control.effective_limit(c, self.self_parallelism) if lane == "free-api" else 1
            if len(in_lane) >= limit:
                return None
            rows = c.execute("SELECT b.id,b.payload,b.deps FROM backlog b "
                             "LEFT JOIN self_backoff s ON b.id=s.id "
                             "WHERE b.state='PENDING' AND (s.not_before IS NULL OR s.not_before<=?) "
                             "ORDER BY " + control.priority_order_sql().replace("backlog.id", "b.id").replace("backlog.priority", "b.priority"), (time.time(),)).fetchall()
            for task_id, raw, deps in rows:
                payload = json.loads(raw)
                if payload.get("lane") != lane or not control.claim_allowed(c, payload):
                    continue
                # Extra slots are exclusively for independent self-development tasks.
                if in_lane and (not payload.get("self_task") or
                                any(not a.get("self_task") for a in in_lane)):
                    continue
                if any(a.get("repository") == payload["repository"] and
                       {f.casefold() for f in a.get("files", [])} &
                       {f.casefold() for f in payload["files"]} for a in active):
                    continue
                if not all(c.execute("SELECT state FROM backlog WHERE id=?", (d,)).fetchone()
                           == ("PASS",) for d in json.loads(deps)):
                    continue
                token = secrets.token_hex(16)
                c.execute("UPDATE backlog SET state='RUNNING',token=? WHERE id=?", (token, task_id))
                c.commit()
                return task_id, payload, token
            c.commit()
            return None

