"use strict";
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
let api = null;
let S = {};               // settings
let state = "starting";
let level = 0;            // mic loudness while listening
let voiceLevel = 0;       // Jarvis's own voice loudness while speaking
let micOn = false;
let TEAM = {};            // agent name -> profile (title, colour, job…)
let channel = "jarvis";   // the open chat: "jarvis", "team" (#team feed) or a specialist's name
window.orbState = () => ({ state, level, voiceLevel, gameMode: !!window.gameMode });

const LABELS = {
  idle: "Standing by", listening: "Listening", transcribing: "Processing", thinking: "Thinking",
  speaking: "Speaking", starting: "Starting up", "loading speech model": "Loading speech model",
};

// ------------------------------------------------------------ events from Python
window.onJarvis = (kind, d) => {
  switch (kind) {
    case "state": setState(d.state); break;
    case "level": level = d.rms; break;
    case "voice_level": voiceLevel = d.rms; break;
    case "mic": setMic(d.on, d.error); break;
    case "wake": $("#hint").textContent = "Yes?"; break;
    case "message": onMessage(d); break;
    case "handoff": onHandoff(d); break;
    case "approval": showApproval(d); break;
    case "model": {      // switched by voice
      S.ai_mode = d.mode;
      const pick = $('[data-set="ai_mode"]'); if (pick) pick.value = d.mode;
      refreshChips(); break;
    }
    case "approval_done": doneApproval(d); break;
    case "activity": $("#st-activity").textContent = d.text; addActivity({ ts: Date.now() / 1000, kind: "activity", text: d.text }); break;
    case "warning": toast(d.text); break;
    case "notification": toast(d.text); if (!$("#tab-tasks").classList.contains("hidden")) loadAgent();
      if (!$("#tab-today").classList.contains("hidden")) loadToday(); break;
    case "briefing": if (!$("#tab-today").classList.contains("hidden")) loadToday(); break;
    case "jobs": renderBg(d.jobs); break;
    case "paired": toast(`Paired ${d.name}.`); $("#pair-box").classList.add("hidden"); renderDevices(); break;
    case "presence": S.user_out = d.out; $('[data-set="user_out"]').checked = d.out; break;
    case "game_mode": setGame(d.on);
      if (d.auto) toast(d.on ? `Game mode on${d.game ? " (" + d.game + ")" : ""}: listening paused.` : "Game mode off: listening again.");
      break;
    case "system": setSystem(d); break;
    case "ready": $("#st-stt").textContent = d.stt ? `ready (${S.stt_model})` : "unavailable";
      $("#chip-wake").className = "chip " + (d.wake && wakeListening() ? "on" : "off"); break;
  }
};

let wakePhrase = "Hey Jarvis";
// True when Jarvis is waiting for the wake word (not in press-and-talk mode).
const wakeListening = () => S.wake_word_enabled && S.input_mode !== "push_to_talk";
// How to get his attention right now: the wake word, the talk key, or neither.
const callHim = () => wakeListening() ? `Say "${wakePhrase}"` : S.input_mode === "push_to_talk" && pttLabel ? `Hold ${pttLabel} and speak` : "";

function setGame(on) {
  window.gameMode = !!on;
  $("#chip-game").className = "chip " + (on ? "mid" : "off");
  $("#chip-game").textContent = on ? "Game mode on" : "Game mode";
  setState(state);
}

function setState(s) {
  state = s;
  $("#state-label").textContent = window.gameMode && s === "idle" ? "Game mode" : LABELS[s] || s;
  $("#st-state").textContent = s;
  const hints = { listening: "Go ahead…", speaking: `${callHim() ? callHim() + " or p" : "P"}ress Stop to interrupt.`,
    idle: window.gameMode ? "Listening is paused while you play. Type below, or press the Game mode chip."
      : micOn ? `${callHim() ? callHim() + ", or p" : "P"}ress Talk.` : "Microphone is off. Type below or turn the mic on." };
  $("#hint").textContent = hints[s] || "";
  if (s === "idle") $("#st-activity").textContent = "-";
}

function setMic(on, error) {
  micOn = !!on;
  $("#btn-mic").classList.toggle("muted-mic", !micOn);
  $("#btn-mic").textContent = micOn ? "Mic" : "Muted";
  $("#chip-mic").className = "chip " + (micOn ? "on" : "off");
  $("#chip-mic").textContent = micOn ? "Mic on" : "Mic off";
  $("#st-mic").textContent = micOn ? "on" : error ? "error" : "off";
  if (error) toast("Microphone: " + error);
  setState(state);
}

function setSystem(d) {
  $("#m-cpu").style.width = d.cpu + "%"; $("#v-cpu").textContent = Math.round(d.cpu) + "%";
  $("#m-ram").style.width = d.ram + "%"; $("#v-ram").textContent = Math.round(d.ram) + "%";
  $("#v-me").textContent = `${d.jarvis_mb} MB · ${d.jarvis_cpu}% CPU`;
}

// ------------------------------------------------------------ conversation
function fmtTime(ts) { return new Date(ts * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }); }

// ------------------------------------------------------------ the team (Discord-style chat)
function agentOf(name) { return TEAM[name] || { name: name || "jarvis", title: name ? name[0].toUpperCase() + name.slice(1) : "Jarvis", color: "#ffb040", job: "" }; }

function avatar(name, size) {
  const a = agentOf(name), el = document.createElement("span");
  el.className = "avatar" + (size ? " " + size : ""); el.style.setProperty("--c", a.color); el.textContent = a.title[0];
  el.title = a.title;
  return el;
}

async function loadTeam() {
  try {
    const list = await api.team();
    list.forEach((a) => { TEAM[a.name] = a; });
    renderRoster(list);
    if (channel !== "jarvis" && channel !== "team") renderChannelHead();
    $$("#channels .chan").forEach((b) => { const a = TEAM[b.dataset.chan]; if (a) b.dataset.status = a.status; });
  } catch (e) { console.warn("team", e); }
}

function renderRoster(list) {
  const ul = $("#roster"); ul.innerHTML = "";
  list.forEach((a) => {
    const li = document.createElement("li"); li.dataset.status = a.status; li.style.setProperty("--c", a.color);
    li.appendChild(avatar(a.name, "sm"));
    const t = document.createElement("div");
    const b = document.createElement("b"); b.textContent = a.title;
    const s = document.createElement("small");
    s.textContent = a.status === "working" ? "working…" : a.status === "off" ? "switched off" : a.done_today ? `${a.done_today} done today` : "ready";
    t.append(b, s); li.appendChild(t);
    li.onclick = () => { $('[data-tab="chat"]').click(); selectChannel(a.name); };
    ul.appendChild(li);
  });
}

function renderChannels() {
  const nav = $("#channels"); nav.innerHTML = "";
  const mk = (id, label, icon, color) => {
    const b = document.createElement("button"); b.className = "chan"; b.dataset.chan = id; b.title = label;
    b.style.setProperty("--c", color);
    if (icon) b.appendChild(icon); else { const h = document.createElement("span"); h.className = "avatar hash"; h.textContent = "#"; b.appendChild(h); }
    const l = document.createElement("small"); l.textContent = label; b.appendChild(l);
    b.onclick = () => selectChannel(id);
    nav.appendChild(b);
  };
  mk("jarvis", "Jarvis", avatar("jarvis"), agentOf("jarvis").color);
  mk("team", "team", null, "#8fa7c4");
  const sep = document.createElement("i"); sep.className = "sep"; nav.appendChild(sep);
  Object.values(TEAM).filter((a) => a.name !== "jarvis").forEach((a) => mk(a.name, a.title, avatar(a.name), a.color));
  selectChannel(channel);
}

function renderChannelHead() {
  const head = $("#channel-head"); head.innerHTML = "";
  if (channel === "team") {
    head.innerHTML = "<div><b># team</b><small>Who did what: handoffs between agents and their work, as it happens.</small></div>";
    return;
  }
  const a = agentOf(channel);
  head.style.setProperty("--c", a.color);
  const info = document.createElement("div");
  const b = document.createElement("b"); b.textContent = a.title;
  const s = document.createElement("small");
  s.textContent = channel === "jarvis" ? "Leads the team. Ask anything; he passes work to the right specialist."
    : `${a.job} ${a.used_today != null ? "· " + a.used_today + " AI requests today" : ""}`;
  info.append(b, s);
  head.append(avatar(channel), info);
  if (channel !== "jarvis") {
    const sw = document.createElement("label"); sw.className = "switch"; sw.title = "Switch this agent on or off";
    const cb = document.createElement("input"); cb.type = "checkbox"; cb.checked = a.enabled !== false;
    cb.onchange = async () => { (await api.set_agent(channel, cb.checked)).forEach((x) => { TEAM[x.name] = x; }); renderRoster(Object.values(TEAM)); renderChannelHead(); };
    sw.append(cb, document.createElement("i")); head.appendChild(sw);
  }
}

let opening = 0, early = null;   // which chat is being opened, and what arrived in it meanwhile
async function selectChannel(id) {
  const mine = ++opening;
  channel = id; early = [];
  $$("#channels .chan").forEach((b) => { b.classList.toggle("active", b.dataset.chan === id); if (b.dataset.chan === id) b.classList.remove("unread"); });
  renderChannelHead();
  const chat = $("#chat"); chat.innerHTML = "";
  $("#ask-input").placeholder = id === "jarvis" || id === "team" ? "Ask Jarvis anything…  (Esc stops him)" : `Message ${agentOf(id).title} directly…`;
  let rows;
  try { rows = await (id === "team" ? api.team_feed() : api.chat_history(id)); }
  finally { if (mine === opening && !rows) early = null; }
  if (mine !== opening) return;   // another chat was picked while this one loaded
  const waiting = early.filter((m) => !rows.slice(-10).some((r) => r.text === m.text)); early = null;
  rows.forEach(id === "team" ? addFeedItem : addMessage);
  waiting.forEach(id === "team" ? addFeedItem : addMessage);
  $("#channel-body").scrollTop = 1e9;
}

function onMessage(m) {
  const ch = m.channel || "jarvis";
  if (channel === ch) addMessage(m);
  else if (channel === "team" && m.role === "assistant" && m.agent && m.agent !== "jarvis") {
    addFeedItem({ ts: Date.now() / 1000, kind: "agent", from: m.agent, text: m.text });
  } else if (m.role === "assistant") {
    const b = $(`#channels .chan[data-chan="${ch}"]`); if (b) b.classList.add("unread");
  }
  if (m.role === "assistant" && m.agent) loadTeam();
}

function onHandoff(h) {
  if (channel === "team") addFeedItem({ ts: Date.now() / 1000, kind: "handoff", from: h.from, to: h.to, text: h.what, status: h.status });
  if (TEAM[h.to]) { TEAM[h.to].status = h.status === "working" ? "working" : "idle"; renderRoster(Object.values(TEAM)); }
  if (h.status === "working") $("#st-activity").textContent = `${agentOf(h.to).title} is working`;
}

function addFeedItem(f) {
  if (early) { early.push(f); return; }
  const el = document.createElement("div"); el.className = "feed " + f.kind;
  const from = f.from === "you" ? { title: "You", color: "#e8e8e8" } : agentOf(f.from);
  el.style.setProperty("--c", from.color);
  el.appendChild(f.from === "you" ? Object.assign(document.createElement("span"), { className: "avatar", textContent: "Y" }) : avatar(f.from));
  const body = document.createElement("div");
  const who = document.createElement("b"); who.textContent = from.title;
  if (f.kind === "handoff") {
    const to = agentOf(f.to), arrow = document.createElement("span"); arrow.className = "to"; arrow.style.setProperty("--c", to.color);
    arrow.textContent = " → " + to.title;
    who.appendChild(arrow);
  }
  const t = document.createElement("time"); t.textContent = fmtTime(f.ts);
  const p = document.createElement("p");
  p.textContent = f.kind === "quick" ? `Handled “${f.text}” (no AI needed)` : f.text;  // quick: the text is your request
  if (f.status && f.status !== "open") { const s = document.createElement("em"); s.className = "status " + f.status; s.textContent = f.status; who.appendChild(s); }
  body.append(who, t, p);
  if (f.result) { const r = document.createElement("small"); r.textContent = "Result: " + f.result; body.appendChild(r); }
  el.appendChild(body);
  $("#chat").appendChild(el);
  $("#channel-body").scrollTop = 1e9;
}

function addMessage(m) {
  if (early) { early.push(m); return; }
  const el = document.createElement("div");
  el.className = "msg " + m.role;
  if (m.role === "assistant") {
    const a = agentOf(m.agent || "jarvis");
    el.style.setProperty("--c", a.color);
    const who = document.createElement("div"); who.className = "who";
    who.append(avatar(m.agent || "jarvis", "xs"), document.createTextNode(a.title));
    el.appendChild(who);
  }
  el.appendChild(document.createTextNode(m.text));
  if (m.sources && m.sources.length) {
    const src = document.createElement("div");
    src.className = "src";
    m.sources.forEach((s, i) => {
      const a = document.createElement("a");
      a.href = "#"; a.textContent = `[${i + 1}] ${s.title || s.url}`; a.title = s.url;
      a.onclick = (e) => { e.preventDefault(); api.open_link(s.url); };
      src.appendChild(a);
    });
    el.appendChild(src);
  }
  const t = document.createElement("time");
  t.textContent = fmtTime(m.ts || Date.now() / 1000);
  el.appendChild(t);
  const chat = $("#chat");
  chat.appendChild(el);
  while (chat.children.length > 200) chat.firstChild.remove();
  $("#channel-body").scrollTop = 1e9;
}

function addActivity(a, append) {
  const li = document.createElement("li");
  li.innerHTML = `<span></span><em></em>`;
  li.children[0].textContent = new Date(a.ts * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  li.children[1].textContent = a.kind;
  li.appendChild(document.createTextNode(a.text));
  const ul = $("#activity");
  append ? ul.appendChild(li) : ul.prepend(li);
}

// ------------------------------------------------------------ approvals
const FIELD_LABELS = { to: "To", subject: "Subject", body: "Message", text: "Message", channel: "Channel",
  name: "App", start: "Start", end: "End", location: "Location" };
const READONLY = ["replying_to", "windows", "id", "job", "change", "summary", "files", "tests", "full_path"];

function showApproval(p) {
  if (document.getElementById("ap-" + p.id)) return;
  const card = document.createElement("div");
  card.className = "approval"; card.id = "ap-" + p.id;
  const h = document.createElement("h4"); h.textContent = p.title + ": needs your approval"; card.appendChild(h);
  const inputs = {};
  const fields = Object.entries(p.preview).sort(([a], [b]) => READONLY.includes(b) - READONLY.includes(a));
  for (const [k, v] of fields) {
    if (k === "id") continue;
    const lab = document.createElement("label");
    lab.textContent = FIELD_LABELS[k] || k.replace("_", " ");
    let inp;
    if (READONLY.includes(k)) { inp = document.createElement("div"); inp.textContent = v; inp.style.color = "var(--text)"; }
    else {
      inp = document.createElement(k === "body" || k === "text" || k === "caption" ? "textarea" : "input");
      inp.value = v ?? "";
      if (k in p.args) inputs[k] = inp;
    }
    lab.appendChild(inp); card.appendChild(lab);
  }
  const shots = document.createElement("div"); shots.className = "shots";
  if (p.images && p.images.length) card.appendChild(shots);
  for (const shot of p.images || []) {              // Builder's before and after pictures; click one to enlarge it
    const fig = document.createElement("figure"), cap = document.createElement("figcaption"), img = document.createElement("img");
    cap.textContent = shot.label; img.src = shot.src; img.alt = shot.label + " preview";
    img.onclick = () => fig.classList.toggle("big");
    fig.append(cap, img); shots.appendChild(fig);
  }
  if (p.mode === "voice") {
    const hint = document.createElement("p"); hint.className = "muted"; hint.textContent = 'Say "yes" or "no", or click.';
    card.appendChild(hint);
  }
  const act = document.createElement("div"); act.className = "actions";
  const no = document.createElement("button"); no.textContent = "Cancel"; no.className = "ghost";
  const yes = document.createElement("button"); yes.className = "go";
  yes.textContent = p.tool === "instagram_post" ? "Post it" : p.tool.startsWith("email") || p.tool === "discord_post" ? "Approve & send" : "Approve";
  // The card normally goes when "approval_done" arrives. If it's still here after the reply, its request has gone (or still waits).
  const answer = async (send) => {
    const label = yes.textContent;
    yes.disabled = no.disabled = true; yes.textContent = "Working…";
    let gone = false, said = "";
    try {
      said = await send();
      await new Promise((r) => setTimeout(r, 400));
      gone = !card.isConnected || !(await api.init()).pending.some((x) => x.id === p.id);
    } catch (e) { said = e.message; }
    if (!card.isConnected) return;
    if (gone) card.remove(); else { yes.disabled = no.disabled = false; yes.textContent = label; }
    toast(said);
  };
  no.onclick = () => answer(() => api.reject(p.id));
  yes.onclick = () => {
    const edits = {}; for (const [k, el] of Object.entries(inputs)) edits[k] = el.value;
    answer(() => api.approve(p.id, edits));
  };
  if (p.tool === "builder_apply" && api.builder_preview) {      // a phone has no builder_preview: it opens on the laptop
    const see = document.createElement("button"); see.textContent = "Try it (opens in browser)"; see.className = "ghost";
    see.onclick = async () => {
      see.disabled = true; see.textContent = "Preparing…";
      const r = await api.builder_preview(p.id);
      if (!r.ok) toast(r.error);
      see.disabled = false; see.textContent = "Try it (opens in browser)";
    };
    act.appendChild(see);
  }
  const always = document.createElement("button"); always.textContent = "Always approve"; always.className = "ghost";
  always.onclick = () => {
    if (!window.confirm(alwaysWarning(p))) return;
    const edits = {}; for (const [k, el] of Object.entries(inputs)) edits[k] = el.value;
    answer(() => api.approve_always(p.id, edits));
  };
  act.append(no, always, yes); card.appendChild(act);
  $("#approvals").appendChild(card);
}

// Said once, before "Always approve" is turned on: what will happen from now on without asking.
function alwaysWarning(p) {
  const what = p.kind === "claude_code"
    ? "Claude Code will run any command, and change or delete files on this laptop, without asking you."
    : `JARVIS will stop asking before this: ${p.title}. He could do it by mistake, and it may not be possible to undo.`;
  return what + '\n\nSay "ask me again" to turn this off.';
}

function doneApproval(d) { const el = $("#ap-" + d.id); if (el) el.remove(); }

// Messages from the app (an error, "ID saved" and so on) go into the open chat, so the user can reply to them,
// and in the corner too when that chat isn't on the screen.
async function toast(text) {
  if (!text) return;
  const seen = channel !== "team" && !$("#tab-chat").classList.contains("hidden");
  if (!seen) popup(String(text));
  try { if (api.note && await api.note(String(text), channel === "team" ? "jarvis" : channel) === true) return; } catch {}
  if (seen) popup(String(text));   // couldn't reach the chat
}
// A button whose request failed must not just do nothing.
window.addEventListener("unhandledrejection", (e) => { if (e.reason && e.reason.message) popup(e.reason.message); });

// After the connection dropped for a moment: whatever was sent meanwhile was missed, so fetch it.
window.onJarvisReconnect = async () => {
  if (!booted || !api) return;
  try {
    const init = await api.init(), waiting = new Set(init.pending.map((p) => "ap-" + p.id));
    $$("#approvals .approval").forEach((el) => { if (!waiting.has(el.id)) el.remove(); });
    init.pending.forEach(showApproval);
    setMic(init.mic); setGame(init.integrations.game_mode.on); setState(init.state);
    await selectChannel(channel);
  } catch (e) { console.warn("catching up", e); }
};

function popup(text) {
  if ([...$("#toasts").children].some((t) => t.textContent === text)) return;
  const t = document.createElement("div"); t.className = "toast"; t.textContent = text;
  $("#toasts").appendChild(t); setTimeout(() => t.remove(), 7000);
}

// ------------------------------------------------------------ settings binding
// A <select> drops a value it has no option for, so add one (e.g. a pasted ElevenLabs voice ID).
function setValue(el, v) {
  if (el.tagName === "SELECT" && v !== "" && ![...el.options].some((o) => o.value === String(v))) {
    const o = document.createElement("option"); o.value = v; o.textContent = `Custom voice (${v})`; el.appendChild(o);
  }
  el.value = v;
}

// ------------------------------------------------------------ hold-to-talk key picker
let capturingKey = false;
const MODIFIER_CODES = ["ControlLeft", "ControlRight", "ShiftLeft", "ShiftRight", "AltLeft", "AltRight", "MetaLeft", "MetaRight"];

function setupKeyCapture() {
  const btn = $("#ptt-change"), box = $("#ptt-key"), status = $("#ptt-status");
  if (!btn) return;
  let held = [];   // codes pressed so far, in order, during this capture
  const finish = () => { capturingKey = false; btn.textContent = "Change key"; document.removeEventListener("keydown", down, true); document.removeEventListener("keyup", up, true); };
  const down = (e) => {
    e.preventDefault(); e.stopPropagation();
    if (e.repeat) return;
    if (e.code === "Escape") { finish(); status.textContent = "Cancelled. The key was not changed."; return; }
    if (!held.includes(e.code) && held.length < 3) held.push(e.code);
    box.value = held.join(" + ");
  };
  const up = async (e) => {   // letting go of the keys commits the choice
    e.preventDefault(); e.stopPropagation();
    if (!held.length) return;
    // a combo like Ctrl+Space: modifiers first, then the key
    held.sort((a, b) => MODIFIER_CODES.includes(b) - MODIFIER_CODES.includes(a));
    const key = held.join("+"); held = []; finish();
    const r = await api.set_ptt_key(key);
    if (r.ok) { S.ptt_key = r.key; box.value = pttLabel = r.label; setState(state); status.textContent = `Hold ${r.label}, speak, then let go.`; }
    else { box.value = pttLabel; status.textContent = r.error; }
  };
  btn.onclick = () => {
    if (capturingKey) { finish(); box.value = pttLabel; return; }
    capturingKey = true; held = []; btn.textContent = "Cancel";
    box.value = ""; status.textContent = "Press and hold the key you want, then let go. (Esc cancels)";
    document.addEventListener("keydown", down, true); document.addEventListener("keyup", up, true);
  };
}
let pttLabel = "";

// The number in a box, kept within its limits; null when the box is empty.
function numberIn(el) {
  const v = parseFloat(el.value);
  if (Number.isNaN(v)) return null;
  return Math.min(el.max === "" ? v : +el.max, Math.max(el.min === "" ? v : +el.min, v));
}

function bindSettings() {
  $$("[data-set]").forEach((el) => {
    const k = el.dataset.set;
    if (el.type === "checkbox") el.checked = !!S[k]; else setValue(el, S[k] ?? "");
    el.addEventListener("change", async () => {
      let v = el.type === "checkbox" ? el.checked : el.value.trim();
      if (el.type === "range" || el.type === "number") {
        v = numberIn(el);
        setValue(el, v ?? S[k] ?? "");       // an emptied box goes back to what it was
        if (v === null) return;
      }
      S = await api.save_settings({ [k]: v });
      $$(`[data-set="${k}"]`).forEach((o) => { if (o !== el && o.type !== "checkbox") setValue(o, S[k] ?? ""); });
      applyShow(); refreshChips(); setState(state);
      if (k === "ms_client_id") refreshIntegrations();
    });
  });
  // School senders: an explicit Save button (it also saves when you click away), with a "saved" confirmation.
  const box = $('[data-set="agent_school_senders"]'), note = $("#senders-state");
  if (box && note) {
    const count = () => (S.agent_school_senders || "").split(/[\n,;]/).filter((x) => x.trim()).length;
    box.addEventListener("input", () => { note.textContent = "Unsaved changes"; });
    $("#senders-save").addEventListener("click", async () => {
      S = await api.save_settings({ agent_school_senders: box.value.trim() });
      note.textContent = `Saved ✓ (${count()} entries)`;
    });
    box.addEventListener("change", () => { note.textContent = "Saved ✓"; });
  }
  $$("[data-save-secret]").forEach((b) => b.addEventListener("click", async () => {
    const name = b.dataset.saveSecret, inp = $(`[data-secret="${name}"]`);
    const st = await api.set_secret(name, inp.value);
    inp.value = ""; inp.placeholder = st[name] ? "saved securely (paste to replace)" : "paste key, then Save";
    refreshChips(st); refreshIntegrations();
  }));
  applyShow();
}

function applyShow() {
  $$("[data-show]").forEach((el) => { const [k, v] = el.dataset.show.split("="); el.classList.toggle("hidden", S[k] !== v); });
  $("#st-voice").textContent = S.tts_provider === "edge" ? S.edge_voice : S.tts_provider === "kokoro" ? "offline: " + S.kokoro_voice : S.tts_provider;
}

// ------------------------------------------------------------ AI backups: any number, each with its own key
const BACKUP_PROVIDERS = [["openrouter", "OpenRouter"], ["bazaarlink", "BazaarLink"], ["orcarouter", "OrcaRouter"],
  ["gemini", "Google Gemini"], ["groq", "Groq"], ["mistral", "Mistral"], ["anthropic", "Anthropic Claude"],
  ["openai", "OpenAI ChatGPT"], ["deepseek", "DeepSeek"], ["xai", "xAI Grok"], ["ollama", "Ollama (on this PC)"],
  ["custom", "Other OpenAI-compatible"]];
const NO_KEY = ["ollama"];
let BACKUPS = [];

const until = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

function renderBackups(st) {
  BACKUPS = st.backups.map((b) => ({ id: b.id, provider: b.provider, model: b.model || "" }));
  const box = $("#backup-list");
  if (!box) return;
  box.innerHTML = "";
  st.backups.forEach((b, i) => {
    const row = document.createElement("div"); row.className = "backup-row";
    const head = document.createElement("div"); head.className = "backup-head";
    const num = document.createElement("b"); num.textContent = `Backup ${i + 1}`;
    const sel = document.createElement("select");
    BACKUP_PROVIDERS.forEach(([v, t]) => { const o = document.createElement("option"); o.value = v; o.textContent = t; sel.appendChild(o); });
    sel.value = b.provider;
    sel.onchange = () => { BACKUPS[i].provider = sel.value; BACKUPS[i].model = ""; saveBackups(); };
    const up = document.createElement("button"); up.className = "small"; up.textContent = "\u25B2"; up.title = "Move up"; up.disabled = i === 0;
    up.onclick = () => { [BACKUPS[i - 1], BACKUPS[i]] = [BACKUPS[i], BACKUPS[i - 1]]; saveBackups(); };
    const down = document.createElement("button"); down.className = "small"; down.textContent = "\u25BC"; down.title = "Move down"; down.disabled = i === st.backups.length - 1;
    down.onclick = () => { [BACKUPS[i + 1], BACKUPS[i]] = [BACKUPS[i], BACKUPS[i + 1]]; saveBackups(); };
    const del = document.createElement("button"); del.className = "small"; del.textContent = "Remove";
    del.onclick = () => { if (confirm(`Remove backup ${i + 1}? Its saved key is deleted too.`)) { BACKUPS.splice(i, 1); saveBackups(); } };
    head.append(num, sel, up, down, del);

    const model = document.createElement("input");
    model.value = b.model || ""; model.placeholder = "Model: empty = " + (S[b.provider + "_model"] || "the usual one");
    model.onchange = () => { BACKUPS[i].model = model.value.trim(); saveBackups(); };

    const keyRow = document.createElement("span"); keyRow.className = "secret-row";
    const key = document.createElement("input"); key.type = "password";
    key.placeholder = b.own_key ? "own key saved securely (paste to replace)" : "paste this backup's API key, then Save";
    const save = document.createElement("button"); save.className = "small"; save.textContent = "Save";
    save.onclick = async () => { await api.set_secret(`backup_${b.id}_api_key`, key.value); key.value = ""; refreshChips(); };
    keyRow.append(key, save);
    if (NO_KEY.includes(b.provider)) keyRow.classList.add("hidden");

    const status = document.createElement("div"); status.className = "muted";
    status.textContent = b.resting ? `Resting until ${until(b.resting)} (reached its limit)` :
      b.in_use ? (b.own_key || NO_KEY.includes(b.provider) ? "Ready" : "Ready, using the key saved for this service above") :
      b.ready ? "Same as one above, so it's skipped" : "Needs an API key before it can be used";
    row.append(head, model, keyRow, status);
    box.appendChild(row);
  });
  const chain = $("#ai-chain");
  if (chain) chain.textContent = st.chain.length ? "Order now: " + st.chain.map((c) => c.label + (c.resting ? ` (resting until ${until(c.resting)})` : "")).join(" \u2192 ") + "." : "";
}

async function saveBackups() {
  renderBackups(await api.save_backups(BACKUPS));
}

function newBackupId() {
  const chars = "abcdefghijklmnopqrstuvwxyz0123456789";
  return Array.from(crypto.getRandomValues(new Uint8Array(8)), (n) => chars[n % chars.length]).join("");
}

async function refreshChips(secrets) {
  secrets = secrets || (await api.init()).secrets;
  $("#chip-wake").className = "chip " + (wakeListening() ? "on" : "off");
  const ai = $("#chip-ai");
  const names = { gemini: "Gemini", anthropic: "Claude", openai: "ChatGPT", openrouter: "OpenRouter", bazaarlink: "BazaarLink", orcarouter: "OrcaRouter", groq: "Groq",
    mistral: "Mistral", deepseek: "DeepSeek", xai: "Grok", ollama: "Ollama", custom: "Custom" };
  const needsKey = !["off", "ollama", "custom"].includes(S.llm_provider);
  if (S.llm_provider === "off") { ai.className = "chip off"; ai.textContent = "AI off"; }
  else if (needsKey && !secrets[S.llm_provider + "_api_key"]) { ai.className = "chip mid"; ai.textContent = `AI: ${names[S.llm_provider] || S.llm_provider}, no key`; }
  else { ai.className = "chip on"; ai.textContent = "AI: " + (names[S.llm_provider] || S.llm_provider); }
  try {
    const st = await api.ai_status();
    if (st.mode) {       // a mode picked (by voice or in Settings) says where requests go, whatever the provider box holds
      const spent = st.mode === "groq" && st.groq_resting;
      ai.className = spent ? "chip mid" : "chip on";
      ai.textContent = st.mode === "split" ? "AI: Split" : "AI: " + (st.main === "groq" && !spent ? "Groq" : "Ollama");
    } else if (S.llm_provider !== "off" && st.chain.slice(1).some((c) => c.slot === st.active)) {    // a backup is standing in
      ai.className = "chip mid"; ai.textContent = "AI: " + st.active_label;
    }
    renderBackups(st);
  } catch (e) { /* no backups info */ }
  $$("[data-secret]").forEach((i) => { if (secrets[i.dataset.secret]) i.placeholder = "saved securely (paste to replace)"; });
}

const EXPIRED = "Sign-in expired. Sign in again.";
async function refreshIntegrations(integ) {
  integ = integ || await api.integrations();
  const rows = [
    ["Outlook.com / To Do", integ.microsoft.expired ? ["warn", "sign in again"] : integ.microsoft.connected ? ["ok", "connected"] : integ.microsoft.configured ? ["warn", "not signed in"] : ["muted", "not set up"]],
    ["Classic Outlook", integ.outlook_classic.connected ? ["ok", "enabled"] : integ.outlook_classic.available ? ["muted", "off"] : ["muted", "not installed"]],
    ["Discord bot", integ.discord.connected ? ["ok", `${integ.discord.channels.length} channels`] : ["muted", "not connected"]],
    ["Gmail / Google", integ.google.expired ? ["warn", "sign in again"] : integ.google.connected ? ["ok", "connected"] : integ.google.configured ? ["warn", "not signed in"] : ["muted", "not set up"]],
    ["Google Classroom", integ.classroom.expired ? ["warn", "sign in again"] : integ.classroom.connected ? ["ok", "connected"] : ["muted", "not connected"]],
    ["GitHub", integ.github.connected ? ["ok", "connected"] : ["muted", "not connected"]],
    ["Notion", integ.notion.connected ? ["ok", "connected"] : ["muted", "not connected"]],
    ["Slack", integ.slack.connected ? ["ok", "connected"] : ["muted", "not connected"]],
    ["Telegram", integ.telegram.connected ? ["ok", "connected"] : ["muted", "not connected"]],
    ["Smart home", integ.home.connected ? ["ok", "connected"] : ["muted", "not connected"]],
    ["Robot vacuum", integ.vacuum.connected ? ["ok", "connected"] : !integ.vacuum.installed ? ["warn", "helper missing"] : ["muted", "not connected"]],
    ["Games", integ.games.count ? ["ok", `${integ.games.count} installed`] : ["muted", "none found"]],
    ["YouTube Music", ["ok", "browser"]],
    ["Phone", integ.phone_app.paired ? ["ok", "Jarvis app paired"] : !integ.phone.installed ? ["muted", "not paired"] : !integ.phone.devices.length ? ["warn", "not paired"]
      : integ.phone.devices.some((d) => d.reachable) ? ["ok", integ.phone.devices[0].name] : ["warn", "not reachable"]],
    ["WhatsApp", integ.whatsapp.connected ? ["ok", S.confirm_sends ? "drafts" : "sends"] : ["muted", "off"]],
    ["Spotify", ["ok", "desktop app"]],
    ["Weather", ["ok", "Open-Meteo"]],
    ["Web search", ["ok", "free, several engines"]],
    ["ElevenLabs", integ.elevenlabs.key ? ["ok", "key saved"] : ["muted", "no key"]],
  ];
  $("#integrations").innerHTML = "";
  for (const [name, [cls, txt]] of rows) {
    const li = document.createElement("li");
    li.innerHTML = `<span></span><b></b>`; li.children[0].textContent = name;
    li.children[1].textContent = txt; li.children[1].className = cls;
    $("#integrations").appendChild(li);
  }
  $("#ms-status").textContent = integ.microsoft.expired ? EXPIRED : integ.microsoft.connected ? "Signed in" : "Not signed in";
  $("#classic-toggle").checked = integ.outlook_classic.connected;
  $("#classic-toggle").disabled = !integ.outlook_classic.available;
  if (!integ.outlook_classic.available) $("#classic-status").textContent = "Classic Outlook isn't installed.";
  $("#discord-status").textContent = integ.discord.connected ? "Connected" : "Not connected";
  $("#google-status").textContent = integ.google.expired ? EXPIRED : integ.google.connected ? "Signed in" : integ.google.configured ? "Not signed in" : "Add your OAuth client ID and secret first";
  $("#github-status").textContent = integ.github.connected ? "Connected" : "Not connected";
  $("#classroom-status").textContent = integ.classroom.expired ? EXPIRED : integ.classroom.connected ? "Connected" : "Not connected";
  renderDiscordChannels(null, integ.discord.channels, integ.discord.connected);
  $$("[data-service]").forEach((card) => {
    card.querySelector("[data-status]").textContent = integ[card.dataset.service].connected ? "Connected" : "Not connected";
  });
  const url = $('[data-service="home"] [data-url]'); if (url && !url.value) url.value = S.home_url || "";
  if ($("#vac-status")) {
    $("#vac-status").textContent = integ.vacuum.connected ? "Connected" : !integ.vacuum.installed ? "The vacuum helper (.vacuum-venv) isn't installed on this PC." : "Not connected";
    if (!$("#vac-user").value) $("#vac-user").value = integ.vacuum.user || "";
    if (!$("#vac-country").value) $("#vac-country").value = S.ecovacs_country || "ae";
  }
  $("#games-status").textContent = integ.games.count ? `${integ.games.count} games found in Steam and Epic.` : "No Steam or Epic games found.";
  $("#overlay-toggle").checked = integ.overlay.on;  $("#autostart-toggle").checked = integ.autostart.on;
  const ph = integ.phone;
  $("#kde-card").classList.toggle("hidden", !ph.installed);
  showPhoneApp(integ.phone_app);
  $("#phone-status").textContent = !ph.installed ? "KDE Connect isn't installed on this laptop."
    : !ph.devices.length ? "No phone paired in KDE Connect yet."
    : ph.devices.map((d) => `${d.name}: ${d.reachable ? "connected" : "not reachable"}`).join(", ");
  setGame(integ.game_mode.on);
  wakePhrase = integ.wake.phrase; $("#st-wake").textContent = `"${wakePhrase}"`;
  if (integ.ptt) { pttLabel = integ.ptt.label; if (!capturingKey) $("#ptt-key").value = pttLabel; }
  setState(state);   // the hint names the wake word or the talk key
  const builtIn = ["hey_jarvis", "alexa", "hey_mycroft", "hey_rhasspy"].includes(integ.wake.model);
  $("#wake-model").value = builtIn ? integ.wake.model : "custom";
  $("#wake-custom").classList.toggle("hidden", builtIn);
  if (!builtIn) { $("#wake-path").value = integ.wake.model; $("#wake-label").value = S.wake_phrase_label || ""; }
}

let savingChannels = Promise.resolve();
function renderDiscordChannels(all, chosen, connected) {
  const box = $("#discord-channels");
  if (!all && connected && box.querySelector("input")) return;    // the tick boxes are open: leave them as you ticked them
  if (!all) {
    box.innerHTML = chosen.length ? "<p class='muted'>Selected: " + chosen.map((c) => "#" + c.name).join(", ").replace(/</g, "") + "</p>" : "";
    return;
  }
  box.innerHTML = "<p class='muted'>Choose which channels Jarvis may read:</p>";
  const ids = new Set(chosen.map((c) => c.id));
  all.forEach((c) => {
    const lab = document.createElement("label"); lab.className = "check";
    const cb = document.createElement("input"); cb.type = "checkbox"; cb.checked = ids.has(c.id);
    cb.onchange = () => {
      const sel = all.filter((x, i) => box.querySelectorAll("input")[i].checked).map((x) => ({ id: x.id, name: x.name }));
      savingChannels = savingChannels.catch(() => {}).then(() => api.discord_set_channels(sel)).then(() => refreshIntegrations());   // one at a time, so the last tick wins
    };
    lab.append(cb, document.createTextNode(` ${c.guild} › #${c.name}`));
    box.appendChild(lab);
  });
}

function renderMemories(list) {
  const ul = $("#memories"); ul.innerHTML = "";
  if (!list.length) { ul.innerHTML = "<li class='muted'>Nothing yet. Say “remember that…”, or turn on learning above.</li>"; return; }
  list.forEach((m) => {
    const li = document.createElement("li"); li.textContent = m.text;
    const b = document.createElement("button"); b.className = "small ghost"; b.textContent = "Forget";
    b.onclick = async () => renderMemories(await api.forget(m.id));
    const e = document.createElement("button"); e.className = "small ghost"; e.textContent = "Edit";
    e.onclick = () => {
      const box = document.createElement("input"); box.value = m.text;
      li.textContent = ""; li.appendChild(box); box.focus();
      box.onkeydown = (k) => { if (k.key === "Enter") box.blur(); };
      box.onblur = async () => renderMemories(await api.edit_memory(m.id, box.value));
    };
    li.appendChild(e); li.appendChild(b); ul.appendChild(li);
  });
}

function renderTasks(list) {
  const ul = $("#tasks"); ul.innerHTML = "";
  if (!list.length) { ul.innerHTML = "<li class='muted'>Nothing on your list. New assignments from school appear here by themselves.</li>"; return; }
  [...list].sort((a, b) => (a.status === "maybe") - (b.status === "maybe")).forEach((t) => {
    const maybe = t.status === "maybe", act = (label, fn) => {
      const b = document.createElement("button"); b.className = "small ghost"; b.textContent = label; b.onclick = fn; return b;
    };
    const li = document.createElement("li");
    li.className = t.due_text.startsWith("overdue") || t.due_text === "today" ? "urgent" : t.due_text === "tomorrow" ? "soon" : "";
    const main = document.createElement("div");
    const title = document.createElement("b"); title.textContent = (maybe ? "Maybe: " : "") + t.title;
    const meta = document.createElement("small");
    meta.textContent = `${t.due ? "due " + t.due_text : "no due date"} · ${t.kind}${t.source !== "you" ? " · from " + t.source : ""}`;
    main.append(title, meta);
    if (t.details) { main.title = t.details; }
    const done = document.createElement("button"); done.className = "small"; done.textContent = "Done";
    done.onclick = async () => renderTasks(await api.complete_task(t.id));
    const drop = document.createElement("button"); drop.className = "small ghost"; drop.textContent = "Dismiss";
    drop.onclick = async () => renderTasks(await api.dismiss_task(t.id));
    const btns = document.createElement("span");
    if (t.source !== "you") {
      btns.append(act("Source", async () => {
        const old = main.querySelector(".source"); if (old) { old.remove(); return; }
        const s = await api.task_source(t.id), box = document.createElement("div");
        box.className = "source"; box.style.cssText = "margin-top:6px;padding-left:8px;border-left:2px solid currentColor;white-space:pre-wrap;user-select:text";
        const line = (tag, text) => { if (!text) return; const e = document.createElement(tag); e.textContent = text; e.style.display = "block"; box.append(e); };
        if (s.ok) {
          line("small", `${s.app} · ${s.chat}${s.from && s.from !== s.chat ? " · " + s.from : ""} · read ${s.when}`);
          line("span", s.message); line("small", s.note);
          if (s.can_open) box.append(act("Open it", async () => toast(await api.open_source(t.id))));
        } else line("small", s.error);
        main.append(box);
      }));
    }
    if (maybe) {
      btns.append(act("Yes, add it", async () => renderTasks(await api.accept_task(t.id))),
                  act("Not interested", async () => renderTasks(await api.dismiss_task(t.id))));
    } else {
    if (!t.result_path && ["presentation", "document", "notes", "revision", "spreadsheet", "reading", "other"].includes(t.kind)) {
      const prep = document.createElement("button"); prep.className = "small ghost"; prep.textContent = "Prepare";
      prep.title = "Have Jarvis prepare a draft of this";
      prep.onclick = async () => { toast(await api.prepare_task(t.id)); loadJobs(); };
      btns.append(prep);
    }
    btns.append(done, drop);
    if (t.source !== "you") btns.append(act("Not a task", async () => renderTasks(await api.not_task(t.id))));
    }
    li.append(main, btns); ul.appendChild(li);
  });
}

function when(ts) {
  if (!ts) return "never";
  const d = new Date(ts * 1000), mins = Math.round((d - Date.now()) / 60000);
  if (Math.abs(mins) < 1) return "now";
  if (Math.abs(mins) < 90) return mins < 0 ? `${-mins} min ago` : `in ${mins} min`;
  return d.toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit" });
}

// ------------------------------------------------------------ Today view
function li(text, cls, extra) {
  const el = document.createElement("li"); el.textContent = text; if (cls) el.className = cls;
  if (extra) el.appendChild(extra);
  return el;
}

function fill(sel, rows, emptyText) {
  const ul = $(sel); ul.innerHTML = "";
  if (!rows.length) { ul.appendChild(li(emptyText, "muted")); return; }
  rows.forEach((r) => ul.appendChild(r));
}

function renderToday(d) {
  const b = d.briefing, s = b.sections;
  $("#td-brief").textContent = b.spoken;
  $("#td-since").textContent = "Since " + new Date(b.since * 1000).toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit" });
  const t = s.tasks, dueCls = (x) => x.due.startsWith("overdue") || x.due === "today" ? "urgent" : x.due === "tomorrow" ? "soon" : "";
  fill("#td-tasks", [
    ...t.overdue.map((x) => li(`${x.title}: ${x.due}`, "urgent")),
    ...t.new.map((x) => li(`New: ${x.title}, due ${x.due}`, dueCls(x))),
    ...t.top.filter((x) => !t.new.some((n) => n.id === x.id) && !t.overdue.some((o) => o.id === x.id)).slice(0, 4)
      .map((x) => li(`${x.title}, due ${x.due}`, dueCls(x))),
    ...(t.done.length ? [li(`Done since then: ${t.done.join(", ")}`, "muted")] : []),
  ], "No open tasks.");
  const m = s.messages;
  fill("#td-messages", [
    li(`${m.emails} emails, ${m.messages} messages, ${m.school} from school`, "muted"),
    ...m.important.map((x) => li(`${x.summary} (${x.from})`, "soon")),
    ...m.needs_reply.map((x) => li(`Needs a reply: ${x.summary} (${x.from})`)),
    ...m.announcements.map((x) => li(`Announcement: ${x}`)),
  ], "");
  const a = s.agent;
  const files = a.files.map((f) => {
    const btn = document.createElement("button"); btn.className = "small ghost"; btn.textContent = "Open";
    btn.onclick = async () => toast(await api.open_result(f.id));
    return li(`Prepared ${f.title}`, "", btn);
  });
  fill("#td-agent", [
    li(`${a.checks} checks, ${a.analysed} school items understood`, "muted"),
    ...files,
    ...(a.approvals ? [li(`${a.approvals} waiting for your approval (cards in the middle)`, "soon")] : []),
    ...a.failed.map((x) => li(`Couldn't finish: ${x}`, "urgent")),
    ...(a.waiting ? [li(`${a.waiting} waiting for AI budget`, "muted")] : []),
    ...a.problems.map((x) => li(x, "muted")),
  ], "");
  const sc = s.schedule;
  fill("#td-schedule", [
    ...sc.today.map((e) => li(`Today ${e.time}: ${e.subject}`)),
    ...sc.tomorrow.map((e) => li(`Tomorrow ${e.time}: ${e.subject}`, "muted")),
    ...sc.due_tomorrow.map((x) => li(`Due tomorrow: ${x}`, "soon")),
    ...(sc.calendar_error ? [li("Calendar: " + sc.calendar_error, "muted")] : []),
  ], "Nothing on your calendar today or tomorrow.");
  const st = d.status, ph = d.phone;
  fill("#td-devices", [
    li(`${st.name}: ${st.battery ? st.battery.percent + "%" + (st.battery.plugged ? " charging" : "") : "mains"}, ` +
       `CPU ${Math.round(st.cpu)}%, ${st.keep_awake ? "kept awake" : "normal sleep"}${st.game_mode ? ", game mode" : ""}`),
    ...(ph.devices || []).map((x) => li(`${x.name}: ${x.reachable ? "connected" : "not reachable"}`, x.reachable ? "" : "muted")),
    ...(!ph.installed ? [li("Phone: KDE Connect not installed", "muted")] : []),
  ], "");
  fill("#td-activity", d.activity.slice(0, 8).map((x) => li(`${fmtTime(x.ts)} ${x.text.slice(0, 140)}`, "muted")), "Nothing yet.");
}

const BG_STATE = { queued: "waiting its turn", running: "working", done: "done", failed: "couldn't finish", stopped: "stopped" };
function renderBg(rows) {
  fill("#td-bg", (rows || []).slice(0, 6).map((r) =>
    li(`${r.title}: ${BG_STATE[r.state] || r.state}${r.state === "done" && r.result ? ": " + r.result.slice(0, 110) : ""}`,
       r.state === "failed" ? "urgent" : r.state === "running" ? "soon" : "muted")), "Nothing running. Press Esc to stop a screen task.");
}
async function loadBg() { try { renderBg(await api.jobs_status()); } catch (e) { /* older engine */ } }
async function loadToday() {
  try { renderToday(await api.today()); } catch (e) { $("#td-brief").textContent = "Couldn't load: " + e.message; }
  loadBg();
}

const JOB_STATE = { done: "ready", running: "working on it", queued: "queued", waiting: "waiting for AI budget", failed: "couldn't finish" };

async function loadJobs() {
  const list = await api.jobs(), ul = $("#jobs"); ul.innerHTML = "";
  if (!list.length) { ul.innerHTML = "<li class='muted'>Nothing yet. Try saying “make a 10-slide presentation about renewable energy”.</li>"; return; }
  list.slice(0, 10).forEach((j) => {
    const li = document.createElement("li"); li.className = j.state === "failed" ? "urgent" : j.state === "done" ? "" : "soon";
    const main = document.createElement("div");
    const b = document.createElement("b"); b.textContent = j.title;
    const s = document.createElement("small");
    s.textContent = `${j.kind} · ${JOB_STATE[j.state] || j.state}${j.state === "running" && j.step ? " (" + j.step + ")" : ""}${j.error ? " · " + j.error : ""}`;
    main.append(b, s);
    if (j.review && j.review.length) main.title = "Jarvis's own check noted: " + j.review.join(" ");
    const btns = document.createElement("span");
    if (j.state === "done") {
      const o = document.createElement("button"); o.className = "small"; o.textContent = "Open";
      o.onclick = async () => toast(await api.open_result(j.id)); btns.append(o);
    }
    li.append(main, btns); ul.appendChild(li);
  });
}

async function loadAgent() {
  renderTasks(await api.tasks());
  loadJobs();
  const s = await api.agent_status();
  $("#ag-last").textContent = s.running ? "checking now…" : when(s.last_run);
  $("#ag-next").textContent = s.enabled ? when(s.next_run) : "off";
  $("#ag-usage").textContent = `${s.usage.total} of about ${s.usage.limit} (agent ${s.usage.agent} of ${s.usage.agent_budget})${s.usage.exhausted ? ", daily limit reached" : ""}`;
  $("#ag-summary").textContent = s.summary;
  $("#ag-problems").textContent = (s.problems || []).join(" ");
}

async function renderDevices() {
  const list = await api.devices(), ul = $("#devices"); ul.innerHTML = "";
  list.forEach((d) => {
    const li = document.createElement("li");
    li.textContent = `${d.name} · last used ${new Date(d.last_seen * 1000).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}`;
    const b = document.createElement("button"); b.className = "small ghost"; b.textContent = "Remove";
    b.onclick = async () => { await api.remove_device(d.id); renderDevices(); };
    li.appendChild(b); ul.appendChild(li);
  });
}

function showPhoneApp(p) {
  $("#app-status").textContent = p.paired ? "Paired" : "Not paired";
  if (p.missing) $("#app-out").textContent = p.missing;
  $("#app-pair").textContent = p.paired ? "Pair again" : "Pair phone";
  $("#app-ring").classList.toggle("hidden", !p.paired);
  $("#app-unpair").classList.toggle("hidden", !p.paired);
}

async function renderRemote() {
  const r = await api.remote_status();
  $("#remote-card").classList.toggle("hidden", !r.installed);
  $("#remote-status").textContent = !r.installed ? "Tailscale not installed" : !r.running ? "Tailscale installed, not signed in"
    : `Reachable at https://${r.host}`;
  renderDevices();
}

function renderRoutines(book) {
  const ul = $("#routines"); ul.innerHTML = "";
  if (!Object.keys(book).length) { ul.innerHTML = "<li class='muted'>No routines yet. Say “when I say focus mode, close Discord and open Notepad”.</li>"; return; }
  for (const [name, steps] of Object.entries(book)) {
    const li = document.createElement("li"); li.textContent = `“${name}”: ${steps.join(", then ")}`;
    const b = document.createElement("button"); b.className = "small ghost"; b.textContent = "Delete";
    b.onclick = async () => renderRoutines(await api.delete_routine(name));
    li.appendChild(b); ul.appendChild(li);
  }
}

// ------------------------------------------------------------ focus mode (study / do not disturb)
let focusTimer = null;
const fmtLeft = (s) => `${Math.floor(s / 3600) ? Math.floor(s / 3600) + "h " : ""}${String(Math.floor(s / 60) % 60).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;

function renderFocus(st, fillFields) {
  $("#focus-state").textContent = st.active
    ? `On: ${st.mode === "allow" ? "only your allow list is open" : "your block list is closed"}${st.strict ? ", strict" : ""}.`
    : "Off.";
  $("#focus-off").classList.toggle("hidden", st.active);
  $("#focus-on").classList.toggle("hidden", !st.active);
  if (st.active) {
    $("#focus-left").textContent = fmtLeft(st.seconds_left);
    $("#focus-count").textContent = `${st.blocked.apps} apps, ${st.blocked.sites} sites`;
    $("#focus-exc").textContent = st.approvals_left;
  }
  if (fillFields === true) {      // "lists" leaves the minutes, mode and strictness you picked alone
    $("#focus-minutes").value = st.minutes || 45;
    $("#focus-mode").value = st.mode;
    $("#focus-strict").checked = st.strict;
    $("#focus-toasts").checked = st.pause_notifications;
  }
  if (fillFields) {
    for (const k of ["block_apps", "block_sites", "allow_apps", "allow_sites"]) $("#fl-" + k).value = (st.lists[k] || []).join("\n");
    $("#focus-pk-state").textContent = st.has_passkey ? "A passkey is set." : "No passkey yet: in strict mode the long puzzle is the only way out. Set one below.";
    $("#pk-old-row").classList.toggle("hidden", !st.has_passkey);
  }
}

async function loadFocus(fillFields = true) {
  try { renderFocus(await api.focus_status(), fillFields); } catch (e) { $("#focus-state").textContent = "Couldn't load: " + e.message; }
}

function drawPuzzle(code) {
  // 64 characters in 4 short lines (4 groups each), so the whole code fits even in a narrow window
  const c = $("#focus-canvas"), g = c.getContext("2d"), parts = code.split("-"), perLine = 4;
  c.width = 300; c.height = 20 + Math.ceil(parts.length / perLine) * 32; c.style.maxWidth = "100%";
  g.clearRect(0, 0, c.width, c.height); g.fillStyle = "#0b0803"; g.fillRect(0, 0, c.width, c.height);
  for (let row = 0; row * perLine < parts.length; row++) {
    const line = parts.slice(row * perLine, row * perLine + perLine).join("-");
    let x = 14;
    for (const ch of line) {
      g.save(); g.translate(x, 30 + row * 32 + (Math.random() * 5 - 2.5)); g.rotate((Math.random() - 0.5) * 0.25);
      g.font = "700 20px Consolas, monospace"; g.fillStyle = `hsl(${35 + Math.random() * 20}, 90%, ${70 + Math.random() * 12}%)`; g.fillText(ch, 0, 0); g.restore();
      x += 14.5;
    }
  }
  g.strokeStyle = "rgba(255,181,71,.25)";
  for (let i = 0; i < 7; i++) { g.beginPath(); g.moveTo(Math.random() * c.width, 0); g.lineTo(Math.random() * c.width, c.height); g.stroke(); }
}

function setupFocus() {
  if (!$("#focus-start")) return;
  const saveLists = async () => {
    await api.focus_save_lists({ block_apps: $("#fl-block_apps").value, block_sites: $("#fl-block_sites").value,
                                 allow_apps: $("#fl-allow_apps").value, allow_sites: $("#fl-allow_sites").value });
    loadFocus("lists");
  };
  ["block_apps", "block_sites", "allow_apps", "allow_sites"].forEach((k) => $("#fl-" + k).addEventListener("change", saveLists));
  for (const which of ["block", "allow"]) {
    $("#fa-" + which + "-btn").onclick = async () => {
      const r = await api.focus_add("site", $("#fa-" + which).value, which);
      if (r.ok) { $("#fa-" + which).value = ""; loadFocus("lists"); } else toast(r.error);
    };
  }
  const addApp = (which) => async () => {
    const v = $("#fa-app").value; if (!v) return;
    const r = await api.focus_add("app", v, which); if (r.ok) loadFocus("lists"); else toast(r.error);
  };
  $("#fa-app-block").onclick = addApp("block"); $("#fa-app-allow").onclick = addApp("allow");
  api.running_apps().then((apps) => {
    const sel = $("#fa-app");
    (apps || []).filter((a) => !["pythonw", "python", "explorer"].includes(a.app)).forEach((a) => {
      const browser = ["msedge", "chrome", "brave", "vivaldi", "opera", "firefox"].includes(a.app);
      const o = document.createElement("option");
      o.value = browser ? a.title.replace(/\s*[-–].*$/, "") || a.app : a.app;      // an installed web app in Edge/Chrome is blocked by its name
      o.textContent = browser ? `${o.value}  (${a.app} window)` : `${a.app}  (${a.title})`; sel.appendChild(o);
    });
  }).catch(() => {});

  $("#focus-start").onclick = async () => {
    const mode = $("#focus-mode").value, minutes = Math.round(numberIn($("#focus-minutes")) || 45);
    $("#focus-minutes").value = minutes;
    await api.save_settings({ focus_pause_notifications: $("#focus-toasts").checked });
    if (mode === "allow") {
      const names = await api.focus_preview("allow");
      if (names.length && !confirm("Starting this will ask these programs to close: " + names.join(", ") + ".\nThey can still ask you to save first. Continue?")) return;
    }
    const r = await api.focus_start(minutes, mode, $("#focus-strict").checked);
    if (!r.ok) toast(r.error); else toast("Focus mode is on. You've got this.");
    loadFocus(false);
  };
  $("#focus-ask").onclick = async () => {
    $("#focus-verdict").textContent = "Thinking…";
    const r = await api.focus_request($("#focus-want").value, $("#focus-why").value);
    $("#focus-verdict").textContent = r.reply || (r.ok ? "Approved." : "No.");
    loadFocus(false);
  };
  $("#focus-puzzle").onclick = async () => { drawPuzzle(await api.focus_puzzle()); $("#focus-puzzle-box").classList.remove("hidden"); };
  $("#focus-end").onclick = async () => {
    const answer = $("#focus-code").value.trim() || $("#focus-pass").value;
    const r = await api.focus_end(answer);
    if (r.ok) { toast("Focus mode ended."); $("#focus-pass").value = $("#focus-code").value = ""; $("#focus-puzzle-box").classList.add("hidden"); }
    else toast(r.error);
    loadFocus(false);
  };
  $("#pk-save").onclick = async () => {
    if (!$("#pk-old").value && !$("#pk-old-row").classList.contains("hidden")) { $("#pk-msg").textContent = "Type your current passkey first."; return; }
    const r = await api.focus_set_passkey($("#pk-new").value, $("#pk-old").value || null);
    $("#pk-msg").textContent = r.ok ? "Saved." : r.error;
    if (r.ok) { $("#pk-new").value = $("#pk-old").value = ""; loadFocus("lists"); }
  };
}

function focusTab(on) {
  clearInterval(focusTimer); focusTimer = null;
  if (on) { loadFocus(true); focusTimer = setInterval(() => loadFocus(false), 2000); }
}

// ------------------------------------------------------------ UI wiring
function wire() {
  setupFocus();
  setupDca();
  $$("[data-tab]").forEach((b) => b.addEventListener("click", () => {
    const tab = b.dataset.tab;
    $$(".tabs button").forEach((x) => x.classList.toggle("active", x.dataset.tab === tab));
    $$(".tab").forEach((t) => t.classList.toggle("hidden", t.id !== "tab-" + tab));
    focusTab(tab === "focus");
    if (tab === "activity") loadActivity();
    if (tab === "tasks") loadAgent();
    if (tab === "today") loadToday();
    if (tab === "settings") { api.routines().then(renderRoutines); renderRemote(); }
  }));
  $("#btn-mic").onclick = async () => setMic(await api.set_mic(!micOn));
  $("#btn-talk").onclick = async () => { const r = await api.push_to_talk(); if (r !== "ok") toast(r); };
  $("#btn-stop").onclick = () => api.stop();
  $("#ask").onsubmit = async (e) => {
    e.preventDefault();
    const box = $("#ask-input"), v = box.value.trim(); if (!v) return;
    box.value = "";
    try {
      if (TEAM[channel] && channel !== "jarvis") { await api.ask_agent(channel, v); return; }  // a direct chat with one agent
      if (channel !== "jarvis") await selectChannel("jarvis");  // from #team: the answer shows in Jarvis's chat
      await api.send_text(v);
    } catch (err) {
      if (!box.value) box.value = v;       // still there to send again
      popup("That wasn't sent. " + err.message);
    }
  };
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") api.stop();
    if (capturingKey) return;
    if (e.ctrlKey && e.code === "Space" && S.input_mode !== "push_to_talk") { e.preventDefault(); $("#btn-talk").click(); }
  });
  setupKeyCapture();
  $("#test-voice").onclick = () => api.test_voice();
  $("#refresh-activity").onclick = loadActivity;
  $("#clear-history").onclick = async () => {
    if (!confirm("Delete all conversation history? Remembered facts are kept.")) return;
    await api.clear_history(); $("#chat").innerHTML = "";
  };
  $("#el-load").onclick = async () => {
    $("#el-usage").textContent = "Loading…";
    const r = await api.elevenlabs_info();
    if (!r.ok) { $("#el-usage").textContent = "Error: " + r.error; return; }
    const u = r.usage; $("#el-usage").textContent = `Plan: ${u.tier}. Used ${u.used.toLocaleString()} of ${u.limit.toLocaleString()} characters this month.`;
    const sel = $("#el-voices"); sel.innerHTML = "";
    r.voices.forEach((v) => { const o = document.createElement("option"); o.value = v.id;
      o.textContent = v.name + (v.labels.accent ? ` (${v.labels.accent}${v.labels.age ? ", " + v.labels.age : ""})` : ""); sel.appendChild(o); });
    setValue(sel, S.elevenlabs_voice_id || "");
  };
  // Shows progress in a status line and always ends with a result, even if the request itself fails.
  const connectFlow = async (status, waiting, call, done) => {
    const el = $(status); el.textContent = waiting;
    let r = null, text;
    try {
      r = await call();
      text = r.ok ? done(r) : "Error: " + r.error;
    } catch (e) {
      text = "Error: " + (e.message || e);
    }
    try { await refreshIntegrations(); } catch {}
    el.textContent = text;  // after the refresh, which would otherwise overwrite it
    return r;
  };
  $("#ms-connect").onclick = () => connectFlow("#ms-status", "Complete sign-in in your browser…", () => api.ms_connect(), () => "Signed in");
  $("#ms-disconnect").onclick = async () => refreshIntegrations(await api.ms_disconnect());
  $("#google-connect").onclick = () => connectFlow("#google-status", "Complete sign-in in your browser…",
    () => api.google_connect(), (r) => "Signed in as " + r.account);
  $("#google-disconnect").onclick = async () => refreshIntegrations(await api.google_disconnect());
  $("#github-connect").onclick = async () => {
    const r = await connectFlow("#github-status", "Connecting…", () => api.github_connect($("#github-token").value || null),
      (r) => "Connected as " + r.user);
    if (r && r.ok) $("#github-token").value = "";
  };
  $("#github-disconnect").onclick = async () => refreshIntegrations(await api.github_disconnect());
  $("#classic-toggle").onchange = async (e) => {
    const r = await api.classic_outlook(e.target.checked);
    $("#classic-status").textContent = r.ok ? (r.accounts ? "Accounts: " + r.accounts.join(", ") : "Disabled") : "Error: " + r.error;
    refreshIntegrations();
  };
  $("#discord-connect").onclick = async () => {
    const r = await connectFlow("#discord-status", "Connecting…", () => api.discord_connect($("#discord-token").value || null),
      (r) => `Connected as ${r.bot}`);
    if (!r || !r.ok) return;
    $("#discord-token").value = "";
    renderDiscordChannels(r.channels, (await api.integrations()).discord.channels);
  };
  $("#discord-disconnect").onclick = async () => refreshIntegrations(await api.discord_disconnect());
  // Notion, Slack, Telegram, Home Assistant: same token flow, one handler
  $$("[data-service]").forEach((card) => {
    const name = card.dataset.service, tok = card.querySelector("[data-token]"), url = card.querySelector("[data-url]");
    const status = `[data-service="${name}"] [data-status]`;
    card.querySelector("[data-connect]").onclick = async () => {
      const r = await connectFlow(status, "Connecting…", () => api.connect_service(name, tok.value || null, url ? url.value : null),
        (r) => "Connected: " + r.who);
      if (r && r.ok) tok.value = "";
    };
    card.querySelector("[data-disconnect]").onclick = async () => refreshIntegrations(await api.disconnect_service(name));
  });
  // Robot vacuum: email, password and country go to Python; the password is never shown again
  $("#vac-connect").onclick = async () => {
    const r = await connectFlow("#vac-status", "Logging in to Ecovacs…", () => api.vacuum_connect($("#vac-user").value, $("#vac-pass").value || null, $("#vac-country").value || "ae"),
      (r) => "Connected: " + r.who);
    if (r && r.ok) { $("#vac-pass").value = ""; refreshIntegrations(); }
  };
  $("#vac-disconnect").onclick = async () => refreshIntegrations(await api.vacuum_disconnect());
  $("#brief-me").onclick = async () => { $("#td-brief").textContent = await api.brief_me(); loadToday(); };
  $("#bg-stop").onclick = async () => { const r = await api.jobs_stop(); toast(r.stopped ? `Stopping ${r.stopped} background task(s).` : "Nothing is running."); loadBg(); };
  $$("[data-quick]").forEach((b) => b.onclick = async () => {
    const q = b.dataset.quick;
    if (q === "ring") toast(await api.phone_ring());
    if (q === "game") { toast(await api.game_mode(!window.gameMode)); refreshIntegrations(); }
    if (q === "check") toast(await api.agent_run_now());
    if (q === "tasks") $('[data-tab="tasks"]').click();
  });
  $("#agent-run").onclick = async () => {
    toast(await api.agent_run_now());
    $("#ag-last").textContent = "checking now…";
    const poll = setInterval(async () => { const s = await api.agent_status(); if (!s.running) { clearInterval(poll); loadAgent(); } }, 3000);
  };
  $("#task-add").onsubmit = async (e) => {
    e.preventDefault();
    const r = await api.add_task($("#task-title").value, $("#task-due").value);
    if (!r.ok) { toast(r.error); return; }
    $("#task-title").value = ""; $("#task-due").value = ""; renderTasks(r.tasks);
  };
  $("#classroom-connect").onclick = () => connectFlow("#classroom-status", "Complete sign-in in your browser with your school account…",
    () => api.classroom_connect(), (r) => `Signed in as ${r.account}: ${r.classes} classes found`);
  $("#classroom-disconnect").onclick = async () => refreshIntegrations(await api.classroom_disconnect());
  $("#phone-ring").onclick = async () => { $("#phone-out").textContent = await api.phone_ring(); };
  $("#phone-notes").onclick = async () => { $("#phone-out").textContent = "Checking…"; $("#phone-out").textContent = await api.phone_notifications(); };
  $("#phone-yt").onclick = async () => { $("#phone-out").textContent = await api.phone_open("youtube"); };
  $("#autostart-toggle").onchange = async (e) => { e.target.checked = await api.set_autostart(e.target.checked); };
  $("#restart-jarvis").onclick = async () => { const r = await api.restart_jarvis(); toast(r.ok ? "Restarting Jarvis… this window will close and reopen in a few seconds." : r.text); };
  $("#quit-jarvis").onclick = async () => { if (confirm("Close Jarvis completely? It will stop listening until you open it again.")) { const r = await api.quit_jarvis(); toast(r.ok ? "Closing Jarvis…" : r.text); } };
  const phoneApp = async (button, working, action) => {
    $("#app-out").textContent = working; button.disabled = true;
    try { $("#app-out").textContent = await action(); }
    finally { button.disabled = false; showPhoneApp((await api.integrations()).phone_app); }
  };
  $("#app-pair").onclick = (e) => phoneApp(e.target, "Pairing… keep the phone plugged in and unlocked.", () => api.phone_pair());
  $("#app-ring").onclick = (e) => phoneApp(e.target, "Ringing…", () => api.phone_test_ring());
  $("#app-unpair").onclick = (e) => { if (confirm("Unpair the phone? It won't be able to reach Jarvis until you pair it again.")) phoneApp(e.target, "Unpairing…", () => api.phone_unpair()); };
  $("#pair-start").onclick = async () => {
    const r = await api.pair_start();
    $("#pair-box").classList.remove("hidden");
    $("#pair-code-show").textContent = r.code;
    $("#pair-qr").innerHTML = r.qr || "";  // SVG made locally by Jarvis from its own address
    $("#pair-info").textContent = r.url ? `On your phone, open ${r.url} and enter the code (or scan the QR code).`
      : "Set up Tailscale first so your phone can reach this laptop. You can still test pairing at http://127.0.0.1:8765/m here.";
    clearTimeout(window.pairTimer);
    window.pairTimer = setTimeout(() => $("#pair-box").classList.add("hidden"), 5 * 60 * 1000);
  };
  const kokoroRefresh = async () => {
    const el = $("#kokoro-status"); if (!el) return;
    const r = await api.kokoro_status();
    el.textContent = r && r.ready ? "Downloaded. Ready to use offline." : "Not downloaded yet.";
    $("#kokoro-download").classList.toggle("hidden", !!(r && r.ready));
  };
  $('[data-set="tts_provider"]').addEventListener("change", kokoroRefresh);
  kokoroRefresh();
  $("#kokoro-download").onclick = async () => {
    $("#kokoro-status").textContent = "Downloading about 115 MB… (this can take a few minutes)"; $("#kokoro-download").disabled = true;
    const r = await api.kokoro_download();
    $("#kokoro-download").disabled = false;
    if (r.ok) { kokoroRefresh(); api.test_voice(); } else $("#kokoro-status").textContent = "Download failed: " + r.error;
  };
  $("#chip-game").onclick = async () => { toast(await api.game_mode(!window.gameMode)); refreshIntegrations(); };
  $("#overlay-toggle").onchange = async (e) => { e.target.checked = await api.set_overlay(e.target.checked); };
  $("#wake-model").onchange = (e) => $("#wake-custom").classList.toggle("hidden", e.target.value !== "custom");
  $("#wake-apply").onclick = async () => {
    const custom = $("#wake-model").value === "custom";
    $("#wake-status").textContent = "Loading…";
    const r = await api.set_wake_model(custom ? $("#wake-path").value : $("#wake-model").value, custom ? $("#wake-label").value : "");
    $("#wake-status").textContent = r.ok ? `Now listening for "${r.phrase}".` : "Error: " + r.error;
    if (r.ok) refreshIntegrations();
  };
  $("#dc-add").onclick = async () => {
    // an empty note box means "keep the note already saved for this nickname" (change notes in the list below)
    const r = await api.discord_save_contact($("#dc-nick").value, $("#dc-name").value, $("#dc-id").value, $("#dc-note").value.trim() || null);
    if (!r.ok) { toast(r.error); return; }
    $("#dc-nick").value = $("#dc-name").value = $("#dc-id").value = $("#dc-note").value = "";
    renderDiscordContacts(r.contacts);
  };
  $("#wa-add").onclick = async () => {
    const r = await api.whatsapp_save_contact($("#wa-name").value, $("#wa-phone").value);
    if (!r.ok) { toast(r.error); return; }
    $("#wa-name").value = ""; $("#wa-phone").value = "";
    renderContacts(r.contacts);
  };
}

// ---- the Discord assistant (JARVIS bot answering friends)
let dcaTimer = null;
function renderDca(st, fill) {
  if (!$("#dca-on")) return;
  if (fill) {
    $("#dca-on").checked = st.enabled; $("#dca-scope").value = st.scope; $("#dca-focus").checked = st.only_focus;
    $("#dca-state").value = st.status || ""; $("#dca-facts").value = st.facts || "";
  }
  if (st.install_link && $("#dca-link").value !== st.install_link) $("#dca-link").value = st.install_link;
  $("#dca-status").textContent = !st.has_token ? "Add your bot token above first."
    : st.enabled ? (st.connected
        ? "On and connected to Discord. " + (st.command_ready ? "The /jarvis command is registered (it can take a few minutes to show up). " : "")
        + "Friends reach it with /jarvis (after adding the app with the link below), or by messaging the JARVIS bot. Messages to your own account are not visible to it."
        : st.error ? "Not connected: " + st.error : "Connecting…")
      : "Off. Tick the box above to turn it on (or start focus mode, which can turn it on for you).";
  const box = $("#dca-pending"); box.innerHTML = "";
  for (const p of st.pending || []) {
    const d = document.createElement("div"); d.className = "group";
    const q = document.createElement("p"); q.textContent = `${p.friend} asked: ${p.question}`; d.appendChild(q);
    const inp = document.createElement("input"); inp.placeholder = "Your answer (or say: tell him …)"; d.appendChild(inp);
    const send = document.createElement("button"); send.className = "small"; send.textContent = "Send answer";
    send.onclick = async () => { const r = await api.dc_assistant_answer(p.id, inp.value); toast(r.message); renderDca(r, false); };
    d.appendChild(send);
    const mine = document.createElement("button"); mine.className = "small ghost"; mine.textContent = "I'll talk to them myself";
    mine.onclick = async () => { const r = await api.dc_assistant_handover(p.friend); toast(r.message); renderDca(r, false); };
    d.appendChild(mine); box.appendChild(d);
  }
}
async function loadDca(fill = true) { try { renderDca(await api.dc_assistant_status(), fill); } catch (e) { /* not available yet */ } }
function setupDca() {
  if (!$("#dca-on")) return;
  $("#dca-on").onchange = async (e) => renderDca(await api.dc_assistant_toggle(e.target.checked), false);
  $("#dca-announce").onclick = async () => {
    if (!confirm("The JARVIS bot will message your saved Discord friends (only the ones whose user ID it knows) that you're studying and how to reach it. Send it?")) return;
    const r = await api.dc_announce_study(); toast(r.message);
  };
  $("#dca-copy").onclick = async () => {
    const link = $("#dca-link").value; if (!link) { toast("Add your bot token first."); return; }
    try { await navigator.clipboard.writeText(link); toast("Link copied. Send it to your friend."); } catch { $("#dca-link").select(); toast("Press Ctrl+C to copy the selected link."); }
  };
  const save = async () => renderDca(await api.dc_assistant_save($("#dca-scope").value, $("#dca-focus").checked, $("#dca-state").value, $("#dca-facts").value), false);
  ["#dca-scope", "#dca-focus", "#dca-state", "#dca-facts"].forEach((s) => $(s).addEventListener("change", save));
  loadDca(true); clearInterval(dcaTimer); dcaTimer = setInterval(() => loadDca(false), 4000);
}

function renderDiscordContacts(book) {
  const ul = $("#dc-contacts"); if (!ul) return; ul.innerHTML = "";
  for (const [nick, c] of Object.entries(book || {})) {
    const li = document.createElement("li"); li.style.display = "block";
    const head = document.createElement("div");
    head.textContent = `${nick} · ${c.name}${c.id ? " · ID " + c.id : " · no user ID yet"}`;
    const edit = document.createElement("button"); edit.className = "small ghost"; edit.textContent = "Edit name / ID";
    edit.onclick = () => {   // put the name and ID back in the boxes at the top; press Add to save (the note is kept)
      $("#dc-nick").value = nick; $("#dc-name").value = c.name || ""; $("#dc-id").value = c.id || ""; $("#dc-note").value = "";
      $("#dc-name").focus();
    };
    const b = document.createElement("button"); b.className = "small ghost"; b.textContent = "Remove";
    b.onclick = async () => renderDiscordContacts(await api.discord_remove_contact(nick));
    head.appendChild(edit); head.appendChild(b);
    // this friend's Discord user ID: paste it here (saved when you click away). Needed for "tell my friends I'm studying".
    const idBox = document.createElement("input"); idBox.value = c.id || ""; idBox.style.width = "100%"; idBox.spellcheck = false;
    idBox.placeholder = `${nick}'s Discord user ID (right-click them in Discord, Copy User ID)`;
    idBox.addEventListener("change", async () => {
      const r = await api.discord_set_id(nick, idBox.value);
      if (r.ok) { head.firstChild.textContent = `${nick} · ${c.name}${idBox.value.trim() ? " · ID saved" : " · no user ID yet"}`; toast(idBox.value.trim() ? "ID saved." : "ID cleared."); }
      else { toast(r.error); }
    });
    // this friend's note: always shown here, and saved by itself when you click away
    const note = document.createElement("input"); note.value = c.note || ""; note.maxLength = 300; note.style.width = "100%"; note.style.marginTop = "4px";
    note.placeholder = `Note about ${nick}, e.g. huge Drake fan, plays Valorant`;
    const state = document.createElement("small"); state.className = "muted"; state.textContent = c.note ? "Note saved." : "No note yet.";
    note.addEventListener("input", () => { state.textContent = "Click away to save…"; });
    note.addEventListener("change", async () => {
      const r = await api.discord_set_note(nick, note.value);
      if (r.ok) { state.textContent = note.value.trim() ? "Note saved." : "Note cleared."; } else { toast(r.error); }
    });
    li.appendChild(head); li.appendChild(idBox); li.appendChild(note); li.appendChild(state); ul.appendChild(li);
  }
}

function renderContacts(book) {
  const ul = $("#wa-contacts"); ul.innerHTML = "";
  for (const [name, phone] of Object.entries(book)) {
    const li = document.createElement("li");
    li.textContent = `${name} · +${phone}`;
    const b = document.createElement("button"); b.className = "small ghost"; b.textContent = "Remove";
    b.onclick = async () => renderContacts(await api.whatsapp_remove_contact(name));
    li.appendChild(b); ul.appendChild(li);
  }
}

async function loadActivity() {
  const list = await api.activity(); $("#activity").innerHTML = "";
  list.forEach((a) => addActivity(a, true));
}

// The core: 3D when the machine can (and low-power mode is off), the 2D orb otherwise.
let coreStarted = false;
function startCore() {
  if (coreStarted || !api) return;  // needs the settings first
  if (!S.ui_low_power) {
    if (!window.startCore3D && !window.core3dFailed) return;  // the 3D module is still loading
    if (window.startCore3D) {
      try {
        if (window.startCore3D($("#core-host"))) { coreStarted = true; $("#orb").classList.add("hidden"); return; }
      } catch (e) { console.warn("3D core unavailable", e); }
    }
  }
  coreStarted = true;  // low-power mode, no WebGL, or the module failed: the 2D orb
  startOrb($("#orb"));
}
window.addEventListener("core3d-ready", startCore);
setTimeout(() => { if (!coreStarted) { window.core3dFailed = true; startCore(); } }, 4000);  // module didn't load: 2D

// Boot sequence: a short "systems coming online" screen while the dashboard loads.
(() => {
  const lines = ["Initialising core", "Loading voice and wake word", "Connecting the team: Scholar, Forge, Herald, Operator, Scout",
    "Checking integrations", "All systems online"];
  let i = 0;
  const tick = setInterval(() => {
    if (i < lines.length) { const d = document.createElement("div"); d.textContent = "› " + lines[i++]; $("#boot-lines").appendChild(d); }
    else { clearInterval(tick); }
  }, 260);
  window.endBoot = () => setTimeout(() => $("#boot").classList.add("done"), Math.max(0, 1500 - performance.now()));
})();

setInterval(() => { $("#clock").textContent = new Date().toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit", hour12: true }); }, 1000);
window.addEventListener("online", () => { $("#chip-net").className = "chip on"; $("#chip-net").textContent = "Online"; });
window.addEventListener("offline", () => { $("#chip-net").className = "chip off"; $("#chip-net").textContent = "Offline"; });

// ------------------------------------------------------------ boot
let booted = false;
window.addEventListener("pywebviewready", async () => {
  // The dashboard is served by the background core; web-bridge.js provides window.jarvisApi. In the desktop
  // window pywebview also announces itself, so only start once and keep using Jarvis's own API.
  if (booted) return;
  booted = true;
  api = window.jarvisApi || window.pywebview.api;
  const init = await api.init();
  S = init.settings;
  const ev = $("#edge-voices");
  (await api.edge_voices()).forEach((v) => { const o = document.createElement("option"); o.value = o.textContent = v; ev.appendChild(o); });
  bindSettings(); wire();
  const addBackup = $("#backup-add");
  if (addBackup) addBackup.onclick = () => { BACKUPS.push({ id: newBackupId(), provider: "openrouter", model: "" }); saveBackups(); };
  setMic(init.mic); setState(init.state);
  $("#chip-net").className = "chip " + (navigator.onLine ? "on" : "off");
  $("#chip-wake").className = "chip " + (wakeListening() ? "on" : "off");
  if (init.ready.stt) $("#st-stt").textContent = `ready (${S.stt_model})`;
  init.history.forEach(addMessage);
  await loadTeam();
  renderChannels();
  startCore();
  window.endBoot();
  setInterval(() => { if (!document.hidden) loadTeam(); }, 15000);
  init.pending.forEach(showApproval);
  renderMemories(init.memories);
  renderContacts(await api.whatsapp_contacts());
  renderDiscordContacts(await api.discord_contacts());
  renderRoutines(await api.routines());
  refreshChips(init.secrets); refreshIntegrations(init.integrations);
  loadToday();
  setInterval(() => { if (!document.hidden && !$("#tab-today").classList.contains("hidden")) loadToday(); }, 60000);
});
