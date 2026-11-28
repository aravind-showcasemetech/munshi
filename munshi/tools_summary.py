"""Summary tools: the day's numbers, read out at night or whenever the owner asks."""

from __future__ import annotations

from google.adk.tools import ToolContext

from .ledger import LedgerError
from .summary import day_summary, summary_day
from .tools import _desk


def get_day_summary(day: str = "", tool_context: ToolContext = None) -> dict:
    """The day's numbers: credit given, money collected, total still owed, who is due or
    overdue, items out of stock, reminders to send and website visits. Speak the few that
    matter, in one or two sentences.

    Args:
        day: Empty or "aaj" for today, "kal" or "yesterday" for yesterday, or YYYY-MM-DD.
    """
    shop = _desk(tool_context).shop
    try:
        day_ = summary_day(day, shop.today())
    except LedgerError as exc:
        return {"status": "error", "message": str(exc)}
    return {"status": "ok", **day_summary(shop, day_)}


SUMMARY_TOOLS = [get_day_summary]
