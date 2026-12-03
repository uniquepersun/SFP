"use strict";
const $ = (s) => document.querySelector(s);
const el = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const post = (u, b) => fetch(u, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) }).then((r) => r.json());
const swap = (fn) => (document.startViewTransition ? document.startViewTransition(fn) : fn()); // fluid state change where supported
const EXAMPLES = ["A USB-powered ESP32 desk sensor with a green LED, a button and an I2C header", "A WiFi doorbell with a push button and a status light", "A plant monitor with a soil-moisture sensor and an indicator LED", "A BLE beacon on a tiny board with a user button"];
let history = [], run = null, artifacts = {}, tab = "overview", stageEls = {}, costData = null, renders = [], filter = "all", arch = null;

fetch("/api/state").then((r) => r.json()).then((s) => {
  const b = $("#status"); b.textContent = s.model_ready ? "model ready" : "add an API key: sfp setup --keys";
  b.className = "badge badge-soft " + (s.model_ready ? "badge-success" : "badge-warning");
  window.STAGES = s.stages;
});
EXAMPLES.forEach((t) => { const c = el("button", "chip", esc(t)); c.type = "button"; c.onclick = () => { $("#prompt").value = t; $("#prompt").focus(); }; $("#examples").append(c); });
$("#ask").addEventListener("submit", (e) => { e.preventDefault(); const t = $("#prompt").value.trim(); if (!t) return; swap(() => { $("#hero").hidden = true; $("#work").hidden = false; }); history = [{ role: "user", content: t }]; addMsg("user", esc(t)); converse(); });
$("#prompt").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#ask").requestSubmit(); } });

function addMsg(kind, html) { const m = el("div", "msg " + kind, html); $("#messages").append(m); m.scrollIntoView({ behavior: "smooth", block: "end" }); return m; }
function typing() { return addMsg("agent", '<span class="loading loading-dots loading-sm"></span>'); }

async function converse() {
  const t = typing();
  const r = await post("/api/clarify", { history }).catch((e) => ({ error: String(e) }));
  t.remove();
  if (r.declined) return addMsg("err", esc(r.declined));
  if (r.error) return addMsg("err", esc(r.error));
  if (r.message) addMsg("agent", esc(r.message));
  if (r.ready) return start(r.brief);
  const card = addMsg("agent", ""); const answers = []; const qs = r.questions;
  qs.forEach((q, i) => {
    const box = el("div", "q", `<p>${esc(q.q)}</p>`); const chips = el("div", "chips");
    const pick = (v) => { answers[i] = v; chips.querySelectorAll(".chip").forEach((c) => c.style.opacity = c.textContent === v ? 1 : .45); if (answers.filter(Boolean).length === qs.length) submit(); };
    (q.options || []).forEach((o) => { const c = el("button", "chip", esc(o)); c.type = "button"; c.onclick = () => pick(o); chips.append(c); });
    const inp = el("input"); inp.placeholder = "or type your own, then Enter"; inp.onkeydown = (e) => { if (e.key === "Enter" && inp.value.trim()) pick(inp.value.trim()); };
    box.append(chips, inp); card.append(box);
  });
  function submit() { const text = answers.join("; "); card.querySelectorAll("button,input").forEach((x) => x.disabled = true); history.push({ role: "assistant", content: JSON.stringify({ questions: qs }), questions_text: qs.map((q) => q.q).join(" / ") }, { role: "user", content: text }); addMsg("user", esc(text)); converse(); }
}

async function start(brief) {
  addMsg("agent", "Great. Building it now: you can watch each stage on the right.");
  const r = await post("/api/start", { brief, gallery: "quick" });
  if (r.error || r.declined) return addMsg("err", esc(r.error || r.declined));
  watch(r.run);
}

function watch(id) {
  run = id; location.hash = "run=" + id;
  buildStages();
  const es = new EventSource("/api/events/" + id);
  es.onmessage = (m) => handle(JSON.parse(m.data));
  es.addEventListener("end", () => es.close());
}
function buildStages() {
  const ol = $("#stages"); ol.innerHTML = ""; stageEls = {};
  (window.STAGES || []).forEach(([id, title], i) => { const li = el("li", "stage", `<span class="dot">${i + 1}</span><div><b>${esc(title)}</b><small></small><div class="bar"><i></i></div></div>`); li.style.animationDelay = i * 60 + "ms"; ol.append(li); stageEls[id] = li; });
}
function handle(ev) {
  if (ev.kind === "stage") { const li = stageEls[ev.id]; if (!li) return; li.classList.toggle("on", ev.state === "start"); if (ev.state === "done") { li.classList.remove("on"); li.classList.add("ok"); li.querySelector(".dot").textContent = "✓"; li.querySelector(".bar i").style.width = "100%"; } else li.querySelector(".bar i").style.width = "8%"; if (ev.detail) li.querySelector("small").textContent = ev.detail; }
  else if (ev.kind === "progress" && ev.total) { const li = stageEls[ev.id]; if (li) { li.querySelector(".bar i").style.width = Math.min(98, 8 + 90 * ev.done / ev.total) + "%"; li.querySelector("small").textContent = `${ev.done} of ${ev.total} renders`; } }
  else if (ev.kind === "architecture") { arch = ev; addMsg("agent", `<b>${esc(ev.summary)}</b><br><small>${ev.blocks.map(esc).join(" · ")}</small>`); showResults(); }
  else if (ev.kind === "artifact") { addArtifact(ev); }
  else if (ev.kind === "cost") { costData = ev.data; render(); }
  else if (ev.kind === "error") { addMsg("err", esc(ev.message)); }
  else if (ev.kind === "done") { addMsg("agent", "Your design is ready. Explore the schematic, the board in 3D, and every finish from every angle."); tab = "overview"; render(); }
}
const url = (p) => `/runs/${run}/${p}`;
function addArtifact(a) { if (a.what === "render") renders.push(a); else artifacts[a.what] = a; showResults(); render(); }
function showResults() { $("#results").hidden = false; renderTabs(); }
const TABS = [["overview", "Overview"], ["schematic", "Schematic"], ["pcb", "PCB"], ["model", "3D board"], ["renders", "Renders"], ["cost", "Cost"]];
function renderTabs() { const t = $("#tabs"); t.innerHTML = ""; TABS.forEach(([id, label]) => { const b = el("button", "tab" + (tab === id ? " tab-active" : ""), label + (id === "renders" && renders.length ? ` <span class="badge badge-xs">${renders.length}</span>` : "")); b.role = "tab"; b.onclick = () => { tab = id; renderTabs(); render(); }; t.append(b); }); }
function lightbox(src) { const d = $("#lightbox"); d.querySelector("img").src = src; d.showModal(); }
function render() {
  const body = $("#tabbody"); body.innerHTML = ""; renderTabs();
  const img = (p, cls = "") => { const i = el("img", "stage-img " + cls); i.src = url(p); i.alt = ""; i.onclick = () => lightbox(i.src); return i; };
  const wait = (t) => body.append(el("div", "msg agent", `<span class="loading loading-ring loading-sm"></span> ${t}`));
  if (tab === "schematic") return artifacts.schematic ? body.append(img(artifacts.schematic.path)) : wait("The schematic appears once the electrical rules pass.");
  if (tab === "pcb") return artifacts.pcb ? body.append(img(artifacts.pcb.path, "dark")) : wait("The board appears once it is placed and routed.");
  if (tab === "model") { if (!artifacts.model) return wait("The 3D board appears with the PCB."); const m = el("model-viewer"); m.setAttribute("src", url(artifacts.model.path)); m.setAttribute("camera-controls", ""); m.setAttribute("auto-rotate", ""); m.setAttribute("shadow-intensity", "1"); m.setAttribute("exposure", "1.1"); return body.append(m); }
  if (tab === "renders") {
    if (!renders.length) return wait("Renders appear here one by one while Blender works.");
    const fams = ["all", ...new Set(renders.map((r) => r.path.split("/")[1].split("_")[0]))]; const bar = el("div", "chips");
    fams.forEach((f) => { const c = el("button", "chip", f); c.type = "button"; if (f === filter) c.style.borderColor = "var(--acc)"; c.onclick = () => { filter = f; render(); }; bar.append(c); });
    const g = el("div", "gallery"); renders.filter((r) => filter === "all" || r.path.split("/")[1].startsWith(filter)).forEach((r) => { const t = el("div", "tile", `<img loading="lazy" src="${url(r.path)}" alt=""><span>${esc(r.label)}</span>`); t.onclick = () => lightbox(url(r.path)); g.append(t); });
    return body.append(bar, g);
  }
  if (tab === "cost") {
    if (!costData) return wait("Pricing the parts from live supplier data.");
    const b = costData.bom, rows = b.lines.map((l) => `<tr><td>${l.qty}×</td><td>${esc(l.value)}</td><td>${l.part ? esc(l.part.mpn) : "-"}</td><td>${l.unit && l.unit[1] != null ? "$" + l.unit[1].toFixed(4) : "-"}</td></tr>`).join("");
    const enc = (costData.enclosure || []).map((o) => `<tr><td>${esc(o.option)}</td><td>${o.grams} g</td><td>$${o.material_usd.toFixed(2)}</td></tr>`).join("");
    return body.append(el("div", "", `<div class="stat"><div><b>$${b.per_board[1].toFixed(2)}</b><small>per board at 1</small></div><div><b>$${b.per_board[10].toFixed(2)}</b><small>at 10 boards</small></div><div><b>$${b.per_board[100].toFixed(2)}</b><small>at 100 boards</small></div></div><table class="cost" style="margin-top:1rem"><tr><th>Qty</th><th>Part</th><th>Matched</th><th>Unit</th></tr>${rows}</table><table class="cost" style="margin-top:1rem"><tr><th>Printed enclosure</th><th>Plastic</th><th>Material</th></tr>${enc}</table>`));
  }
  const done = $("#stages .stage.ok")?.parentElement.querySelectorAll(".ok").length || 0;
  body.append(el("div", "stat", `<div><b>${arch ? arch.blocks.length : "-"}</b><small>building blocks</small></div><div><b>${done}/7</b><small>stages complete</small></div><div><b>${renders.length}</b><small>renders so far</small></div><div><b>${costData ? "$" + costData.bom.per_board[1].toFixed(0) : "-"}</b><small>parts cost at 1</small></div>`));
  if (artifacts.pcb) body.append(el("div", "", "<br>"), img(artifacts.pcb.path, "dark"));
}
if (location.hash.startsWith("#run=")) { swap(() => { $("#hero").hidden = true; $("#work").hidden = false; }); fetch("/api/state").then((r) => r.json()).then((s) => { window.STAGES = s.stages; watch(location.hash.slice(5)); }); }
