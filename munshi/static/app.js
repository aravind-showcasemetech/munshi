// Munshi web client: hold to talk, play Munshi's voice, show the plan and the khata.
"use strict";

const $ = (id) => document.getElementById(id);
const talkBtn = $("talk");
const chat = $("chat");
let ws;
let micCtx, micNode, micStream;
let playCtx, playAt = 0;
const playing = new Set();
let holding = false;
let bubble = { owner: null, munshi: null };
let tokens = { prompt: 0, response: 0 };
let failed = false;

// ---------- connection ----------
function connect() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws?shop=demo`);
  ws.binaryType = "arraybuffer";
  ws.onopen = () => { failed = false; setStatus("Ready", "on"); };
  ws.onclose = () => {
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

// ---------- messages from the server ----------
function handle(m) {
  switch (m.type) {
    case "owner": return say("owner", m.text, m.final);
    case "munshi": return say("munshi", m.text, m.final);
    case "interrupted": stopPlayback(); bubble.munshi = null; return;
    case "turn_complete": bubble = { owner: null, munshi: null }; return;
    case "state": return render(m);
    case "error": failed = true; return setStatus(m.message, "off");
    case "latency": { const b = $("latency"); b.hidden = false; b.textContent = `Reply in ${(m.ms / 1000).toFixed(1)} s`; return; }
    case "usage": {
      tokens.prompt += m.prompt; tokens.response += m.response;
      const b = $("tokens"); b.hidden = false; b.textContent = `${tokens.prompt + tokens.response} tokens`; return;
    }
  }
}
function say(who, text, final) {
  if (!text) return;
  if (!bubble[who]) {
    bubble[who] = document.createElement("li");
    bubble[who].className = who;
    chat.appendChild(bubble[who]);
  }
  bubble[who].textContent = final ? text : bubble[who].textContent + text;
  if (final) bubble[who] = null;
  chat.scrollTop = chat.scrollHeight;
}
function rupees(n) { return "₹" + Number(n).toLocaleString("en-IN"); }
function render(state) {
  const plan = $("plan");
  plan.replaceChildren(...(state.plan.length ? state.plan.map((t) => li(t)) : [li("Nothing waiting", "empty")]));
  const dues = $("dues");
  dues.replaceChildren(...state.dues.map((d) => {
    const row = document.createElement("li");
    const who = document.createElement("span"); who.className = "who"; who.textContent = d.customer;
    if (d.due) { const s = document.createElement("small"); s.textContent = "due " + new Date(d.due + "T00:00").toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" }); who.appendChild(s); }
    const amt = document.createElement("span"); amt.className = "amt"; amt.textContent = rupees(d.owed);
    row.append(who, amt); return row;
  }));
  $("total").textContent = state.dues.length ? rupees(state.dues.reduce((a, d) => a + d.owed, 0)) : "";
}
function li(text, cls) { const e = document.createElement("li"); e.textContent = text; if (cls) e.className = cls; return e; }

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

connect();
