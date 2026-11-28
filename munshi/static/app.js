// Munshi web client: hold to talk, play Munshi's voice, show the plan, khata, items,
// reminders and the day's numbers.
"use strict";

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const SHOP = params.get("shop") || "demo";
const KEY = params.get("key") || "";
const talkBtn = $("talk");
const chat = $("chat");
let ws;
let micCtx, micNode, micStream;
let playCtx, playAt = 0;
const playing = new Set();
let holding = false;
let bubble = { owner: null, munshi: null };
let tokens = 0;
let failed = false;

function query(extra = {}) {
  const q = new URLSearchParams({ shop: SHOP, ...extra });
  if (KEY) q.set("key", KEY);
  return q.toString();
}

// ---------- connection ----------
function connect() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws?${query()}`);
  ws.binaryType = "arraybuffer";
  ws.onopen = () => { failed = false; setStatus("Ready", "on"); };
  ws.onclose = (e) => {
    if (e.code === 1008) { failed = true; setStatus("Owner key needed in the link", "off"); return; }
    if (!failed) setStatus("Disconnected, retrying", "off");
    setTimeout(connect, failed ? 8000 : 1500);
  };
  ws.onmessage = (msg) => {
    if (typeof msg.data !== "string") return play(msg.data);
    handle(JSON.parse(msg.data));
  };
}
function setStatus(text, cls) { $("status").textContent = text; $("dot").className = `dot ${cls || ""}`; }
function send(obj) { if (ws && ws.readyState === 1) ws.send(JSON.stringify(obj)); }

async function refresh() {
  try {
    const res = await fetch(`/api/state?${query()}`);
    if (res.ok) render(await res.json());
  } catch (_) { /* the socket will bring the state when it connects */ }
}

// ---------- messages from the server ----------
function handle(m) {
  switch (m.type) {
    case "owner": return say("owner", m.text, m.final);
    case "munshi": return say("munshi", m.text, m.final);
    case "interrupted": stopPlayback(); bubble.munshi = null; return;
    case "turn_complete": bubble = { owner: null, munshi: null }; return;
    case "state": return render(m);
    case "result": return result(m);
    case "error": failed = true; return setStatus(m.message, "off");
    case "latency": { const b = $("latency"); b.hidden = false; b.textContent = `Reply in ${(m.ms / 1000).toFixed(1)} s`; return; }
    case "cost": { const b = $("cost"); b.hidden = false; b.dataset.rupees = "1"; b.textContent = `₹${m.action_inr.toFixed(2)} this request · ₹${m.session_inr.toFixed(2)} session`; return; }
    case "usage": {
      if ($("cost").dataset.rupees) return;
      tokens += m.prompt + m.response;
      const b = $("cost"); b.hidden = false; b.textContent = `${tokens} tokens`; return;
    }
  }
}
// What the tools really did, so the screen tells the truth even if Munshi misspeaks.
const RESULTS = {
  confirm_plan: { saved: "✓ Saved", waiting_for_owner: "Not saved yet: say haan", error: "Not saved: try again", nothing_pending: "Nothing to save" },
  cancel_plan: { cancelled: "Cancelled" },
  undo_last: { undone: "↩ Undone", error: "Nothing to undo" },
};
function result(m) {
  const text = (RESULTS[m.name] || {})[m.status];
  if (!text) return;
  chat.appendChild(el("li", m.status === "saved" || m.status === "undone" ? "note ok" : "note", text));
  chat.scrollTop = chat.scrollHeight;
}

function say(who, text, final) {
  if (!text) { if (final && bubble[who]) bubble[who] = null; return; }
  if (!bubble[who]) {
    bubble[who] = document.createElement("li");
    bubble[who].className = who;
    chat.appendChild(bubble[who]);
  }
  bubble[who].textContent = final ? text : bubble[who].textContent + text;
  if (final) bubble[who] = null;
  chat.scrollTop = chat.scrollHeight;
}

// ---------- rendering ----------
const rupees = (n) => "₹" + Number(n).toLocaleString("en-IN");
const day = (iso) => new Date(iso + "T00:00").toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" });
function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
function row(left, sub, right, cls) {
  const li = el("li", cls);
  const who = el("span", "who", left);
  if (sub) who.appendChild(el("small", null, sub));
  li.append(who, el("span", "amt", right));
  return li;
}

function render(s) {
  $("shop-name").textContent = s.shop.name;
  $("demo").hidden = !s.shop.id.startsWith("demo");
  $("plan").replaceChildren(...(s.plan.length ? s.plan.map((t) => el("li", null, t)) : [el("li", "empty", "Nothing waiting")]));

  $("total").textContent = rupees(s.dues.reduce((a, d) => a + d.owed, 0));
  $("dues").replaceChildren(...(s.dues.length
    ? s.dues.map((d) => row(d.customer, d.due ? "due " + day(d.due) : "", rupees(d.owed)))
    : [el("li", "empty", "Nobody owes anything")]));

  $("hours").textContent = s.hours;
  $("site-link").href = s.site;
  $("offers").replaceChildren(...s.offers.map((o) => el("li", null, o)));
  $("items").replaceChildren(...s.items.map((i) => {
    const r = row(i.name, "", i.price, i.in_stock ? "" : "out");
    if (!i.in_stock) r.querySelector(".who").appendChild(el("span", "stock", "Out of stock"));
    return r;
  }));

  const count = $("rem-count");
  count.hidden = !s.reminders.length; count.textContent = s.reminders.length;
  $("reminders").replaceChildren(...(s.reminders.length ? s.reminders.map(reminder) : [el("li", "empty", "No reminders today")]));

  const t = s.today;
  const stat = (value, label, wide) => { const d = el("div", "stat" + (wide ? " wide" : "")); d.append(el("b", null, value), el("span", null, label)); return d; };
  $("today").replaceChildren(
    stat(rupees(t.collected), `collected (${t.payments})`),
    stat(rupees(t.credit_given), `given on credit (${t.credit_entries})`),
    stat(rupees(t.total_owed), `still owed by ${t.customers_owing}`),
    stat(String(t.website_visits), "website visits"),
    stat(t.overdue.length ? t.overdue.map((o) => o.customer).join(", ") : "None", "overdue", true),
    stat(t.out_of_stock.length ? t.out_of_stock.join(", ") : "Nothing", "out of stock", true),
  );
}

function reminder(r) {
  const li = el("li");
  const head = el("div", "head"); head.append(el("span", null, r.customer), el("span", null, rupees(r.owed)));
  const wa = el("a", "wa", "Send on WhatsApp"); wa.href = r.link; wa.target = "_blank"; wa.rel = "noopener";
  const done = el("button", "ghost", "Mark sent"); done.type = "button";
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

document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => {
  document.querySelectorAll(".tabs button").forEach((x) => x.setAttribute("aria-selected", String(x === b)));
  document.querySelectorAll(".tab").forEach((t) => { t.hidden = t.id !== `tab-${b.dataset.tab}`; });
}));
$("hear").addEventListener("click", () => { stopPlayback(); say("owner", "Aaj ka hisaab batao", true); send({ type: "text", text: "Aaj ka hisaab batao" }); });

// ---------- microphone: 16 kHz 16-bit PCM, only while the button is held ----------
const WORKLET = `
class Pcm16 extends AudioWorkletProcessor {
  constructor() { super(); this.ratio = sampleRate / 16000; this.pos = 0; this.out = []; }
  process(inputs) {
    const ch = inputs[0][0];
    if (!ch) return true;
    for (; this.pos < ch.length; this.pos += this.ratio) {
      const i = Math.floor(this.pos), f = this.pos - i;
      const s = ch[i] + ((ch[i + 1] ?? ch[i]) - ch[i]) * f;
      this.out.push(Math.max(-1, Math.min(1, s)) * 0x7fff);
    }
    this.pos -= ch.length;
    if (this.out.length >= 640) { this.port.postMessage(Int16Array.from(this.out).buffer, []); this.out = []; }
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
  micNode.port.onmessage = (e) => { if (holding && ws.readyState === 1) ws.send(e.data); };
  micCtx.createMediaStreamSource(micStream).connect(micNode);
}

// ---------- playback: Munshi's 24 kHz voice ----------
function play(buffer) {
  // While the owner holds the button the mic is open: playing Munshi now would be heard by
  // the mic and sent back as if the owner had said it. Drop the audio; the words still show.
  if (holding) return;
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

// ---------- hold to talk (touch, mouse or the space bar) ----------
async function press(e) {
  if (e) e.preventDefault();
  if (holding) return;
  try { await startMic(); } catch (_) { $("hint").textContent = "Allow the microphone to talk, or type below."; return; }
  if (micCtx.state === "suspended") await micCtx.resume();
  stopPlayback(); // the owner talking over Munshi interrupts it
  holding = true; talkBtn.classList.add("on"); $("hint").textContent = "Listening… release when done.";
  send({ type: "start" });
}
function release(e) {
  if (e) e.preventDefault();
  if (!holding) return;
  holding = false; talkBtn.classList.remove("on"); $("hint").textContent = "Hold to talk. Release when done.";
  setTimeout(() => send({ type: "end" }), 120); // let the last audio chunk go first
}
talkBtn.addEventListener("pointerdown", press);
["pointerup", "pointercancel", "pointerleave"].forEach((t) => talkBtn.addEventListener(t, release));
document.addEventListener("keydown", (e) => { if (e.code === "Space" && e.target.tagName !== "INPUT" && !e.repeat) press(e); });
document.addEventListener("keyup", (e) => { if (e.code === "Space" && e.target.tagName !== "INPUT") release(e); });

$("typed").addEventListener("submit", (e) => {
  e.preventDefault();
  const text = $("typed-text").value.trim();
  if (!text) return;
  stopPlayback(); say("owner", text, true); send({ type: "text", text }); $("typed-text").value = "";
});

refresh();
connect();
