"use strict";
const WANT_TAB = (/tab=(\w+)/.exec(location.hash) || [])[1]; // deep link: #run=<id>&tab=renders
const $ = (s) => document.querySelector(s);
const el = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const post = (u, b) => fetch(u, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) }).then((r) => r.json());
const swap = (fn) => (document.startViewTransition ? document.startViewTransition(fn) : fn()); // fluid state change where supported
const EXAMPLES = ["A wide USB-C board that measures its own PCB temperature, with one status LED", "A WiFi doorbell with a push button and a status light", "A tall plant monitor for an external 3.3 V analog soil-moisture probe", "A Raspberry Pi Pico desktop shortcut button. Choose the shape, finish and lighting."];
let complete = false;
let es = null, history = [], run = null, artifacts = {}, tab = "overview", stageEls = {}, costData = null, renders = [], filter = "all", arch = null;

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
  const conversation = history;
  const t = typing();
  const r = await post("/api/clarify", { history }).catch((e) => ({ error: String(e) }));
  t.remove();
  if (conversation !== history) return;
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
  const conversation = history;
  addMsg("agent", "Great. Building it now: you can watch each stage on the right.");
  const r = await post("/api/start", { brief, gallery: "quick" });
  if (conversation !== history) {
    if (r.run) await post("/api/cancel", { run: r.run }).catch(() => {});
    return;
  }
  if (r.error || r.declined) return addMsg("err", esc(r.error || r.declined));
  watch(r.run);
}

function running(on) { $("#cancel").hidden = !on; $("#cancel").disabled = false; $("#cancel").textContent = "■ cancel build"; }
$("#cancel").onclick = async () => { if (!run) return; $("#cancel").disabled = true; $("#cancel").textContent = "stopping…"; await post("/api/cancel", { run }).catch(() => {}); };
function newProject() { // back to the prompt screen with nothing of the last project left
  es && es.close(); es = null; run && post("/api/cancel", { run }).catch(() => {}); running(false); run = null; history = []; artifacts = {}; renders = []; costData = null; arch = null; filter = "all"; tab = "overview";
  ["#messages", "#tabbody", "#stages"].forEach((s) => $(s).innerHTML = ""); $("#log").textContent = ""; $("#results").hidden = true; $("#prompt").value = "";
  location.hash = ""; swap(() => { $("#work").hidden = true; $("#hero").hidden = false; }); $("#prompt").focus();
}
$("#new").onclick = newProject;
function watch(id) {
  complete = false; run = id; location.hash = "run=" + id;
  artifacts = {}; renders = []; costData = null; arch = null; filter = "all"; tab = WANT_TAB || "overview"; // a new run starts clean: nothing from the last one may stay on screen
  $("#tabbody").innerHTML = ""; $("#log").textContent = ""; $("#results").hidden = true;
  buildStages(); running(true);
  es && es.close(); // a late event from the previous run must never land in this one
  const mine = es = new EventSource("/api/events/" + id);
  mine.onmessage = (m) => mine === es && handle(JSON.parse(m.data));
  mine.addEventListener("end", () => { mine.close(); mine === es && running(false); });
}
function buildStages() {
  const ol = $("#stages"); ol.innerHTML = ""; stageEls = {};
  (window.STAGES || []).forEach(([id, title], i) => { const li = el("li", "stage", `<span class="dot">${String(i + 1).padStart(2, "0")}/07</span><div><b>${esc(title)}</b><small></small><div class="bar"><i></i></div></div>`); li.style.animationDelay = i * 60 + "ms"; ol.append(li); stageEls[id] = li; });
}
function handle(ev) {
  if (ev.kind === "stage") { const li = stageEls[ev.id]; if (!li) return; li.classList.toggle("on", ev.state === "start"); if (ev.state === "done") { li.classList.remove("on"); li.classList.add("ok"); li.querySelector(".dot").textContent = "✓ done"; li.querySelector(".bar i").style.width = "100%"; } else li.querySelector(".bar i").style.width = "8%"; if (ev.detail) li.querySelector("small").textContent = ev.detail; }
  else if (ev.kind === "progress" && ev.total) { const li = stageEls[ev.id]; if (li) { li.querySelector(".bar i").style.width = Math.min(98, 8 + 90 * ev.done / ev.total) + "%"; li.querySelector("small").textContent = `${ev.done} of ${ev.total} renders`; } }
  else if (ev.kind === "architecture") { arch = ev; addMsg("agent", `<b>${esc(ev.summary)}</b><br><small>${ev.blocks.map(esc).join(" · ")}</small>${(ev.notes || []).map(note => `<br>${esc(note)}`).join("")}`); showResults(); }
  else if (ev.kind === "artifact") { addArtifact(ev); }
  else if (ev.kind === "cost") { costData = ev.data; render(); }
  else if (ev.kind === "log") { const l = $("#log"); l.insertAdjacentHTML("beforeend", esc(ev.msg).replace(/^(\d\/\d)/, "<b>$1</b>") + "\n"); l.scrollTop = l.scrollHeight; }
  else if (ev.kind === "error") { addMsg("err", esc(ev.message)); running(false); }
  else if (ev.kind === "cancelled") { running(false); Object.values(stageEls).forEach((li) => { if (li.classList.contains("on")) { li.classList.remove("on"); li.querySelector("small").textContent = "cancelled"; } }); addMsg("err", "Build cancelled. Nothing more will run. Use + new project to start another."); }
  else if (ev.kind === "done") { complete = true; running(false); addMsg("agent", "Your design is ready. Explore the schematic, the board in 3D, and the product renders."); tab = WANT_TAB || "overview"; render(); }
}
const MATS = { glass: ["Clear glass", "Transparent lid: the board shows through"], frosted: ["Frosted glass", "Translucent lid: soft glow, parts as shadows"], aluminium: ["Aluminium", "Machined metal shell, anodised colours"], plastic: ["Plastic", "Moulded shell in solid colours"] };
const HEX = { clear: "#dbe7f3", smoke: "#6b7684", blue: "#5b9bf2", white: "#f4f4f0", green: "#7ad9a0", natural: "#c9ccd2", black: "#16161a", bronze: "#b3733f", red: "#c0392b" };
const fam = (r) => r.path.split("/")[1].split("_")[0], col = (r) => r.path.split("/")[1].split("_")[1] || "";
const cap = (s) => s[0].toUpperCase() + s.slice(1);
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
    const fams = [...new Set(renders.map(fam))]; if (filter !== "all" && !fams.includes(filter)) filter = "all";
    const cards = el("div", "mats");
    fams.forEach((f) => { const cols = [...new Set(renders.filter((r) => fam(r) === f).map(col))]; const c = el("button", "mat" + (filter === f ? " on" : ""), `<b>${(MATS[f] || [cap(f)])[0]}</b><small>${(MATS[f] || ["", ""])[1]} · ${cols.length} colour${cols.length > 1 ? "s" : ""}</small><span class="sw">${cols.map((x) => `<i title="${x}" style="background:${HEX[x] || "#888"}"></i>`).join("")}</span>`); c.type = "button"; c.onclick = () => { filter = filter === f ? "all" : f; render(); }; cards.append(c); });
    const g = el("div", "gallery"); renders.filter((r) => filter === "all" || fam(r) === filter).forEach((r) => { const v = r.path.split("/")[2].replace(".png", "").replace(/_/g, " "); const t = el("div", "tile", `<img loading="lazy" src="${url(r.path)}" alt=""><div class="cap"><b>${(MATS[fam(r)] || [cap(fam(r))])[0]} · ${cap(col(r))}</b><span>${esc(v)}</span></div>`); t.onclick = () => lightbox(url(r.path)); g.append(t); });
    return body.append(cards, g);
  }
  if (tab === "cost") {
    if (!costData) return wait("Pricing the parts from live supplier data.");
    const b = costData.bom, rows = b.lines.map((l) => `<tr><td>${l.qty}×</td><td>${esc(l.value)}</td><td>${l.part ? esc(l.part.mpn) : "-"}</td><td>${l.unit && l.unit[1] != null ? "$" + l.unit[1].toFixed(4) : "-"}</td></tr>`).join("");
    const enc = (costData.enclosure || []).map((o) => `<tr><td>${esc(o.option)}</td><td>${o.grams} g</td><td>$${o.material_usd.toFixed(2)}</td></tr>`).join("");
    return body.append(el("div", "", `<div class="stat"><div><b>$${b.per_board[1].toFixed(2)}</b><small>per board at 1</small></div><div><b>$${b.per_board[10].toFixed(2)}</b><small>at 10 boards</small></div><div><b>$${b.per_board[100].toFixed(2)}</b><small>at 100 boards</small></div></div><table class="cost" style="margin-top:1rem"><tr><th>Qty</th><th>Part</th><th>Matched</th><th>Unit</th></tr>${rows}</table><table class="cost" style="margin-top:1rem"><tr><th>Printed enclosure</th><th>Plastic</th><th>Material</th></tr>${enc}</table>`));
  }
  const done = $("#stages .stage.ok")?.parentElement.querySelectorAll(".ok").length || 0;
  body.append(el("div", "stat", `<div><b>${arch ? arch.blocks.length : "-"}</b><small>building blocks</small></div><div><b>${done}/7</b><small>stages complete</small></div><div><b>${renders.length}</b><small>renders so far</small></div><div><b>${costData ? "$" + costData.bom.per_board[1].toFixed(0) : "-"}</b><small>parts cost at 1</small></div>`));
  const cards = el("div", "result-previews");
  const hero = renders.find(r => r.path.endsWith("/hero.png")) || renders[0];
  for (const [target, label, artifact] of [["schematic", "Schematic", artifacts.schematic], ["pcb", "PCB", artifacts.pcb], ["renders", "Product render", hero]]) {
    if (!artifact) continue;
    const card = el("button", "tile");
    card.type = "button";
    const preview = el("img");
    preview.src = url(artifact.path);
    preview.alt = "";
    card.append(preview, el("b", "cap", label));
    card.onclick = () => { tab = target; render(); };
    cards.append(card);
  }
  body.append(cards);
  if (complete) {
    const link = el("a", "btn", "Download design files (.zip)");
    link.href = "/api/download/" + encodeURIComponent(run);
    body.append(link);
  }
}
if (location.hash.startsWith("#run=")) { const initialHash = location.hash; swap(() => { $("#hero").hidden = true; $("#work").hidden = false; }); fetch("/api/state").then((r) => r.json()).then((s) => { if (location.hash !== initialHash) return; window.STAGES = s.stages; watch(initialHash.slice(5).split("&")[0]); const m = /tab=(\w+)/.exec(location.hash); if (m) { tab = m[1]; setTimeout(render, 3000); } }); }
