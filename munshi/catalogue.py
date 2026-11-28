"""What the shop sells: items with prices and stock, offers, and the days it is closed.
Everything here shows on the shop's public website."""

from __future__ import annotations

import itertools
import re
from dataclasses import asdict, dataclass, field
from datetime import date

from .ledger import LedgerError, _known, next_id
from .text import match, normalise

WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

UNITS = {
    "kilo": "kg",
    "kgs": "kg",
    "kilogram": "kg",
    "litre": "L",
    "liter": "L",
    "ltr": "L",
    "pc": "piece",
    "pcs": "piece",
    "packet": "packet",
    "pkt": "packet",
    "dozen": "dozen",
}


def clean_unit(unit: str) -> str:
    unit = normalise(unit)
    return UNITS.get(unit, unit)


@dataclass
class Item:
    id: str
    name: str
    price: int | None = None
    unit: str = ""
    in_stock: bool = True

    def price_label(self) -> str:
        if self.price is None:
            return ""
        return f"₹{self.price}/{self.unit}" if self.unit else f"₹{self.price}"


@dataclass
class Offer:
    id: str
    text: str
    until: date | None = None

    def describe(self) -> str:
        return f"{self.text}, until {self.until:%a %d %b}" if self.until else self.text


@dataclass
class Catalogue:
    items: dict[str, Item] = field(default_factory=dict)
    offers: list[Offer] = field(default_factory=list)
    closed_days: list[int] = field(default_factory=list)  # 0 = Monday
    _ids: itertools.count = field(default_factory=lambda: itertools.count(1), repr=False)

    def _next(self, prefix: str) -> str:
        return f"{prefix}{next(self._ids)}"

    # ---- items ----------------------------------------------------------------------

    def find(self, name: str) -> list[Item]:
        return match(self.items.values(), name, lambda i: i.name)

    def add_item(
        self, name: str, price: int | None = None, unit: str = "", in_stock: bool = True
    ) -> Item:
        name = name.strip()
        if not name:
            raise LedgerError("An item needs a name.")
        if any(normalise(i.name) == normalise(name) for i in self.items.values()):
            raise LedgerError(f"{name} is already in the list.")
        _check_price(price)
        item = Item(self._next("i"), name, price, clean_unit(unit), in_stock)
        self.items[item.id] = item
        return item

    def remove_item(self, item_id: str) -> None:
        self.items.pop(item_id, None)

    def set_price(self, item_id: str, price: int | None, unit: str) -> None:
        _check_price(price)
        item = self.items[item_id]
        item.price, item.unit = price, clean_unit(unit)

    def set_stock(self, item_id: str, in_stock: bool) -> None:
        self.items[item_id].in_stock = in_stock

    # ---- offers and closed days -----------------------------------------------------

    def add_offer(self, text: str, until: date | None = None) -> Offer:
        text = text.strip()
        if not text:
            raise LedgerError("An offer needs some words.")
        offer = Offer(self._next("o"), text, until)
        self.offers.append(offer)
        return offer

    def remove_offer(self, offer_id: str) -> Offer | None:
        for k, o in enumerate(self.offers):
            if o.id == offer_id:
                return self.offers.pop(k)
        return None

    def find_offer(self, said: str) -> list[Offer]:
        return match(self.offers, said, lambda o: o.text, cutoff=0.6) or [
            o for o in self.offers if normalise(said) and normalise(said) in normalise(o.text)
        ]

    def active_offers(self, today: date) -> list[Offer]:
        return [o for o in self.offers if o.until is None or o.until >= today]

    def is_open(self, day: date) -> bool:
        return day.weekday() not in self.closed_days

    def closed_label(self) -> str:
        if not self.closed_days:
            return "Open every day"
        return "Closed on " + " and ".join(WEEKDAY_NAMES[d] for d in sorted(self.closed_days))

    # ---- saving and loading -----------------------------------------------------------

    def to_dict(self) -> dict:
        return {
            "items": [asdict(i) for i in self.items.values()],
            "offers": [
                {**asdict(o), "until": o.until.isoformat() if o.until else None}
                for o in self.offers
            ],
            "closed_days": list(self.closed_days),
        }

    @classmethod
    def from_dict(cls, data: dict) -> Catalogue:
        cat = cls()
        for raw in data.get("items", []):
            item = Item(**_known(Item, raw))
            cat.items[item.id] = item
        for raw in data.get("offers", []):
            offer = Offer(**_known(Offer, raw))
            offer.until = date.fromisoformat(raw["until"]) if raw.get("until") else None
            cat.offers.append(offer)
        cat.closed_days = [int(d) for d in data.get("closed_days", [])]
        cat._ids = itertools.count(next_id([*cat.items, *(o.id for o in cat.offers)]))
        return cat


def _check_price(price: int | None) -> None:
    if price is not None and (not isinstance(price, int) or price <= 0):
        raise LedgerError("A price must be a whole number of rupees above zero.")


EVERY_DAY = re.compile(r"\b(every day|everyday|roz|har din|daily|kabhi band nahi|none|no day)\b")


def parse_closed_days(said: str) -> list[int]:
    """'Sunday band' -> [6]; 'Monday aur Tuesday' -> [0, 1]; 'roz khula' -> []."""
    from .dates import WORD_TO_WEEKDAY  # dates imports ledger; keep this module import-light

    words = normalise(said)
    if EVERY_DAY.search(words):
        return []
    days = sorted({WORD_TO_WEEKDAY[w] for w in words.split() if w in WORD_TO_WEEKDAY})
    if not days:
        raise LedgerError(f"Could not tell which days from '{said}'. Ask the owner.")
    return days
