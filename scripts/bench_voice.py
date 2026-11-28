"""Voice benchmark: play recorded owner sentences into a running Munshi, with or without shop
noise, and measure what the jury asked for: reply speed, accuracy and cost per action.

    python -m scripts.bench_voice eval/voice/cases.csv --url ws://localhost:8080/ws
    python -m scripts.bench_voice eval/voice/cases.csv --noise eval/voice/shop-noise.wav --snr 5

cases.csv columns (paths are relative to the CSV):
    file     a 16 kHz mono 16-bit WAV of the owner speaking
    expect   text that must appear in the plan, ";"-separated, or ASK:word|word when Munshi
             should ask a question back instead (for example ASK:kirana|driver)
    then     optional second WAV played next, usually "haan"; the case then also needs the
             plan to be saved

Each case talks to a fresh demo shop. Results go to bench-results.csv (one row per case, with
cost_usd for scripts/unit_economics.py --from-bench) and a summary is printed.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import time
from pathlib import Path

import websockets

from munshi.bench import chunks, judge, mix_noise, percentile, read_pcm16


async def speak(ws, audio, realtime: bool, timeout: float) -> dict:
    """Hold the button, stream one clip, release, and collect Munshi's whole answer."""
    turn = {
        "latency_ms": None,
        "cost_usd": 0.0,
        "owner": "",
        "munshi": "",
        "plan": None,
        "tools": [],
    }
    await ws.send(json.dumps({"type": "start"}))
    for piece in chunks(audio):
        await ws.send(piece)
        if realtime:
            await asyncio.sleep(0.04)
    await ws.send(json.dumps({"type": "end"}))
    released = time.perf_counter()
    deadline = released + timeout
    while time.perf_counter() < deadline:
        try:
            message = await asyncio.wait_for(ws.recv(), deadline - time.perf_counter())
        except TimeoutError:
            break
        if isinstance(message, bytes):
            if turn["latency_ms"] is None:
                turn["latency_ms"] = round((time.perf_counter() - released) * 1000)
            continue
        m = json.loads(message)
        kind = m.get("type")
        if kind == "owner":
            turn["owner"] = m["text"] if m.get("final") else turn["owner"] + m["text"]
        elif kind == "munshi":
            turn["munshi"] = m["text"] if m.get("final") else turn["munshi"] + m["text"]
        elif kind == "state":
            turn["plan"] = m["plan"]
        elif kind == "tool":
            turn["tools"] += m["names"]
        elif kind == "cost":
            turn["cost_usd"] += m["turn_usd"]
        elif kind == "error":
            raise RuntimeError(m["message"])
        elif kind == "turn_complete":
            break
    return turn


async def run_case(n: int, row: dict, base: Path, args, noise) -> dict:
    def load(name: str):
        audio = read_pcm16(str(base / name))
        return mix_noise(audio, noise, args.snr) if noise is not None else audio

    url = f"{args.url}?shop=demo-bench-{n}" + (f"&key={args.key}" if args.key else "")
    async with websockets.connect(url, max_size=None) as ws:
        first = await ws.recv()  # the shop's state before anything is said
        plan_before = json.loads(first).get("plan", [])
        turn = await speak(ws, load(row["file"]), not args.fast, args.timeout)
        plan = turn["plan"] if turn["plan"] is not None else plan_before
        passed = judge(row["expect"], plan, turn["munshi"])
        cost = turn["cost_usd"]
        if passed and row.get("then"):
            confirm = await speak(ws, load(row["then"]), not args.fast, args.timeout)
            cost += confirm["cost_usd"]
            passed = "confirm_plan" in confirm["tools"] and not (confirm["plan"] or [])
    return {
        "file": row["file"],
        "expect": row["expect"],
        "passed": passed,
        "latency_ms": turn["latency_ms"],
        "cost_usd": round(cost, 6),
        "owner_heard": turn["owner"],
        "munshi_said": turn["munshi"],
        "plan": " ; ".join(plan),
    }


async def main_async(args) -> None:
    cases = Path(args.cases)
    with cases.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    noise = read_pcm16(args.noise) if args.noise else None
    results = []
    for n, row in enumerate(rows, 1):
        try:
            result = await run_case(n, row, cases.parent, args, noise)
        except Exception as exc:  # one broken clip should not stop the run
            result = {
                "file": row["file"],
                "expect": row["expect"],
                "passed": False,
                "error": str(exc),
            }
        results.append(result)
        mark = "PASS" if result["passed"] else "FAIL"
        print(
            f"{mark} {row['file']}: {result.get('latency_ms')} ms, "
            f"heard {result.get('owner_heard', result.get('error', ''))!r}"
        )

    with open(args.out, "w", newline="", encoding="utf-8") as f:
        fields = [
            "file",
            "expect",
            "passed",
            "latency_ms",
            "cost_usd",
            "owner_heard",
            "munshi_said",
            "plan",
            "error",
        ]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(results)

    latencies = [r["latency_ms"] for r in results if r.get("latency_ms") is not None]
    costs = [r["cost_usd"] for r in results if r.get("cost_usd")]
    passed = sum(1 for r in results if r["passed"])
    noise_note = f", shop noise at {args.snr} dB SNR" if noise is not None else ", no added noise"
    print(
        f"\n{passed}/{len(results)} right ({100 * passed / max(len(results), 1):.0f}%){noise_note}"
    )
    if latencies:
        print(
            f"Reply in: median {percentile(latencies, 50):.0f} ms, "
            f"90th percentile {percentile(latencies, 90):.0f} ms"
        )
    if costs:
        print(f"Cost per case: US${sum(costs) / len(costs):.4f} on average")
    print(f"Details: {args.out}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("cases", help="cases.csv")
    ap.add_argument("--url", default="ws://localhost:8080/ws")
    ap.add_argument("--key", default="", help="the owner key, if the server has one")
    ap.add_argument("--noise", help="a 16 kHz mono WAV of shop noise to mix in")
    ap.add_argument("--snr", type=float, default=10.0, help="speech-to-noise ratio in dB")
    ap.add_argument("--fast", action="store_true", help="send audio faster than real time")
    ap.add_argument("--timeout", type=float, default=20.0, help="seconds to wait for a reply")
    ap.add_argument("--out", default="bench-results.csv")
    asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    main()
