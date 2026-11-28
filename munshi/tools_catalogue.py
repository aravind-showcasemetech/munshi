"""Catalogue and website tools: prices, stock, offers, closing days. Everything here shows on
the shop's public page, so every change is staged and saved only after the owner's "haan"."""

from __future__ import annotations

from google.adk.tools import ToolContext

from .catalogue import clean_unit, parse_closed_days
from .dates import parse_due
from .ledger import LedgerError
from .shop import ClosedDays, EndOffer, NewItem, NewOffer, PriceChange, StockChange
from .tools import _desk, _rupees, proposed


def _one_item(desk, item: str) -> tuple[object | None, dict | None]:
    matches = desk.shop.catalogue.find(item)
    if len(matches) > 1:
        return None, {
            "status": "ambiguous",
            "options": [m.name for m in matches],
            "instruction": "Ask the owner which item they mean.",
        }
    return (matches[0] if matches else None), None


def find_item(item: str, tool_context: ToolContext = None) -> dict:
    """Look up an item in the shop's list: its price and whether it is in stock.

    Args:
        item: The item as the owner said it, for example "paneer".
    """
    found, problem = _one_item(_desk(tool_context), item)
    if problem:
        return problem
    if found is None:
        return {"status": "not_found", "item": item}
    return {
        "status": "found",
        "item": found.name,
        "price": found.price_label(),
        "in_stock": found.in_stock,
    }


def list_catalogue(tool_context: ToolContext = None) -> dict:
    """Everything on the shop's website: items with prices and stock, offers, closing days."""
    snap = _desk(tool_context).snapshot()
    return {
        "status": "ok",
        "items": snap["items"],
        "offers": snap["offers"],
        "hours": snap["hours"],
    }


def propose_price(item: str, price: int, unit: str = "", tool_context: ToolContext = None) -> dict:
    """Stage a new price for an item, or add a new item with its price. Saved after "haan".

    Args:
        item: The item, for example "tomato".
        price: Rupees, a whole number.
        unit: What the price is for, as the owner said it: "kg", "kilo", "dozen", "packet",
            "250g". Empty to keep the current unit.
    """
    desk = _desk(tool_context)
    try:
        rupees = _rupees(price)
    except LedgerError as exc:
        return {"status": "error", "message": str(exc)}
    found, problem = _one_item(desk, item)
    if problem:
        return problem
    if found is None:
        desk.stage(NewItem(item.strip(), price=rupees, unit=clean_unit(unit)))
        result = proposed(desk)
        result["new_item"] = True
        return result
    unit = clean_unit(unit) or found.unit
    desk.stage(
        PriceChange(found.name, item_id=found.id, price=rupees, unit=unit, was=found.price_label())
    )
    return proposed(desk)


def propose_stock(item: str, available: bool, tool_context: ToolContext = None) -> dict:
    """Stage an item as out of stock ("paneer khatam") or back in stock ("paneer aa gaya").
    The website shows it right after "haan".

    Args:
        item: The item, for example "paneer".
        available: False when it has run out, True when it is back.
    """
    desk = _desk(tool_context)
    found, problem = _one_item(desk, item)
    if problem:
        return problem
    if found is None:
        return {
            "status": "not_found",
            "item": item,
            "instruction": "This item is not on the shop's list. Ask the owner if they want "
            "to add it, and its price; then use propose_price.",
        }
    desk.stage(StockChange(found.name, item_id=found.id, in_stock=bool(available)))
    return proposed(desk)


def propose_offer(offer: str, until: str = "", tool_context: ToolContext = None) -> dict:
    """Stage an offer for the shop's website, in the owner's own words ("Diwali pe 10% off").

    Args:
        offer: The offer as the owner said it, short.
        until: Last day of the offer, as YYYY-MM-DD or the owner's words. Empty if not said.
    """
    desk = _desk(tool_context)
    try:
        last_day = parse_due(until, desk.shop.today())
    except LedgerError as exc:
        return {"status": "error", "message": str(exc)}
    if not offer.strip():
        return {"status": "error", "message": "What is the offer? Ask the owner."}
    desk.stage(NewOffer(offer.strip(), until=last_day))
    return proposed(desk)


def propose_end_offer(offer: str, tool_context: ToolContext = None) -> dict:
    """Stage taking an offer off the website ("Diwali offer hata do").

    Args:
        offer: Words from the offer the owner wants to end.
    """
    desk = _desk(tool_context)
    matches = desk.shop.catalogue.find_offer(offer)
    if not matches:
        return {"status": "not_found", "offers": [o.text for o in desk.shop.catalogue.offers]}
    if len(matches) > 1:
        return {
            "status": "ambiguous",
            "options": [o.text for o in matches],
            "instruction": "Ask the owner which offer to end.",
        }
    desk.stage(EndOffer(matches[0].text, offer_id=matches[0].id))
    return proposed(desk)


def propose_closed_days(days: str, tool_context: ToolContext = None) -> dict:
    """Stage the days the shop is closed ("Sunday band"), or open every day ("roz khula").

    Args:
        days: The owner's words for the closed days, or "every day" to be open daily.
    """
    desk = _desk(tool_context)
    try:
        closed = parse_closed_days(days)
    except LedgerError as exc:
        return {"status": "error", "message": str(exc)}
    desk.stage(ClosedDays(days=closed))
    return proposed(desk)


CATALOGUE_TOOLS = [
    find_item,
    list_catalogue,
    propose_price,
    propose_stock,
    propose_offer,
    propose_end_offer,
    propose_closed_days,
]
