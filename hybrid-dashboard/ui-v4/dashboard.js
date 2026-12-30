"use strict";
document.documentElement.classList.add("js");

const root = document.getElementById("dashboard-content");
const connection = document.getElementById("connection-status");
let controller = null;
let toastTimer = null;

function normalized(value) {
  return value.toLocaleLowerCase("el").normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim();
}

function localTimes() {
  const format = new Intl.DateTimeFormat("el-GR", {
    day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit"
  });
  document.querySelectorAll("time[data-local-time]").forEach(el => {
    const date = new Date(el.dateTime);
    if (!Number.isNaN(date.getTime())) el.textContent = format.format(date);
  });
}

function filterModels(updateUrl = true) {
  const input = document.getElementById("model-search");
  const select = document.getElementById("model-filter");
  if (!input || !select) return;
  const query = normalized(input.value);
  let count = 0;
  document.querySelectorAll("[data-model-row]").forEach(row => {
    const ready = row.dataset.ready === "1";
    const match = (select.value === "all" || (select.value === "ready" ? ready : !ready)) &&
      (!query || normalized(row.dataset.search || "").includes(query));
    row.hidden = !match;
    if (match) count++;
  });
  const empty = document.getElementById("no-models");
  if (empty) empty.hidden = count > 0;
  if (updateUrl) {
    const url = new URL(location.href);
    url.searchParams.set("filter", select.value);
    if (input.value) url.searchParams.set("q", input.value);
    else url.searchParams.delete("q");
    history.replaceState(null, "", url);
    updatePeriodLinks();
  }
}

function updatePeriodLinks() {
  const input = document.getElementById("model-search");
  const select = document.getElementById("model-filter");
  document.querySelectorAll("a[data-period]").forEach(link => {
    const url = new URL(location.href);
    url.searchParams.set("period", link.dataset.period);
    if (select) url.searchParams.set("filter", select.value);
    if (input && input.value) url.searchParams.set("q", input.value);
    else url.searchParams.delete("q");
    link.href = url.href;
  });
}

function message(text, temporary = false) {
  clearTimeout(toastTimer);
  connection.textContent = text;
  connection.hidden = false;
  if (temporary) toastTimer = setTimeout(() => { connection.hidden = true; }, 2500);
}

async function refresh(manual = false, navigation = false) {
  if (controller) controller.abort();
  const current = new AbortController();
  controller = current;
  const timeout = setTimeout(() => current.abort(), 12000);
  try {
    const url = new URL("/fragment", location.origin);
    url.search = location.search;
    const response = await fetch(url, {signal: current.signal, cache: "no-store"});
    if (!response.ok) throw new Error("unavailable");
    const html = await response.text();
    if (controller !== current) return;
    const oldInput = document.getElementById("model-search");
    const oldSelect = document.getElementById("model-filter");
    const query = oldInput ? oldInput.value : "";
    const filter = oldSelect ? oldSelect.value : "ready";
    const opened = new Set(Array.from(root.querySelectorAll("details[open][id]"), e => e.id));
    const active = document.activeElement;
    const focusId = active && root.contains(active) ? active.id : "";
    const selection = active === oldInput ? [oldInput.selectionStart, oldInput.selectionEnd] : null;
    root.innerHTML = html;
    // Keep an in-progress search intact during background refresh.
    if (!navigation) {
      const input = document.getElementById("model-search");
      const select = document.getElementById("model-filter");
      if (input) input.value = query;
      if (select) select.value = filter;
    }
    opened.forEach(id => { const el = document.getElementById(id); if (el) el.open = true; });
    localTimes();
    filterModels(false);
    updatePeriodLinks();
    if (focusId) {
      const next = document.getElementById(focusId);
      if (next) {
        next.focus({preventScroll: true});
        if (selection && next.id === "model-search") {
          try { next.setSelectionRange(...selection); } catch (_) {}
        }
      }
    }
    connection.hidden = true;
    if (manual) message("Τα δεδομένα ανανεώθηκαν.", true);
  } catch (error) {
    if (controller === current) message("Η ανανέωση απέτυχε. Εμφανίζονται τα τελευταία διαθέσιμα δεδομένα.");
  } finally {
    clearTimeout(timeout);
    if (controller === current) controller = null;
  }
}

document.addEventListener("input", event => {
  if (event.target.id === "model-search") {
    filterModels(false);
    updatePeriodLinks();
  }
});
document.addEventListener("change", event => {
  if (event.target.id === "model-filter") filterModels();
});
document.addEventListener("submit", event => {
  if (event.target.id === "model-filters") {
    event.preventDefault();
    filterModels();
  }
});
document.addEventListener("click", event => {
  const refreshButton = event.target.closest("[data-refresh]");
  if (refreshButton) { event.preventDefault(); refresh(true); return; }
  const link = event.target.closest("a[data-period]");
  if (link && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
    event.preventDefault();
    history.pushState(null, "", link.href);
    refresh(false, true);
  }
});
window.addEventListener("popstate", () => refresh(false, true));
setInterval(() => { if (!document.hidden && !controller) refresh(); }, 30000);
localTimes();
filterModels(false);
updatePeriodLinks();
