"""What a conversation costs, from the token counts the Live API reports with each turn.

Prices are Gemini Live API list prices in US$ per million tokens (November 2026, 25 audio
tokens a second). They change: override any of them with MUNSHI_PRICE_AUDIO_IN,
MUNSHI_PRICE_AUDIO_OUT, MUNSHI_PRICE_TEXT_IN or MUNSHI_PRICE_TEXT_OUT, and the rupee rate with
MUNSHI_USD_INR. Check the totals against Cloud Billing after the first real day.
"""

from __future__ import annotations

import os

LIST_PRICES = {"audio_in": 3.00, "audio_out": 12.00, "text_in": 0.75, "text_out": 4.50}
USD_INR = 88.0


def prices() -> dict[str, float]:
    return {
        name: float(os.environ.get(f"MUNSHI_PRICE_{name.upper()}", default))
        for name, default in LIST_PRICES.items()
    }


def usd_inr() -> float:
    return float(os.environ.get("MUNSHI_USD_INR", USD_INR))


def turn_cost_usd(usage: dict, price: dict[str, float] | None = None) -> float:
    """Cost of one turn from a usage summary (server.usage_summary).

    Input tokens by modality: audio at the audio price, everything else at the text price.
    Output tokens by modality the same way; output the API did not break down is priced as
    audio, the dearer of the two, so the estimate errs high. Thinking is priced as text output.
    """
    p = price or prices()
    cost = 0.0
    prompt = usage.get("prompt_by_modality") or {}
    if prompt:
        for modality, tokens in prompt.items():
            cost += tokens * (p["audio_in"] if modality == "audio" else p["text_in"])
    else:
        cost += usage.get("prompt", 0) * p["text_in"]
    response = usage.get("response_by_modality") or {}
    if response:
        for modality, tokens in response.items():
            cost += tokens * (p["audio_out"] if modality == "audio" else p["text_out"])
    else:
        cost += usage.get("response", 0) * p["audio_out"]
    cost += usage.get("thoughts", 0) * p["text_out"]
    return cost / 1_000_000
