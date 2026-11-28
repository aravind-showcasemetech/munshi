"""Turn a spoken due date ("Friday tak", "kal", "parso", "shukravar") into a date."""

from __future__ import annotations

import re
from datetime import date, timedelta

from .ledger import LedgerError
from .text import normalise

# English, Hindi and Telugu weekday names as they come out of speech-to-text in Latin script.
WEEKDAYS = {
    0: ["monday", "mon", "somvar", "somwar", "somavaram"],
    1: ["tuesday", "tue", "tues", "mangalvar", "mangalwar", "mangalavaram"],
    2: ["wednesday", "wed", "budhvar", "budhwar", "budhavaram"],
    3: ["thursday", "thu", "thurs", "guruvar", "guruwar", "brihaspativar", "guruvaram"],
    4: ["friday", "fri", "shukravar", "shukrawar", "sukravaram", "shukravaram"],
    5: ["saturday", "sat", "shanivar", "shaniwar", "shanivaram"],
    6: ["sunday", "sun", "ravivar", "raviwar", "itvaar", "itwar", "aadivaram", "adivaram"],
}
WORD_TO_WEEKDAY = {word: day for day, words in WEEKDAYS.items() for word in words}

# "kal" means tomorrow when it is a due date. "repu"/"ellundi" are Telugu.
RELATIVE = {
    "today": 0,
    "aaj": 0,
    "eeroju": 0,
    "ivala": 0,
    "tomorrow": 1,
    "kal": 1,
    "repu": 1,
    "parso": 2,
    "ellundi": 2,
    "next week": 7,
    "agle hafte": 7,
    "agle week": 7,
    "vachhe vaaram": 7,
}


def parse_due(text: str, today: date) -> date | None:
    """Return the due date, None when nothing was said, or raise LedgerError when unclear.

    A weekday means its next occurrence after today: on a Friday, "Friday" is next Friday.
    """
    words = normalise(text)
    if not words:
        return None
    iso = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", text)
    if iso:
        try:
            return date.fromisoformat(iso.group(0))
        except ValueError as exc:
            raise LedgerError(f"Not a real date: {iso.group(0)}") from exc
    for phrase, days in sorted(RELATIVE.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{re.escape(phrase)}\b", words):
            return today + timedelta(days=days)
    for word in words.split():
        if word in WORD_TO_WEEKDAY:
            ahead = (WORD_TO_WEEKDAY[word] - today.weekday()) % 7 or 7
            return today + timedelta(days=ahead)
    raise LedgerError(f"Could not understand the due date '{text}'. Ask the owner for the day.")
