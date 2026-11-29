"""Settings from the environment. The model id lives here, never in code (README, "Settings")."""

from __future__ import annotations

import os


def live_model() -> str:
    """The Gemini Live model Munshi talks with. Required: there is no default."""
    model = os.environ.get("MUNSHI_LIVE_MODEL", "").strip()
    if not model:
        raise RuntimeError(
            "MUNSHI_LIVE_MODEL is not set. Copy .env.example to .env and set it to a Gemini Live "
            "(native audio) model available in your project and region."
        )
    return model


def text_model() -> str:
    """The Gemini text model for the text agents (Agent Runtime, Gemini Enterprise app, the
    evaluation). Required only when they are built: the voice server does not need it."""
    model = os.environ.get("MUNSHI_TEXT_MODEL", "").strip()
    if not model:
        raise RuntimeError("MUNSHI_TEXT_MODEL is not set. See .env.example.")
    return model


def model_location() -> str | None:
    """Optional location for the text agents' model calls, such as "global", when the model is
    not served where the agent runs (Agent Runtime runs in us-central1). Empty means the
    location from the environment (GOOGLE_CLOUD_LOCATION)."""
    return os.environ.get("MUNSHI_MODEL_LOCATION", "").strip() or None


def agent_engine_id() -> str:
    """Optional Agent Runtime (Agent Engine) id: when set, conversations are kept in Agent
    Platform Sessions and remembered in Memory Bank instead of in memory."""
    return os.environ.get("MUNSHI_AGENT_ENGINE_ID", "").strip()


def voice_name() -> str | None:
    """Optional prebuilt voice for Munshi's replies; empty means the model's default."""
    return os.environ.get("MUNSHI_VOICE", "").strip() or None


# The published demo of the working prototype (demo/README.md).
DEMO_VIDEO = "https://youtu.be/aesHbXrYzHI"


def demo_video() -> str:
    """The demo video on the landing page: a YouTube link or id, or an https link to an .mp4 or
    .webm file. Unset means the published demo; set but empty means no demo (munshi/landing.py)."""
    value = os.environ.get("MUNSHI_DEMO_VIDEO")
    return DEMO_VIDEO if value is None else value.strip()


def app_link() -> str:
    """Where the landing page's "Open the app" buttons go: an owner link with its key, so visitors
    land in a working demo shop. Unset means the demo shop, which asks for a key. It is a key, so
    it lives in the deployment's settings only (munshi/landing.py)."""
    return os.environ.get("MUNSHI_APP_LINK", "").strip()


def store_kind() -> str:
    """Where shops are kept: "memory" (default, lost on restart), "file" (JSON files on this
    computer, MUNSHI_DATA_DIR) or "firestore"."""
    return os.environ.get("MUNSHI_STORE", "memory").strip().lower()


def firestore_project() -> str | None:
    """The project that holds the shops' Firestore database (its id, not its number). Empty
    means the project from the environment. Agent Runtime gives its agents the project's number,
    and Firestore finds no database by number, so the text agent's deploy sets this."""
    return os.environ.get("MUNSHI_FIRESTORE_PROJECT", "").strip() or None


def data_dir() -> str:
    return os.environ.get("MUNSHI_DATA_DIR", ".munshi-data").strip() or ".munshi-data"


def sheet_id() -> str:
    """Optional Google Sheet id that mirrors the credit book of shops without their own sheet."""
    return os.environ.get("MUNSHI_SHEET_ID", "").strip()


def context_tokens() -> tuple[int, int]:
    """How much of the call Gemini re-reads on every reply. Once the conversation passes the
    first number of tokens, the oldest turns are dropped down to the second. The khata lives
    in the tools, not in the conversation, so Munshi only needs the last few exchanges.
    Without this, every reply re-reads the whole call, and cost grows with every turn."""
    trigger = int(os.environ.get("MUNSHI_CONTEXT_TRIGGER_TOKENS", "6000"))
    target = int(os.environ.get("MUNSHI_CONTEXT_TARGET_TOKENS", "3500"))
    return trigger, target
