#!/usr/bin/env python3
"""Install or serve a loopback-only bridge for the private Hybrid Worker site."""
import argparse
from contextlib import closing
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import sqlite3
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler, Request

ORIGIN = "https://hybrid-worker-control-20261230.anast-stathopoulos.chatgpt.site"
UPSTREAM = "http://127.0.0.1:8765"
PORT = 8766
ACTIONS = frozenset(("dispatch.pause", "dispatch.resume", "self.pause", "self.resume",
    "limit.set", "model.disable", "model.enable", "provider.disable", "provider.enable",
    "task.cancel", "task.restore", "task.retry", "task.priority", "catalog.request",
    "catalog.withdraw"))
PERIODS = {"24h", "7d", "30d", "all"}
CONFIG = Path.home() / ".config/hybrid-worker"
KEY = CONFIG / "site-bridge.key"
UNIT = Path.home() / ".config/systemd/user/hybrid-worker-site-bridge.service"
SERVICE = "hybrid-worker-site-bridge.service"
MARKER = "# Managed by Hybrid Worker site bridge v1"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

OPENER = build_opener(ProxyHandler({}), NoRedirect())

def upstream(path, data=None, headers=None):
    if not (path in ("/healthz", "/api/control", "/manage") or
            re.fullmatch(r"/api/usage\?period=(24h|7d|30d|all)", path)):
        raise ValueError("invalid upstream path")
    req = Request(UPSTREAM + path, data=data, headers=headers or {})
    try:
        with OPENER.open(req, timeout=30) as resp:
            body = resp.read(4_000_001)
            if len(body) > 4_000_000:
                raise ValueError("response too large")
            return resp.status, body
    except HTTPError as exc:
        return exc.code, exc.read(8192)

def checked_json(path):
    code, body = upstream(path)
    if code != 200:
        raise RuntimeError("local dashboard unavailable")
    return json.loads(body)

def read_key():
    st = KEY.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise RuntimeError("bridge key must be a private regular file")
    key = KEY.read_text().strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{40,100}", key):
        raise RuntimeError("invalid bridge key")
    return key

def valid_action(obj):
    return (type(obj) is dict and set(obj) == {"request_id", "revision", "action", "target", "value"}
        and isinstance(obj["request_id"], str) and re.fullmatch(r"[a-f0-9]{32}", obj["request_id"])
        and type(obj["revision"]) is int and obj["revision"] >= 0
        and isinstance(obj["action"], str) and obj["action"] in ACTIONS)

def read_overview(control):
    """Read the same bounded ledger evidence used by the local dashboard."""
    path = CONFIG / "ledger.db"
    try:
        uri = path.resolve(strict=True).as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=3)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            if not db.execute("SELECT 1 FROM worker_migrations WHERE name='provider-ledger-v1'").fetchone():
                return None
            used = db.execute("SELECT used FROM budget WHERE day=date('now')").fetchone()
            daily = (used[0] if used else 0) + db.execute(
                "SELECT COUNT(*) FROM ai22 WHERE day=date('now')").fetchone()[0]
            if daily < 0:
                return None
            db.create_function("sha256text", 1, lambda x: hashlib.sha256(x.encode()).hexdigest(), deterministic=True)
            rows = db.execute(
                "SELECT r.identity,r.provider,r.model,e.status FROM reservations r "
                "LEFT JOIN model_events e ON e.ticket=sha256text(r.identity) "
                "AND e.provider=r.provider AND e.model=r.model "
                "WHERE r.created>? AND r.identity LIKE '%::%::%'",
                (time.time() - 30 * 86400,))
            states = {t["id"]: t["state"] for t in control["tasks"]}
            approved = {tuple(m) for m in control["models"]}
            models = {}
            pattern = re.compile(r"([A-Za-z0-9][A-Za-z0-9_.-]{0,99})::([0-9]{1,9})::([a-f0-9]{20})")
            for identity, provider, model, status in rows:
                match = pattern.fullmatch(identity) if isinstance(identity, str) else None
                if not match or match[1] not in states or (provider, model) not in approved:
                    continue
                digest = hashlib.sha256((provider + "::" + model).encode()).hexdigest()[:20]
                if match[3] != digest:
                    continue
                entry = models.setdefault((provider, model), {"provider": provider, "model": model,
                    "valid": 0, "failed": 0, "unknown": 0, "task_ids": set()})
                entry["task_ids"].add(match[1])
                entry["unknown" if status is None else "valid" if status == "pass" else "failed"] += 1
            result = []
            for entry in models.values():
                tasks = entry.pop("task_ids")
                entry.update(tasks=len(tasks), task_pass=sum(states[t] == "PASS" for t in tasks),
                             task_fail=sum(states[t] == "FAIL" for t in tasks))
                result.append(entry)
            db.rollback()
            return {"daily_reserved": daily, "daily_limit": 450, "models": result}
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError):
        return None

def handler_for(key, origin=ORIGIN, port=PORT):
    class Handler(BaseHTTPRequestHandler):
        server_version = "HybridSiteBridge/1"
        def log_message(self, *args):
            pass
        def permitted(self):
            return (self.headers.get("Host") == "127.0.0.1:" + str(port)
                    and self.headers.get("Origin") == origin)
        def authenticated(self):
            return self.permitted() and hmac.compare_digest(
                self.headers.get("Authorization", ""), "Bearer " + key)
        def send_json(self, code, value):
            data = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Vary", "Origin")
            self.send_header("X-Content-Type-Options", "nosniff")
            if self.permitted():
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
                self.send_header("Access-Control-Allow-Private-Network", "true")
            self.end_headers()
            self.wfile.write(data)
        def do_OPTIONS(self):
            if not self.permitted():
                return self.send_json(403, {"error": "origin denied"})
            self.send_json(200, {})
        def do_GET(self):
            if not self.authenticated():
                return self.send_json(403, {"error": "access denied"})
            url = urlsplit(self.path)
            try:
                if url.path == "/snapshot":
                    query = parse_qs(url.query, max_num_fields=2)
                    period = query.get("period", ["24h"])[0]
                    if period not in PERIODS or set(query) - {"period"}:
                        return self.send_json(400, {"error": "invalid period"})
                    health = checked_json("/healthz")
                    if health.get("service") != "hybrid-worker-dashboard-v6" or not health.get("ready"):
                        raise RuntimeError("incompatible local dashboard")
                    control = checked_json("/api/control")
                    usage = checked_json("/api/usage?period=" + period)
                    return self.send_json(200, {"health": health, "control": control,
                        "usage": usage, "overview": read_overview(control), "period": period, "captured_at": int(time.time())})
                return self.send_json(404, {"error": "not found"})
            except (OSError, ValueError, RuntimeError, URLError):
                return self.send_json(503, {"error": "local dashboard unavailable"})
        def do_POST(self):
            if not self.authenticated():
                return self.send_json(403, {"error": "access denied"})
            if self.path != "/action":
                return self.send_json(404, {"error": "not found"})
            try:
                if self.headers.get("Transfer-Encoding") or self.headers.get_content_type() != "application/json":
                    raise ValueError()
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 8192:
                    raise ValueError()
                self.connection.settimeout(10)
                obj = json.loads(self.rfile.read(size))
                if not valid_action(obj):
                    raise ValueError()
                code, page = upstream("/manage")
                token = re.search(rb'name="csrf-token" content="([A-Za-z0-9_-]+)"', page)
                if code != 200 or not token:
                    raise RuntimeError("local control unavailable")
                code, body = upstream("/api/control", json.dumps(obj).encode(), {
                    "Content-Type": "application/json", "Origin": UPSTREAM,
                    "X-CSRF-Token": token[1].decode()})
                return self.send_json(code, json.loads(body))
            except (ValueError, UnicodeError):
                return self.send_json(400, {"error": "invalid request"})
            except (OSError, RuntimeError, URLError):
                return self.send_json(503, {"error": "change not confirmed; refresh before retrying"})
    return Handler

def install():
    health = checked_json("/healthz")
    if health.get("service") != "hybrid-worker-dashboard-v6" or not health.get("ready"):
        raise RuntimeError("Hybrid Worker dashboard v6 must be running on port 8765")
    if not shutil.which("systemctl"):
        raise RuntimeError("systemctl is required")
    subprocess.run(["systemctl", "--user", "show-environment"], check=True, stdout=subprocess.DEVNULL)
    if UNIT.exists() and MARKER not in UNIT.read_text():
        raise RuntimeError("existing service unit belongs to another installation")
    CONFIG.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        fd = os.open(KEY, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_urlsafe(48) + "\n")
    read_key()
    source = Path(__file__).read_bytes()
    digest = hashlib.sha256(source).hexdigest()
    directory = Path.home() / ".local/share/hybrid-worker/site-bridge" / digest
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    dest = directory / "bridge.py"
    if not dest.exists():
        with dest.open("xb") as f:
            f.write(source)
        dest.chmod(0o600)
    elif dest.read_bytes() != source:
        raise RuntimeError("existing bridge content mismatch")
    UNIT.parent.mkdir(parents=True, exist_ok=True)
    python = str(Path(sys.executable).resolve())
    # systemd executable paths may contain spaces and percent specifiers.
    def quote(s):
        return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%") + '"'
    unit = (MARKER + "\n[Unit]\nDescription=Hybrid Worker private site bridge\n"
        "[Service]\nType=simple\nExecStart=" + quote(python) + " -B " + quote(dest) +
        " --serve\nRestart=on-failure\nRestartSec=5\nNoNewPrivileges=true\n"
        "[Install]\nWantedBy=default.target\n")
    tmp = UNIT.with_suffix(".tmp-" + secrets.token_hex(8))
    with tmp.open("x") as f:
        f.write(unit)
    os.replace(tmp, UNIT)
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "--user", "enable", SERVICE], check=True)
    subprocess.run(["systemctl", "--user", "restart", SERVICE], check=True)
    for _ in range(20):
        if subprocess.run(["systemctl", "--user", "is-active", "--quiet", SERVICE]).returncode == 0:
            try:
                req = Request("http://127.0.0.1:8766/snapshot?period=24h",
                    headers={"Origin": ORIGIN, "Authorization": "Bearer " + read_key()})
                with OPENER.open(req, timeout=35) as response:
                    snapshot = json.load(response)
                if snapshot.get("health", {}).get("service") == "hybrid-worker-dashboard-v6":
                    print("Site bridge active. Local dashboard verified. Pair using the private key in " + str(KEY))
                    return
            except (OSError, ValueError, URLError):
                pass
        time.sleep(0.5)
    raise RuntimeError("bridge did not verify; inspect journalctl --user -u " + SERVICE)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true")
    args = parser.parse_args()
    if args.serve:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), handler_for(read_key()))
        server.daemon_threads = True
        server.serve_forever()
    else:
        install()

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, URLError) as exc:
        print("Site bridge setup failed: " + type(exc).__name__ + ": " + str(exc), file=sys.stderr)
        sys.exit(1)
