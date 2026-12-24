import json, sqlite3, re, logging
from contextlib import closing
from datetime import datetime, timezone
from shared_budget import MAX_DAILY_CALLS

REPO = "babis96/Hybrid-AI-Worker"
BRANCH = "implementation/worker-status"
STATES = ("PENDING", "RUNNING", "INTERRUPTED", "PASS", "FAIL")

def snapshot(q, db, limit):
    if type(limit) is not int or not 1 <= limit <= MAX_DAILY_CALLS:
        raise ValueError("invalid daily limit")
    counts = dict.fromkeys(STATES, 0)
    active, results = [], []
    with closing(q.connect()) as c:
        c.execute("BEGIN")
        for state, n in c.execute("SELECT state,count(*) FROM backlog GROUP BY state"):
            if state in counts: counts[state] = n
        for id, state, lane in c.execute("SELECT id,state,json_extract(payload,'$.lane') FROM backlog WHERE state IN ('RUNNING','PASS','FAIL') ORDER BY rowid DESC LIMIT 100"):
            if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", id): continue
            item = {"id": id, "state": state}
            if lane in ("free-api","scheduled"): item["lane"] = lane
            (active if state == "RUNNING" else results).append(item)
        c.rollback()
    used = None
    if db.exists():
        with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro", uri=True, timeout=10)) as c:
            c.execute("BEGIN")
            tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            used = 0
            if "budget" in tables:
                used += c.execute("SELECT coalesce(sum(used),0) FROM budget WHERE day=date('now')").fetchone()[0]
            if "ai22" in tables:
                used += c.execute("SELECT count(*) FROM ai22 WHERE day=date('now')").fetchone()[0]
            c.rollback()
    return {"schema":1,"heartbeat":datetime.now(timezone.utc).isoformat(),"backlog":counts,"active":active,"results":results,"quota":{"used":used,"limit":limit,"remaining":None if used is None else max(0,limit-used)}}

def publish(remote, status):
    if remote.is_private(REPO) is not True: raise ValueError("private repository required")
    plan = {"repository":REPO,"branch":BRANCH,"parent":remote.head(REPO,BRANCH),"message":"Worker heartbeat [skip ci]","files":{"WORKER_STATUS.json":json.dumps(status,sort_keys=True,indent=2)+"\n"}}
    return remote.compare_and_swap(plan)

def loop(stop, q, db, limit, remote, interval=300):
    while not stop.is_set():
        try: publish(remote,snapshot(q,db,limit))
        except Exception: logging.warning("Worker status publication failed")
        stop.wait(interval)
