"""The voice benchmark's helpers and the text evaluation's cases and scoring."""

import json
import math
import wave
from array import array
from pathlib import Path

import pytest

from munshi.agent import build_single_agent
from munshi.bench import AudioError, chunks, judge, mix_noise, percentile, read_pcm16, rms
from munshi.evaluation import Observed, check

ROOT = Path(__file__).resolve().parents[1]


def write_wav(path, samples, rate=16000, channels=1):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(array("h", samples).tobytes())


def tone(n=16000, amp=8000, freq=440):
    return [int(amp * math.sin(2 * math.pi * freq * k / 16000)) for k in range(n)]


def test_reads_16k_mono_and_refuses_anything_else(tmp_path):
    good, bad = tmp_path / "good.wav", tmp_path / "bad.wav"
    write_wav(good, tone(1600))
    write_wav(bad, tone(1600), rate=44100)
    assert len(read_pcm16(str(good))) == 1600
    with pytest.raises(AudioError, match="16 kHz mono"):
        read_pcm16(str(bad))


@pytest.mark.parametrize("snr", [20.0, 10.0, 5.0])
def test_noise_is_mixed_at_the_asked_ratio(snr):
    speech = array("h", tone())
    noise = array("h", tone(800, 3000, 97))  # shorter: it loops
    mixed = mix_noise(speech, noise, snr)
    added = array("h", [m - s for m, s in zip(mixed, speech, strict=True)])
    assert 20 * math.log10(rms(speech) / rms(added)) == pytest.approx(snr, abs=0.3)


def test_audio_goes_out_in_40ms_pieces():
    pieces = chunks(array("h", tone(1700)))
    assert [len(p) for p in pieces] == [1280, 1280, 840]


def test_percentiles():
    assert percentile([100, 200, 300, 400], 50) == 250
    assert percentile([], 90) is None


def test_judging_a_voice_case():
    plan = ["Ramesh (kirana wale): ₹500 on credit", "Paneer: out of stock on the website"]
    assert judge("Ramesh (kirana wale): ₹500 on credit; Paneer: out of stock", plan, "")
    assert not judge("Kavita", plan, "")
    assert judge("ASK:kirana|driver", [], "Ramesh kirana wale ya Ramesh driver?")
    assert not judge("ASK:kirana|driver", plan, "Ramesh kirana wale ya driver?")


def test_scoring_a_text_case():
    case = {"plan": ["Kavita: ₹300"], "absent": ["₹500"], "tools": ["propose_credit"]}
    good = Observed(plan=["Kavita: ₹300 on credit"], tools=["propose_credit"])
    assert check(case, good) == []
    bad = Observed(plan=["Kavita: ₹500 on credit"])
    assert len(check(case, bad)) == 3
    assert check({"ask": ["driver"]}, Observed(reply="Kaunsa Ramesh, driver?")) == []
    assert check({"balance": {"Kavita": 1500}}, Observed(balances={"Kavita": 1200}))


def test_every_evaluation_case_is_well_formed():
    cases = json.loads((ROOT / "eval" / "cases.json").read_text(encoding="utf-8"))
    known = {"id", "say", "plan", "absent", "empty", "ask", "saved", "tools", "balance"}
    tools = {t.__name__ for t in build_single_agent("test-text-model").tools}
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)) >= 25
    for case in cases:
        assert set(case) <= known and case["say"], case["id"]
        assert set(case.get("tools", [])) <= tools, case["id"]
        assert len(set(case) - {"id", "say"}) >= 1, case["id"]


def test_benchmark_talks_to_a_server_end_to_end(tmp_path):
    """A stand-in for Munshi's socket: hears one clip, answers with audio and a plan."""
    import asyncio
    from types import SimpleNamespace

    import websockets

    from scripts.bench_voice import run_case

    write_wav(tmp_path / "say.wav", tone(3200))

    async def fake_munshi(ws):
        await ws.send(json.dumps({"type": "state", "plan": []}))
        async for message in ws:
            if isinstance(message, str) and json.loads(message)["type"] == "end":
                await ws.send(
                    json.dumps({"type": "owner", "text": "Imran ne 200 diye", "final": True})
                )
                await ws.send(b"\x00\x00" * 240)  # first audio: latency is measured here
                await ws.send(
                    json.dumps({"type": "state", "plan": ["Imran paid ₹200, ₹150 still due"]})
                )
                await ws.send(json.dumps({"type": "cost", "turn_usd": 0.004}))
                await ws.send(json.dumps({"type": "turn_complete"}))

    async def go():
        async with websockets.serve(fake_munshi, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            args = SimpleNamespace(
                url=f"ws://127.0.0.1:{port}", key="", snr=10.0, fast=True, timeout=5.0
            )
            return await run_case(
                1, {"file": "say.wav", "expect": "Imran paid ₹200"}, tmp_path, args, None
            )

    result = asyncio.run(go())
    assert result["passed"] is True
    assert result["latency_ms"] is not None and result["cost_usd"] == 0.004
    assert result["owner_heard"] == "Imran ne 200 diye"
