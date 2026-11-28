"""The day's numbers for the owner: "aaj ka hisaab batao"."""

from __future__ import annotations

from datetime import date, timedelta

from .ledger import LedgerError
from .reminders import due_list
from .text import normalise

YESTERDAY = {"kal", "yesterday", "kal ka", "ninna"}  # for a summary, "kal" means yesterday
TODAY = {"", "aaj", "today", "aaj ka", "eeroju", "ivala"}


def summary_day(said: str, today: date) -> date:
    words = normalise(said)
    if words in TODAY:
        return today
    if words in YESTERDAY:
        return today - timedelta(days=1)
    try:
        return date.fromisoformat(said.strip())
    except ValueError as exc:
        raise LedgerError(f"Which day is '{said}'? Ask the owner.") from exc


def day_summary(shop, day: date) -> dict:
    ledger, cat = shop.ledger, shop.catalogue
    entries = [e for e in ledger.entries if e.day == day]
    credit = [e for e in entries if e.kind == "credit"]
    paid = [e for e in entries if e.kind == "payment"]
    dues = ledger.dues()
    return {
        "day": day.isoformat(),
        "credit_given": sum(e.amount for e in credit),
        "credit_entries": len(credit),
        "collected": sum(e.amount for e in paid),
        "payments": len(paid),
        "total_owed": sum(owed for _, owed, _ in dues),
        "customers_owing": len(dues),
        "due_today": [{"customer": c.display(), "owed": owed} for c, owed, d in dues if d == day],
        "overdue": [
            {"customer": c.display(), "owed": owed, "since": d.isoformat()}
            for c, owed, d in dues
            if d and d < day
        ],
        "out_of_stock": sorted(i.name for i in cat.items.values() if not i.in_stock),
        "reminders_to_send": len(due_list(ledger, shop.name, shop.lang, day)),
        "website_visits": shop.visits.get(day.isoformat(), 0),
    }
