#!/usr/bin/env python3
"""Accessible, local-only Hybrid Worker dashboard. Reads the pinned worker ledger."""
import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import re
import os
import subprocess
import sys
import unicodedata
import threading
import time
from urllib.parse import parse_qs, urlencode, urlsplit

VERSION = "hybrid-worker-dashboard-v4"
RUNTIME_SHA = "6c2875a30f621976fbc7c1ccd755f97f3f0bf2e4"
PORT = 8765
PERIODS = {"24h": "24 ώρες", "7d": "7 ημέρες", "30d": "30 ημέρες", "all": "Όλα"}
FILTERS = {"ready": "Έτοιμα", "all": "Όλα", "limited": "Με περιορισμό"}


def backend_for(runtime, sha=RUNTIME_SHA):
    if not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise ValueError("Invalid runtime SHA")
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null",
               GIT_NO_REPLACE_OBJECTS="1", GIT_TERMINAL_PROMPT="0")
    def git(*args):
        return subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
                               "-C", str(runtime), *args], env=env, text=True, capture_output=True,
                              timeout=20, check=True).stdout.strip()
    if git("rev-parse", "HEAD") != sha or git("status", "--porcelain", "--untracked-files=no"):
        raise ValueError("Runtime is not the pinned clean checkout")
    source = runtime / "hybrid-dashboard/worker_dashboard.py"
    spec = importlib.util.spec_from_file_location("hybrid_dashboard_backend", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.verify_runtime(runtime, sha)
    sys.path.insert(0, str(runtime))
    return module


def number(n):
    return "—" if n is None else f"{n:,}".replace(",", ".")


def stamp(ts):
    if not ts:
        return "—"
    date = datetime.fromtimestamp(ts, timezone.utc)
    return (f'<time datetime="{date.isoformat()}" data-local-time>'
            f'{date:%d/%m %H:%M} UTC</time>')


def normalized(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.casefold())
                   if not unicodedata.combining(c)).strip()


def query_values(query):
    period = query.get("period", ["24h"])[0]
    filt = query.get("filter", ["ready"])[0]
    search = query.get("q", [""])[0][:100]
    return (period if period in PERIODS else "24h",
            filt if filt in FILTERS else "ready", search)


def render_content(view, service, period="24h", filt="ready", search=""):
    import html
    esc = lambda x: html.escape(str(x), quote=True)
    label = lambda s: {
        "pass": "Έγκυρη", "invalid": "Μη έγκυρη", "invalid_json": "Μη έγκυρο JSON",
        "invalid_schema": "Μη έγκυρη δομή", "invalid_python": "Μη έγκυρος κώδικας",
        "invalid_value": "Μη έγκυρη τιμή", "network": "Σφάλμα δικτύου",
        "http_auth": "Έλεγχος πρόσβασης", "http_rate": "Όριο παρόχου",
        "http_error": "Σφάλμα παρόχου", "error": "Σφάλμα",
        "unrecorded": "Χωρίς καταγραφή", "PASS": "Ολοκληρώθηκε", "FAIL": "Απέτυχε",
        "PENDING": "Σε αναμονή", "RUNNING": "Σε εξέλιξη", "INTERRUPTED": "Διακόπηκε",
    }.get(s, str(s))
    period = period if period in PERIODS else "24h"
    filt = filt if filt in FILTERS else "ready"
    usage = view.get("usage", {})
    selected = usage.get("periods", {}).get(period, {})
    total = selected.get("total", {})
    tokens = total.get("tokens", {})
    known, requests = total.get("known_total", 0), total.get("requests", 0)
    models = view["models"]
    ready = sum(m["ready"] == "Έτοιμο τοπικά" for m in models)
    states = view["states"]
    pending, running, interrupted = (states.get(k, 0) for k in ("PENDING", "RUNNING", "INTERRUPTED"))
    queue_count = pending + running + interrupted
    quota = view["today"]
    health = "good" if service == "Ενεργός" else "bad" if service in ("Σφάλμα", "Ανενεργός") else "neutral"
    notes = []
    if health != "good":
        notes.append(f"Η υπηρεσία worker έχει κατάσταση «{esc(service)}».")
    if interrupted:
        notes.append(f"{number(interrupted)} εργασίες έχουν διακοπεί και χρειάζονται έλεγχο.")
    if not ready:
        notes.append("Κανένα μοντέλο δεν είναι τοπικά διαθέσιμο με τα τρέχοντα όρια.")
    if quota >= 450:
        notes.append("Το κοινό ημερήσιο όριο δεσμεύσεων έχει εξαντληθεί.")
    notice = ('<aside class="notice" role="status"><strong>Χρειάζεται προσοχή</strong><ul>'
              + "".join(f"<li>{n}</li>" for n in notes) + "</ul></aside>") if notes else ""
    period_links = "".join(
        f'<a id="period-{key}" data-period="{key}" class="period{" selected" if key == period else ""}" '
        f'{"aria-current=page" if key == period else ""} '
        f'href="/?{esc(urlencode({"period": key, "filter": filt, "q": search}))}">{name}</a>'
        for key, name in PERIODS.items())
    measured = {(m["provider"], m["model"]): m for m in selected.get("models", [])}
    rows = []
    for m in sorted(models, key=lambda x: (x["ready"] != "Έτοιμο τοπικά", x["provider"], x["model"])):
        is_ready = m["ready"] == "Έτοιμο τοπικά"
        matches = filt == "all" or (filt == "ready" and is_ready) or (filt == "limited" and not is_ready)
        matches = matches and (not search or normalized(search) in
                               normalized(m["provider"] + " " + m["model"] + " " + m["ready"]))
        last = m.get("last")
        last_html = (f'<span class="result {"success" if last[0] == "pass" else "muted"}">'
                     f'{esc(label(last[0]))}</span><small>{stamp(last[1])}</small>') if last else '<span class="muted">Χωρίς πρόσφατη καταγραφή</span>'
        value = measured.get((m["provider"], m["model"]), {}).get("tokens", {}).get("total_tokens")
        rows.append(f'<tr data-model-row data-ready="{int(is_ready)}" '
                    f'data-search="{esc(m["provider"] + " " + m["model"] + " " + m["ready"])}" {"" if matches else "hidden"}>'
                    f'<td data-label="Μοντέλο"><strong class="model-name">{esc(m["model"])}</strong><small>{esc(m["provider"])}</small></td>'
                    f'<td data-label="Κατάσταση"><span class="badge {"good" if is_ready else "neutral"}"><i></i>'
                    f'{esc("Έτοιμο" if is_ready else m["ready"])}</span></td>'
                    f'<td class="numeric" data-label="Tokens">{number(value)}</td><td data-label="Τελευταία απόκριση">{last_html}</td></tr>')
    options = "".join(f'<option value="{k}" {"selected" if k == filt else ""}>{v}</option>'
                      for k, v in FILTERS.items())
    attempts, seen = [], set()
    for task, provider, model, ts, result, state in view.get("attempts", []):
        if task in seen:
            continue
        seen.add(task)
        tone = "good" if state == "PASS" else "bad" if state in ("FAIL", "INTERRUPTED") else "neutral"
        attempts.append(f'<li class="task"><div><strong>{esc(task)}</strong>'
                        f'<small>{esc(provider)} · {esc(model)} · {stamp(ts)}</small></div>'
                        f'<span class="badge {tone}">{esc(label(state))}</span></li>')
        if len(attempts) >= 5:
            break
    recent_tasks = "".join(attempts) or '<li class="empty">Δεν υπάρχουν πρόσφατες συνδεδεμένες εργασίες.</li>'
    performance = []
    for m in sorted((m for m in models if m.get("tasks", 0)),
                    key=lambda x: (-x["tasks"], x["provider"], x["model"])):
        performance.append(f'<tr><td><strong>{esc(m["model"])}</strong><small>{esc(m["provider"])}</small></td>'
                           f'<td>{number(m["tasks"])}</td><td>{number(m["valid"])}</td>'
                           f'<td>{number(m["failed"])}</td><td>{number(m["unknown"])}</td></tr>')
    performance_rows = "".join(performance) or '<tr><td colspan="5" class="empty">Δεν υπάρχουν συνδεδεμένες προσπάθειες.</td></tr>'
    queue = "".join(f'<li><strong>{esc(i)}</strong> · {esc(label(s))}</li>' for i, s in view.get("queue", []))
    queue_detail = (f'<details id="queue-details"><summary>Προβολή ουράς</summary><ul class="plain">{queue}</ul>'
                    '<small>Έως 30 εγγραφές.</small></details>') if queue_count else ""
    attempt_rows = "".join(
        f'<tr><td>{esc(task)}</td><td>{esc(provider)}<small>{esc(model)}</small></td>'
        f'<td>{esc(label(result))}</td><td>{esc(label(state))}</td><td>{stamp(ts)}</td></tr>'
        for task, provider, model, ts, result, state in view.get("attempts", []))
    attempt_rows = attempt_rows or '<tr><td colspan="5" class="empty">Δεν υπάρχουν πρόσφατες προσπάθειες.</td></tr>'
    breakdown = []
    for r in selected.get("providers", []):
        breakdown.append(f'<tr><td>{esc(r["provider"])}</td><td>{number(r["requests"])}</td>'
                         f'<td>{number(r["tokens"].get("total_tokens"))}</td>'
                         f'<td>{r["known_total"]}/{r["requests"]}</td></tr>')
    provider_rows = "".join(breakdown) or '<tr><td colspan="4" class="empty">Δεν υπάρχουν μετρήσεις.</td></tr>'
    task_rows = "".join(f'<tr><td>{esc(r["task"])}</td><td>{r["requests"]}</td>'
                        f'<td>{number(r["tokens"].get("total_tokens"))}</td><td>{r["known_total"]}/{r["requests"]}</td></tr>'
                        for r in selected.get("tasks", [])) or '<tr><td colspan="4" class="empty">Δεν υπάρχουν μετρήσεις εργασιών.</td></tr>'
    day_rows = "".join(f'<tr><td>{esc(r["day"])}</td><td>{number(r["tokens"].get("total_tokens"))}</td>'
                       f'<td>{r["known_total"]}/{r["requests"]}</td></tr>' for r in selected.get("daily", []))
    day_rows = day_rows or '<tr><td colspan="3" class="empty">Δεν υπάρχουν ημερήσιες μετρήσεις.</td></tr>'
    receipts = "".join(f'<tr><td>{esc(r["provider"])}<small>{esc(r["model"])}</small></td>'
                       f'<td>{esc(r.get("task") or r["kind"])}</td><td>{number(r["total_tokens"])}</td>'
                       f'<td>{stamp(r["started"])}</td></tr>' for r in selected.get("recent", []))
    receipts = receipts or '<tr><td colspan="4" class="empty">Δεν υπάρχουν πρόσφατες μετρήσεις.</td></tr>'
    def token_part(field):
        return number(tokens.get(field))
    coverage = (f'{known}/{requests} αιτήματα με σύνολο' if requests else 'Αναμονή μετρήσεων')
    token_note = (f'Είσοδος {token_part("input_tokens")} · Έξοδος {token_part("output_tokens")}'
                  if requests else 'Οι μετρήσεις εμφανίζονται μετά τις αποκρίσεις.')
    if requests and known < requests:
        coverage += ' · ελλιπή στοιχεία'
    return f"""
<header class="top">
  <div class="brand"><div class="brand-mark" aria-hidden="true">
    <svg viewBox="0 0 32 32" fill="none"><path d="M5 21 12 10l5 8 4-6 6 9" stroke="currentColor" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/><circle cx="12" cy="10" r="2" fill="currentColor"/></svg>
  </div><div><h1>Hybrid Worker</h1><p>Πίνακας λειτουργίας</p></div></div>
  <div class="top-actions"><span class="badge {health}"><i></i>Worker · {esc(service)}</span>
    <a id="refresh-button" class="refresh" data-refresh href="/" aria-label="Ανανέωση δεδομένων">↻ <span>Ανανέωση</span></a></div>
</header>
<div class="updated">Τελευταία ενημέρωση {stamp(view["now"])} <span>· Αυτόματη ανανέωση ανά 30 δευτ.</span></div>
{notice}
<section aria-labelledby="summary-heading" class="summary-section">
  <div class="section-head"><div><p class="eyebrow">Επισκόπηση</p><h2 id="summary-heading">Σύνοψη</h2></div>
    <nav class="periods" aria-label="Περίοδος χρήσης tokens">{period_links}</nav></div>
  <div class="metrics">
    <article class="metric"><div class="metric-label"><span class="symbol blue" aria-hidden="true">≋</span> Tokens</div>
      <div class="metric-value">{token_part("total_tokens")}</div><p>{esc(token_note)}</p><small>{esc(coverage)}</small></article>
    <article class="metric"><div class="metric-label"><span class="symbol teal" aria-hidden="true">◈</span> Μοντέλα έτοιμα</div>
      <div class="metric-value">{ready}<span class="denom"> / {len(models)}</span></div>
      <p>Τοπικά διαθέσιμα για αίτημα</p><small>{len(models)-ready} με περιορισμό</small></article>
    <article class="metric"><div class="metric-label"><span class="symbol violet" aria-hidden="true">▤</span> Ουρά εργασιών</div>
      <div class="metric-value">{number(queue_count)}</div><p>{running} σε εξέλιξη · {pending} σε αναμονή</p>
      <small>{f"{interrupted} διακοπές" if interrupted else "Χωρίς διακοπές"}</small></article>
  </div>
  <div class="quota"><div class="quota-head"><div><strong>Ημερήσιο όριο</strong>
    <small>Τοπικές δεσμεύσεις · ημέρα UTC</small></div><b>{number(quota)} / 450</b></div>
    <progress max="450" value="{max(0, min(quota, 450))}" aria-label="Ημερήσιες δεσμεύσεις"></progress></div>
  {queue_detail}
</section>
<section class="panel" aria-labelledby="models-heading">
  <div class="section-head"><div><p class="eyebrow">Διαθεσιμότητα</p><h2 id="models-heading">Μοντέλα</h2></div>
    <span class="count-pill">{ready} έτοιμα από {len(models)}</span></div>
  <p class="hint">Η ετοιμότητα βασίζεται στα τοπικά όρια. Η τελευταία απόκριση δείχνει το τελευταίο καταγεγραμμένο αποτέλεσμα.</p>
  <form class="filters" action="/" method="get" id="model-filters">
    <input type="hidden" name="period" value="{period}">
    <label for="model-search" class="sr-only">Αναζήτηση μοντέλου</label>
    <input type="search" id="model-search" name="q" maxlength="100" value="{esc(search)}" placeholder="Αναζήτηση μοντέλου ή παρόχου">
    <label for="model-filter" class="sr-only">Κατάσταση μοντέλων</label>
    <select id="model-filter" name="filter">{options}</select><button class="filter-submit" type="submit">Εφαρμογή</button>
  </form>
  <div class="table-wrap model-table"><table><thead><tr><th>Μοντέλο</th><th>Κατάσταση</th><th>Tokens</th><th>Τελευταία απόκριση</th></tr></thead>
  <tbody>{"".join(rows)}</tbody></table></div>
  <p id="no-models" class="empty" {"hidden" if any('data-ready' in r and ' hidden>' not in r for r in rows) else ""}>Δεν βρέθηκαν μοντέλα με αυτά τα φίλτρα.</p>
</section>
<section class="panel" aria-labelledby="tasks-heading"><div class="section-head"><div><p class="eyebrow">Πρόσφατη δραστηριότητα</p>
  <h2 id="tasks-heading">Εργασίες</h2></div><span class="count-pill">{view["task_count"]} με προσπάθεια / 30 ημέρες</span></div>
  <ul class="tasks">{recent_tasks}</ul><p class="hint">Η κατάσταση αφορά ολόκληρη την εργασία.</p>
  <details id="performance-details"><summary>Απόδοση ανά μοντέλο · 30 ημέρες</summary>
    <p class="hint">Οι αποκρίσεις μετρούνται ανά προσπάθεια. Μια εργασία μπορεί να συνδέεται με πολλά μοντέλα.</p>
    <div class="table-wrap"><table><thead><tr><th>Μοντέλο</th><th>Εργασίες</th><th>Έγκυρες</th><th>Μη έγκυρες</th><th>Χωρίς αποτέλεσμα</th></tr></thead>
    <tbody>{performance_rows}</tbody></table></div>
  </details>
  <details id="attempt-details"><summary>Πρόσφατες προσπάθειες</summary>
    <div class="table-wrap"><table><thead><tr><th>Εργασία</th><th>Μοντέλο</th><th>Απόκριση</th><th>Εργασία</th><th>Χρόνος</th></tr></thead>
    <tbody>{attempt_rows}</tbody></table></div><small>Έως 30 προσπάθειες των τελευταίων 30 ημερών.</small>
  </details>
</section>
<details class="panel extra" id="usage-details"><summary>Αναλυτική χρήση tokens</summary>
  <p class="hint">Περίοδος {esc(PERIODS[period])}. Περιλαμβάνονται μόνο μετρήσεις μετά την ενεργοποίηση. Η χρήση εκτός worker δεν εμφανίζεται.</p>
  <h3>Ανά πάροχο</h3><div class="table-wrap"><table><thead><tr><th>Πάροχος</th><th>Αιτήματα</th><th>Tokens</th><th>Κάλυψη</th></tr></thead><tbody>{provider_rows}</tbody></table></div>
  <h3>Ανά εργασία</h3><div class="table-wrap"><table><thead><tr><th>Εργασία</th><th>Αιτήματα</th><th>Tokens</th><th>Κάλυψη</th></tr></thead><tbody>{task_rows}</tbody></table></div>
  <details id="daily-details"><summary>Ημερήσια χρήση UTC</summary><div class="table-wrap"><table><thead><tr><th>Ημέρα</th><th>Tokens</th><th>Κάλυψη</th></tr></thead><tbody>{day_rows}</tbody></table></div></details>
  <details id="receipts-details"><summary>Πρόσφατες μετρήσεις</summary><div class="table-wrap"><table><thead><tr><th>Μοντέλο</th><th>Εργασία / τύπος</th><th>Tokens</th><th>Χρόνος</th></tr></thead><tbody>{receipts}</tbody></table></div></details>
</details>
<footer>Οι δεσμεύσεις ορίων είναι τοπικές. Τα tokens προέρχονται από τις απαντήσεις των παρόχων. Το «—» σημαίνει ότι δεν υπάρχει μέτρηση.</footer>
"""


def render_page(view, service, period="24h", filt="ready", search=""):
    content = render_content(view, service, period, filt, search)
    return f"""<!doctype html><html lang="el"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hybrid Worker · Πίνακας λειτουργίας</title>
<link rel="stylesheet" href="/assets/dashboard.css"><script defer src="/assets/dashboard.js"></script>
<noscript><meta http-equiv="refresh" content="60"></noscript>
</head><body><main id="dashboard-content">{content}</main>
<div id="connection-status" class="connection-status" role="status" aria-live="polite" hidden></div></body></html>"""


def handler_for(get_view, port, assets):
    class Handler(BaseHTTPRequestHandler):
        server_version = VERSION
        def log_message(self, *args):
            pass
        def do_GET(self):
            if self.headers.get("Host", "").lower() not in (
                    f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"):
                self.send_error(403)
                return
            try:
                url = urlsplit(self.path)
                period, filt, search = query_values(parse_qs(url.query, max_num_fields=12))
            except ValueError:
                self.send_error(400)
                return
            status = 200
            try:
                if url.path in ("/assets/dashboard.css", "/assets/dashboard.js"):
                    name = url.path.rsplit("/", 1)[1]
                    body = (assets / name).read_bytes()
                    mime = "text/css; charset=utf-8" if name.endswith(".css") else "text/javascript; charset=utf-8"
                elif url.path == "/healthz":
                    get_view()
                    body, mime = json.dumps({"service": VERSION, "ready": True}).encode(), "application/json"
                elif url.path == "/api/usage":
                    view, _ = get_view()
                    body = json.dumps(view.get("usage", {}).get("periods", {}).get(period, {}),
                                      ensure_ascii=False).encode()
                    mime = "application/json; charset=utf-8"
                elif url.path in ("/", "/fragment"):
                    view, state = get_view()
                    fn = render_page if url.path == "/" else render_content
                    body, mime = fn(view, state, period, filt, search).encode(), "text/html; charset=utf-8"
                else:
                    self.send_error(404)
                    return
            except (OSError, ValueError, KeyError, TypeError) as exc:
                status = 503
                body = "Τα δεδομένα δεν είναι διαθέσιμα. Δοκίμασε ξανά σε λίγο.".encode()
                mime = "text/plain; charset=utf-8"
            except Exception:
                status = 503
                body, mime = b"Dashboard temporarily unavailable.", "text/plain; charset=utf-8"
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(body)
    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", required=True, type=Path)
    parser.add_argument("--runtime-sha", default=RUNTIME_SHA, choices=[RUNTIME_SHA])
    parser.add_argument("--check", action="store_true", help="Check local data and rendering without starting a server")
    args = parser.parse_args()
    backend = backend_for(args.runtime.resolve(strict=True), args.runtime_sha)
    from multi_models import load
    from oauth_transport import private_read
    from diagnose_api_admission import smoke_payload_size
    config = Path.home() / ".config/hybrid-worker"
    lock, cache = threading.Lock(), [0, None]
    def get_view():
        with lock:
            if cache[1] is None or time.monotonic() - cache[0] >= 10:
                cfg = json.loads(private_read(config / "service-config.json"))
                view = backend.collect(config, load(config, cfg), payload_size=smoke_payload_size())
                cache[:] = [time.monotonic(), (view, backend.worker_state())]
            return cache[1]
    if args.check:
        view, state = get_view()
        page = render_page(view, state)
        assets = Path(__file__).parent
        if not all((assets / name).is_file() for name in ("dashboard.css", "dashboard.js")) or "Hybrid Worker" not in page:
            raise ValueError("Dashboard assets or rendering unavailable")
        print("Dashboard read-only check passed.", flush=True)
        return
    server = ThreadingHTTPServer(("127.0.0.1", PORT), handler_for(get_view, PORT, Path(__file__).parent))
    server.daemon_threads = True
    print(f"{VERSION} listening on http://127.0.0.1:{PORT}/", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
