#!/usr/bin/env python3
"""Local Hybrid Worker dashboard with read-only usage analytics."""
import argparse
from datetime import datetime, timezone
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit

from dashboard_data import axis_max, provider_overview, read_series

VERSION = "hybrid-worker-dashboard-v6"
RUNTIME_SHA = "6c2875a30f621976fbc7c1ccd755f97f3f0bf2e4"
PORT = 8765
PERIODS = {"24h": "24 ώρες", "7d": "7 ημέρες", "30d": "30 ημέρες", "all": "Όλα"}
FILTERS = {"ready": "Έτοιμα", "all": "Όλα", "limited": "Με περιορισμό"}
SORTS = {"ready": "Διαθεσιμότητα", "tokens": "Tokens", "tasks": "Εργασίες", "name": "Όνομα"}
STATUS = {"pass": "Έγκυρη", "invalid": "Μη έγκυρη", "invalid_json": "Μη έγκυρο JSON",
          "invalid_schema": "Μη έγκυρη δομή", "invalid_python": "Μη έγκυρος κώδικας",
          "invalid_value": "Μη έγκυρη τιμή", "network": "Σφάλμα δικτύου",
          "http_auth": "Έλεγχος πρόσβασης", "http_rate": "Όριο παρόχου",
          "http_error": "Σφάλμα παρόχου", "error": "Σφάλμα",
          "unrecorded": "Χωρίς καταγραφή", "PASS": "Ολοκληρώθηκε", "FAIL": "Απέτυχε",
          "PENDING": "Σε αναμονή", "RUNNING": "Σε εξέλιξη", "INTERRUPTED": "Διακόπηκε"}
PROVIDER_NAMES = {"gemini": "Gemini", "groq": "Groq", "cloudflare": "Cloudflare",
                  "openrouter": "OpenRouter", "nvidia": "NVIDIA", "cohere": "Cohere", "ollama": "Ollama"}
ICONS = {
    "brand": '<path d="M5 21 12 10l5 8 4-6 6 9"/><circle cx="12" cy="10" r="1.5"/>',
    "tokens": '<path d="M4 8c3-4 5 4 8 0s5 4 8 0M4 13c3-4 5 4 8 0s5 4 8 0M4 18c3-4 5 4 8 0s5 4 8 0"/>',
    "models": '<path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5"/>',
    "queue": '<rect x="4" y="5" width="16" height="15" rx="3"/><path d="M8 9h8M8 13h8M8 17h4"/>',
    "requests": '<path d="M4 8h15m-4-4 4 4-4 4M20 16H5m4-4-4 4 4 4"/>',
    "refresh": '<path d="M20 8a8 8 0 1 0 1 7M20 3v5h-5"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
    "arrow": '<path d="m9 6 6 6-6 6"/>',
    "moon": '<path d="M20 15.4A8.5 8.5 0 0 1 8.6 4a8.5 8.5 0 1 0 11.4 11.4Z"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l2 2m10 10 2 2M19 5l-2 2M7 17l-2 2"/>',
}


def icon(name):
    return ('<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" '
            f'aria-hidden="true">{ICONS[name]}</svg>')


def esc(value):
    return html.escape(str(value), quote=True)


def number(n):
    return "—" if n is None else f"{n:,}".replace(",", ".")


def normalized(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.casefold())
                   if not unicodedata.combining(c)).strip()


def stamp(ts):
    if not ts:
        return "—"
    date = datetime.fromtimestamp(ts, timezone.utc)
    return (f'<time datetime="{date.isoformat()}" data-local-time>'
            f'{date:%d/%m %H:%M} UTC</time>')


def query_values(query):
    def choice(key, allowed, default):
        value = query.get(key, [default])[0]
        return value if value in allowed else default
    provider = query.get("provider", [""])[0]
    if not re.fullmatch(r"[a-z0-9_-]{1,32}", provider):
        provider = ""
    return (choice("period", PERIODS, "24h"), choice("filter", FILTERS, "ready"),
            query.get("q", [""])[0][:100], provider, choice("sort", SORTS, "ready"))


def url_for(period, filt, search, provider, sort):
    values = {"period": period, "filter": filt}
    if search:
        values["q"] = search
    if provider:
        values["provider"] = provider
    if sort != "ready":
        values["sort"] = sort
    return "/?" + urlencode(values)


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
    spec = importlib.util.spec_from_file_location("hybrid_dashboard_backend", runtime / "hybrid-dashboard/worker_dashboard.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.verify_runtime(runtime, sha)
    sys.path.insert(0, str(runtime))
    return module


def chart_label(ts, unit):
    dt = datetime.fromtimestamp(ts, timezone.utc)
    return dt.strftime({"hour": "%H:%M", "day": "%d/%m", "month": "%m/%Y", "year": "%Y"}[unit])


def axis_label(value):
    if value >= 1_000_000:
        return f"{value / 1_000_000:g}".replace(".", ",") + " εκ."
    if value >= 1_000:
        return f"{value / 1_000:g}".replace(".", ",") + " χιλ."
    return number(value)


def chart(series, period):
    buckets = series.get("buckets", [])
    unit = series.get("unit", "day")
    measured = [b["tokens"] for b in buckets if b["tokens"] is not None]
    unit_name = {"hour": "ώρα", "day": "ημέρα", "month": "μήνα", "year": "έτος"}[unit]
    if not measured:
        return ('<div class="chart-empty"><span class="empty-icon">' + icon("tokens") +
                '</span><strong>Δεν υπάρχουν μετρημένα tokens</strong>'
                '<p>Η τάση θα εμφανιστεί όταν καταγραφούν αποκρίσεις με usage.</p></div>')
    top, step = axis_max(max(measured))
    left, right, ytop, bottom = 68, 708, 12, 176
    height = bottom - ytop
    width = right - left
    parts = ['<svg class="trend-chart" viewBox="0 0 720 210" role="img" aria-labelledby="chart-title chart-desc">',
             f'<title id="chart-title">Χρήση tokens ανά {unit_name} σε UTC</title>',
             '<desc id="chart-desc">Οι μπάρες δείχνουν καταγεγραμμένα σύνολα tokens. '
             'Οι γκρι δείκτες δηλώνουν αιτήματα χωρίς σύνολο.</desc>',
             '<defs><linearGradient id="bar-fill" x1="0" x2="0" y1="0" y2="1">'
             '<stop offset="0%" stop-color="#527de0"/><stop offset="100%" stop-color="#315bb9"/>'
             '</linearGradient></defs>']
    for tick in range(0, top + 1, step):
        y = bottom - height * tick / top
        parts.append(f'<path class="grid-line" d="M{left} {y:.2f}H{right}"/>'
                     f'<text class="axis-label" x="{left-9}" y="{y+4:.2f}" text-anchor="end">{axis_label(tick)}</text>')
    slot = width / max(1, len(buckets))
    bar_width = min(36, max(3, slot * .61))
    for i, b in enumerate(buckets):
        x = left + slot * (i + .5)
        value = b["tokens"]
        label = chart_label(b["start"], unit)
        if value is not None and value > 0:
            h = height * value / top
            parts.append(f'<rect class="chart-bar" x="{x-bar_width/2:.2f}" y="{bottom-h:.2f}" '
                         f'width="{bar_width:.2f}" height="{h:.2f}" rx="3"><title>'
                         f'{esc(label)} UTC · {number(value)} tokens · {b["known"]}/{b["requests"]} μετρήσεις'
                         '</title></rect>')
        elif b["requests"]:
            desc = "0 tokens" if value == 0 else "Χωρίς σύνολο tokens"
            parts.append(f'<circle class="missing-dot" cx="{x:.2f}" cy="{bottom-3}" r="3">'
                         f'<title>{esc(label)} UTC · {desc}</title></circle>')
    label_indices = sorted({round(i * (len(buckets) - 1) / min(4, len(buckets) - 1))
                            for i in range(min(4, len(buckets) - 1) + 1)}) if len(buckets) > 1 else [0]
    for i in label_indices:
        x = left + slot * (i + .5)
        parts.append(f'<text class="axis-label" x="{x:.2f}" y="199" text-anchor="middle">'
                     f'{esc(chart_label(buckets[i]["start"], unit))}</text>')
    parts.append('</svg>')
    return "".join(parts)


def render_content(view, service, period="24h", filt="ready", search="", provider="", sort="ready"):
    period = period if period in PERIODS else "24h"
    filt = filt if filt in FILTERS else "ready"
    sort = sort if sort in SORTS else "ready"
    selected = view.get("usage", {}).get("periods", {}).get(period, {})
    total = selected.get("total", {})
    usage_available = view.get("usage", {}).get("available", False)
    tokens = total.get("tokens", {})
    requests, known = total.get("requests", 0), total.get("known_total", 0)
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
    operator = view.get("operator", {})
    if operator.get("dispatch_paused"):
        notes.append("Η δρομολόγηση έχει τεθεί σε παύση. Οι τρέχουσες εργασίες μπορούν να ολοκληρωθούν.")
    if operator.get("self_paused"):
        notes.append("Η αυτοανάπτυξη έχει τεθεί σε παύση.")
    notice = ('<aside class="notice" role="status"><strong>Χρειάζεται προσοχή</strong><ul>' +
              "".join(f"<li>{n}</li>" for n in notes) + "</ul></aside>") if notes else ""
    links = "".join(f'<a id="period-{key}" data-period="{key}" class="period{" selected" if key == period else ""}" '
                    f'{"aria-current=page" if key == period else ""} '
                    f'href="{esc(url_for(key, filt, search, provider, sort))}">{name}</a>'
                    for key, name in PERIODS.items())
    summary_coverage = (f"{known}/{requests} με σύνολο" if requests else "Χωρίς καταγραφές")
    token_note = f'Είσοδος {number(tokens.get("input_tokens"))} · Έξοδος {number(tokens.get("output_tokens"))}'
    if not requests:
        token_note = "Αναμονή μετρήσεων παρόχων"
    if known < requests:
        summary_coverage += " · ελλιπή στοιχεία"
    measured = {(m["provider"], m["model"]): m for m in selected.get("models", [])}
    def model_tokens(m):
        return measured.get((m["provider"], m["model"]), {}).get("tokens", {}).get("total_tokens")
    def model_key(m):
        if sort == "tokens":
            value = model_tokens(m)
            return (value is None, -(value or 0), m["provider"], m["model"])
        if sort == "tasks":
            return (-m.get("tasks", 0), m["provider"], m["model"])
        if sort == "name":
            return (m["model"].casefold(), m["provider"])
        return (m["ready"] != "Έτοιμο τοπικά", m["provider"], m["model"])
    rows = []
    visible = 0
    for m in sorted(models, key=model_key):
        is_ready = m["ready"] == "Έτοιμο τοπικά"
        match = (filt == "all" or (filt == "ready" and is_ready) or (filt == "limited" and not is_ready))
        match = match and (not provider or m["provider"] == provider)
        match = match and (not search or normalized(search) in normalized(m["provider"] + " " + m["model"] + " " + m["ready"]))
        visible += int(match)
        last = m.get("last")
        last_html = (f'<span class="result {"success" if last[0] == "pass" else "muted"}">'
                     f'{esc(STATUS.get(last[0], last[0]))}</span><small>{stamp(last[1])}</small>') if last else '<span class="muted">Χωρίς καταγραφή</span>'
        value = model_tokens(m)
        rows.append(f'<tr data-model-row data-ready="{int(is_ready)}" data-provider="{esc(m["provider"])}" '
                    f'data-name="{esc(m["model"])}" data-tokens="{value if value is not None else ""}" '
                    f'data-tasks="{m.get("tasks", 0)}" data-search="{esc(m["provider"] + " " + m["model"] + " " + m["ready"])}" '
                    f'{"" if match else "hidden"}><td data-label="Μοντέλο"><strong class="model-name">{esc(m["model"])}</strong>'
                    f'<small>{esc(m["provider"])}</small></td><td data-label="Κατάσταση"><span class="badge '
                    f'{"good" if is_ready else "neutral"}"><i></i>{esc("Έτοιμο" if is_ready else m["ready"])}</span></td>'
                    f'<td class="numeric" data-label="Tokens">{number(value)}</td>'
                    f'<td class="numeric" data-label="Εργασίες">{number(m.get("tasks", 0))}</td>'
                    f'<td data-label="Τελευταία απόκριση">{last_html}</td></tr>')
    def options(mapping, current):
        return "".join(f'<option value="{esc(k)}" {"selected" if k == current else ""}>{esc(v)}</option>'
                       for k, v in mapping.items())
    providers = provider_overview(models, selected)
    provider_options = {"": "Όλοι οι πάροχοι", **{p["provider"]: PROVIDER_NAMES.get(p["provider"], p["provider"])
                                                for p in providers if p["models"]}}
    if provider and provider not in provider_options:
        provider_options[provider] = provider
    provider_cards = []
    for p in providers:
        url = url_for(period, "all", "", p["provider"], "ready") + "#models"
        name = esc(PROVIDER_NAMES.get(p["provider"], p["provider"]))
        title = f'<a class="provider-link" href="{esc(url)}">{name} {icon("arrow")}</a>' if p["models"] else name
        amount = number(p["tokens"]) if p["known"] else "—"
        count = f'{p["ready"]}/{p["models"]} έτοιμα' if p["models"] else "Χωρίς ενεργά μοντέλα"
        provider_cards.append(f'<li class="provider-row"><div class="provider-line"><strong>{title}</strong>'
                              f'<span class="provider-count">{count}</span></div>'
                              f'<progress max="{max(1,p["models"])}" value="{p["ready"]}" aria-label="Διαθέσιμα μοντέλα {esc(p["provider"])}"></progress>'
                              f'<small>{number(p["requests"])} αιτήματα · {amount} tokens</small></li>')
    provider_html = "".join(provider_cards) or '<li class="empty">Δεν υπάρχουν καταχωρισμένοι πάροχοι.</li>'
    series = view.get("series", {}).get(period, {})
    unit = series.get("unit", "day")
    unit_text = {"hour": "Ανά ώρα", "day": "Ανά ημέρα", "month": "Ανά μήνα", "year": "Ανά έτος"}[unit]
    attempts, seen = [], set()
    for task, prov, model, ts, result, state in view.get("attempts", []):
        if task in seen:
            continue
        seen.add(task)
        tone = "good" if state == "PASS" else "bad" if state in ("FAIL", "INTERRUPTED") else "neutral"
        attempts.append(f'<li class="task"><div><strong>{esc(task)}</strong>'
                        f'<small>{esc(prov)} · {esc(model)} · {stamp(ts)}</small></div>'
                        f'<span class="badge {tone}">{esc(STATUS.get(state, state))}</span></li>')
        if len(attempts) >= 5:
            break
    recent_tasks = "".join(attempts) or '<li class="empty">Δεν υπάρχουν πρόσφατες συνδεδεμένες εργασίες.</li>'
    performance, performance_cards = [], []
    ranked = sorted((m for m in models if m.get("tasks", 0)),
                    key=lambda m: (-m["tasks"], m["provider"], m["model"]))
    for m in ranked:
        performance.append(f'<tr><td><strong class="model-name">{esc(m["model"])}</strong><small>{esc(m["provider"])}</small></td>'
                           f'<td>{number(m["tasks"])}</td><td class="success">{number(m["valid"])}</td>'
                           f'<td>{number(m["failed"])}</td><td>{number(m["unknown"])}</td></tr>')
    for m in ranked[:5]:
        assessed = m["valid"] + m["failed"]
        bar = (f'<progress max="{assessed}" value="{m["valid"]}" aria-label="Έγκυρες αποκρίσεις"></progress>'
               if assessed else '<span class="muted">Χωρίς αξιολογημένες αποκρίσεις</span>')
        performance_cards.append(f'<li class="performance-row"><div class="provider-line"><strong class="model-name">'
                                 f'{esc(m["model"])}</strong><span class="provider-count">{m["tasks"]} εργασίες</span></div>'
                                 f'{bar}<small>{m["valid"]} έγκυρες · {m["failed"]} αποτυχίες'
                                 f' · {m["unknown"]} χωρίς αποτέλεσμα</small></li>')
    performance_rows = "".join(performance) or '<tr><td colspan="5" class="empty">Δεν υπάρχουν συνδεδεμένες προσπάθειες.</td></tr>'
    performance_list = "".join(performance_cards) or '<li class="empty">Δεν υπάρχουν συνδεδεμένες προσπάθειες 30 ημερών.</li>'
    queue = "".join(f'<li><strong>{esc(i)}</strong> · {esc(STATUS.get(s,s))}</li>' for i, s in view.get("queue", []))
    queue_detail = (f'<details id="queue-details"><summary>Προβολή ουράς</summary><ul class="plain">{queue}</ul>'
                    '<small>Έως 30 εγγραφές.</small></details>') if queue_count else ""
    attempt_rows = "".join(f'<tr><td>{esc(task)}</td><td>{esc(prov)}<small>{esc(model)}</small></td>'
                           f'<td>{esc(STATUS.get(result,result))}</td><td>{esc(STATUS.get(state,state))}</td><td>{stamp(ts)}</td></tr>'
                           for task, prov, model, ts, result, state in view.get("attempts", []))
    attempt_rows = attempt_rows or '<tr><td colspan="5" class="empty">Δεν υπάρχουν πρόσφατες προσπάθειες.</td></tr>'
    receipts = "".join(f'<tr><td>{esc(r["provider"])}<small>{esc(r["model"])}</small></td>'
                       f'<td>{esc(r.get("task") or r["kind"])}</td><td>{number(r["total_tokens"])}</td>'
                       f'<td>{stamp(r["started"])}</td></tr>' for r in selected.get("recent", []))
    receipts = receipts or '<tr><td colspan="4" class="empty">Δεν υπάρχουν πρόσφατες μετρήσεις.</td></tr>'
    nav = "".join(f'<a data-section="{key}" href="#{key}" {"aria-current=location" if key == "overview" else ""}>{name}</a>'
                  for key, name in (("overview", "Επισκόπηση"), ("providers", "Πάροχοι"), ("models", "Μοντέλα"), ("tasks", "Εργασίες")))
    return f"""
<header class="site-header"><div class="header-inner">
  <a class="brand" href="#overview"><span class="brand-mark">{icon("brand")}</span><span>Hybrid Worker<small>Πίνακας λειτουργίας</small></span></a>
  <nav class="main-nav" aria-label="Ενότητες">{nav}<a href="/manage">Διαχείριση</a></nav>
  <div class="top-actions"><span class="badge {health}"><i></i>Worker · {esc(service)}</span>
    <button id="theme-toggle" class="refresh theme-toggle" type="button" aria-label="Αλλαγή θέματος" hidden>
      <span class="theme-moon">{icon("moon")}</span><span class="theme-sun">{icon("sun")}</span></button>
    <a id="refresh-button" class="refresh" data-refresh href="{esc(url_for(period,filt,search,provider,sort))}" aria-label="Ανανέωση δεδομένων">{icon("refresh")}</a></div>
</div></header>
<main class="shell">
<section id="overview" class="overview" aria-labelledby="overview-heading">
  <div class="section-head hero-head"><div><p class="eyebrow">Hybrid Worker</p><h1 id="overview-heading">Επισκόπηση</h1>
    <p class="subtle">Ενημέρωση {stamp(view["now"])} · αυτόματα ανά 30 δευτ.</p></div>
    <nav class="periods" aria-label="Περίοδος χρήσης">{links}</nav></div>
  {notice}
  <div class="metrics">
    <article class="metric"><div class="metric-label"><span class="symbol blue">{icon("tokens")}</span> Tokens</div>
      <div class="metric-value">{number(tokens.get("total_tokens"))}</div><p>{esc(token_note)}</p><small>{esc(summary_coverage)}</small></article>
    <article class="metric"><div class="metric-label"><span class="symbol teal">{icon("models")}</span> Έτοιμα μοντέλα</div>
      <div class="metric-value">{ready}<span class="denom"> / {len(models)}</span></div><p>Τοπική διαθεσιμότητα</p><small>{len(models)-ready} με περιορισμό</small></article>
    <article class="metric"><div class="metric-label"><span class="symbol violet">{icon("queue")}</span> Ουρά</div>
      <div class="metric-value">{number(queue_count)}</div><p>{running} σε εξέλιξη · {pending} σε αναμονή</p><small>{f"{interrupted} διακοπές" if interrupted else "Χωρίς διακοπές"}</small></article>
    <article class="metric"><div class="metric-label"><span class="symbol amber">{icon("requests")}</span> Αιτήματα</div>
      <div class="metric-value">{number(requests) if usage_available else "—"}</div><p>Καταγραφές περιόδου</p><small>{f"{known}/{requests} με σύνολο tokens" if usage_available else "Χωρίς διαθέσιμη μέτρηση"}</small></article>
  </div>
  <div class="quota-strip"><div><strong>Ημερήσιο όριο</strong><small>Τοπικές δεσμεύσεις · UTC</small></div>
    <progress max="450" value="{max(0,min(quota,450))}" aria-label="Ημερήσιες δεσμεύσεις"></progress><b>{number(quota)} / 450</b></div>
  {queue_detail}
</section>
<div class="insights">
<section class="panel trend-panel" aria-labelledby="trend-heading"><div class="section-head"><div><p class="eyebrow">Κατανάλωση</p>
  <h2 id="trend-heading">Τάση tokens</h2></div><span class="count-pill">{unit_text} · UTC</span></div>
  {chart(series,period)}
  <p class="hint">Σύνολα από αποκρίσεις. Οι γκρι δείκτες δηλώνουν μηδενική ή ελλιπή μέτρηση.</p>
  <details id="series-details"><summary>Πίνακας μετρήσεων</summary><div class="table-wrap"><table>
    <thead><tr><th>Διάστημα UTC</th><th>Αιτήματα</th><th>Μετρήσεις</th><th>Tokens</th></tr></thead><tbody>
    {"".join(f'<tr><td>{esc(chart_label(b["start"],unit))}</td><td>{b["requests"]}</td><td>{b["known"]}/{b["requests"]}</td><td>{number(b["tokens"])}</td></tr>' for b in series.get("buckets",[]) if b["requests"]) or '<tr><td colspan="4" class="empty">Δεν υπάρχουν μετρήσεις.</td></tr>'}
    </tbody></table></div></details>
</section>
<section class="panel provider-panel" id="providers" aria-labelledby="providers-heading"><div class="section-head"><div>
  <p class="eyebrow">Κατανομή</p><h2 id="providers-heading">Πάροχοι</h2></div></div>
  <ul class="provider-list">{provider_html}</ul><p class="hint">Η ετοιμότητα βασίζεται στα τοπικά όρια.</p></section>
</div>
<section class="panel" id="models" aria-labelledby="models-heading">
  <div class="section-head"><div><p class="eyebrow">Διαθεσιμότητα</p><h2 id="models-heading">Μοντέλα</h2></div>
    <span class="count-pill">{ready} έτοιμα από {len(models)}</span></div>
  <p class="hint">Η ετοιμότητα είναι τοπική εκτίμηση. Η τελευταία απόκριση δείχνει το τελευταίο καταγεγραμμένο αποτέλεσμα.</p>
  <form class="filters" action="/" method="get" id="model-filters">
    <input type="hidden" name="period" value="{period}">
    <label class="sr-only" for="model-search">Αναζήτηση</label>
    <input type="search" id="model-search" name="q" maxlength="100" value="{esc(search)}" placeholder="Αναζήτηση μοντέλου">
    <label class="sr-only" for="model-filter">Κατάσταση</label><select id="model-filter" name="filter">{options(FILTERS,filt)}</select>
    <label class="sr-only" for="provider-filter">Πάροχος</label><select id="provider-filter" name="provider">{options(provider_options,provider)}</select>
    <label class="sr-only" for="model-sort">Ταξινόμηση</label><select id="model-sort" name="sort">{options(SORTS,sort)}</select>
    <button class="filter-submit" type="submit">Εφαρμογή</button>
  </form>
  <div class="table-wrap model-table"><table><thead><tr><th>Μοντέλο</th><th>Κατάσταση</th><th>Tokens</th><th>Εργασίες</th><th>Τελευταία απόκριση</th></tr></thead>
  <tbody>{"".join(rows)}</tbody></table></div>
  <p id="no-models" class="empty" {"hidden" if visible else ""}>Δεν βρέθηκαν μοντέλα με αυτά τα φίλτρα.</p>
</section>
<section class="panel" id="tasks" aria-labelledby="tasks-heading"><div class="section-head"><div>
  <p class="eyebrow">Αποτελέσματα</p><h2 id="tasks-heading">Εργασίες</h2></div>
  <span class="count-pill">{view["task_count"]} με προσπάθεια / 30 ημέρες</span></div>
  <div class="activity-grid"><div><h3>Πρόσφατες εργασίες</h3>
    <ul class="tasks">{recent_tasks}</ul><p class="hint">Η κατάσταση αφορά ολόκληρη την εργασία.</p></div>
    <div><h3>Απόδοση μοντέλων</h3><ul class="performance-list">{performance_list}</ul>
    <p class="hint">Έως 5 μοντέλα με τις περισσότερες συνδεδεμένες εργασίες. Η εγκυρότητα αφορά την απόκριση.</p></div></div>
  <details id="performance-details"><summary>Απόδοση ανά μοντέλο · 30 ημέρες</summary>
    <p class="hint">Οι αποτυχίες περιλαμβάνουν σφάλματα παρόχου και δικτύου. Μια εργασία μπορεί να συνδέεται με πολλά μοντέλα.</p>
    <div class="table-wrap"><table><thead><tr><th>Μοντέλο</th><th>Εργασίες</th><th>Έγκυρες</th><th>Αποτυχίες</th><th>Χωρίς αποτέλεσμα</th></tr></thead>
    <tbody>{performance_rows}</tbody></table></div></details>
  <details id="attempt-details"><summary>Πρόσφατες προσπάθειες</summary>
    <div class="table-wrap"><table><thead><tr><th>Εργασία</th><th>Μοντέλο</th><th>Απόκριση</th><th>Εργασία</th><th>Χρόνος</th></tr></thead>
    <tbody>{attempt_rows}</tbody></table></div><small>Έως 30 προσπάθειες των τελευταίων 30 ημερών.</small></details>
</section>
<details class="panel extra" id="usage-details"><summary>Πρόσφατες μετρήσεις tokens</summary>
  <p class="hint">Περίοδος {esc(PERIODS[period])}. Περιλαμβάνονται μόνο καταγραφές μετά την ενεργοποίηση της μέτρησης.</p>
  <div class="table-wrap"><table><thead><tr><th>Μοντέλο</th><th>Εργασία / τύπος</th><th>Tokens</th><th>Χρόνος</th></tr></thead>
  <tbody>{receipts}</tbody></table></div><small>Έως 50 πρόσφατες μετρήσεις.</small></details>
<footer><span>«—» σημαίνει απουσία μέτρησης. Οι δεσμεύσεις ορίων είναι τοπικές.</span></footer>
</main>
"""


def render_page(view, service, period="24h", filt="ready", search="", provider="", sort="ready"):
    content = render_content(view, service, period, filt, search, provider, sort)
    return f"""<!doctype html><html lang="el"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hybrid Worker · Πίνακας λειτουργίας</title>
<link rel="stylesheet" href="/assets/dashboard.css"><script defer src="/assets/dashboard.js"></script>
<noscript><meta http-equiv="refresh" content="60"></noscript>
</head><body><div id="dashboard-content">{content}</div>
<div id="connection-status" class="connection-status" role="status" aria-live="polite" hidden></div></body></html>"""


def handler_for(get_view, port, assets, get_control=None, mutate=None):
    import hmac
    import secrets
    from control_view import render as render_control
    csrf = secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        server_version = VERSION
        def log_message(self, *args):
            pass
        def host_ok(self):
            return self.headers.get("Host", "").lower() in (f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}")
        def reply(self, status, body, mime="application/json; charset=utf-8"):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode()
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
        def do_GET(self):
            if not self.host_ok():
                self.reply(403, {"error":"Απαγορεύεται."})
                return
            try:
                url = urlsplit(self.path)
                period, filt, search, provider, sort = query_values(parse_qs(url.query, max_num_fields=12))
                if url.path in ("/assets/dashboard.css", "/assets/dashboard.js", "/assets/control.css", "/assets/control.js"):
                    name = url.path.rsplit("/", 1)[1]
                    mime = "text/css; charset=utf-8" if name.endswith(".css") else "text/javascript; charset=utf-8"
                    self.reply(200, (assets / name).read_bytes(), mime)
                elif url.path == "/healthz":
                    get_view()
                    self.reply(200, {"service": VERSION, "ready": True})
                elif url.path == "/api/usage":
                    view, _ = get_view()
                    self.reply(200, view.get("usage", {}).get("periods", {}).get(period, {}))
                elif url.path == "/manage" and get_control is not None:
                    self.reply(200, render_control(get_control(), csrf).encode(), "text/html; charset=utf-8")
                elif url.path == "/api/control" and get_control is not None:
                    self.reply(200, get_control())
                elif url.path in ("/", "/fragment"):
                    view, state = get_view()
                    fn = render_page if url.path == "/" else render_content
                    self.reply(200, fn(view, state, period, filt, search, provider, sort).encode(), "text/html; charset=utf-8")
                else:
                    self.reply(404, {"error":"Η σελίδα δεν βρέθηκε."})
            except ValueError:
                self.reply(400, {"error":"Μη έγκυρο αίτημα."})
            except Exception:
                self.reply(503, {"error":"Τα τοπικά δεδομένα δεν είναι διαθέσιμα."})
        def do_POST(self):
            if (not self.host_ok() or self.path != "/api/control" or mutate is None or
                self.headers.get("Origin", "") != "http://" + self.headers.get("Host", "") or
                self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin" or
                not hmac.compare_digest(self.headers.get("X-CSRF-Token", ""), csrf)):
                self.reply(403, {"error":"Το αίτημα δεν επιτρέπεται."})
                return
            try:
                if self.headers.get("Transfer-Encoding") or self.headers.get_content_type() != "application/json":
                    raise ValueError()
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 8192:
                    raise ValueError()
                self.connection.settimeout(10)
                raw = self.rfile.read(size)
                if len(raw) != size:
                    raise ValueError()
                def unique(pairs):
                    obj = {}
                    for key, value in pairs:
                        if key in obj: raise ValueError()
                        obj[key] = value
                    return obj
                request = json.loads(raw, object_pairs_hook=unique)
                result = mutate(request)
                self.reply(200, result)
            except Exception as exc:
                from worker_control import ControlError
                if isinstance(exc, ControlError):
                    self.reply(exc.status, {"error":str(exc)})
                elif isinstance(exc, (ValueError, UnicodeError, TimeoutError)):
                    self.reply(400, {"error":"Μη έγκυρο αίτημα."})
                else:
                    self.reply(503, {"error":"Η αλλαγή δεν επιβεβαιώθηκε. Ανανέωσε τη σελίδα."})
    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", required=True, type=Path)
    parser.add_argument("--runtime-sha", required=True)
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
                view["series"] = read_series(config, view["now"])
                import worker_control as ctl
                import sqlite3
                from contextlib import closing
                try:
                    with closing(ctl.connect(config / "service-backlog.db", "ro")) as db:
                        operator = ctl.state_in(db)
                        excluded = {(p, m) for p, m in db.execute("SELECT provider,model FROM operator_models")}
                        providers = {p for (p,) in db.execute("SELECT provider FROM operator_providers")}
                    view["operator"] = operator
                    for model in view["models"]:
                        if (model["provider"], model["model"]) in excluded or model["provider"] in providers:
                            model["ready"] = "Εξαιρείται από διαχείριση"
                except sqlite3.OperationalError:
                    if not args.check:
                        raise
                cache[:] = [time.monotonic(), (view, backend.worker_state())]
            return cache[1]
    if args.check:
        view, state = get_view()
        assets = Path(__file__).parent
        for period in PERIODS:
            if "Hybrid Worker" not in render_page(view, state, period):
                raise ValueError("Dashboard rendering unavailable")
        if not all((assets / name).is_file() for name in ("dashboard.css", "dashboard.js")):
            raise ValueError("Dashboard assets unavailable")
        print("Dashboard read-only check passed.", flush=True)
        return
    from control_view import context as control_context, change as control_change
    def get_control():
        cfg = json.loads(private_read(config / "service-config.json"))
        return control_context(config, cfg)
    def mutate(request):
        cfg = json.loads(private_read(config / "service-config.json"))
        return control_change(config, cfg, request)
    server = ThreadingHTTPServer(("127.0.0.1", PORT), handler_for(get_view, PORT, Path(__file__).parent, get_control, mutate))
    server.daemon_threads = True
    print(f"{VERSION} listening on http://127.0.0.1:{PORT}/", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
