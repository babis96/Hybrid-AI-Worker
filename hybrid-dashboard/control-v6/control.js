"use strict";
(() => {
  const token = document.querySelector('meta[name="csrf-token"]').content;
  const revision = Number(document.getElementById("control-revision").dataset.revision);
  const message = document.getElementById("control-message");
  let busy = false;
  const media = window.matchMedia("(prefers-color-scheme: dark)");
  let theme = null;
  try { theme = localStorage.getItem("hybrid-worker-theme"); } catch (_) {}
  function applyTheme() {
    document.documentElement.dataset.theme = ["light", "dark"].includes(theme) ? theme : media.matches ? "dark" : "light";
  }
  media.addEventListener("change", applyTheme);
  window.addEventListener("storage", event => {
    if (event.key === "hybrid-worker-theme") { theme = event.newValue; applyTheme(); }
  });
  applyTheme();
  function show(text) {
    message.hidden = false;
    message.textContent = text;
    message.scrollIntoView({block: "nearest"});
  }
  async function submit(action, target, value) {
    if (busy) return;
    if (!window.confirm("Να εφαρμοστεί αυτή η αλλαγή στον worker;")) return;
    busy = true;
    document.querySelectorAll("button").forEach(b => { b.disabled = true; });
    try {
      const bytes = crypto.getRandomValues(new Uint8Array(16));
      const request_id = Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("");
      const response = await fetch("/api/control", {
        method: "POST", headers: {"Content-Type": "application/json", "X-CSRF-Token": token},
        body: JSON.stringify({request_id, revision, action, target, value})
      });
      const result = await response.json();
      if (!response.ok) {
        show(result.error || "Η αλλαγή δεν εφαρμόστηκε.");
        if (response.status === 409) {
          const link = document.createElement("a");
          link.href = "/manage"; link.textContent = " Ανανέωση"; message.appendChild(link);
        }
        return;
      }
      location.reload();
    } catch (_) {
      show("Δεν επιβεβαιώθηκε η αλλαγή. Ανανέωσε τη σελίδα πριν δοκιμάσεις ξανά.");
      const link = document.createElement("a");
      link.href = "/manage"; link.textContent = " Ανανέωση"; message.appendChild(link);
    } finally {
      busy = false;
      document.querySelectorAll("button").forEach(b => { b.disabled = false; });
    }
  }
  document.addEventListener("click", event => {
    const b = event.target.closest("button");
    if (!b) return;
    if (b.id === "control-theme") {
      theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      try { localStorage.setItem("hybrid-worker-theme", theme); } catch (_) {}
      applyTheme();
    } else if (b.hasAttribute("data-limit")) {
      submit("limit.set", null, Number(document.getElementById("self-limit").value));
    } else if (b.dataset.action) {
      let value = JSON.parse(b.dataset.value);
      const target = JSON.parse(b.dataset.target);
      if (b.dataset.action === "task.priority") {
        const input = Array.from(document.querySelectorAll("[data-priority]")).find(x => x.dataset.priority === target);
        value = Number(input.value);
        if (!input.reportValidity() || !Number.isInteger(value)) return;
      }
      submit(b.dataset.action, target, value);
    }
  });
})();
