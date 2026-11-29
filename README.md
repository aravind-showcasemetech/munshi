# Munshi

A voice clerk for India's small shops, built for **Build with Google Gemini** (YourStory, Google
Cloud, Hack2skill), problem statement 2: voice-driven agentic workflow automation.

**Demo video (1:37):** https://youtu.be/aesHbXrYzHI, the working prototype recorded live.
**Live:** https://munshi-328864688222.asia-south1.run.app (Cloud Run, Mumbai).

The owner taps the mic and speaks the way they would to a helper, in Hindi, Telugu or mixed
with English:

> "Ramesh ne 500 ka saaman udhaar liya, Friday tak dega. Paneer khatam, site se hata do."

Munshi turns that into changes, reads them back, and saves them only after the owner says
"haan":

```
Ramesh (kirana wale): ₹500 on credit, due Fri 04 Dec
Reminder for Ramesh (kirana wale) on Fri 04 Dec
Paneer: out of stock on the website
```

## What it does

| Area | What the owner says | What Munshi does |
|---|---|---|
| Credit book (khata) | "Kavita ne 300 liya", "Imran ne 200 diye" | Credit with due dates, part payments ("₹150 still due"), two customers with one name ("Ramesh kirana wale ya driver?"), new customers |
| Reminders | "Ramesh ko Friday yaad dilana" | On the day, a polite message in Hindi, Telugu or English and a WhatsApp link the owner sends with one tap |
| Catalogue and website | "Paneer khatam", "Tomato ab 40 rupaye kilo", "Diwali pe 10% off", "Sunday band" | Stock, prices, new items, offers and closing days, shown on the shop's public page |
| Summary | "Aaj ka hisaab batao" | Collected, given on credit, still owed, overdue, out of stock, reminders, website visits |
| Safety | "nahi, 300", "galti ho gayi" | Corrections replace the staged change; undo reverses the last save |

**Nothing changes without "haan", and that is enforced in code** (`munshi/shop.py`, `Desk`): a
plan proposed in the owner's turn N can be saved only after the owner speaks again. The model
cannot propose and save in the same breath, and a hand-over between agents never counts as the
owner speaking.

## How it is built

```
owner's phone (web app)        Cloud Run: munshi.server                Gemini Enterprise Agent Platform
 tap to talk, 16 kHz PCM  ──►   voice gateway (WebSocket)  ──► ADK Runner.run_live ──► Gemini Live API
 Munshi's voice 24 kHz    ◄──   /shop/<id> website                  └─ voice agent: every tool group
 plan, khata, tabs        ◄──   /api/state, /tasks/daily            Agent Runtime (text): root agent
                                    │                                 + khata, catalogue, reminders,
                                    ▼                                   summary specialists
                          Firestore (shops)  ──►  owner's Google Sheet (khata copy)
```

- **Two shapes of the same agent** (`munshi/agent.py`). Voice is one Gemini Live agent holding
  every specialist's tools, because handing a live call between agents adds a pause at a busy
  counter. Text (Agent Runtime, the Gemini Enterprise app, `adk web`, the evaluation) is a root
  agent that hands each request to one of four specialists. Both share tools and instructions.
- **Tap to talk** with manual activity signals: tap the mic, speak (the words appear in the
  message box as Gemini hears them), then Send. Shop noise between turns never reaches the
  model and silence is never billed. Pressing while Munshi speaks interrupts it.
- **Data**: Firestore keeps each shop; after every confirmed change the khata is rewritten to
  the owner's own Google Sheet in the background. If Firestore refuses a save, the change is
  taken back and the owner is told, never "saved" for something lost.
- **Memory**: with `MUNSHI_AGENT_ENGINE_ID`, conversations use Agent Platform Sessions and
  Memory Bank.

## Demo video

The published demo is https://youtu.be/aesHbXrYzHI, and the landing page plays it.
`demo/README.md` is the plan it was recorded from: the script (what to say, what appears, the
captions), recording on Windows, editing, and the upload. `MUNSHI_DEMO_VIDEO` swaps in another
video, or hides it when set to nothing.

## The jury's three asks

| Ask | Where |
|---|---|
| Unit economics: AI cost per shop against pricing | Every turn is priced from the Live API's token counts (`munshi/costs.py`) and shown on screen; `scripts/unit_economics.py` gives cost per shop a month against the plan price |
| A live noisy counter: latency and interruptions | `scripts/bench_voice.py` plays recorded sentences with real shop noise mixed in at a chosen speech-to-noise ratio, and reports accuracy and reply time (median, 90th percentile); interruption is built into the voice loop |
| Ambiguous names and partial payments | Two Rameshes, a new third Ramesh, part payments, paying more than owed: in the tools, the tests and `eval/cases.json` |

## Run it on your laptop

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env        # fill in GOOGLE_CLOUD_PROJECT, GOOGLE_CLOUD_LOCATION, MUNSHI_LIVE_MODEL
gcloud auth application-default login
uvicorn munshi.server:app --port 8080
```

Open http://localhost:8080 (the landing page), http://localhost:8080/app?shop=demo (the owner
app with the demo shop) and http://localhost:8080/shop/demo (its website). Tap the mic, speak,
then tap Send, or type. Browsers allow the microphone only on
localhost or HTTPS. The demo shop is made up: no real people.

## Deploy to Google Cloud

```bash
PROJECT=my-project REGION=asia-south1 deploy/setup.sh
PROJECT=my-project LIVE_MODEL=<live model id> MODEL_LOCATION=<its region> deploy/cloud-run.sh
PROJECT=my-project deploy/scheduler.sh                 # nightly summary at 21:30 IST
PROJECT=my-project REGION=us-central1 deploy/agent-runtime.sh   # text agent for Gemini Enterprise
```

`agent-runtime.sh` reads the deployed agent's settings from `.env.agent-runtime` (git-ignored;
the script lists what goes in it) and its dependencies from `munshi/requirements.txt`. Install
`requirements-deploy.txt` once on the computer you deploy from: it adds the Agent Platform SDK.
`setup.sh` turns on the APIs, creates Firestore in Mumbai, a service account and two random
secrets (the owner key and the nightly job's token). The owner opens
`<service url>/app?shop=<id>&key=<owner key>`; the landing page is at `<service url>/`.

## Test, evaluate, benchmark

```bash
pytest                                     # 92 tests, no network
python -m scripts.eval_text                # 26 shop sentences through the agents (needs a model)
python -m scripts.bench_voice eval/voice/cases.csv --noise eval/voice/shop-noise.wav --snr 5
python -m scripts.unit_economics --from-bench bench-results.csv --price 299 --free 5
```

Recording the voice test set: `eval/voice/README.md`.

## Unit economics, at list prices

Estimated cost per voice action: about US$0.0055 (₹0.48): 10 s spoken in, 6 s spoken back,
2,000 tokens of instructions and context. Plan: free up to 5 actions a day, ₹299 a month above.

| Voice actions a day | AI cost a month | Shop pays | Margin |
|---|---|---|---|
| 5 | ₹136 | ₹0 | free tier |
| 10 | ₹209 | ₹299 | ₹90 (30%) |
| 20 | ₹354 | ₹299 | ₹-55 (-18%) |

A flat ₹299 covers about 15 actions a day at list prices. The benchmark replaces this estimate
with measured cost; the levers are shorter spoken read-backs (details on screen), a shorter
instruction, and a higher tier or distributor-paid plan for very busy shops.

## Access

- The landing page and each shop's website are public.
- Each shop's owner app opens with **that shop's own key**, from a link made by
  `scripts/shop_key.py`. Only the key's SHA-256 fingerprint is stored; a key opens its own shop
  and no other. Opening the link moves the key into an httpOnly cookie (30 days) and cleans the
  address bar. Making a new link replaces the key, and the old link stops working at once.
- `MUNSHI_OWNER_KEY` is a fallback for shops without their own key; it never opens a shop that
  has one. With no keys at all the app is open, for your laptop only.
- The nightly job has its own token and refuses every call without one.

```bash
python -m scripts.shop_key demo --reset-demo                  # local, with MUNSHI_STORE=file
MUNSHI_STORE=firestore python -m scripts.shop_key sunita-kirana --name "Sunita Kirana" \
  --base-url https://<service url>                              # the deployed app
```

## Settings

Every setting is in `.env.example`. Required: `MUNSHI_LIVE_MODEL` for voice,
`MUNSHI_TEXT_MODEL` for the text agents. Deployed: `MUNSHI_STORE=firestore`,
`MUNSHI_OWNER_KEY`, `MUNSHI_TASK_TOKEN`, and a key per shop. On your laptop, `MUNSHI_STORE=file`
keeps shops in `.munshi-data/` across restarts. Model ids live only in settings, never in code.
`MUNSHI_DEMO_VIDEO` replaces the landing page's demo video (empty hides it). `MUNSHI_APP_LINK`
sends the landing page's "Open the app" buttons to an owner link with its key, so visitors land in
a working demo shop; it is a key, so it goes in the deployment's settings, never in the code.

## Project layout

```
munshi/
  ledger.py, catalogue.py      the shop's data: khata and reminders; items, offers, closed days
  shop.py                      Shop, staged changes (Actions), Desk with the "haan" rule
  state.py, store.py, sheets.py  shops in memory, Firestore, the Google Sheet copy
  tools*.py                    what the agents can call, by specialist
  agent.py                     voice agent, text root agent and four specialists
  server.py, static/           voice gateway, landing page, owner app, design system, APIs
  site.py, reminders.py, summary.py, costs.py, economics.py, bench.py, evaluation.py
  landing.py                   the landing page, with the demo video
scripts/                       unit economics, voice benchmark, text evaluation
eval/                          evaluation cases, voice test set guide
demo/                          how to record, edit and publish the demo video
deploy/                        Google Cloud setup, Cloud Run, Scheduler, Agent Runtime
```

## Privacy and safety

- Munshi stores no audio. Logs carry ids, not what was said.
- Customers are never messaged by Munshi: the owner sends reminders from their own WhatsApp.
- Shop data stays in the shop's Firestore document and the owner's own Google Sheet.
- Everything spoken that reaches the public website is escaped.
- Demo and test data are made up.

## Known limits (next steps)

- One Cloud Run instance: shops are cached in memory between saves. Move the cache out before
  scaling out.
- Owner access is a per-shop key in the owner's link; Firebase phone sign-in per owner is next.
- Names are matched in Latin script; transcripts in Devanagari or Telugu script need
  transliteration first.
- The text agent treats the caller as the shop. Mapping a partner's staff (a distributor or
  bank) to the shops they serve is phase 2.
