"""Cost per turn and the unit economics table."""

import pytest

from munshi.costs import LIST_PRICES, prices, turn_cost_usd
from munshi.economics import Plan, monthly, table


def test_one_voice_action_at_list_prices():
    # 10 s in (250 audio tokens), 2,000 text tokens of context, 6 s out (150 audio tokens),
    # 300 thinking tokens: about half a US cent, as the deck estimated.
    usage = {
        "prompt_by_modality": {"audio": 250, "text": 2000},
        "response_by_modality": {"audio": 150},
        "thoughts": 300,
    }
    assert turn_cost_usd(usage, LIST_PRICES) == pytest.approx(0.0054)


def test_unbroken_output_is_priced_as_audio_so_estimates_err_high():
    assert turn_cost_usd({"prompt": 1000, "response": 1000}, LIST_PRICES) == pytest.approx(
        (1000 * 0.75 + 1000 * 12.00) / 1e6
    )


def test_prices_can_be_overridden(monkeypatch):
    monkeypatch.setenv("MUNSHI_PRICE_AUDIO_OUT", "6")
    assert prices()["audio_out"] == 6.0 and prices()["text_in"] == 0.75


def test_free_tier_and_paying_shops():
    plan = Plan(price_inr=299, free_actions_per_day=5)
    light = monthly(5, 0.0055, 0.024, 88, plan)
    busy = monthly(20, 0.0055, 0.024, 88, plan)
    assert light.revenue_inr == 0 and light.margin_pct is None
    assert busy.ai_cost_inr == pytest.approx(30 * (20 * 0.0055 + 0.024) * 88)
    assert busy.revenue_inr == 299 and busy.margin_inr == pytest.approx(299 - busy.ai_cost_inr)
    text = table([light, busy], plan)
    assert "| 20 | ₹354 | ₹299 |" in text and "free tier" in text


def test_usage_is_read_from_both_kinds_of_usage_metadata():
    """ADK hands back GenerateContentResponseUsageMetadata (candidates_*) on live events; the
    Live API itself uses UsageMetadata (response_*). Both must give the same summary."""
    from google.genai import types

    from munshi.server import usage_summary

    audio = types.MediaModality.AUDIO
    text = types.MediaModality.TEXT
    prompt = [
        types.ModalityTokenCount(modality=audio, token_count=250),
        types.ModalityTokenCount(modality=text, token_count=2000),
    ]
    out = [types.ModalityTokenCount(modality=audio, token_count=150)]
    from_adk = types.GenerateContentResponseUsageMetadata(
        prompt_token_count=2250,
        candidates_token_count=150,
        thoughts_token_count=300,
        prompt_tokens_details=prompt,
        candidates_tokens_details=out,
    )
    from_live = types.UsageMetadata(
        prompt_token_count=2250,
        response_token_count=150,
        thoughts_token_count=300,
        prompt_tokens_details=prompt,
        response_tokens_details=out,
    )
    expected = {
        "prompt": 2250,
        "response": 150,
        "thoughts": 300,
        "prompt_by_modality": {"audio": 250, "text": 2000},
        "response_by_modality": {"audio": 150},
    }
    assert usage_summary(from_adk) == expected == usage_summary(from_live)
    assert turn_cost_usd(usage_summary(from_adk), LIST_PRICES) == pytest.approx(0.0054)


def test_calls_keep_only_recent_context_so_cost_does_not_grow_every_turn(monkeypatch):
    from munshi.server import run_config

    cfg = run_config().context_window_compression
    assert cfg.trigger_tokens == 6000 and cfg.sliding_window.target_tokens == 3500
    monkeypatch.setenv("MUNSHI_CONTEXT_TRIGGER_TOKENS", "0")  # can be switched off
    assert run_config().context_window_compression is None
