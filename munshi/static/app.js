// Munshi owner app: tap the mic and speak (the words appear in the box as Gemini hears them),
// then Send. Or type. Shows what is waiting for "haan", the khata, items, reminders and today.
"use strict";

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const SHOP = params.get("shop") || "demo";
const KEY = params.get("key") || "";
const chat = $("chat");
const msg = $("msg");
const micBtn = $("mic");
const sendBtn = $("send");

let ws;
let failed = false;
let blocked = false;          // no access key: stop reconnecting
let listening = false;        // the mic is open and audio is going to Gemini
let ownerText = "";           // what Gemini has heard of the owner's current turn
let ownerBubble = null;       // the owner's bubble waiting for Gemini's final words
let munshiBubble = null;
let micCtx, micNode, micStream;
let playCtx, playAt = 0;
const playing = new Set();

function query() {
  const q = new URLSearchParams({ shop: SHOP });
  if (KEY) q.set("key", KEY);
  return q.toString();
}

// ---------- status ----------
const STATUS = { connecting: "chip-warning", ready: "chip-success", listening: "chip-brand", error: "chip-danger" };
function setStatus(kind, text) {
  $("status").className = `chip ${STATUS[kind]}`;
  $("status-text").textContent = text;
}
function needsAccess() {
  blocked = true;
  $("access").hidden = false;
  $("workspace").hidden = true;
  $("site-link").hidden = true;
  setStatus("error", "No access");
}

// ---------- connection ----------
function connect() {
  if (blocked) return;
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws?${query()}`);
  ws.binaryType = "arraybuffer";
  ws.onopen = () => { failed = false; setStatus("ready", "Ready"); refreshUI(); };
  ws.onclose = (e) => {
    if (blocked) return;
    if (e.code === 1008) return needsAccess();
    if (listening) stopListening(false);
    if (!failed) setStatus("connecting", "Reconnecting");
    refreshUI();
    setTimeout(connect, failed ? 8000 : 1500);
  };
  ws.onmessage = (m) => (typeof m.data === "string" ? handle(JSON.parse(m.data)) : play(m.data));
}
const connected = () => ws && ws.readyState === 1;
function send(obj) { if (connected()) ws.send(JSON.stringify(obj)); }

async function refresh() {
  try {
    const res = await fetch(`/api/state?${query()}`);
    if (res.status === 403) return needsAccess();
    if (res.ok) render(await res.json());
  } catch (_) { /* the socket brings the state when it connects */ }
}

// ---------- messages from the server ----------
function handle(m) {
  switch (m.type) {
    case "owner": return ownerWords(m.text, m.final);
    case "munshi": return munshiWords(m.text, m.final);
    case "interrupted": stopPlayback(); munshiBubble = null; return;
    case "turn_complete": munshiBubble = null; return;
    case "state": return render(m);
    case "result": return result(m);
    case "error": failed = true; return setStatus("error", "Munshi can't reach the model");
    case "latency": return pill("latency", `Reply in ${(m.ms / 1000).toFixed(1)} s`);
    case "cost": return pill("cost", `₹${m.action_inr.toFixed(2)} this request · ₹${m.session_inr.toFixed(2)} session`);
  }
}
function pill(id, text) { const p = $(id); p.hidden = false; p.textContent = text; }

function ownerWords(text, final) {
  if (!text && !final) return;
  ownerText = final && text ? text : ownerText + (text || "");
  if (listening) { msg.value = ownerText; autoGrow(); refreshUI(); return; }
  if (ownerBubble) {
    if (ownerText.trim()) ownerBubble.textContent = ownerText;
    if (final) ownerBubble = null;
  }
}
function munshiWords(text, final) {
  if (!text) { if (final) munshiBubble = null; return; }
  if (!munshiBubble) munshiBubble = bubble("munshi", "");
  munshiBubble.textContent = final ? text : munshiBubble.textContent + text;
  if (final) munshiBubble = null;
  scrollChat();
}

function bubble(who, text) {
  const li = el("li", `msg ${who}`, text);
  chat.appendChild(li);
  scrollChat();
  return li;
}
function scrollChat() { chat.scrollTop = chat.scrollHeight; }

// What the tools really did, so the screen tells the truth even if Munshi misspeaks.
const RESULTS = {
  confirm_plan: { saved: ["✓ Saved", "ok"], waiting_for_owner: ["Not saved yet: say haan", "warn"], error: ["Not saved, try again", "warn"] },
  cancel_plan: { cancelled: ["Cancelled", ""] },
  undo_last: { undone: ["↩ Undone", "ok"], error: ["Nothing to undo", "warn"] },
};
function result(m) {
  const r = (RESULTS[m.name] || {})[m.status];
  if (!r) return;
  chat.appendChild(el("li", `note ${r[1]}`, r[0]));
  scrollChat();
}

// ---------- rendering ----------
const rupees = (n) => "₹" + Number(n).toLocaleString("en-IN");
const fmtDay = (iso) => new Date(iso + "T00:00").toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" });
const todayISO = () => { const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 10); };
function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
const initials = (name) => name.replace(/\(.*\)/, "").trim().split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();

function dueChip(iso) {
  if (!iso) return null;
  const t = todayISO();
  if (iso < t) return el("span", "chip chip-danger", `Overdue · ${fmtDay(iso)}`);
  if (iso === t) return el("span", "chip chip-warning", "Due today");
  return el("span", "chip", `Due ${fmtDay(iso)}`);
}
function row(name, chip, amount, cls) {
  const li = el("li", cls || "");
  const who = el("span", "who");
  who.append(el("b", null, name));
  if (chip) who.append(chip);
  li.append(el("span", "avatar", initials(name)), who, el("span", "amt", amount));
  return li;
}
const emptyRow = (text) => el("li", "empty", text);

const ICONS = {
  credit: '<path d="M4 19V5a2 2 0 0 1 2-2h12v18H6a2 2 0 0 1-2-2zM8 7h6"/>',
  pay: '<path d="M3 7h18v10H3zM7 12h.01M17 12h.01M12 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4z"/>',
  reminder: '<path d="M6 8a6 6 0 1 1 12 0c0 7 3 8 3 8H3s3-1 3-8M10 21h4"/>',
  site: '<path d="M3 9l1-5h16l1 5M4 9v11h16V9M9 20v-6h6v6"/>',
  person: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/>',
};
function planIcon(text) {
  if (text.startsWith("Reminder")) return ICONS.reminder;
  if (text.startsWith("New customer")) return ICONS.person;
  if (text.includes(" paid ")) return ICONS.pay;
  if (text.includes("on credit")) return ICONS.credit;
  return ICONS.site;
}

function render(s) {
  $("shop-name").textContent = s.shop.name;
  $("demo").hidden = !s.shop.id.startsWith("demo");
  $("site-link").href = s.site;

  // waiting for yes
  const plan = $("plan");
  plan.replaceChildren(...s.plan.map((t) => {
    const li = el("li");
    li.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">${planIcon(t)}</svg>`;
    li.append(document.createTextNode(t));
    return li;
  }));
  const waiting = s.plan.length > 0;
  $("pending-card").classList.toggle("is-empty", !waiting);
  $("plan-empty").hidden = waiting;
  $("plan-actions").hidden = !waiting;
  const count = $("pending-count");
  count.hidden = !waiting; count.textContent = `${s.plan.length} change${s.plan.length === 1 ? "" : "s"}`;

  // khata
  $("total").textContent = rupees(s.dues.reduce((a, d) => a + d.owed, 0));
  $("dues").replaceChildren(...(s.dues.length ? s.dues.map((d) => row(d.customer, dueChip(d.due), rupees(d.owed))) : [emptyRow("Nobody owes anything")]));

  // items
  $("hours").textContent = s.hours;
  $("offers").replaceChildren(...s.offers.map((o) => el("li", null, o)));
  $("items").replaceChildren(...s.items.map((i) => row(i.name, i.in_stock ? null : el("span", "chip chip-danger", "Out of stock"), i.price, i.in_stock ? "" : "out")));

  // reminders
  const rc = $("rem-count");
  rc.hidden = !s.reminders.length; rc.textContent = s.reminders.length;
  $("reminders").replaceChildren(...(s.reminders.length ? s.reminders.map(reminderCard) : [el("li", "empty", "No reminders to send today")]));

  // today
  const t = s.today;
  const tile = (value, label, wide) => { const d = el("div", "stat-tile" + (wide ? " wide" : "")); d.append(el("b", null, value), el("span", null, label)); return d; };
  $("today").replaceChildren(
    tile(rupees(t.collected), `collected · ${t.payments} payment${t.payments === 1 ? "" : "s"}`),
    tile(rupees(t.credit_given), `given on credit · ${t.credit_entries}`),
    tile(rupees(t.total_owed), `still owed by ${t.customers_owing}`),
    tile(String(t.website_visits), "website visits"),
    tile(t.overdue.length ? t.overdue.map((o) => o.customer).join(", ") : "None", "overdue", true),
    tile(t.out_of_stock.length ? t.out_of_stock.join(", ") : "Nothing", "out of stock", true),
  );
}

function reminderCard(r) {
  const li = el("li", "card");
  const head = el("div", "head"); head.append(el("span", null, r.customer), el("span", "amt", rupees(r.owed)));
  const wa = el("a", "btn btn-success btn-sm", "Send on WhatsApp"); wa.href = r.link; wa.target = "_blank"; wa.rel = "noopener";
  const done = el("button", "btn btn-secondary btn-sm", "Mark sent"); done.type = "button";
  const markSent = async () => {
    const res = await fetch(`/api/reminders/${encodeURIComponent(r.id)}/sent?${query()}`, { method: "POST" });
    if (res.ok) render(await res.json());
  };
  wa.addEventListener("click", () => setTimeout(markSent, 800));
  done.addEventListener("click", markSent);
  const actions = el("div", "actions"); actions.append(wa, done);
  li.append(head, el("p", null, r.text), actions);
  return li;
}

// ---------- tabs (arrow keys move between them) ----------
const tabs = [...document.querySelectorAll('[role="tab"]')];
function selectTab(tab) {
  tabs.forEach((t) => {
    const on = t === tab;
    t.setAttribute("aria-selected", String(on)); t.tabIndex = on ? 0 : -1;
    $(t.getAttribute("aria-controls")).hidden = !on;
  });
}
tabs.forEach((t, i) => {
  t.addEventListener("click", () => selectTab(t));
  t.addEventListener("keydown", (e) => {
    const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (d) { const n = tabs[(i + d + tabs.length) % tabs.length]; selectTab(n); n.focus(); }
  });
});

// ---------- sending ----------
function sendText(text) {
  if (!connected() || !text.trim()) return;
  stopPlayback();
  bubble("owner", text.trim());
  send({ type: "text", text: text.trim() });
}
$("yes").addEventListener("click", () => sendText("haan"));
$("no").addEventListener("click", () => sendText("cancel karo"));
$("hear").addEventListener("click", () => sendText("Aaj ka hisaab batao"));

$("composer").addEventListener("submit", (e) => {
  e.preventDefault();
  if (listening) return stopListening(true);
  const text = msg.value;
  msg.value = ""; autoGrow();
  sendText(text);
  refreshUI();
});
msg.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("composer").requestSubmit(); }
});
msg.addEventListener("input", () => { autoGrow(); refreshUI(); });
function autoGrow() { msg.style.height = "auto"; msg.style.height = Math.min(msg.scrollHeight, 132) + "px"; }

function refreshUI() {
  micBtn.classList.toggle("on", listening);
  micBtn.setAttribute("aria-pressed", String(listening));
  micBtn.setAttribute("aria-label", listening ? "Stop and send" : "Start speaking");
  micBtn.disabled = !connected();
  msg.readOnly = listening;
  $("listening").hidden = !listening;
  msg.placeholder = listening ? "Speak now…" : "Type, or tap the mic";
  sendBtn.disabled = !connected() || (!listening && !msg.value.trim());
  $("hint").textContent = listening ? "Tap Send when you have finished speaking." : "Tap the mic, speak, then tap Send. Or type.";
  if (connected() && !failed) setStatus(listening ? "listening" : "ready", listening ? "Listening" : "Ready");
}

// ---------- microphone: 16 kHz 16-bit PCM while listening, plus a level for the ring ----------
const WORKLET = `
class Pcm16 extends AudioWorkletProcessor {
  constructor() { super(); this.ratio = sampleRate / 16000; this.pos = 0; this.out = []; this.sum = 0; this.n = 0; }
  process(inputs) {
    const ch = inputs[0][0];
    if (!ch) return true;
    for (; this.pos < ch.length; this.pos += this.ratio) {
      const i = Math.floor(this.pos), f = this.pos - i;
      const s = Math.max(-1, Math.min(1, ch[i] + ((ch[i + 1] ?? ch[i]) - ch[i]) * f));
      this.out.push(s * 0x7fff); this.sum += s * s; this.n++;
    }
    this.pos -= ch.length;
    if (this.out.length >= 640) {
      const pcm = Int16Array.from(this.out).buffer;
      this.port.postMessage({ pcm, level: Math.sqrt(this.sum / this.n) }, [pcm]);
      this.out = []; this.sum = 0; this.n = 0;
    }
    return true;
  }
}
registerProcessor("pcm16", Pcm16);`;

async function startMic() {
  if (micCtx) return;
  micStream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
  micCtx = new AudioContext();
  const url = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
  await micCtx.audioWorklet.addModule(url);
  micNode = new AudioWorkletNode(micCtx, "pcm16");
  micNode.port.onmessage = (e) => {
    if (!listening) return;
    if (connected()) ws.send(e.data.pcm);
    micBtn.style.setProperty("--level", Math.min(1, e.data.level * 5).toFixed(2));
  };
  micCtx.createMediaStreamSource(micStream).connect(micNode);
}

async function startListening() {
  if (!connected() || listening) return;
  try { await startMic(); } catch (_) {
    $("hint").textContent = "Allow the microphone to speak, or type your message.";
    return;
  }
  if (micCtx.state === "suspended") await micCtx.resume();
  stopPlayback(); // the owner talking over Munshi interrupts it
  listening = true;
  ownerText = ""; ownerBubble = null;
  msg.value = ""; autoGrow();
  send({ type: "start" });
  refreshUI();
}
function stopListening(sendIt) {
  if (!listening) return;
  listening = false;
  micBtn.style.setProperty("--level", 0);
  if (sendIt) {
    ownerBubble = bubble("owner", msg.value.trim() || "…");
    setTimeout(() => send({ type: "end" }), 150); // let the last audio chunk go first
  }
  msg.value = ""; autoGrow();
  refreshUI();
}
micBtn.addEventListener("click", () => (listening ? stopListening(true) : startListening()));

// ---------- playback: Munshi's 24 kHz voice ----------
function play(buffer) {
  // While the mic is open, Munshi's voice would be heard by it and sent back as if the owner
  // had said it. Drop the audio; the words still show.
  if (listening) return;
  if (!playCtx) playCtx = new AudioContext({ sampleRate: 24000 });
  const pcm = new Int16Array(buffer);
  const audio = playCtx.createBuffer(1, pcm.length, 24000);
  const ch = audio.getChannelData(0);
  for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 0x8000;
  const src = playCtx.createBufferSource();
  src.buffer = audio; src.connect(playCtx.destination);
  playAt = Math.max(playAt, playCtx.currentTime);
  src.start(playAt); playAt += audio.duration;
  playing.add(src); src.onended = () => playing.delete(src);
}
function stopPlayback() {
  for (const s of playing) { try { s.stop(); } catch (_) { /* already stopped */ } }
  playing.clear(); if (playCtx) playAt = playCtx.currentTime;
}

refreshUI();
refresh();
connect();
