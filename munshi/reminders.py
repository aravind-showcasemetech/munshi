"""Polite payment reminders the owner sends from their own WhatsApp, one tap each.

Munshi never messages customers itself: it drafts the text and builds a WhatsApp click-to-chat
link; the owner taps it and presses send. No WhatsApp API, no customer data leaves the shop.
"""

from __future__ import annotations

from datetime import date

from .ledger import Customer, Ledger
from .site import whatsapp_link

TEMPLATES = {
    "hi": (
        "Namaste {name} ji, {shop} se yaad dilana tha: ₹{owed} baaki hai{due}. Dhanyavaad!",
        ", {due:%d %b} tak",
    ),
    "te": (
        "Namaskaram {name} garu, {shop} nundi gurthu chesthunnam: ₹{owed} baaki undi{due}. "
        "Dhanyavaadalu!",
        ", {due:%d %b} lopu",
    ),
    "en": (
        "Hello {name}, a reminder from {shop}: ₹{owed} is due{due}. Thank you!",
        " by {due:%d %b}",
    ),
}


def draft(customer: Customer, owed: int, due: date | None, shop_name: str, lang: str) -> str:
    text, due_part = TEMPLATES.get(customer.lang or lang, TEMPLATES["hi"])
    return text.format(
        name=customer.name, shop=shop_name, owed=owed, due=due_part.format(due=due) if due else ""
    )


def due_list(ledger: Ledger, shop_name: str, lang: str, today: date) -> list[dict]:
    """Reminders to send today, each with its message and WhatsApp link."""
    rows = []
    for r in ledger.due_reminders(today):
        c = ledger.customers[r.customer_id]
        owed, due = ledger.balance(c.id), ledger.due_date(c.id)
        text = draft(c, owed, due, shop_name, lang)
        rows.append(
            {
                "id": r.id,
                "customer": c.display(),
                "owed": owed,
                "on": r.on.isoformat(),
                "text": text,
                "link": whatsapp_link(c.phone, text),
            }
        )
    return rows
