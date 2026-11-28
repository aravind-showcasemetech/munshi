"""Helpers for the voice benchmark (scripts/bench_voice.py): audio in, shop noise, scoring."""

from __future__ import annotations

import math
import wave
from array import array

RATE = 16000


class AudioError(ValueError):
    pass


def read_pcm16(path: str) -> array:
    """A 16 kHz, mono, 16-bit WAV as samples. Convert others first, for example:
    ffmpeg -i clip.m4a -ar 16000 -ac 1 -sample_fmt s16 clip.wav"""
    with wave.open(path, "rb") as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (RATE, 1, 2):
            raise AudioError(
                f"{path}: need 16 kHz mono 16-bit WAV, got {w.getframerate()} Hz, "
                f"{w.getnchannels()} channel(s), {8 * w.getsampwidth()}-bit"
            )
        samples = array("h")
        samples.frombytes(w.readframes(w.getnframes()))
        return samples


def rms(samples: array) -> float:
    return math.sqrt(sum(s * s for s in samples) / len(samples)) if samples else 0.0


def mix_noise(speech: array, noise: array, snr_db: float) -> array:
    """Speech with shop noise underneath at the given signal-to-noise ratio (lower is louder
    noise: 20 dB is a quiet shop, 5 dB a busy counter). The noise loops to the speech length."""
    if not noise:
        return array("h", speech)
    gain = rms(speech) / (max(rms(noise), 1e-9) * 10 ** (snr_db / 20))
    out = array("h")
    for k, s in enumerate(speech):
        v = s + gain * noise[k % len(noise)]
        out.append(max(-32768, min(32767, int(round(v)))))
    return out


def chunks(samples: array, ms: int = 40) -> list[bytes]:
    step = RATE * ms // 1000
    return [samples[i : i + step].tobytes() for i in range(0, len(samples), step)]


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    k = (len(ordered) - 1) * p / 100
    lo, hi = math.floor(k), math.ceil(k)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def judge(expect: str, plan: list[str], reply: str) -> bool:
    """`expect` is "; "-separated text that must appear in the plan, or "ASK:a|b" for a
    question back to the owner (nothing staged, and the reply mentions a and b)."""
    if expect.startswith("ASK:"):
        words = [w.strip().lower() for w in expect[4:].split("|") if w.strip()]
        return not plan and all(w in reply.lower() for w in words)
    joined = " ; ".join(plan).lower()
    return all(part.strip().lower() in joined for part in expect.split(";") if part.strip())
