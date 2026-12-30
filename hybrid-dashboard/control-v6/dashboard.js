"use strict";
document.documentElement.classList.add("js");

const root = document.getElementById("dashboard-content");
const statusBox = document.getElementById("connection-status");
const norm = value => String(value).toLocaleLowerCase("el").normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim();
let request = null;
let toastTimer = null;
let scrollFrame = 0;
const themeMedia = window.matchMedia("(prefers-color-scheme: dark)");
let chosenTheme = null;
try {
  const saved = localStorage.getItem("hybrid-worker-theme");
  if (saved === "light" || saved === "dark") chosenTheme = saved;
} catch (_) {}

function applyTheme() {
  const theme = chosenTheme || (themeMedia.matches ? "dark" : "light");
  document.documentElement.dataset.theme = theme;
  const button = document.getElementById("theme-toggle");
  if (button) {
    button.hidden = false;
    button.setAttribute("aria-label", theme === "dark" ? "Φωτεινό θέμα" : "Σκούρο θέμα");
    button.title = theme === "dark" ? "Φωτεινό θέμα" : "Σκούρο θέμα";
  }
}

themeMedia.addEventListener("change", () => { if (!chosenTheme) applyTheme(); });
window.addEventListener("storage", event => {
  if (event.key === "hybrid-worker-theme") {
    chosenTheme = ["light", "dark"].includes(event.newValue) ? event.newValue : null;
    applyTheme();
  }
});

function localTimes() {
  const format = new Intl.DateTimeFormat("el-GR", {
    day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit"
  });
  document.querySelectorAll("time[data-local-time]").forEach(el => {
    const date = new Date(el.dateTime);
    if (!Number.isNaN(date.getTime())) el.textContent = format.format(date);
  });
}

function controls() {
  return {
    search: document.getElementById("model-search"),
    filter: document.getElementById("model-filter"),
    provider: document.getElementById("provider-filter"),
    sort: document.getElementById("model-sort")
  };
}

function updateLinks() {
  const c = controls();
  if (!c.search) return;
  document.querySelectorAll("a[data-period]").forEach(link => {
    const url = new URL(location.pathname, location.origin);
    url.searchParams.set("period", link.dataset.period);
    url.searchParams.set("filter", c.filter.value);
    if (c.search.value) url.searchParams.set("q", c.search.value);
    if (c.provider.value) url.searchParams.set("provider", c.provider.value);
    if (c.sort.value !== "ready") url.searchParams.set("sort", c.sort.value);
    link.href = url.href;
  });
}

function applyModels(writeUrl = true) {
  const c = controls();
  const tbody = document.querySelector(".model-table tbody");
  if (!c.search || !tbody) return;
  const query = norm(c.search.value);
  const rows = Array.from(tbody.querySelectorAll("[data-model-row]"));
  let visible = 0;
  rows.forEach(row => {
    const ready = row.dataset.ready === "1";
    const match = (c.filter.value === "all" || (c.filter.value === "ready" ? ready : !ready)) &&
      (!c.provider.value || row.dataset.provider === c.provider.value) &&
      (!query || norm(row.dataset.search).includes(query));
    row.hidden = !match;
    if (match) visible++;
  });
  const compareText = (a, b) => a.localeCompare(b, "el", {sensitivity: "base"});
  rows.sort((a, b) => {
    const x = a.dataset, y = b.dataset;
    if (c.sort.value === "name") return compareText(x.name, y.name) || compareText(x.provider, y.provider);
    if (c.sort.value === "tokens") {
      const ax = x.tokens === "" ? -1 : Number(x.tokens);
      const by = y.tokens === "" ? -1 : Number(y.tokens);
      if (ax !== by) return by - ax;
    } else if (c.sort.value === "tasks" && Number(x.tasks) !== Number(y.tasks)) {
      return Number(y.tasks) - Number(x.tasks);
    } else if (c.sort.value === "ready" && x.ready !== y.ready) {
      return Number(y.ready) - Number(x.ready);
    }
    return compareText(x.provider, y.provider) || compareText(x.name, y.name);
  });
  rows.forEach(row => tbody.appendChild(row));
  const empty = document.getElementById("no-models");
  if (empty) empty.hidden = visible > 0;
  if (writeUrl) {
    const url = new URL(location.href);
    const values = {q: c.search.value, filter: c.filter.value, provider: c.provider.value, sort: c.sort.value};
    Object.entries(values).forEach(([key, value]) => {
      if (!value || (key === "sort" && value === "ready")) url.searchParams.delete(key);
      else url.searchParams.set(key, value);
    });
    history.replaceState(null, "", url);
  }
  updateLinks();
}

function activeSection() {
  const links = Array.from(document.querySelectorAll(".main-nav [data-section]"));
  if (!links.length) return;
  const header = document.querySelector(".site-header");
  const threshold = (header ? header.getBoundingClientRect().height : 72) + 35;
  let active = links[0].dataset.section;
  links.forEach(link => {
    const section = document.getElementById(link.dataset.section);
    if (section && section.getBoundingClientRect().top <= threshold) active = link.dataset.section;
  });
  links.forEach(link => {
    if (link.dataset.section === active) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  });
}

function scheduleNav() {
  if (!scrollFrame) scrollFrame = requestAnimationFrame(() => { scrollFrame = 0; activeSection(); });
}

function message(text, temporary = false) {
  clearTimeout(toastTimer);
  statusBox.textContent = text;
  statusBox.hidden = false;
  if (temporary) toastTimer = setTimeout(() => { statusBox.hidden = true; }, 2500);
}

async function refresh(manual = false, navigation = false) {
  if (request) request.abort();
  const current = new AbortController();
  request = current;
  const timeout = setTimeout(() => current.abort(), 15000);
  try {
    const url = new URL("/fragment", location.origin);
    url.search = location.search;
    const response = await fetch(url, {signal: current.signal, cache: "no-store"});
    if (!response.ok) throw new Error("unavailable");
    const markup = await response.text();
    if (request !== current) return;
    const c = controls();
    const values = c.search ? [c.search.value, c.filter.value, c.provider.value, c.sort.value] : null;
    const opened = new Set(Array.from(root.querySelectorAll("details[open][id]"), e => e.id));
    const active = document.activeElement;
    const focusId = active && root.contains(active) ? active.id : "";
    const selection = c.search && active === c.search ? [c.search.selectionStart, c.search.selectionEnd] : null;
    root.innerHTML = markup;
    applyTheme();
    if (!navigation && values) {
      const next = controls();
      if (next.search) {
        next.search.value = values[0];
        next.filter.value = values[1];
        if (!Array.from(next.provider.options).some(o => o.value === values[2])) {
          next.provider.add(new Option(values[2], values[2]));
        }
        next.provider.value = values[2];
        next.sort.value = values[3];
      }
    }
    opened.forEach(id => { const el = document.getElementById(id); if (el) el.open = true; });
    localTimes();
    applyModels(false);
    activeSection();
    if (focusId) {
      const next = document.getElementById(focusId);
      if (next) {
        next.focus({preventScroll: true});
        if (selection && next.id === "model-search") {
          try { next.setSelectionRange(...selection); } catch (_) {}
        }
      }
    }
    statusBox.hidden = true;
    if (manual) message("Τα δεδομένα ανανεώθηκαν.", true);
  } catch (_) {
    if (request === current) message("Η ανανέωση απέτυχε. Εμφανίζονται τα τελευταία διαθέσιμα δεδομένα.");
  } finally {
    clearTimeout(timeout);
    if (request === current) request = null;
  }
}

document.addEventListener("input", event => {
  if (event.target.id === "model-search") applyModels();
});
document.addEventListener("change", event => {
  if (["model-filter", "provider-filter", "model-sort"].includes(event.target.id)) applyModels();
});
document.addEventListener("submit", event => {
  if (event.target.id === "model-filters") { event.preventDefault(); applyModels(); }
});
document.addEventListener("click", event => {
  if (event.target.closest("#theme-toggle")) {
    chosenTheme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    try { localStorage.setItem("hybrid-worker-theme", chosenTheme); } catch (_) {}
    applyTheme();
    return;
  }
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
window.addEventListener("scroll", scheduleNav, {passive: true});
window.addEventListener("resize", scheduleNav);
setInterval(() => { if (!document.hidden && !request) refresh(); }, 30000);
applyTheme();
localTimes();
applyModels(false);
activeSection();
