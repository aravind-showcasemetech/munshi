"""Voice gateway: the phone's hold-to-talk audio in, Munshi's voice out, over one WebSocket.

Browser -> server:  {"type": "start"} on press, raw 16 kHz 16-bit PCM chunks while held,
                    {"type": "end"} on release, or {"type": "text", "text": "..."} typed.
Server -> browser:  raw 24 kHz 16-bit PCM audio, and JSON: transcripts, the pending plan and
                    dues ("state"), "interrupted", reply latency, and token usage per turn.

Run: uvicorn munshi.server:app --port 8080   (README, "Run it")
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from fastapi import (  # noqa: E402
    FastAPI,
    HTTPException,  # noqa: E402
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse, HTMLResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from google.adk.agents import LiveRequestQueue  # noqa: E402
from google.adk.agents.run_config import RunConfig, StreamingMode  # noqa: E402
from google.adk.runners import Runner  # noqa: E402
from google.adk.sessions import InMemorySessionService  # noqa: E402
from google.genai import types  # noqa: E402

from .agent import root_agent  # noqa: E402
from .config import voice_name  # noqa: E402
from .site import render_shop_page, valid_shop_id  # noqa: E402
from .state import REGISTRY  # noqa: E402

log = logging.getLogger("munshi")
APP_NAME = "munshi"
STATIC = Path(__file__).parent / "static"
MIC_MIME = "audio/pcm;rate=16000"

session_service = InMemorySessionService()
runner = Runner(app_name=APP_NAME, agent=root_agent, session_service=session_service)
app = FastAPI(title="Munshi")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/shop/{shop_id}", response_class=HTMLResponse)
async def shop_page(shop_id: str) -> HTMLResponse:
    """The shop's public website. Anyone may open it; it shows only what the owner published."""
    shop = REGISTRY.find_shop(shop_id) if valid_shop_id(shop_id) else None
    if shop is None:
        raise HTTPException(status_code=404, detail="No such shop")
    REGISTRY.record_visit(shop)
    return HTMLResponse(render_shop_page(shop, shop.today()))


@app.get("/healthz")
async def healthz() -> dict:
    return {"ok": True}


def run_config() -> RunConfig:
    voice = voice_name()
    return RunConfig(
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


def usage_summary(usage: types.UsageMetadata) -> dict:
    def by_modality(details: list[types.ModalityTokenCount] | None) -> dict:
        return {
            str(d.modality.value if d.modality else "unknown").lower(): d.token_count or 0
            for d in details or []
        }

    return {
        "prompt": usage.prompt_token_count or 0,
        "response": usage.response_token_count or 0,
        "thoughts": usage.thoughts_token_count or 0,
        "prompt_by_modality": by_modality(usage.prompt_tokens_details),
        "response_by_modality": by_modality(usage.response_tokens_details),
    }


@app.websocket("/ws")
async def talk(websocket: WebSocket) -> None:
    await websocket.accept()
    shop_id = websocket.query_params.get("shop", "demo")
    session = await session_service.create_session(app_name=APP_NAME, user_id=shop_id)
    desk = REGISTRY.desk(session.id, shop_id)
    queue = LiveRequestQueue()
    timing = {"released_at": None, "first_audio_sent": True}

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
                queue.send_activity_start()
            elif data.get("type") == "end":
                queue.send_activity_end()
                timing.update(released_at=time.perf_counter(), first_audio_sent=False)
            elif data.get("type") == "text" and data.get("text", "").strip():
                desk.owner_turn += 1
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
            if event.input_transcription and event.input_transcription.text:
                await send_json(
                    {
                        "type": "owner",
                        "text": event.input_transcription.text,
                        "final": bool(event.input_transcription.finished),
                    }
                )
            if event.output_transcription and event.output_transcription.text:
                await send_json(
                    {
                        "type": "munshi",
                        "text": event.output_transcription.text,
                        "final": bool(event.output_transcription.finished),
                    }
                )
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
                await send_json({"type": "state", **desk.snapshot()})
            if event.usage_metadata:
                await send_json({"type": "usage", **usage_summary(event.usage_metadata)})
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
