"use strict";
// The cockpit: a full-screen view that follows what Jarvis is really doing. It uses the dashboard's own data and
// borrows its 3D core, approval cards and pop-ups while it's open, so there is only one of each.
(() => {
  const MODES = {   // colour, orb state, title
    idle: ["#ffb547", "idle", "Standing by"], listening: ["#6fd6ff", "listening", "Listening"],
    thinking: ["#ff9a3c", "thinking", "Thinking"], speaking: ["#ffb547", "speaking", "Speaking"],
    research: ["#b48cff", "research", "Researching"], work: ["#4fe3a1", "work", "Working"],
    ask: ["#ff5f6d", "ask", "Needs your yes"], focus: ["#a9c8ff", "focus", "Focus mode"],
    game: ["#ff4fa3", "idle", "Game mode"],
  };
  // Cards that send something to another person are never approved by a key press.
  const SENDS = /mail|discord|whatsapp|telegram|send|message|post|call|share/i;
  const q = (s, el = root) => el.querySelector(s);
  let root = null, open = false, mode = "", heard = "", said = "", heardAt = 0, game = "", gameSince = 0, timers = [], homeSlots = [], cardSince = 0;
  const D = { tasks: [], today: null, jobs: [], bg: [], focus: {}, pending: [], doing: [] };
  let hidden = false;
  try { hidden = localStorage.getItem("cockpit_hide") === "1"; } catch (e) { /* no storage */ }

  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
  const panel = (title, rows, empty) => {
    const p = el("section", "p"); p.appendChild(el("h4", "", title));
    if (!rows.length) p.appendChild(el("div", "none", empty || "Nothing here."));
    rows.forEach(([a, b, cls]) => { const r = el("div", "row " + (cls || "")); r.append(el("b", "", a), el("span", "", b || "")); p.appendChild(r); });
    return p;
  };
  const meter = (p, label, value) => {
    const r = el("div", "row"); r.append(el("b", "", label), el("span", "", Math.round(value) + "%")); p.appendChild(r);
    const t = el("div", "track"), i = el("i"); i.style.width = Math.min(100, value) + "%"; t.appendChild(i); p.appendChild(t);
  };

  function build() {
    root = el("div", "off"); root.id = "cockpit";
    root.innerHTML = `<div class="bg"></div>
      <svg class="hud" viewBox="0 0 1000 1000" fill="none" stroke="var(--a)" aria-hidden="true">
        <g><circle cx="500" cy="500" r="478" stroke-opacity=".55" stroke-width="2" stroke-dasharray="190 60 20 60 420 40 8 8 8 60"/></g>
        <g class="rev"><circle cx="500" cy="500" r="456" stroke-opacity=".3" stroke-width="9" stroke-dasharray="2 14"/></g>
        <g><circle cx="500" cy="500" r="432" stroke-opacity=".8" stroke-width="4" stroke-dasharray="120 780 60 1754"/></g></svg>
      <div class="orb"></div><div class="centrepiece"></div><div class="sources"></div>
      <div class="top"><div><div class="logo">J.A.R.V.I.S</div><div class="sub ck-status"></div></div><div><div class="time"></div><div class="sub date" style="text-align:right"></div></div></div>
      <div class="side l"></div><div class="side r"></div>
      <div class="mid"><div class="title"></div><div class="say"></div><div class="wave"></div></div>
      <div class="cards"><div class="keys"></div></div><div class="toasts"></div>
      <form class="ck-bar" autocomplete="off"><input maxlength="2000" aria-label="Ask Jarvis"><button type="button" class="main">Talk</button><button type="button" class="stop">Stop all</button></form>
      <div class="corner left"><button type="button" class="hide"></button></div><div class="corner right"><button type="button" class="exit">Exit cockpit</button></div>`;
    document.body.appendChild(root);
    q(".wave").innerHTML = "<i></i>".repeat(41);
    q(".exit").onclick = leave;
    q(".hide").onclick = () => { hidden = !hidden; try { localStorage.setItem("cockpit_hide", hidden ? "1" : "0"); } catch (e) { /* no storage */ } render(); };
    q(".main").onclick = async () => {
      if (mode === "game") { await api.game_mode(false); return; }
      const r = await api.push_to_talk(); if (r !== "ok") toast(r);
    };
    q(".stop").onclick = async () => {
      if (mode === "focus") { leave(); document.querySelector('[data-tab="focus"]').click(); return; }  // the passkey and puzzle live there
      await api.stop(); await api.jobs_stop();
    };
    q(".ck-bar").onsubmit = async (e) => {
      e.preventDefault();
      const box = q(".ck-bar input"), v = box.value.trim(); if (!v) return;
      box.value = "";
      try { await api.send_text(v); } catch (err) { box.value = box.value || v; toast("That wasn't sent. " + err.message); }
    };
  }

  // ---------- which mode
  const running = () => D.jobs.find((j) => j.state === "running");
  const busyBg = () => D.bg.find((j) => j.state === "running");
  function pick() {
    if (window.gameMode) return "game";
    if (D.pending.length) return "ask";
    if (state === "listening") return "listening";
    if (state === "speaking") return "speaking";
    if (D.focus.active) return "focus";
    const j = running();
    if (j && j.step === "research") return "research";
    if (j || busyBg()) return "work";
    if (state === "thinking" || state === "transcribing") return "thinking";
    return "idle";
  }

  // ---------- drawing
  function sides() {
    const L = q(".side.l"), R = q(".side.r"); L.textContent = ""; R.textContent = "";
    const late = (t) => t.due_text && t.due_text.startsWith("overdue");
    const due = (t) => (late(t) ? "late" : t.due_text);
    const tasks = D.tasks.filter((t) => t.status !== "maybe");
    const s = D.today && D.today.briefing.sections, st = D.today && D.today.status;
    if (mode === "game") {
      L.appendChild(panel("Now playing", [[game || "A game", "", "now"], ...(gameSince ? [["Since", new Date(gameSince).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })]] : [])]));
      if (st) { const p = el("section", "p"); p.appendChild(el("h4", "", "Laptop")); meter(p, "Processor", st.cpu); meter(p, "Memory", st.ram); L.appendChild(p); }
      R.appendChild(panel("Switched off", [["Listening", "paused"], ["This animation", "stopped"], ["Announcements", "waiting"]]));
      return;
    }
    if (mode === "focus") {
      const n = Object.values(D.focus.blocked || {}).reduce((a, b) => a + b, 0);
      L.appendChild(panel("Next due", tasks.slice(0, 3).map((t) => [t.title, due(t), late(t) ? "late" : ""]), "Nothing due."));
      L.appendChild(panel("Staying strong", [["Blocked so far", String(n)], ["Exceptions left", String(D.focus.approvals_left ?? "-")]]));
      R.appendChild(panel("On hold", [["Announcements", "waiting"], ["Strict mode", D.focus.strict ? "on" : "off"]]));
      const p = el("section", "p"); p.append(el("h4", "", "Need something?"), el("div", "none", "Tell me what you need and why, and I'll decide.")); R.appendChild(p);
      return;
    }
    const events = s ? s.schedule.today.map((e) => [e.subject, e.time]) : [];
    L.appendChild(panel("Today", events.slice(0, 4), "Nothing on your calendar."));
    L.appendChild(panel(`Tasks  ${tasks.length || ""}`, tasks.slice(0, 4).map((t) => [t.title, due(t), late(t) ? "late" : ""]), "No open tasks."));
    const msgs = s ? [...s.messages.needs_reply.map((m) => [m.summary, m.from]), ...s.messages.important.map((m) => [m.summary, m.from])] : [];
    const covered = hidden || (D.today && D.today.status.sharing);
    R.appendChild(panel("Messages", covered ? [] : msgs.slice(0, 3),
      covered ? (hidden ? "Hidden." : "Hidden while your screen is on your phone.") : "Nothing needs you."));
    const clockOf = (n) => (n >= 3600 ? Math.floor(n / 3600) + ":" + String(Math.floor(n / 60) % 60).padStart(2, "0") : Math.floor(n / 60)) + ":" + String(n % 60).padStart(2, "0");
    const now = (D.doing || []).map((x) => [covered ? "Working" : x.title, (x.detail ? x.detail + "  " : "") + clockOf(x.seconds), "now"]);
    const box = panel("Doing now", now, "Nothing running.");
    box.style.cssText = "max-height:38vh;overflow-y:auto";
    R.appendChild(box);
  }

  function centre() {
    const c = q(".centrepiece");
    if (mode === "focus") {
      if (!q(".ring")) {
        c.innerHTML = `<div class="ring"><svg viewBox="0 0 400 400" fill="none"><circle cx="200" cy="200" r="190" stroke="#ffffff18" stroke-width="6"/>
          <circle class="arc" cx="200" cy="200" r="190" stroke="var(--a)" stroke-width="6" stroke-linecap="round" transform="rotate(-90 200 200)"/></svg><div class="count"></div></div>`;
      }
      tickFocus();
    } else if (mode === "game") {
      c.innerHTML = `<div class="ring"><svg viewBox="0 0 400 400" fill="none" stroke="var(--a)" stroke-width="5" stroke-linejoin="round" stroke-linecap="round">
        <path d="M200 32 345 116V284L200 368 55 284V116Z" stroke-width="2" stroke-opacity=".45"/><path d="M200 60 321 130V270L200 340 79 270V130Z" stroke-width="1" stroke-opacity=".3"/>
        <path d="M150 150h100c34 0 52 26 58 62l6 34c4 26-26 38-42 18l-20-25h-104l-20 25c-16 20-46 8-42-18l6-34c6-36 24-62 58-62Z"/><path d="M152 178v32M136 194h32"/><circle cx="240" cy="204" r="6"/><circle cx="262" cy="184" r="6"/></svg></div>`;
    } else c.textContent = "";
  }

  function tickFocus() {
    const count = q(".count"); if (!count || !D.focus.ends_at) return;
    const left = Math.max(0, Math.round(D.focus.ends_at - Date.now() / 1000)), h = Math.floor(left / 3600), m = Math.floor(left / 60) % 60;
    const two = (n) => String(n).padStart(2, "0");
    count.textContent = (h ? h + ":" + two(m) : two(m)) + ":" + two(left % 60);
    count.appendChild(el("small", "", "left"));
    const total = D.focus.total || left || 1;
    q(".arc").setAttribute("stroke-dasharray", `${(left / total) * 1194} 1194`);
  }

  function sources() {
    const box = q(".sources"); box.textContent = "";
    const j = D.jobs.find((x) => x.sources && x.sources.length && x.state === "running");
    if (!j || (mode !== "research" && mode !== "work") || innerWidth <= 1000) return;
    [[31.5, 16], [68.5, 16], [31.5, 62], [68.5, 62]].slice(0, j.sources.length).forEach(([x, y], i) => {
      const p = el("section", "p"); p.style.left = x + "%"; p.style.top = y + "%";
      p.append(el("h4", "", "Source " + (i + 1)), el("div", "", j.sources[i])); box.appendChild(p);
    });
  }

  // Captions while he talks: each sentence is cut into pages of two lines, turned in time with his voice.
  let page = "", turns = [];
  const stopTurning = () => { turns.forEach(clearTimeout); turns = []; page = ""; };

  function pages(text) {
    const box = q(".say"), probe = box.cloneNode(false);      // same width and type, without the two-line cut
    probe.style.cssText = `position:absolute;visibility:hidden;display:block;-webkit-line-clamp:unset;width:${box.clientWidth}px;min-height:0`;
    box.parentNode.appendChild(probe);
    probe.textContent = "A";
    const most = probe.offsetHeight * 2 + 2, out = [];
    let now = "";
    for (const word of text.split(/\s+/).filter(Boolean)) {
      probe.textContent = now ? now + " " + word : word;
      if (now && probe.offsetHeight > most) { out.push(now); now = word; }
      else now = probe.textContent;
    }
    probe.remove();
    return now ? [...out, now] : out;
  }

  function caption(text, seconds) {
    stopTurning();
    if (!open) return;
    const all = pages(text), total = all.reduce((n, p) => n + p.length, 0);
    let at = 0;
    all.forEach((p, i) => {
      if (i === 0) page = p;
      else turns.push(setTimeout(() => { page = p; if (mode === "speaking") q(".say").textContent = p; }, at));
      at += seconds * 1000 * p.length / total;
    });
  }

  function words() {
    const j = running(), b = busyBg();
    let title = MODES[mode][2], line = "";
    if (mode === "idle") line = callHim() || (micOn ? "Press Talk" : "The microphone is off. Type below.");
    else if (mode === "listening") line = "Go ahead...";
    else if (mode === "thinking") line = heard ? `"${heard}"` : "";
    else if (mode === "speaking") line = page || said;
    else if (mode === "research" || mode === "work") { line = (j || b || {}).title || ""; if (mode === "work" && j) title = "Making your " + j.kind; }
    else if (mode === "focus") line = "Stay with it. You've got this.";
    else if (mode === "game") line = "I've stopped listening so your game runs smoothly.";
    else if (mode === "ask") line = "Have a look, then choose.";
    q(".title").textContent = title.toUpperCase(); q(".say").textContent = line;
  }

  function render() {
    if (!open) return;
    const next = pick(), changed = next !== mode;
    mode = next; root.dataset.mode = mode; root.style.setProperty("--a", MODES[mode][0]);
    words(); sides(); sources(); if (changed) centre(); else if (mode === "focus") tickFocus();
    q(".ck-status").textContent = [micOn ? "Mic on" : "Mic off", navigator.onLine ? "Online" : "Offline",
      D.today && D.today.status.battery ? "Laptop " + D.today.status.battery.percent + "%" : ""].filter(Boolean).join("  /  ");
    q(".main").textContent = mode === "game" ? "I'm done playing" : "Talk";
    q(".stop").textContent = mode === "focus" ? "End early" : "Stop all";
    q(".stop").hidden = mode === "game";
    q(".ck-bar input").placeholder = mode === "game" ? "Listening is paused. You can still type..." : "Ask Jarvis anything...";
    q(".hide").textContent = hidden ? "Show messages" : "Hide messages";
    const card = q("#approvals .card, #approvals > *");
    q(".keys").textContent = !card ? "" : keyable() ? "Press Y for yes, or N to cancel." : "This one sends something, so click the button. N cancels.";
  }

  const keyable = () => D.pending.length && !SENDS.test(D.pending[0].tool);

  function clock() {
    const d = new Date();
    q(".time").textContent = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: true });
    q(".date").textContent = d.toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" });
    if (mode === "focus") tickFocus();
  }

  function wave(t) {
    if (!open) return;
    requestAnimationFrame(wave);
    if (mode === "game" || mode === "focus" || document.hidden) return;
    const loud = mode === "speaking" ? 6 + voiceLevel * 90 : mode === "listening" ? 6 + level * 200 : mode === "idle" ? 4 : 10;
    [...q(".wave").children].forEach((bar, i) => {
      const edge = Math.max(0, 1 - Math.abs(i - 20) / 21);
      bar.style.height = 4 + edge * Math.min(24, loud) * Math.abs(Math.sin(t / 170 + i * .7) * Math.cos(t / 310 + i * .3)) + "px";
    });
  }

  // ---------- data
  async function get(key, call) { try { D[key] = await call(); } catch (e) { console.warn("cockpit", key, e); } }
  async function fast() {   // what changes by the second
    await Promise.all([get("jobs", () => api.jobs()), get("bg", () => api.jobs_status()), get("focus", () => api.focus_status())]);
    if (D.focus.active && D.focus.ends_at) D.focus.total = Math.max(1, D.focus.ends_at - (D.focus.started || D.focus.ends_at - D.focus.seconds_left));
    render();
  }
  async function slow() {   // homework, calendar, messages, the laptop
    await Promise.all([get("today", () => api.today()), get("tasks", () => api.tasks()), get("pending", async () => (await api.init()).pending)]);
    render();
  }

  // ---------- opening and closing
  function borrow(node, into) {
    if (!node) return;
    const mark = document.createComment("cockpit"); node.before(mark); into.prepend(node); homeSlots.push([node, mark]);
  }
  function enter() {
    if (open || !api) return;
    if (!root) build();
    open = true; mode = "";
    borrow(document.querySelector("#core-host"), q(".orb"));
    borrow(document.querySelector("#approvals"), q(".cards"));
    borrow(document.querySelector("#toasts"), q(".toasts"));
    root.className = "enter"; void root.offsetWidth; root.className = "";
    clock(); slow(); fast(); requestAnimationFrame(wave);
    const tick = async () => { await get("doing", () => api.doing()); render(); };    // the timers count by the second
    timers = [setInterval(clock, 1000), setInterval(tick, 1000), setInterval(fast, 2000), setInterval(slow, 30000)];
  }
  function leave() {
    if (!open) return;
    open = false; mode = ""; timers.forEach(clearInterval); timers = [];
    homeSlots.forEach(([node, mark]) => mark.replaceWith(node)); homeSlots = [];
    root.className = "off";
  }

  // ---------- what Jarvis tells the page
  const before = window.onJarvis;
  window.onJarvis = (kind, d) => {
    before(kind, d);
    if (kind === "game_mode") { game = d.game || ""; gameSince = d.on ? Date.now() : 0; }
    if (kind === "message" && d.text) { if (d.role === "user") heard = d.text; else if (!d.note) said = d.text; }
    if (kind === "approval") { D.pending = [...D.pending.filter((p) => p.id !== d.id), d]; cardSince = Date.now(); }
    if (kind === "approval_done") D.pending = D.pending.filter((p) => p.id !== d.id);
    if (kind === "voice_line") caption(d.text, d.seconds);
    if (kind === "state" && d.state !== "speaking") stopTurning();
    if (kind === "jobs") D.bg = d.jobs;
    if (open && !["level", "voice_level", "system"].includes(kind)) render();
  };
  // The orb shows the cockpit's mode (purple while researching, and so on) while the cockpit is open.
  const orbBefore = window.orbState;
  window.orbState = () => (open && mode ? { ...orbBefore(), state: MODES[mode][1], gameMode: mode === "game" } : orbBefore());

  // Y and N answer the first card. Never while typing, never just after it appears, and never for sending.
  document.addEventListener("keydown", (e) => {
    if (!open || !D.pending.length || e.ctrlKey || e.altKey || e.metaKey || e.repeat) return;
    if (e.target.closest && e.target.closest("input, textarea, select, [contenteditable]")) return;
    if (Date.now() - cardSince < 800) return;
    const card = document.getElementById("ap-" + D.pending[0].id), k = e.key.toLowerCase();
    if (!card) return;
    if (k === "y" && keyable()) card.querySelector(".actions .go")?.click();
    if (k === "n") card.querySelector(".actions .ghost:last-of-type, .actions button.ghost")?.click();
  });

  const chip = document.getElementById("chip-cockpit");
  if (chip) chip.onclick = enter;
})();
