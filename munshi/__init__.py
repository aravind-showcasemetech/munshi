"""Munshi: a voice clerk for small shops (Build with Google Gemini prototype)."""

from dotenv import load_dotenv

load_dotenv()  # settings from .env, before the agent reads them

from . import agent  # noqa: E402, F401  (lets `adk web` / `adk run` find root_agent)
