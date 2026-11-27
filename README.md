# Munshi

A voice clerk for India's small shops, built for **Build with Google Gemini** (YourStory, Google
Cloud, Hack2skill), problem statement 2. The owner holds a button and speaks in Hindi, Telugu or
mixed with English; Munshi plans the change, reads it back, and saves it only after "haan".

**Status (day 2 of 10):** the credit book (khata) and the voice loop. Catalogue and website,
reminders, the nightly summary and deployment come next (see "Plan").

## How it works

```
phone (web page)  --hold-to-talk PCM 16 kHz-->  server.py (FastAPI WebSocket)
                  <--Munshi's voice 24 kHz----   └─ ADK Runner.run_live ── Gemini Live API
                  <--transcripts, plan, dues--        └─ root agent "munshi" + khata tools
```

- `munshi/ledger.py`: the credit book. Customers, credit, part payments, dues, matching two
  customers with one name. Pure Python, fully tested.
- `munshi/shop.py`: the plan waiting for "haan", saving all or nothing, and undo. **The
  confirmation rule is enforced in code:** a plan proposed in the owner's turn N can be saved
  only after the owner speaks again. The model cannot propose and save in the same breath.
- `munshi/tools.py`: what the agent can call: `propose_credit`, `propose_payment`,
  `confirm_plan`, `cancel_plan`, `undo_last`, `find_customer`, `get_dues`.
- `munshi/agent.py`: the root agent and its instructions.
- `munshi/server.py`: the voice gateway. Hold-to-talk uses manual activity signals, so shop
  noise between presses never reaches the model and silence is never billed. Sends reply
  latency (release to first audio) and token usage per turn to the page.
- `munshi/static/`: the phone screen.

The demo shop is made up (two customers called Ramesh, Kavita, Imran). No real people.

## The jury's three asks, and where they are

| Ask | Where |
|---|---|
| Unit economics | Token usage per turn is captured now (`usage` messages); cost per action and per shop is day 8 |
| Noisy counter, latency, interruptions | Hold-to-talk + browser noise suppression; latency shown on screen; pressing the button while Munshi speaks interrupts it |
| Ambiguous names, partial payments | `tests/test_tools.py`: two Rameshes, a new third Ramesh, part payments, corrections |

## Set up

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # then fill in the project, region and model
gcloud auth application-default login
gcloud services enable aiplatform.googleapis.com --project YOUR_PROJECT
```

## Run it

```bash
uvicorn munshi.server:app --port 8080
```

Open http://localhost:8080 on a laptop, or on a phone over HTTPS (browsers allow the microphone
only on localhost or HTTPS). Hold the button (or the space bar), speak, release.

Text-only check of the agent, without the microphone: `adk web` from this folder, then pick
`munshi`. Note that a native-audio Live model may not answer text-only calls; the typed box on
the voice page works with the Live model.

## Test

```bash
pytest
```

## Plan (prototype due 6 Dec)

| Days | Work |
|---|---|
| 27 to 29 Nov | Voice loop, khata agent, confirm and undo, ambiguity and part payments (done in code; needs a live run) |
| 30 Nov to 2 Dec | Catalogue and website agent, reminders (WhatsApp click-to-chat), nightly summary; ledger in Google Sheets; deploy to Cloud Run |
| 3 to 4 Dec | 50+ recorded test sentences with shop noise; latency, accuracy and cost per action |
| 5 to 6 Dec | Demo video in a real shop; submit |
