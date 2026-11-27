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


def voice_name() -> str | None:
    """Optional prebuilt voice for Munshi's replies; empty means the model's default."""
    return os.environ.get("MUNSHI_VOICE", "").strip() or None
