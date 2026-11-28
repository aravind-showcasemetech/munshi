"""Matching what the owner said against names in the book or the catalogue."""

from __future__ import annotations

import difflib
import re
import unicodedata
from collections.abc import Callable, Iterable
from typing import TypeVar

T = TypeVar("T")


def normalise(text: str) -> str:
    """Lower-case, strip accents and punctuation, collapse spaces: 'Ramesh-ji ' -> 'ramesh ji'."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^\w\s]", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def match(items: Iterable[T], said: str, name: Callable[[T], str], cutoff: float = 0.8) -> list[T]:
    """Items whose name is what the owner said. Exact (normalised) matches win; otherwise close
    spellings count, so a transcription of 'Rames' or 'Kavitha' still finds the right name."""
    wanted = normalise(said)
    if not wanted:
        return []
    items = list(items)
    exact = [i for i in items if normalise(name(i)) == wanted]
    if exact:
        return exact
    return [
        i
        for i in items
        if difflib.SequenceMatcher(None, normalise(name(i)), wanted).ratio() >= cutoff
    ]
