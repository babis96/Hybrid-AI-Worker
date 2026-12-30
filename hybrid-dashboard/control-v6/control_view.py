"""Presentation and validation adapters for the local worker control page."""
from datetime import datetime
import html
import json
import subprocess


def esc(value):
    return html.escape(str(value), quote=True)

SELF_LABELS = {
    "disabled": "Απενεργοποιημένη", "paused": "Σε παύση",
    "catalog_unavailable": "Ο κατάλογος δεν είναι διαθέσιμος",
    "needs_recovery": "Απαιτείται έλεγχος διακοπής",
    "running": "Εκτελείται εργασία", "waiting": "Σε αναμονή",
    "ready": "Υπάρχουν διαθέσιμες εργασίες", "dependencies_blocked": "Αναμονή εξαρτήσεων",
    "failed": "Απαιτείται έλεγχος αποτυχίας",
    "catalog_exhausted": "Ο εγκεκριμένος κατάλογος ολοκληρώθηκε",
}
FAILURE_LABELS = {
    "candidate_tests": "Η πρόταση απέτυχε στις δοκιμές",
    "regression": "Απέτυχε ο έλεγχος παλινδρόμησης", "sandbox": "Μη διαθέσιμο sandbox",
    "baseline": "Δεν επιβεβαιώθηκε η αρχική δοκιμή",
    "model_disabled": "Το μοντέλο είναι σε παύση", "repeated_patch": "Επαναλαμβανόμενη πρόταση",
    "network": "Σφάλμα δικτύου", "authentication": "Σφάλμα πρόσβασης παρόχου",
    "rate_limit": "Όριο παρόχου", "provider": "Σφάλμα παρόχου",
    "capacity": "Έλλειψη διαθέσιμης χωρητικότητας", "invalid_data": "Μη έγκυρα δεδομένα",
    "runtime": "Σφάλμα εκτέλεσης", "recovery_unconfirmed": "Απαιτείται έλεγχος ανάκτησης",
    "unknown": "Δεν υπάρχει καταγεγραμμένη αιτία",
}

REVIEW_LABELS = {
    "dispatch_paused": "Η δρομολόγηση είναι σε παύση",
    "self_paused": "Η αυτοανάπτυξη είναι σε παύση",
    "model_disabled": "Το απαιτούμενο μοντέλο είναι σε παύση",
    "dependency_missing": "Λείπει καταγεγραμμένη εξάρτηση",
    "dependency_failed": "Μια εξάρτηση δεν ολοκληρώθηκε επιτυχώς",
    "dependency_waiting": "Αναμονή εξάρτησης",
    "reconcile": "Απαιτείται έλεγχος του τοπικού Git",
    "check_ref": "Η επανάληψη απαιτεί έλεγχο του τοπικού Git",
    "exhausted": "Εξαντλήθηκε το όριο επαναλήψεων",
}


def context(path, cfg):
    import worker_control as ctl
    from worker_diagnostics import self_summary
    models = ctl.model_set(path, cfg)
    catalog, catalog_ok = {}, True
    try:
        catalog = ctl.local_catalog(cfg)
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError):
        catalog_ok = False
    state = ctl.snapshot(path / "service-backlog.db")
    state.update(models=sorted(models), catalog=catalog, catalog_available=catalog_ok,
                 self_enabled=cfg.get("self_development_enabled") is True,
                 maximum=cfg.get("self_parallelism", 1) if cfg.get("self_development_enabled") is True else 1)
    if type(state["maximum"]) is not int or state["maximum"] not in (1, 2):
        raise ValueError("invalid configured limit")
    state["self_status"] = self_summary(state)
    return state


def change(path, cfg, request):
    import worker_control as ctl
    if type(request) is not dict:
        raise ctl.ControlError("Μη έγκυρο αίτημα.")
    action = request.get("action")
    models = ctl.model_set(path, cfg) if isinstance(action, str) and action.startswith("model.") else set()
    if isinstance(action, str) and action.startswith("provider."):
        models = ctl.model_set(path, cfg)
    catalog = ctl.local_catalog(cfg) if action == "catalog.request" else {}
    enabled = cfg.get("self_development_enabled") is True
    maximum = cfg.get("self_parallelism", 1) if enabled else 1
    if type(maximum) is not int or maximum not in (1, 2):
        raise ValueError("invalid configured limit")
    return ctl.apply(path / "service-backlog.db", request, models, catalog, maximum, enabled,
                     retry_guard=lambda task, payload: ctl.retry_safe(cfg, task, payload))


def button(label, action, target=None, value=None, danger=False):
    return (f'<button type="button" class="control-button {"danger" if danger else ""}" '
            f'data-action="{esc(action)}" data-target="{esc(json.dumps(target, ensure_ascii=False))}" '
            f'data-value="{esc(json.dumps(value))}">{esc(label)}</button>')


def render(state, csrf):
    paused, self_paused = state["dispatch_paused"], state["self_paused"]
    enabled, maximum = state["self_enabled"], state["maximum"]
    current = state["self_limit"] or maximum
    dispatch = button("Συνέχιση", "dispatch.resume") if paused else button("Παύση νέων εργασιών", "dispatch.pause", danger=True)
    self_action = (button("Συνέχιση αυτοανάπτυξης", "self.resume") if self_paused else
                   button("Παύση αυτοανάπτυξης", "self.pause")) if enabled else ""
    limits = "".join(f'<option value="{i}" {"selected" if i == current else ""}>{i}</option>'
                     for i in range(1, maximum + 1))
    disabled = {tuple(x) for x in state["disabled_models"]}
    providers_off = set(state["disabled_providers"])
    provider_rows = []
    for provider in sorted({p for p, _ in state["models"]}):
        off = provider in providers_off
        provider_rows.append(f'<tr><td><strong>{esc(provider)}</strong></td><td>'
                             f'{"Σε παύση" if off else "Επιτρέπεται"}</td><td>'
                             f'{button("Συνέχιση" if off else "Παύση", "provider.enable" if off else "provider.disable", provider, danger=not off)}</td></tr>')
    model_rows = []
    for provider, model in state["models"]:
        off = (provider, model) in disabled
        action = button("Ενεργοποίηση" if off else "Απενεργοποίηση", "model.enable" if off else "model.disable",
                        [provider, model], danger=not off)
        model_rows.append(f'<tr><td><strong>{esc(model)}</strong><small>{esc(provider)}</small></td>'
                          f'<td><span class="badge {"neutral" if off else "good"}"><i></i>'
                          f'{"Εξαιρείται" if off else "Πάροχος σε παύση" if provider in providers_off else "Επιτρέπεται"}</span></td><td>{action}</td></tr>')
    tasks = state["tasks"]
    task_states = {t["id"]: t["state"] for t in tasks}
    active = [t for t in tasks if t["state"] in ("PENDING", "RUNNING", "INTERRUPTED", "FAIL", "CANCELLED")]
    task_rows = []
    for t in active:
        id, status = t["id"], t["state"]
        controls = ""
        if status == "PENDING":
            controls = (f'<label class="priority">Προτεραιότητα <input type="number" min="0" max="100" '
                        f'value="{t["priority"]}" data-priority="{esc(id)}"></label>' +
                        button("Αποθήκευση", "task.priority", id) + button("Ακύρωση", "task.cancel", id, danger=True))
        elif status == "CANCELLED":
            controls = button("Επαναφορά", "task.restore", id)
        elif (status == "FAIL" and t["self_task"] and t["retries"] < 3
              and not t.get("recovery_required") and t.get("retry_state") in (None, "check_ref")):
            controls = button("Έλεγχος & επανάληψη", "task.retry", id)
        dependencies = ", ".join(t["dependencies"]) or "Καμία"
        failure = FAILURE_LABELS.get(t.get("failure"), "")
        explanation = f'<small>{esc(failure)}</small>' if failure else ""
        reason = "reconcile" if t.get("recovery_required") else t.get("block_reason") or t.get("retry_state")
        if reason in REVIEW_LABELS:
            explanation += f'<small>{esc(REVIEW_LABELS[reason])}</small>'
        task_rows.append(f'<tr id="task-{esc(id)}"><td><strong>{esc(id)}</strong><small>{esc(t["lane"] or "—")} · '
                         f'Εξαρτήσεις {esc(dependencies)}</small>{explanation}</td><td>{esc(status)}</td><td class="controls">{controls or "—"}</td></tr>')
    insights = state.get("insights", {})
    attention = []
    for t in active:
        reason = ("reconcile" if t["state"] == "INTERRUPTED" or t.get("recovery_required")
                  else t.get("block_reason") or t.get("retry_state"))
        if reason in REVIEW_LABELS:
            attention.append(f'<li><a href="#task-{esc(t["id"])}">{esc(t["id"])}</a> · {esc(REVIEW_LABELS[reason])}</li>')
    attention_html = ("<ul>" + "".join(attention[:8]) + "</ul>") if attention else "<p class=\"subtle\">Δεν υπάρχουν καταγεγραμμένα σημεία προσοχής.</p>"
    review_panel = (f'<section class="panel"><h2>Σημεία προσοχής</h2><p class="subtle">'
                    f'{int(insights.get("blocked", 0))} σε αναμονή · '
                    f'{int(insights.get("reconcile", 0))} για ανάκτηση · '
                    f'{int(insights.get("retry_check", 0))} για έλεγχο επανάληψης.</p>{attention_html}'
                    f'<small>Η δυνατότητα εκτέλεσης εξαρτάται και από τα όρια και την κατάσταση Git.</small></section>') if insights else ""
    catalog_rows = []
    for id, spec in state["catalog"].items():
        request = state["requests"].get(id)
        status = task_states.get(id) or ("WAITING" if request == "WAITING" else "Διαθέσιμη")
        if id in task_states:
            action = ""
        elif request == "WAITING":
            action = button("Απόσυρση προτεραιότητας", "catalog.withdraw", id)
        else:
            action = button("Ζήτηση προτεραιότητας", "catalog.request", id)
        catalog_rows.append(f'<tr><td><strong>{esc(id)}</strong><small>{esc(spec["objective"])}</small></td>'
                            f'<td>{esc(status)}</td><td>{action}</td></tr>')
    audit = []
    for entry in state["audit"]:
        stamp = datetime.fromtimestamp(entry["created"]).astimezone().strftime("%d/%m %H:%M")
        detail = entry["target"] or (str(entry["value"]) if entry["value"] is not None else "—")
        audit.append(f'<tr><td>{esc(stamp)}</td><td>{esc(entry["action"])}</td><td>{esc(detail)}</td>'
                     f'<td>#{entry["revision"]}</td></tr>')
    return f"""<!doctype html><html lang="el"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="csrf-token" content="{esc(csrf)}">
<title>Hybrid Worker · Διαχείριση</title><link rel="stylesheet" href="/assets/dashboard.css">
<link rel="stylesheet" href="/assets/control.css"><script defer src="/assets/control.js"></script></head>
<body><header class="site-header"><div class="header-inner"><a class="brand" href="/">Hybrid Worker</a>
<nav class="main-nav"><a href="/">Επισκόπηση</a><a href="/manage" aria-current="page">Διαχείριση</a></nav>
<button type="button" class="control-button" id="control-theme" aria-label="Αλλαγή θέματος">Θέμα</button></div></header>
<main class="shell management"><section class="section-head"><div><p class="eyebrow">Έλεγχος λειτουργίας</p>
<h1>Διαχείριση worker</h1><p class="subtle">Αλλαγές στην τοπική ουρά και στη δρομολόγηση. Αναθεώρηση #{state["revision"]}.</p></div></section>
<div id="control-message" class="control-message" role="status" aria-live="polite" hidden></div>
{review_panel}
<div class="control-grid"><section class="panel"><h2>Εκτέλεση</h2><p>{'Σε παύση' if paused else 'Επιτρέπονται νέες εργασίες'}</p>
<p class="subtle">Οι εργασίες που εκτελούνται ολοκληρώνονται κανονικά.</p>{dispatch}</section>
<section class="panel"><h2>Αυτοανάπτυξη</h2><p>{'Απενεργοποιημένη στη ρύθμιση' if not enabled else 'Σε παύση' if self_paused else 'Ενεργή'}</p>
<p class="subtle">{esc(SELF_LABELS.get(state.get("self_status", {}).get("status"), "Άγνωστη κατάσταση"))} · Όριο παράλληλων εργασιών έως {maximum}.</p>{self_action}
{f'<div class="limit"><label>Όριο <select id="self-limit">{limits}</select></label><button type="button" class="control-button" data-limit>Αποθήκευση</button></div>' if enabled else ''}</section></div>
<section class="panel"><h2>Πάροχοι</h2><p class="subtle">Η παύση καλύπτει όλα τα μοντέλα του παρόχου. Οι ατομικές εξαιρέσεις διατηρούνται.</p>
<div class="table-wrap"><table><thead><tr><th>Πάροχος</th><th>Δρομολόγηση</th><th>Ενέργεια</th></tr></thead><tbody>{''.join(provider_rows) or '<tr><td colspan="3">Δεν υπάρχουν εγκεκριμένοι πάροχοι.</td></tr>'}</tbody></table></div></section>
<section class="panel"><h2>Μοντέλα</h2><p class="subtle">Η εξαίρεση ισχύει για νέες κλήσεις. Τα όρια και η επιλεξιμότητα του παρόχου παραμένουν σε ισχύ.</p>
<div class="table-wrap"><table><thead><tr><th>Μοντέλο</th><th>Δρομολόγηση</th><th>Ενέργεια</th></tr></thead><tbody>{''.join(model_rows) or '<tr><td colspan="3">Δεν υπάρχουν εγκεκριμένα μοντέλα.</td></tr>'}</tbody></table></div></section>
<section class="panel"><h2>Εργασίες</h2><p class="subtle">Οι διακοπείσες και οι ήδη εκτελούμενες εργασίες χρειάζονται ξεχωριστό έλεγχο.</p>
<div class="table-wrap"><table><thead><tr><th>Εργασία</th><th>Κατάσταση</th><th>Ενέργειες</th></tr></thead><tbody>{''.join(task_rows) or '<tr><td colspan="3">Δεν υπάρχουν εκκρεμείς εργασίες.</td></tr>'}</tbody></table></div></section>
<section class="panel"><h2>Εγκεκριμένος κατάλογος</h2><p class="subtle">Η ζήτηση προτεραιότητας τηρεί τις εξαρτήσεις και τα διαθέσιμα όρια.</p>
{'' if state["catalog_available"] else '<p>Ο τοπικός κατάλογος δεν είναι διαθέσιμος.</p>'}
<div class="table-wrap"><table><thead><tr><th>Εργασία</th><th>Κατάσταση</th><th>Ενέργεια</th></tr></thead><tbody>{''.join(catalog_rows) or '<tr><td colspan="3">Δεν υπάρχουν εγκεκριμένες εργασίες.</td></tr>'}</tbody></table></div></section>
<section class="panel"><h2>Ιστορικό αλλαγών</h2><div class="table-wrap"><table><thead><tr><th>Ώρα</th><th>Ενέργεια</th><th>Στόχος</th><th>Αναθεώρηση</th></tr></thead><tbody>{''.join(audit) or '<tr><td colspan="4">Δεν υπάρχουν αλλαγές.</td></tr>'}</tbody></table></div></section>
</main><div hidden id="control-revision" data-revision="{state["revision"]}"></div></body></html>"""
