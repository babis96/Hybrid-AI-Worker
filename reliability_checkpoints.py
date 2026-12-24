import hashlib, json, os, pathlib, tempfile, time

def classify_failure(reason: str, exit_code=None) -> str:
    r = (reason or "").lower()
    if any(k in r for k in ("interrupted", "timeout", "connection", "service", "lock", "permission", "missing reservation", "receipt mismatch", "pathlike", "fspath", "not 'dict'")):
        return "infrastructure_failure"
    if any(k in r for k in ("parse", "schema", "repeated patch", "invalid json", "anchor", "sha256")):
        return "model_failure"
    return "qa_failure"

def atomic_write_json(path: pathlib.Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(data, indent=2, sort_keys=True) + "\n").encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, path)
        os.chmod(path, 0o600)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise

def write_checkpoint(cfg_dir: pathlib.Path, task_id: str, stage: str, status: str, meta: dict) -> pathlib.Path:
    cp_path = cfg_dir / "checkpoints" / f"{task_id}.json"
    existing = {}
    if cp_path.exists():
        try:
            existing = json.loads(cp_path.read_text(encoding="utf-8"))
        except Exception:
            existing = {}
    stages = existing.get("stages", {})
    stages[stage] = {
        "status": status,
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "meta": meta,
    }
    payload = {
        "task_id": task_id,
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "last_stage": stage,
        "failure_class": classify_failure(str(meta.get("reason", ""))) if status == "FAIL" else None,
        "stages": stages,
    }
    atomic_write_json(cp_path, payload)
    return cp_path

def record_worker_heartbeat(cfg_dir: pathlib.Path, seq: int, service_state: str, quota_used: int, daily_limit: int) -> dict:
    ws_path = cfg_dir / "WORKER_STATUS.json"
    prev = {}
    if ws_path.exists():
        try:
            prev = json.loads(ws_path.read_text(encoding="utf-8"))
        except Exception:
            prev = {}
    history = list(prev.get("heartbeats", []))
    entry = {
        "seq": seq,
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "service_state": service_state,
        "quota_used": quota_used,
        "daily_limit": daily_limit,
        "shared_hard_cap": 450,
        "free_only": True,
        "billing_disabled_confirmed": True,
        "github_delivery_enabled": False,
    }
    history.append(entry)
    history = history[-10:]
    doc = {
        "worker_id": "hybrid-worker.service",
        "heartbeat_count": len(history),
        "consecutive_certified": len(history) >= 2 and history[-1]["seq"] == history[-2]["seq"] + 1,
        "latest": entry,
        "heartbeats": history,
    }
    doc["doc_sha256"] = hashlib.sha256(json.dumps(doc, sort_keys=True).encode("utf-8")).hexdigest()
    atomic_write_json(ws_path, doc)
    return doc


def check_heartbeat_health(cfg_dir: pathlib.Path, max_age_sec: int = 900) -> dict:
    ws_path = cfg_dir / "WORKER_STATUS.json"
    if not ws_path.exists():
        return {"healthy": False, "reason": "missing_worker_status", "age_sec": None}
    try:
        data = json.loads(ws_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"healthy": False, "reason": f"corrupt_worker_status:{type(exc).__name__}", "age_sec": None}
    latest = data.get("latest") or {}
    ts = latest.get("ts")
    if not ts:
        return {"healthy": False, "reason": "missing_ts", "age_sec": None}
    try:
        import datetime
        dt = datetime.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
        age = (datetime.datetime.now(datetime.timezone.utc) - dt).total_seconds()
    except Exception:
        return {"healthy": False, "reason": "invalid_ts", "age_sec": None}
    stale = age > max_age_sec
    return {
        "healthy": (not stale) and bool(data.get("consecutive_certified")),
        "stale": stale,
        "age_sec": int(age),
        "seq": latest.get("seq"),
        "quota_used": latest.get("quota_used"),
    }
