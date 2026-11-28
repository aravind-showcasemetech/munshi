"""Reminder tools: schedule a polite payment reminder, and list who to remind today."""

from __future__ import annotations

from datetime import timedelta

from google.adk.tools import ToolContext

from .dates import parse_due
from .ledger import LedgerError
from .reminders import due_list
from .shop import NewCustomer, SetReminder
from .text import normalise
from .tools import _ambiguous, _desk, proposed


def propose_reminder(
    customer: str, on: str = "", which: str = "", tool_context: ToolContext = None
) -> dict:
    """Stage a payment reminder for a customer. On that day the owner gets a ready WhatsApp
    message to send with one tap. Saved after "haan".

    Args:
        customer: The customer's name as spoken.
        on: The day to remind, as YYYY-MM-DD or the owner's words ("Friday", "kal"). Empty means
            the customer's due date, or tomorrow if there is none.
        which: Words that tell two customers with the same name apart.
    """
    desk = _desk(tool_context)
    ledger = desk.shop.ledger
    try:
        day = parse_due(on, desk.shop.today())
    except LedgerError as exc:
        return {"status": "error", "message": str(exc)}
    matches = ledger.find(customer, which)
    if len(matches) > 1:
        return _ambiguous(customer, [c.display() for c in matches])
    if matches:
        c = matches[0]
        staged_due = next(
            (
                a.due
                for a in (desk.plan.actions if desk.plan else [])
                if getattr(a, "customer_id", None) == c.id and getattr(a, "due", None)
            ),
            None,
        )
        day = day or staged_due or ledger.due_date(c.id)
        name, label, cid = c.name, c.label, c.id
    else:
        new = next(
            (
                a
                for a in (desk.plan.actions if desk.plan else [])
                if isinstance(a, NewCustomer) and normalise(a.name) == normalise(customer)
            ),
            None,
        )
        if new is None:
            return {
                "status": "not_found",
                "name": customer,
                "instruction": "No such customer. Ask the owner to check the name.",
            }
        name, label, cid = new.name, new.label, None
    day = day or desk.shop.today() + timedelta(days=1)
    desk.stage(SetReminder(name, label, customer_id=cid, on=day))
    return proposed(desk)


def reminders_today(tool_context: ToolContext = None) -> dict:
    """Who to remind today: each with what they owe and a ready message. The owner sends them
    from the app; tell them how many there are and the top few names."""
    shop = _desk(tool_context).shop
    rows = due_list(shop.ledger, shop.name, shop.lang, shop.today())
    return {
        "status": "ok",
        "count": len(rows),
        "reminders": [{"customer": r["customer"], "owed": r["owed"]} for r in rows],
    }


REMINDER_TOOLS = [propose_reminder, reminders_today]
