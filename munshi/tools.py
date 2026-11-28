"""The khata tools Munshi's agent can call. Every change is staged first and saved only by
confirm_plan, after the owner has said yes (enforced in shop.Desk, not just asked for).

Each tool returns a small dict with a "status" the model reads, and never raises.
"""

from __future__ import annotations

from google.adk.tools import ToolContext

from .dates import parse_due
from .ledger import LedgerError
from .shop import Credit, Desk, NewCustomer, Payment, SetReminder
from .state import desk_for
from .text import normalise


def _desk(tool_context: ToolContext) -> Desk:
    return desk_for(tool_context)


def _rupees(amount: float | int) -> int:
    value = int(round(float(amount)))
    if value <= 0:
        raise LedgerError("The amount must be above zero.")
    return value


def _ambiguous(name: str, options: list[str]) -> dict:
    return {
        "status": "ambiguous",
        "options": options,
        "instruction": f"There is more than one {name}. Ask the owner which one, using these "
        "labels, then call the tool again with `which` set to their answer. If the owner says "
        "it is someone new, call propose_credit with new_customer_label set to how they "
        "describe them.",
    }


def proposed(desk: Desk) -> dict:
    return {
        "status": "proposed",
        "read_back": desk.plan.read_back() if desk.plan else "",
        "instruction": "Read this back to the owner in their language, briefly, and ask if it is "
        "right. Do not call confirm_plan until the owner says yes in a new turn.",
    }


# ---- khata -------------------------------------------------------------------------------------


def find_customer(name: str, which: str = "", tool_context: ToolContext = None) -> dict:
    """Look up a customer in the credit book by the name the owner said.

    Args:
        name: The customer's name as spoken, for example "Ramesh".
        which: Optional words the owner used to say which one, for example "driver".
    """
    ledger = _desk(tool_context).shop.ledger
    matches = ledger.find(name, which)
    if not matches:
        return {"status": "not_found", "name": name}
    if len(matches) > 1:
        return _ambiguous(name, [c.display() for c in matches])
    c = matches[0]
    due = ledger.due_date(c.id)
    return {
        "status": "found",
        "customer": c.display(),
        "owed": ledger.balance(c.id),
        "due": due.isoformat() if due else None,
    }


def propose_credit(
    customer: str,
    amount: int,
    due: str = "",
    which: str = "",
    note: str = "",
    new_customer_label: str = "",
    remind: bool = True,
    tool_context: ToolContext = None,
) -> dict:
    """Stage credit (udhaar) given to a customer. With a due day it also stages a reminder for
    that day, so one call covers both. Nothing is saved until confirm_plan.

    Args:
        customer: The customer's name as spoken.
        amount: Rupees given on credit, a whole number.
        due: When they will pay, as YYYY-MM-DD or the owner's words ("Friday", "kal").
            Empty if not said.
        which: Words that tell two customers with the same name apart, such as "driver".
        note: What they took, if the owner said it, such as "atta, dal".
        new_customer_label: For a new customer whose name is already in the book, how the
            owner tells them apart (ask the owner for it).
        remind: False only if the owner says not to remind the customer.
    """
    desk = _desk(tool_context)
    ledger = desk.shop.ledger
    try:
        rupees = _rupees(amount)
        due_date = parse_due(due, desk.shop.today())
    except LedgerError as exc:
        return {"status": "error", "message": str(exc)}
    remind_on = due_date if remind else None
    label = new_customer_label.strip()
    if label:
        # The owner said this is a different person with the same name: "naya Ramesh, doodh wale".
        same = [c for c in ledger.find(customer) if normalise(c.label) == normalise(label)]
        if same:
            return _stage_credit(desk, same[0].id, rupees, due_date, note, remind_on)
        return _stage_new_customer_credit(desk, customer, label, rupees, due_date, note, remind_on)
    matches = ledger.find(customer, which)
    if len(matches) > 1:
        return _ambiguous(customer, [c.display() for c in matches])
    if matches:
        return _stage_credit(desk, matches[0].id, rupees, due_date, note, remind_on)
    return _stage_new_customer_credit(desk, customer, "", rupees, due_date, note, remind_on)


def _stage_credit(
    desk: Desk, customer_id: str, rupees: int, due_date, note: str, remind_on=None
) -> dict:
    c = desk.shop.ledger.customers[customer_id]
    desk.stage(Credit(c.name, c.label, c.id, rupees, due_date, note.strip()))
    if remind_on:
        desk.stage(SetReminder(c.name, c.label, customer_id=c.id, on=remind_on))
    return proposed(desk)


def _stage_new_customer_credit(
    desk: Desk, name: str, label: str, rupees: int, due_date, note: str, remind_on=None
) -> dict:
    new = NewCustomer(name.strip(), label)
    if not desk.staged(NewCustomer, new.key()):
        desk.stage(new)
    desk.stage(Credit(new.name, label, None, rupees, due_date, note.strip()))
    if remind_on:
        desk.stage(SetReminder(new.name, label, customer_id=None, on=remind_on))
    result = proposed(desk)
    result["new_customer"] = True
    return result


def propose_payment(
    customer: str, amount: int, which: str = "", tool_context: ToolContext = None
) -> dict:
    """Stage money a customer paid back, in full or in part. Nothing is saved until confirm_plan.

    Args:
        customer: The customer's name as spoken.
        amount: Rupees received, a whole number.
        which: Words that tell two customers with the same name apart.
    """
    desk = _desk(tool_context)
    try:
        rupees = _rupees(amount)
    except LedgerError as exc:
        return {"status": "error", "message": str(exc)}
    matches = desk.shop.ledger.find(customer, which)
    if not matches:
        return {
            "status": "not_found",
            "name": customer,
            "instruction": "No such customer owes money. Ask the owner to check the name.",
        }
    if len(matches) > 1:
        return _ambiguous(customer, [c.display() for c in matches])
    c = matches[0]
    owed = desk.staged_balance(c.id)
    if rupees > owed:
        return {
            "status": "more_than_owed",
            "customer": c.display(),
            "owed": owed,
            "instruction": "Tell the owner how much is owed and ask what they meant.",
        }
    desk.stage(Payment(c.name, c.label, c.id, rupees, owed - rupees))
    return proposed(desk)


def get_dues(customer: str = "", which: str = "", tool_context: ToolContext = None) -> dict:
    """Who owes money, or what one customer owes.

    Args:
        customer: Optional name. Empty means everyone who owes money.
        which: Words that tell two customers with the same name apart.
    """
    if customer.strip():
        return find_customer(customer, which, tool_context)
    rows = _desk(tool_context).snapshot()["dues"]
    return {"status": "ok", "total": sum(r["owed"] for r in rows), "dues": rows}


# ---- saving, cancelling, undoing: shared by every specialist ------------------------------------


def confirm_plan(tool_context: ToolContext = None) -> dict:
    """Save the pending changes. Call only after the owner clearly said yes (haan, theek hai,
    avunu, sare, yes) in reply to your read-back."""
    desk = _desk(tool_context)
    if desk.plan is None:
        return {"status": "nothing_pending"}
    if not desk.can_commit():
        return {
            "status": "waiting_for_owner",
            "read_back": desk.plan.read_back(),
            "instruction": "NOTHING WAS SAVED. Do not say it is saved. The owner has not "
            "answered this read-back yet: read it back and ask them to say haan.",
        }
    try:
        saved = desk.commit()
    except LedgerError as exc:
        return {"status": "error", "message": str(exc)}
    return {"status": "saved", "saved": saved}


def cancel_plan(tool_context: ToolContext = None) -> dict:
    """Drop the pending changes, for example when the owner says no or wants to start over."""
    return {"status": "cancelled" if _desk(tool_context).cancel() else "nothing_pending"}


def undo_last(tool_context: ToolContext = None) -> dict:
    """Reverse the last saved change, when the owner says it was a mistake ("galti ho gayi")."""
    try:
        undone = _desk(tool_context).undo()
    except LedgerError as exc:
        return {"status": "error", "message": str(exc)}
    return {"status": "undone", "undone": undone}


KHATA_TOOLS = [find_customer, propose_credit, propose_payment, get_dues]
COMMON_TOOLS = [confirm_plan, cancel_plan, undo_last]
