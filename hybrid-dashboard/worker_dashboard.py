#!/usr/bin/env python3
"""Local, read-only view of the Hybrid Worker ledger and task queue."""
import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
import re
import sqlite3
import subprocess
import sys
import threading
import time

RUNTIME_SHA = "03e2c0055b764f2dd6cb4ba20460e91a4bf8bd25"
VERSION = "hybrid-worker-dashboard-v2"
PORT = 8765
WINDOW = 30 * 86400
TASK_TICKET = re.compile(r"([A-Za-z0-9][A-Za-z0-9_.-]{0,99})::([0-9]{1,9})::([a-f0-9]{20})")
SAFE_STATUS = re.compile(r"[a-z0-9_]{1,40}")
TASK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")


def verify_runtime(path, expected_sha=RUNTIME_SHA):
    """Only import code from the reviewed, clean worker snapshot."""
    if not re.fullmatch(r"[a-f0-9]{40}", expected_sha):
        raise ValueError("invalid runtime SHA")
    path = path.resolve(strict=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null",
               GIT_NO_REPLACE_OBJECTS="1", GIT_TERMINAL_PROMPT="0")
    def git(*args):
        return subprocess.run(
            ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
             "-C", str(path), *args], env=env, text=True, capture_output=True,
            timeout=15, check=True).stdout.strip()
    if git("rev-parse", "HEAD") != expected_sha or git("status", "--porcelain", "--untracked-files=no"):
        raise ValueError("worker runtime is not the reviewed snapshot")
    return path


def ro(path):
    db = sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=ro", uri=True, timeout=3)
    db.execute("PRAGMA query_only=ON")
    return db


def safe_status(value):
    return value if isinstance(value, str) and SAFE_STATUS.fullmatch(value) else "unknown"


def model_digest(provider, model):
    return hashlib.sha256((provider + "::" + model).encode()).hexdigest()[:20]


def utc_stamp(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if ts else "—"


def readiness(model, data, now, payload_size):
    """Estimate admission for the same synthetic payload used by the smoke test."""
    p, name, group, lim = (model[k] for k in ("provider", "model", "group", "limits"))
    if data["groups"].get(p, group) != group:
        return "Ασυμφωνία λογαριασμού"
    if data["cool"].get(p, 0) > now:
        return "Αναμονή παρόχου"
    if data["health"].get((p, name), 0) > now:
        return "Αναμονή μοντέλου"
    if payload_size > model["max_input_bytes"]:
        return "Όριο εισόδου"
    tokens = 2 * payload_size + model["max_output_tokens"] + 2048
    day = [r for r in data["reservations"] if r[0] == group]
    minute = [r for r in day if r[1] > now - 60]
    if len(day) + 1 > lim["requests_day"] or sum(r[3] for r in day) + model["units_per_call"] > lim["units_day"]:
        return "Ημερήσιο όριο"
    if sum(r[2] for r in day) + tokens > lim["tokens_day"]:
        return "Ημερήσιο όριο tokens"
    if len(minute) + 1 > lim["requests_minute"] or sum(r[2] for r in minute) + tokens > lim["tokens_minute"]:
        return "Όριο λεπτού παρόχου"
    if data["today"] < 0 or data["today"] >= 450 or data["minute_count"] >= 15 or data["minute_tokens"] + tokens > 250000:
        return "Κοινό όριο"
    return "Έτοιμο τοπικά"



USAGE_FIELDS = ("input_tokens", "output_tokens", "total_tokens", "cached_tokens",
                "reasoning_tokens", "tool_input_tokens", "billed_input_tokens", "billed_output_tokens")
PERIODS = {"24h": 86400, "7d": 7 * 86400, "30d": 30 * 86400, "all": None}


def usage_summary(db, now):
    """Aggregates provider receipts, preserving NULL for unavailable counters."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='usage_receipts'").fetchone():
        return {"available": False, "periods": {}}
    fields = ("COUNT(*),COUNT(total_tokens),"
              + ",".join("SUM(" + f + ")" for f in USAGE_FIELDS)
              + ",SUM(CASE WHEN total_basis='sum_components' THEN 1 ELSE 0 END),"
              + ",".join("COUNT(" + f + ")" for f in USAGE_FIELDS))
    def stats(row):
        return {"requests": row[0], "known_total": row[1],
                "tokens": dict(zip(USAGE_FIELDS, row[2:2 + len(USAGE_FIELDS)])),
                "derived": row[2 + len(USAGE_FIELDS)] or 0,
                "field_counts": dict(zip(USAGE_FIELDS, row[3 + len(USAGE_FIELDS):]))}
    out = {}
    for period, seconds in PERIODS.items():
        where, args = ("WHERE started>=? AND started<=?", (now - seconds, now)) if seconds else (
            "WHERE started<=?", (now,))
        total = stats(db.execute("SELECT " + fields + " FROM usage_receipts " + where, args).fetchone())
        states = dict(db.execute("SELECT state,COUNT(*) FROM usage_receipts " + where + " GROUP BY state", args))
        models = [{"provider": r[0], "model": r[1], **stats(r[2:])} for r in db.execute(
            "SELECT provider,model," + fields + " FROM usage_receipts " + where +
            " GROUP BY provider,model ORDER BY COUNT(*) DESC,provider,model", args)]
        tasks = [{"task": r[0], **stats(r[1:])} for r in db.execute(
            "SELECT task_id," + fields + " FROM usage_receipts " + where +
            " AND kind='task' AND task_id IS NOT NULL GROUP BY task_id "
            "ORDER BY MAX(started) DESC LIMIT 50", args) if TASK_ID.fullmatch(r[0])]
        providers = [{"provider": r[0], **stats(r[1:])} for r in db.execute(
            "SELECT provider," + fields + " FROM usage_receipts " + where +
            " GROUP BY provider ORDER BY COUNT(*) DESC,provider", args)]
        recent = [{"provider": r[0], "model": r[1], "reported_model": r[2], "task": r[3],
                   "kind": r[4], "started": r[5], "state": r[6], "total_tokens": r[7],
                   "basis": r[8]} for r in db.execute(
            "SELECT provider,model,reported_model,task_id,kind,started,state,total_tokens,total_basis "
            "FROM usage_receipts " + where + " ORDER BY started DESC LIMIT 50", args)]
        daily = [{"day": r[0], **stats(r[1:])} for r in db.execute(
            "SELECT strftime('%Y-%m-%d',started,'unixepoch') AS day," + fields +
            " FROM usage_receipts " + where + " GROUP BY day ORDER BY day DESC LIMIT 31", args)]
        out[period] = {"total": total, "states": states, "providers": providers,
                       "models": models, "tasks": tasks, "recent": recent, "daily": daily}
    return {"available": True, "periods": out}

def collect(config, models, now=None, payload_size=300):
    now = time.time() if now is None else now
    day = datetime.fromtimestamp(now, timezone.utc).date().isoformat()
    with closing(ro(config / "ledger.db")) as db:
        db.execute("BEGIN")
        if not db.execute("SELECT 1 FROM worker_migrations WHERE name='provider-ledger-v1'").fetchone():
            raise ValueError("ledger migration unavailable")
        used = db.execute("SELECT used FROM budget WHERE day=?", (day,)).fetchone()
        count = db.execute("SELECT COUNT(*) FROM ai22 WHERE day=?", (day,)).fetchone()[0]
        total = db.execute("SELECT COALESCE(SUM(used),0) FROM budget").fetchone()[0]
        total += db.execute("SELECT COUNT(*) FROM ai22").fetchone()[0]
        rate = db.execute("SELECT COUNT(*),COALESCE(SUM(tokens),0) FROM api_rate WHERE ts>?", (now - 60,)).fetchone()
        data = {
            "today": (used[0] if used else 0) + count,
            "minute_count": rate[0], "minute_tokens": rate[1],
            "groups": dict(db.execute("SELECT provider,account_group FROM account_groups")),
            "cool": dict(db.execute("SELECT provider,until FROM cooldowns")),
            "health": {(p, m): until for p, m, until in db.execute(
                "SELECT provider,model,until FROM model_health WHERE until>?", (now,))},
            "reservations": list(db.execute(
                "SELECT account_group,created,tokens,units FROM reservations WHERE created>?", (now - 86400,))),
        }
        recent_usage = dict(((p, m), n) for p, m, n in db.execute(
            "SELECT provider,model,COUNT(*) FROM reservations WHERE created>? GROUP BY provider,model",
            (now - 86400,)))
        latest = {(p, m): (safe_status(st), ts) for p, m, st, ts in db.execute(
            "SELECT provider,model,status,ts FROM (SELECT provider,model,status,ts,"
            "ROW_NUMBER() OVER (PARTITION BY provider,model ORDER BY ts DESC,ticket DESC) AS n "
            "FROM model_events WHERE ts>?) WHERE n=1", (now - WINDOW,))}
        db.create_function("sha256text", 1, lambda s: hashlib.sha256(s.encode()).hexdigest(), deterministic=True)
        attempts = []
        for ticket, p, m, ts, st in db.execute(
            "SELECT r.identity,r.provider,r.model,r.created,e.status FROM reservations r "
            "LEFT JOIN model_events e ON e.ticket=sha256text(r.identity) "
            "AND e.provider=r.provider AND e.model=r.model "
            "WHERE r.created>? AND r.identity LIKE '%::%::%' ORDER BY r.created DESC",
            (now - WINDOW,)):
            match = TASK_TICKET.fullmatch(ticket)
            if match and match[3] == model_digest(p, m):
                attempts.append((match[1], p, m, ts, safe_status(st) if st is not None else "unrecorded"))
        usage = usage_summary(db, now)
        db.rollback()

    with closing(ro(config / "service-backlog.db")) as q:
        states = {i: state for i, state in q.execute("SELECT id,state FROM backlog")
                  if isinstance(i, str) and TASK_ID.fullmatch(i)}
    by_model = {}
    linked = []
    for task, p, m, ts, st in attempts:
        if task not in states:
            continue
        stats = by_model.setdefault((p, m), {"tasks": set(), "valid": 0, "failed": 0, "unknown": 0})
        stats["tasks"].add(task)
        stats["valid" if st == "pass" else "unknown" if st == "unrecorded" else "failed"] += 1
        linked.append((task, p, m, ts, st, states[task]))
    rows = []
    for model in models:
        key = (model["provider"], model["model"])
        stats = by_model.get(key, {"tasks": set(), "valid": 0, "failed": 0, "unknown": 0})
        outcomes = Counter(states[t] for t in stats["tasks"])
        rows.append({"provider": key[0], "model": key[1],
                     "ready": readiness(model, data, now, payload_size),
                     "usage": recent_usage.get(key, 0), "last": latest.get(key),
                     "tasks": len(stats["tasks"]), "valid": stats["valid"],
                     "failed": stats["failed"], "unknown": stats["unknown"],
                     "task_pass": outcomes["PASS"], "task_fail": outcomes["FAIL"]})
    return {"now": now, "usage": usage, "today": data["today"], "total": total,
            "tokens24": sum(r[2] for r in data["reservations"]),
            "requests24": len(data["reservations"]), "models": rows,
            "task_count": len({r[0] for r in linked}), "attempts": linked[:30],
            "states": Counter(states.values()),
            "queue": sorted((i, st) for i, st in states.items()
                            if st in ("PENDING", "RUNNING", "INTERRUPTED"))[:30]}


def worker_state():
    try:
        p = subprocess.run(["systemctl", "--user", "show", "hybrid-worker.service",
                            "--property=ActiveState", "--value"], capture_output=True,
                           text=True, timeout=3, check=True)
        return {"active": "Ενεργός", "inactive": "Ανενεργός", "failed": "Σφάλμα"}.get(
            p.stdout.strip(), "Άγνωστη")
    except (OSError, subprocess.SubprocessError):
        return "Άγνωστη"


def esc(value):
    return html.escape(str(value), quote=True)


def status_label(value):
    return {"pass": "Έγκυρη", "invalid": "Μη έγκυρη", "invalid_json": "Μη έγκυρο JSON",
            "network": "Σφάλμα απόκρισης", "unrecorded": "Χωρίς καταγραφή",
            "PASS": "Ολοκληρώθηκε", "FAIL": "Απέτυχε", "PENDING": "Σε αναμονή",
            "RUNNING": "Σε εξέλιξη", "INTERRUPTED": "Διακόπηκε"}.get(value, value)


def render(view, service, period="24h"):
    ready = sum(m["ready"] == "Έτοιμο τοπικά" for m in view["models"])
    def number(n):
        return f"{n:,}".replace(",", ".")
    usage = view.get("usage", {})
    period = period if period in PERIODS else "24h"
    selected = usage.get("periods", {}).get(period, {})
    total = selected.get("total", {})
    def token_text(n):
        return "—" if n is None else number(n)
    def metric(row, field):
        return token_text(row.get("tokens", {}).get(field))
    def coverage(row):
        return str(row.get("known_total", 0)) + "/" + str(row.get("requests", 0))
    def token_details(row):
        counts = row.get("field_counts", {})
        coverage_text = (f'Είσοδος {counts.get("input_tokens",0)}/{row.get("requests",0)}'
                         f' · Έξοδος {counts.get("output_tokens",0)}/{row.get("requests",0)}')
        return (f'Είσοδος {metric(row, "input_tokens")} · Έξοδος {metric(row, "output_tokens")}'
                f'<br>Cache {metric(row, "cached_tokens")} · Σκέψη {metric(row, "reasoning_tokens")}'
                f'<br>Εργαλεία {metric(row, "tool_input_tokens")}'
                f'<br>Χρεώσιμα μον. εισ./εξ. {metric(row, "billed_input_tokens")} / '
                f'{metric(row, "billed_output_tokens")}<br>Κάλυψη πεδίων {coverage_text}')
    model_usage = {(r["provider"], r["model"]): r for r in selected.get("models", [])}
    usage_rows = []
    for r in selected.get("models", []):
        usage_rows.append(f'<tr><td>{esc(r["provider"])}<br><b>{esc(r["model"])}</b></td>'
                          f'<td>{number(r["requests"])}</td><td>{metric(r, "total_tokens")}<br>'
                          f'<small>Με σύνολο {coverage(r)} · αθροίσματα {r["derived"]}</small></td>'
                          f'<td><small>{token_details(r)}</small></td></tr>')
    task_usage = []
    for r in selected.get("tasks", []):
        task_usage.append(f'<tr><td>{esc(r["task"])}</td><td>{number(r["requests"])}</td>'
                          f'<td>{metric(r, "total_tokens")}</td><td>{coverage(r)}</td></tr>')
    periods = " · ".join(f'<a href="/?period={key}">{label}</a>' for key, label in
                         (("24h", "24 ώρες"), ("7d", "7 ημέρες"), ("30d", "30 ημέρες"), ("all", "Όλα")))
    states = selected.get("states", {})
    provider_rows = []
    for r in selected.get("providers", []):
        provider_rows.append(f'<tr><td>{esc(r["provider"])}</td><td>{number(r["requests"])}</td>'
                             f'<td>{metric(r, "total_tokens")}</td><td>{coverage(r)}</td></tr>')
    receipt_rows = []
    for r in selected.get("recent", []):
        actual = r.get("reported_model")
        alias = f'<br><small>Πάροχος: {esc(actual)}</small>' if actual and actual != r["model"] else ""
        receipt_rows.append(f'<tr><td>{esc(utc_stamp(r["started"]))}</td><td>{esc(r["provider"])}<br>'
                            f'{esc(r["model"])}{alias}</td><td>{esc(r.get("task") or r["kind"])}</td>'
                            f'<td>{token_text(r["total_tokens"])}<br><small>{esc(r["state"])} · '
                            f'{esc(r.get("basis") or "—")}</small></td></tr>')
    days = selected.get("daily", [])
    peak = max((r["tokens"].get("total_tokens") or 0 for r in days), default=0)
    trend_rows = []
    for r in reversed(days):
        value = r["tokens"].get("total_tokens")
        width = 100 * value / peak if value is not None and peak else 0
        trend_rows.append(f'<div class="trend"><small>{esc(r["day"])}</small>'
                          f'<span class="track"><span style="width:{width:.1f}%"></span></span>'
                          f'<b>{token_text(value)}</b><small>{coverage(r)}</small></div>')
    model_rows = []
    for m in sorted(view["models"], key=lambda x: (x["provider"], x["model"])):
        last = m["last"]
        last_text = f"{status_label(last[0])} · {utc_stamp(last[1])}" if last else "Χωρίς καταγραφή 30 ημερών"
        badge = "ok" if m["ready"] == "Έτοιμο τοπικά" else "wait"
        count = m["valid"] + m["failed"]
        quality = f'{m["valid"]}/{count}' if count else "—"
        if m["unknown"]:
            quality += f' (+{m["unknown"]} χωρίς αποτέλεσμα)'
        measured = model_usage.get((m["provider"], m["model"]), {})
        model_rows.append(
            f'<tr><td><small>{esc(m["provider"])}</small><br><b>{esc(m["model"])}</b></td>'
            f'<td><span class="{badge}">{esc(m["ready"])}</span></td>'
            f'<td>{m["usage"]} δεσμεύσεις<br><small>{metric(measured, "total_tokens")} tokens στην επιλεγμένη περίοδο</small></td><td>{m["tasks"]} εργασίες<br><small>Έγκυρες {esc(quality)}'
            f'<br>Συνδεδεμένες PASS {m["task_pass"]} · FAIL {m["task_fail"]}</small></td>'
            f'<td><small>{esc(last_text)}</small></td></tr>')
    task_rows = []
    for task, p, m, ts, status, state in view["attempts"]:
        task_rows.append(f'<tr><td>{esc(task)}<br><small>{esc(utc_stamp(ts))}</small></td>'
                         f'<td>{esc(p)}<br><small>{esc(m)}</small></td>'
                         f'<td>{esc(status_label(status))}</td><td>{esc(status_label(state))}</td></tr>')
    models_html = "".join(model_rows) or '<tr><td colspan="5">Δεν υπάρχουν διαθέσιμα καταχωρισμένα μοντέλα.</td></tr>'
    tasks_html = "".join(task_rows) or '<tr><td colspan="4">Δεν υπάρχουν συνδεδεμένες προσπάθειες τις τελευταίες 30 ημέρες.</td></tr>'
    queue_html = "".join(f'<li>{esc(i)} · {esc(st)}</li>' for i, st in view["queue"]) or "<li>Καμία εκκρεμότητα</li>"
    return f"""<!doctype html><html lang="el"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="30">
<title>Hybrid Worker</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f3f5f8;color:#182335;font:15px system-ui,sans-serif}}
main{{max-width:1180px;margin:auto;padding:26px 18px}}h1{{margin:0;font-size:30px}}h2{{margin:26px 0 10px;font-size:21px}}
p,small{{color:#526174}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:12px;margin:20px 0}}
.card,section{{background:white;border:1px solid #dce2e9;border-radius:12px}}.card{{padding:16px}}.card strong{{display:block;font-size:26px;margin:5px 0}}
.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;text-align:left}}th,td{{padding:12px;border-bottom:1px solid #e6eaf0;vertical-align:top}}
th{{background:#e8edf4;color:#34445a;font-size:13px}}tr:last-child td{{border-bottom:0}}
.ok,.wait{{display:inline-block;padding:4px 8px;border-radius:8px;font-size:13px;white-space:nowrap}}
.ok{{background:#d9f4e3;color:#14633a}}.wait{{background:#fff0cd;color:#794e0a}}
footer{{margin-top:20px;color:#526174;font-size:13px}}b{{overflow-wrap:anywhere}}
details{{margin:10px 0}}summary{{cursor:pointer;color:#34445a}}a{{color:#255c9e}}
.trend{{display:grid;grid-template-columns:95px minmax(60px,1fr) 100px 55px;gap:10px;align-items:center;padding:5px 12px}}
.track{{height:10px;border-radius:8px;background:#e8edf4;overflow:hidden}}.track span{{display:block;background:#477fc0;height:100%}}
</style></head><body><main><h1>Hybrid Worker</h1>
<p>Υπηρεσία worker · {esc(service)} · ενημέρωση {esc(utc_stamp(view["now"]))}</p>
<div class="cards">
<div class="card">Έτοιμα μοντέλα<strong>{ready}/{len(view["models"])}</strong><small>Τοπικός έλεγχος ορίων</small></div>
<div class="card">Χρήση σήμερα<strong>{number(view["today"])} / 450</strong><small>Δεσμεύσεις, ημέρα UTC</small></div>
<div class="card">Σύνολο χρήσης<strong>{number(view["total"])}</strong><small>Καταγεγραμμένες δεσμεύσεις</small></div>
<div class="card">Τελευταίες 24 ώρες<strong>{number(view["requests24"])}</strong><small>{number(view["tokens24"])} δεσμευμένα tokens</small></div>
<div class="card">Εργασίες 30 ημερών<strong>{view["task_count"]}</strong><small>Με συνδεδεμένες προσπάθειες</small></div>
<div class="card">Στην ουρά<strong>{number(sum(view["states"][s] for s in ("PENDING","RUNNING","INTERRUPTED")))}</strong>
<small>{view["states"]["RUNNING"]} σε εξέλιξη</small></div></div>
<details><summary>Εκκρεμείς εργασίες</summary><ul>{queue_html}</ul><small>Έως 30 εγγραφές.</small></details>
<h2>Πραγματική χρήση tokens</h2>
<p>{periods} · Επιλεγμένο διάστημα {esc(period)}</p>
<div class="cards">
<div class="card">Σύνολο tokens<strong>{metric(total, "total_tokens")}</strong><small>Καταγραφές με σύνολο {coverage(total)}</small></div>
<div class="card">Είσοδος<strong>{metric(total, "input_tokens")}</strong><small>Από απαντήσεις παρόχων</small></div>
<div class="card">Έξοδος<strong>{metric(total, "output_tokens")}</strong><small>Από απαντήσεις παρόχων</small></div>
<div class="card">Αιτήματα με μέτρηση<strong>{coverage(total)}</strong><small>Χωρίς απόκριση {states.get("no_response",0)} · χωρίς usage {states.get("missing",0)} · σε εκκρεμότητα {states.get("pending",0)}</small></div>
</div>
<p>Τα σύνολα αφορούν μόνο καταγραφές μετά την αναβάθμιση. Ελλιπή στοιχεία εμφανίζονται ως —.
Τα cache και tokens σκέψης μπορεί να περιλαμβάνονται ήδη στα σύνολα. Οι μονάδες χρέωσης εμφανίζονται χωριστά όπου παρέχονται.</p>
<details><summary>Ημερήσια χρήση UTC</summary><section>
{"".join(trend_rows) or '<p>Δεν υπάρχουν ημερήσιες μετρήσεις ακόμη.</p>'}
</section><small>Έως 31 ημέρες. Οι μπάρες συγκρίνουν τα καταγεγραμμένα σύνολα.</small></details>
<details><summary>Ανάλυση ανά πάροχο</summary><section class="scroll"><table><thead><tr><th>Πάροχος</th><th>Αιτήματα</th><th>Tokens</th><th>Με σύνολο</th></tr></thead><tbody>
{"".join(provider_rows) or '<tr><td colspan="4">Δεν υπάρχουν μετρήσεις ακόμη.</td></tr>'}</tbody></table></section></details>
<details><summary>Ανάλυση ανά μοντέλο</summary><section class="scroll"><table><thead><tr><th>Μοντέλο</th><th>Αιτήματα</th><th>Σύνολο</th><th>Ανάλυση</th></tr></thead><tbody>
{"".join(usage_rows) or '<tr><td colspan="4">Δεν υπάρχουν μετρήσεις ακόμη.</td></tr>'}</tbody></table></section></details>
<details><summary>Tokens ανά εργασία</summary><section class="scroll"><table><thead><tr><th>Εργασία</th><th>Αιτήματα</th><th>Tokens</th><th>Κάλυψη</th></tr></thead><tbody>
{"".join(task_usage) or '<tr><td colspan="4">Δεν υπάρχουν μετρήσεις εργασιών ακόμη.</td></tr>'}</tbody></table></section><small>Έως 50 πρόσφατες εργασίες.</small></details>
<details><summary>Πρόσφατες μετρήσεις παρόχων</summary><section class="scroll"><table><thead><tr>
<th>Χρόνος</th><th>Μοντέλο</th><th>Εργασία / τύπος</th><th>Tokens / προέλευση</th></tr></thead><tbody>
{"".join(receipt_rows) or '<tr><td colspan="4">Δεν υπάρχουν μετρήσεις ακόμη.</td></tr>'}</tbody></table></section>
<small>Έως 50 πρόσφατες καταγραφές.</small></details>
<h2>Μοντέλα</h2><section class="scroll"><table><thead><tr><th>Μοντέλο</th><th>Κατάσταση</th>
<th>Δεσμεύσεις 24ώρου / tokens</th><th>Εργασίες 30 ημερών</th><th>Τελευταία απόκριση</th></tr></thead>
<tbody>{models_html}</tbody></table></section>
<h2>Πρόσφατες προσπάθειες</h2><section class="scroll"><table><thead><tr><th>Εργασία</th><th>Μοντέλο</th>
<th>Απόκριση</th><th>Κατάσταση εργασίας</th></tr></thead><tbody>{tasks_html}</tbody></table></section>
<footer>Αυτόματη ανανέωση ανά 30 δευτερόλεπτα. Οι δεσμεύσεις quota είναι τοπικά ανώτατα όρια. Οι μετρήσεις tokens προέρχονται από τις απαντήσεις των παρόχων και δεν καλύπτουν εξωτερική χρήση του λογαριασμού.
Η έγκυρη απόκριση σημαίνει έγκυρη δομή απάντησης. Οι ολοκληρώσεις και αποτυχίες αφορούν ολόκληρη τη συνδεδεμένη εργασία και μπορούν να εμφανίζονται σε περισσότερα μοντέλα.
Οι δοκιμές μοντέλων και οι εργασίες χωρίς συνδέσιμη καταγραφή εξαιρούνται από τα στατιστικά εργασιών.</footer>
</main></body></html>"""


def handler_for(get_view, port):
    class Handler(BaseHTTPRequestHandler):
        server_version = VERSION
        def log_message(self, *args):
            pass
        def do_GET(self):
            host = self.headers.get("Host", "").lower()
            if host not in (f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"):
                self.send_error(403)
                return
            url = urlsplit(self.path)
            query = parse_qs(url.query)
            period = query.get("period", ["24h"])[0]
            if period not in PERIODS:
                self.send_error(400)
                return
            if url.path == "/healthz":
                try:
                    get_view()
                    status = 200
                except (OSError, ValueError, sqlite3.Error, KeyError, TypeError):
                    status = 503
                body, content_type = json.dumps({"service": VERSION, "ready": status == 200}).encode(), "application/json"
            elif url.path == "/api/usage":
                try:
                    view, _ = get_view()
                    body, status = json.dumps(view.get("usage", {}).get("periods", {}).get(period, {}),
                                              ensure_ascii=False).encode(), 200
                except (OSError, ValueError, sqlite3.Error, KeyError, TypeError):
                    body, status = b'{}', 503
                content_type = "application/json; charset=utf-8"
            elif url.path == "/":
                try:
                    view, state = get_view()
                    body, status = render(view, state, period).encode(), 200
                except (OSError, ValueError, sqlite3.Error, KeyError, TypeError):
                    body = ("<!doctype html><html lang='el'><meta charset='utf-8'>"
                            "<meta http-equiv='refresh' content='30'><p>Τα δεδομένα του worker "
                            "δεν είναι διαθέσιμα. Έλεγχος ξανά σε 30 δευτερόλεπτα.</p></html>").encode()
                    status = 503
                content_type = "text/html; charset=utf-8"
            else:
                self.send_error(404)
                return
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(body)
    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", required=True, type=Path)
    parser.add_argument("--runtime-sha", default=RUNTIME_SHA)
    args = parser.parse_args()
    runtime = verify_runtime(args.runtime, args.runtime_sha)
    sys.path.insert(0, str(runtime))
    from multi_models import load
    from oauth_transport import private_read
    from diagnose_api_admission import smoke_payload_size
    config = Path.home() / ".config/hybrid-worker"
    lock, cache = threading.Lock(), [0, None]
    def get_view():
        with lock:
            if time.monotonic() - cache[0] >= 10 or cache[1] is None:
                cfg = json.loads(private_read(config / "service-config.json"))
                models = load(config, cfg)
                view = collect(config, models, payload_size=smoke_payload_size())
                cache[:] = [time.monotonic(), (view, worker_state())]
            return cache[1]
    server = ThreadingHTTPServer(("127.0.0.1", PORT), handler_for(get_view, PORT))
    server.daemon_threads = True
    print(f"{VERSION} listening on http://127.0.0.1:{PORT}/", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
