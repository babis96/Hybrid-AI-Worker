"use strict";
// Offline logic tests with a small DOM stub. No browser or network is used.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const source = fs.readFileSync(path.join(__dirname, "dashboard.js"), "utf8");

function harness(saved = null, dark = false) {
  const events = {}, windowEvents = {}, mediaEvents = {}, storage = new Map();
  if (saved) storage.set("hybrid-worker-theme", saved);
  const el = (id, value = "") => ({
    id, value, hidden: true, attrs: {}, dataset: {},
    setAttribute(k,v) { this.attrs[k] = v; },
    removeAttribute(k) { delete this.attrs[k]; }
  });
  const search = el("model-search"), filter = el("model-filter", "ready");
  const provider = el("provider-filter"), sort = el("model-sort", "ready");
  provider.options = [{value:""}];
  const theme = el("theme-toggle"), status = el("connection-status"), empty = el("no-models");
  const rows = [
    {dataset:{ready:"0",provider:"groq",name:"B",tokens:"20",tasks:"1",search:"groq B"}},
    {dataset:{ready:"1",provider:"gemini",name:"A",tokens:"100",tasks:"2",search:"gemini A"}},
    {dataset:{ready:"1",provider:"groq",name:"C",tokens:"",tasks:"0",search:"groq C"}}
  ];
  const body = {querySelectorAll:() => rows.slice(), appendChild(row) {
    rows.splice(rows.indexOf(row), 1); rows.push(row);
  }};
  const root = {querySelectorAll:() => [], contains:() => false};
  const ids = {"model-search":search,"model-filter":filter,"provider-filter":provider,
    "model-sort":sort,"theme-toggle":theme,"connection-status":status,"no-models":empty,
    "dashboard-content":root};
  const link = {dataset:{period:"7d"}, href:"http://127.0.0.1:8765/?period=7d"};
  const doc = {
    documentElement:{classList:{add(){}},dataset:{}}, hidden:false, activeElement:{},
    getElementById:id => ids[id] || null,
    querySelector:s => s === ".model-table tbody" ? body : null,
    querySelectorAll:s => s === "a[data-period]" ? [link] : [],
    addEventListener:(k,fn) => {events[k]=fn;}
  };
  const media = {matches:dark, addEventListener:(k,fn) => {mediaEvents[k]=fn;}};
  const win = {matchMedia:() => media, addEventListener:(k,fn) => {windowEvents[k]=fn;}};
  let location = new URL("http://127.0.0.1:8765/");
  const history = {
    replaceState:(_a,_b,url) => {location.href=String(url);},
    pushState:(_a,_b,url) => {location.href=String(url);}
  };
  const context = vm.createContext({document:doc,window:win,location,history,URL,AbortController,
    localStorage:{getItem:k => storage.get(k) || null,setItem:(k,v) => storage.set(k,v)},
    setTimeout,clearTimeout,setInterval:() => 0,requestAnimationFrame:fn => fn(),
    fetch:async () => ({ok:false})});
  vm.runInContext(source, context);
  return {context,doc,rows,search,filter,provider,sort,theme,status,empty,storage,events,media,mediaEvents,windowEvents,location,link};
}

(async () => {
  const h = harness(null, true);
  assert.equal(h.doc.documentElement.dataset.theme, "dark");
  assert.equal(h.theme.hidden, false);
  h.events.click({target:{closest:s => s === "#theme-toggle" ? h.theme : null}});
  assert.equal(h.doc.documentElement.dataset.theme, "light");
  assert.equal(h.storage.get("hybrid-worker-theme"), "light");
  h.media.matches = true; h.mediaEvents.change();
  assert.equal(h.doc.documentElement.dataset.theme, "light");
  h.filter.value = "all"; h.provider.value = "groq"; h.sort.value = "tokens";
  h.events.change({target:{id:"provider-filter"}});
  assert.equal(h.rows.filter(r => !r.hidden).length, 2);
  assert.equal(h.rows[0].dataset.name, "A");
  assert.equal(h.location.searchParams.get("provider"), "groq");
  assert.match(h.link.href, /provider=groq/);
  h.search.value="missing"; h.events.input({target:h.search});
  assert.equal(h.empty.hidden, false);
  h.search.value="B"; h.events.input({target:h.search});
  assert.equal(h.rows.filter(r => !r.hidden).length, 1);
  await vm.runInContext("refresh(true)", h.context);
  assert.equal(h.status.hidden, false);
  assert.match(h.status.textContent, /απέτυχε/);
  const light = harness("dark", false);
  assert.equal(light.doc.documentElement.dataset.theme, "dark");
  console.log("Dashboard JavaScript logic checks passed.");
})().catch(err => { console.error(err); process.exitCode = 1; });
