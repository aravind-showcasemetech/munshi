"""Voice gateway: the phone's hold-to-talk audio in, Munshi's voice out, over one WebSocket.

Browser -> server:  {"type": "start"} on press, raw 16 kHz 16-bit PCM chunks while held,
                    {"type": "end"} on release, or {"type": "text", "text": "..."} typed.
Server -> browser:  raw 24 kHz 16-bit PCM audio, and JSON: transcripts, the pending plan and
                    dues ("state"), "interrupted", reply latency, and token usage per turn.

Run: uvicorn munshi.server:app --port 8080   (README, "Run it")
The package loads .env first (munshi/__init__.py), so settings are in place before the agent.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from pathlib import Path

from fastapi import (
    FastAPI,
    Header,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from google.adk.agents import LiveRequestQueue
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from .access import (
    COOKIE_DAYS,
    cookie_name,
    key_required,
    owner_allowed,
    owner_key,
    task_allowed,
)
from .agent import build_voice_agent
from .config import agent_engine_id, app_link, context_tokens, demo_video, voice_name
from .costs import turn_cost_usd, usd_inr
from .landing import render_landing
from .ledger import LedgerError
from .shop import view
from .site import render_shop_page, valid_shop_id
from .state import REGISTRY
from .summary import day_summary

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"), format="%(levelname)s %(name)s: %(message)s"
)
log = logging.getLogger("munshi")
APP_NAME = "munshi"
STATIC = Path(__file__).parent / "static"
MIC_MIME = "audio/pcm;rate=16000"


def services():
    """Agent Platform Sessions and Memory Bank when MUNSHI_AGENT_ENGINE_ID is set; otherwise
    sessions in memory and no long-term memory (local runs and tests)."""
    engine = agent_engine_id()
    if not engine:
        return InMemorySessionService(), None
    from google.adk.memory import VertexAiMemoryBankService
    from google.adk.sessions import VertexAiSessionService

    project = os.environ.get("GOOGLE_CLOUD_PROJECT")
    location = os.environ.get("GOOGLE_CLOUD_LOCATION")
    return (
        VertexAiSessionService(project=project, location=location, agent_engine_id=engine),
        VertexAiMemoryBankService(project=project, location=location, agent_engine_id=engine),
    )


session_service, memory_service = services()
runner = Runner(
    app_name=APP_NAME,
    agent=build_voice_agent(),
    session_service=session_service,
    memory_service=memory_service,
)
app = FastAPI(title="Munshi")
if not owner_key():
    log.warning(
        "MUNSHI_OWNER_KEY is not set: shops without their own key are open. Local use only."
    )
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", response_class=HTMLResponse)
async def landing() -> HTMLResponse:
    """What Munshi is: the public landing page, with the demo video once there is one."""
    return HTMLResponse(render_landing(demo_video(), app_link()))


@app.get("/app", response_model=None)
async def owner_app(
    request: Request, shop: str = Query("demo"), key: str | None = Query(None)
) -> FileResponse | RedirectResponse:
    """The owner's app. The page is public; its data and voice need the shop's key.

    Opened from the owner's link (`?key=`), a right key is moved into an httpOnly cookie and the
    address bar is cleaned, so the key does not stay in history, screenshots or logs."""
    if key and valid_shop_id(shop):
        s = REGISTRY.find_shop(shop)
        if s is not None and key_required(REGISTRY.sync_key(s)) and owner_allowed(s, key):
            clean = RedirectResponse(url=f"/app?shop={shop}", status_code=303)
            clean.set_cookie(
                cookie_name(shop),
                key,
                max_age=COOKIE_DAYS * 86400,
                httponly=True,
                secure=request.url.scheme == "https",
                samesite="lax",
                path="/",
            )
            return clean
    return FileResponse(STATIC / "app.html")


@app.get("/favicon.ico", include_in_schema=False)
async def favicon() -> FileResponse:
    return FileResponse(STATIC / "favicon.svg", media_type="image/svg+xml")


@app.get("/shop/{shop_id}", response_class=HTMLResponse)
async def shop_page(shop_id: str) -> HTMLResponse:
    """The shop's public website. Anyone may open it; it shows only what the owner published."""
    shop = REGISTRY.find_shop(shop_id) if valid_shop_id(shop_id) else None
    if shop is None:
        raise HTTPException(status_code=404, detail="No such shop")
    REGISTRY.record_visit(shop)
    return HTMLResponse(render_shop_page(shop, shop.today()))


def owner_shop(shop: str, given: str | None):
    """The shop behind an owner request, after checking that shop's key. Shops are created
    with scripts/shop_key.py, never by a request for an unknown id."""
    s = REGISTRY.find_shop(shop) if valid_shop_id(shop) else None
    if s is None:
        raise HTTPException(status_code=404, detail="No such shop")
    if not owner_allowed(REGISTRY.sync_key(s), given):
        raise HTTPException(status_code=403, detail="This shop's access key is needed")
    return s


@app.get("/api/state")
async def state(
    request: Request,
    shop: str = Query("demo"),
    key: str | None = Query(None),
    x_munshi_key: str | None = Header(None),
) -> dict:
    given = key or x_munshi_key or request.cookies.get(cookie_name(shop))
    return view(owner_shop(shop, given))


@app.post("/api/reminders/{reminder_id}/sent")
async def reminder_sent(
    request: Request,
    reminder_id: str,
    shop: str = Query("demo"),
    key: str | None = Query(None),
    x_munshi_key: str | None = Header(None),
) -> dict:
    """The owner tapped "Send on WhatsApp": record it so the reminder leaves today's list."""
    s = owner_shop(shop, key or x_munshi_key or request.cookies.get(cookie_name(shop)))
    try:
        s.ledger.mark_sent(reminder_id, s.today())
    except LedgerError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    REGISTRY.saved(s)
    return view(s)


@app.post("/tasks/daily")
async def daily(x_munshi_task_token: str | None = Header(None)) -> dict:
    """Nightly job (Cloud Scheduler): store each shop's summary for the day, keep 30 days."""
    if not task_allowed(x_munshi_task_token):
        raise HTTPException(status_code=403, detail="Task token needed")
    done = 0
    for shop_id in REGISTRY.shop_ids():
        shop = REGISTRY.shop(shop_id)
        today = shop.today()
        shop.summaries[today.isoformat()] = day_summary(shop, today)
        for old in sorted(shop.summaries)[:-30]:
            del shop.summaries[old]
        REGISTRY.saved(shop)
        done += 1
    return {"shops": done}


@app.get("/healthz")
async def healthz() -> dict:
    return {"ok": True}


NON_SPEECH = re.compile(r"<[^>]*>|\{[^}]*\}")


def clean_transcript(text: str) -> str:
    """Drop the markers the transcription puts in for silence and pauses ("<no speech>",
    "{pause}"), so they never show up as words on the owner's screen."""
    text = NON_SPEECH.sub("", text).strip()
    return text if re.search(r"\w", text) else ""  # "..." alone is not speech


def run_config() -> RunConfig:
    voice = voice_name()
    trigger, target = context_tokens()
    return RunConfig(
        # Keep only the recent part of the call in front of the model: every reply re-reads
        # this context, so an uncapped call gets dearer with every turn (config.context_tokens).
        context_window_compression=types.ContextWindowCompressionConfig(
            trigger_tokens=trigger,
            sliding_window=types.SlidingWindow(target_tokens=target),
        )
        if trigger > 0
        else None,
        streaming_mode=StreamingMode.BIDI,
        response_modalities=[types.Modality.AUDIO],
        # Hold-to-talk: the button marks when the owner speaks, so shop noise between presses
        # never reaches the model, and silence is never billed.
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(disabled=True),
        ),
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)
            )
        )
        if voice
        else None,
    )


def usage_summary(usage) -> dict:
    """Token counts from either usage type: the Live API's UsageMetadata (response_*) or the
    GenerateContentResponseUsageMetadata that ADK hands back on events (candidates_*)."""

    def first(*names):
        for name in names:
            value = getattr(usage, name, None)
            if value is not None:
                return value
        return None

    def by_modality(details) -> dict:
        return {
            str(d.modality.value if d.modality else "unknown").lower(): d.token_count or 0
            for d in details or []
        }

    return {
        "prompt": first("prompt_token_count") or 0,
        "response": first("response_token_count", "candidates_token_count") or 0,
        "thoughts": first("thoughts_token_count") or 0,
        "prompt_by_modality": by_modality(first("prompt_tokens_details")),
        "response_by_modality": by_modality(
            first("response_tokens_details", "candidates_tokens_details")
        ),
    }


@app.websocket("/ws")
async def talk(websocket: WebSocket) -> None:
    shop_id = websocket.query_params.get("shop", "demo")
    given = (
        websocket.query_params.get("key")
        or websocket.headers.get("x-munshi-key")
        or websocket.cookies.get(cookie_name(shop_id))
    )
    shop = REGISTRY.find_shop(shop_id) if valid_shop_id(shop_id) else None
    if shop is None or not owner_allowed(REGISTRY.sync_key(shop), given):
        await websocket.close(code=1008)  # policy violation: unknown shop or wrong key
        return
    await websocket.accept()
    session = await session_service.create_session(app_name=APP_NAME, user_id=shop_id)
    desk = REGISTRY.desk(session.id, shop_id)
    queue = LiveRequestQueue()
    timing = {"released_at": None, "first_audio_sent": True}
    spend = {"usd": 0.0, "turns": 0, "action_usd": 0.0}  # estimated AI cost

    async def send_json(payload: dict) -> None:
        await websocket.send_text(json.dumps(payload, ensure_ascii=False))

    async def upstream() -> None:
        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                return
            if message.get("bytes"):
                queue.send_realtime(types.Blob(mime_type=MIC_MIME, data=message["bytes"]))
                continue
            data = json.loads(message.get("text") or "{}")
            if data.get("type") == "start":
                desk.owner_turn += 1  # the owner spoke: a pending plan may now be confirmed
                spend["action_usd"] = 0.0
                queue.send_activity_start()
            elif data.get("type") == "end":
                queue.send_activity_end()
                timing.update(released_at=time.perf_counter(), first_audio_sent=False)
            elif data.get("type") == "text" and data.get("text", "").strip():
                desk.owner_turn += 1
                spend["action_usd"] = 0.0
                timing.update(released_at=time.perf_counter(), first_audio_sent=False)
                text = types.Content(role="user", parts=[types.Part(text=data["text"])])
                queue.send_content(text)

    async def downstream() -> None:
        await send_json({"type": "state", **desk.snapshot()})
        async for event in runner.run_live(
            user_id=shop_id,
            session_id=session.id,
            live_request_queue=queue,
            run_config=run_config(),
        ):
            if event.interrupted:
                await send_json({"type": "interrupted"})
            for who, said in (
                ("owner", event.input_transcription),
                ("munshi", event.output_transcription),
            ):
                text = clean_transcript(said.text) if said and said.text else ""
                if text or (said and said.finished and said.text):
                    await send_json({"type": who, "text": text, "final": bool(said.finished)})
            for part in event.content.parts if event.content and event.content.parts else []:
                blob = part.inline_data
                if blob and blob.data and (blob.mime_type or "").startswith("audio/pcm"):
                    if not timing["first_audio_sent"] and timing["released_at"] is not None:
                        ms = round((time.perf_counter() - timing["released_at"]) * 1000)
                        timing["first_audio_sent"] = True
                        await send_json({"type": "latency", "ms": ms})
                    await websocket.send_bytes(blob.data)
            if event.get_function_calls():
                names = [c.name for c in event.get_function_calls()]
                await send_json({"type": "tool", "names": names})
            if event.get_function_responses():
                for response in event.get_function_responses():
                    status = (response.response or {}).get("status", "")
                    log.info("tool %s -> %s", response.name, status)  # names and status only
                    await send_json({"type": "result", "name": response.name, "status": status})
                await send_json({"type": "state", **desk.snapshot()})
            if event.usage_metadata:
                try:
                    usage = usage_summary(event.usage_metadata)
                    turn_usd = turn_cost_usd(usage)
                    log.info(
                        "usage prompt=%s response=%s thoughts=%s cost_usd=%.5f",
                        usage["prompt_by_modality"] or usage["prompt"],
                        usage["response_by_modality"] or usage["response"],
                        usage["thoughts"],
                        turn_usd,
                    )
                except Exception:  # cost counting must never end the owner's conversation
                    log.exception("could not read token usage")
                    usage, turn_usd = None, 0.0
            if event.usage_metadata and usage is not None:
                spend["usd"] += turn_usd
                spend["action_usd"] += turn_usd
                spend["turns"] += 1
                await send_json({"type": "usage", **usage})
                await send_json(
                    {
                        "type": "cost",
                        "turn_usd": turn_usd,
                        "session_usd": spend["usd"],
                        "session_inr": spend["usd"] * usd_inr(),
                        "action_inr": spend["action_usd"] * usd_inr(),
                        "owner_turns": desk.owner_turn,
                    }
                )
            if event.turn_complete:
                await send_json({"type": "turn_complete"})

    async def downstream_or_report() -> None:
        try:
            await downstream()
        except Exception:
            # Details go to the server log only; the phone gets a plain message.
            log.exception("live session %s failed", session.id)
            await send_json(
                {"type": "error", "message": "Munshi can't reach the model. Check the server log."}
            )
            raise

    tasks = [asyncio.create_task(upstream()), asyncio.create_task(downstream_or_report())]
    try:
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            if task.exception() and not isinstance(task.exception(), WebSocketDisconnect):
                log.error("session %s ended with an error", session.id, exc_info=task.exception())
    finally:
        queue.close()
        for task in tasks:
            task.cancel()
        REGISTRY.close(session.id)
        if memory_service is not None:  # let Memory Bank learn from this conversation
            try:
                finished = await session_service.get_session(
                    app_name=APP_NAME, user_id=shop_id, session_id=session.id
                )
                if finished is not None:
                    await memory_service.add_session_to_memory(finished)
            except Exception:
                log.exception("could not add session %s to Memory Bank", session.id)
