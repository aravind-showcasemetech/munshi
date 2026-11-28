"""A shop and a desk.

Shop: what belongs to the shop and outlives a conversation (the credit book; later the
catalogue, reminders and visits). One per shop id.

Desk: one conversation with the owner: the plan waiting for "haan", the owner's turns, and undo.
The confirmation rule lives here, in code, not only in the prompt: a plan proposed during the
owner's turn N can be saved only after the owner has spoken again (turn N+1 or later), so the
model cannot propose and save in the same breath.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta

from .catalogue import Catalogue, Item, Offer
from .ledger import Ledger, LedgerError
from .reminders import due_list
from .summary import day_summary
from .text import normalise

Undo = Callable[[], None]


@dataclass
class Shop:
    id: str
    name: str
    ledger: Ledger = field(default_factory=Ledger)
    catalogue: Catalogue = field(default_factory=Catalogue)
    phone: str = ""  # the shop's own WhatsApp number, shown on its website
    lang: str = "hi"  # default language for reminders: "hi", "te" or "en"
    sheet_id: str = ""  # the owner's Google Sheet that mirrors the credit book, if any
    owner_key_hash: str = ""  # fingerprint of the shop's access key (access.py); never the key
    visits: dict[str, int] = field(default_factory=dict)  # website visits per day, "2026-11-28"
    summaries: dict[str, dict] = field(default_factory=dict)  # nightly summaries, last 30 days
    today: Callable[[], date] = field(default=date.today, repr=False, compare=False)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "phone": self.phone,
            "lang": self.lang,
            "sheet_id": self.sheet_id,
            "owner_key_hash": self.owner_key_hash,
            "ledger": self.ledger.to_dict(),
            "catalogue": self.catalogue.to_dict(),
            "visits": dict(self.visits),
            "summaries": dict(self.summaries),
        }

    @classmethod
    def from_dict(cls, data: dict, today: Callable[[], date] = date.today) -> Shop:
        return cls(
            data["id"],
            data.get("name", data["id"]),
            ledger=Ledger.from_dict(data.get("ledger", {})),
            catalogue=Catalogue.from_dict(data.get("catalogue", {})),
            phone=data.get("phone", ""),
            lang=data.get("lang", "hi"),
            sheet_id=data.get("sheet_id", ""),
            owner_key_hash=data.get("owner_key_hash", ""),
            visits={k: int(v) for k, v in data.get("visits", {}).items()},
            summaries=dict(data.get("summaries", {})),
            today=today,
        )


# ---- actions: one staged change each, with how to describe, apply and undo it ----------------


@dataclass
class Action:
    """A change waiting for the owner's "haan". Subclasses say what it is and how to apply it."""

    name: str = ""
    label: str = ""

    def who(self) -> str:
        return f"{self.name} ({self.label})" if self.label else self.name

    def key(self) -> tuple:
        """Two actions with the same key are the same change; the later one replaces the earlier."""
        raise NotImplementedError

    def describe(self) -> str:
        raise NotImplementedError

    def apply(self, shop: Shop, created: dict[str, str]) -> Undo:
        """Make the change. `created` maps new customers' names to their ids within one save."""
        raise NotImplementedError


@dataclass
class NewCustomer(Action):
    def key(self) -> tuple:
        return ("new_customer", normalise(self.who()))

    def describe(self) -> str:
        return f"New customer: {self.who()}"

    def apply(self, shop: Shop, created: dict[str, str]) -> Undo:
        c = shop.ledger.add_customer(self.name, self.label)
        created[normalise(self.who())] = c.id
        return lambda: shop.ledger.remove_customer(c.id)


def _customer_id(action: Action, customer_id: str | None, created: dict[str, str]) -> str:
    cid = customer_id or created.get(normalise(action.who()))
    if cid is None:
        raise LedgerError(f"No customer for {action.who()}.")
    return cid


@dataclass
class Credit(Action):
    customer_id: str | None = None  # None while the customer is new (created in the same save)
    amount: int = 0
    due: date | None = None
    note: str = ""

    def key(self) -> tuple:
        return ("credit", self.customer_id or normalise(self.who()))

    def describe(self) -> str:
        due = f", due {self.due:%a %d %b}" if self.due else ""
        note = f" ({self.note})" if self.note else ""
        return f"{self.who()}: ₹{self.amount} on credit{note}{due}"

    def apply(self, shop: Shop, created: dict[str, str]) -> Undo:
        cid = _customer_id(self, self.customer_id, created)
        e = shop.ledger.add_credit(cid, self.amount, shop.today(), self.due, self.note)
        return lambda: shop.ledger.remove_entry(e.id)


@dataclass
class Payment(Action):
    customer_id: str | None = None
    amount: int = 0
    remaining: int = 0

    def key(self) -> tuple:
        return ("payment", self.customer_id)

    def describe(self) -> str:
        return f"{self.who()} paid ₹{self.amount}, ₹{self.remaining} still due"

    def apply(self, shop: Shop, created: dict[str, str]) -> Undo:
        cid = _customer_id(self, self.customer_id, created)
        e = shop.ledger.add_payment(cid, self.amount, shop.today())
        return lambda: shop.ledger.remove_entry(e.id)


@dataclass
class SetReminder(Action):
    customer_id: str | None = None
    on: date | None = None

    def key(self) -> tuple:
        return ("reminder", self.customer_id or normalise(self.who()))

    def describe(self) -> str:
        return f"Reminder for {self.who()} on {self.on:%a %d %b}"

    def apply(self, shop: Shop, created: dict[str, str]) -> Undo:
        cid = _customer_id(self, self.customer_id, created)
        ledger = shop.ledger
        old = ledger.open_reminder(cid)  # one open reminder per customer: the new date wins
        if old:
            ledger.remove_reminder(old.id)
        new = ledger.add_reminder(cid, self.on)

        def undo() -> None:
            ledger.remove_reminder(new.id)
            if old:
                ledger.reminders.append(old)

        return undo


# ---- catalogue and website actions --------------------------------------------------------------


@dataclass
class NewItem(Action):
    price: int | None = None
    unit: str = ""
    in_stock: bool = True

    def key(self) -> tuple:
        return ("item", normalise(self.name))

    def describe(self) -> str:
        price = f", {Item('', '', self.price, self.unit).price_label()}" if self.price else ""
        stock = "" if self.in_stock else ", out of stock"
        return f"New item: {self.name}{price}{stock}"

    def apply(self, shop: Shop, created: dict[str, str]) -> Undo:
        item = shop.catalogue.add_item(self.name, self.price, self.unit, self.in_stock)
        return lambda: shop.catalogue.remove_item(item.id)


@dataclass
class PriceChange(Action):
    item_id: str = ""
    price: int = 0
    unit: str = ""
    was: str = ""

    def key(self) -> tuple:
        return ("price", self.item_id)

    def describe(self) -> str:
        now = Item("", "", self.price, self.unit).price_label()
        return f"{self.name}: {now}" + (f" (was {self.was})" if self.was else "")

    def apply(self, shop: Shop, created: dict[str, str]) -> Undo:
        item = shop.catalogue.items[self.item_id]
        old = (item.price, item.unit)
        shop.catalogue.set_price(self.item_id, self.price, self.unit)
        return lambda: shop.catalogue.set_price(self.item_id, *old)


@dataclass
class StockChange(Action):
    item_id: str = ""
    in_stock: bool = True

    def key(self) -> tuple:
        return ("stock", self.item_id)

    def describe(self) -> str:
        return f"{self.name}: {'back in stock' if self.in_stock else 'out of stock'} on the website"

    def apply(self, shop: Shop, created: dict[str, str]) -> Undo:
        old = shop.catalogue.items[self.item_id].in_stock
        shop.catalogue.set_stock(self.item_id, self.in_stock)
        return lambda: shop.catalogue.set_stock(self.item_id, old)


@dataclass
class NewOffer(Action):
    until: date | None = None

    def key(self) -> tuple:
        return ("offer", normalise(self.name))

    def describe(self) -> str:
        return f"New offer on the website: {Offer('', self.name, self.until).describe()}"

    def apply(self, shop: Shop, created: dict[str, str]) -> Undo:
        offer = shop.catalogue.add_offer(self.name, self.until)
        return lambda: shop.catalogue.remove_offer(offer.id)


@dataclass
class EndOffer(Action):
    offer_id: str = ""

    def key(self) -> tuple:
        return ("end_offer", self.offer_id)

    def describe(self) -> str:
        return f"End offer: {self.name}"

    def apply(self, shop: Shop, created: dict[str, str]) -> Undo:
        offers = shop.catalogue.offers
        position = next((k for k, o in enumerate(offers) if o.id == self.offer_id), None)
        if position is None:
            raise LedgerError(f"The offer '{self.name}' has already ended.")
        removed = offers.pop(position)
        return lambda: offers.insert(position, removed)


@dataclass
class ClosedDays(Action):
    days: list[int] = field(default_factory=list)

    def key(self) -> tuple:
        return ("closed_days",)

    def describe(self) -> str:
        return Catalogue(closed_days=self.days).closed_label()

    def apply(self, shop: Shop, created: dict[str, str]) -> Undo:
        old = list(shop.catalogue.closed_days)
        shop.catalogue.closed_days = sorted(self.days)
        return lambda: setattr(shop.catalogue, "closed_days", old)


@dataclass
class Plan:
    actions: list[Action]
    owner_turn: int

    def read_back(self) -> str:
        return "; ".join(a.describe() for a in self.actions)


# ---- the desk ----------------------------------------------------------------------------------


@dataclass
class Desk:
    session_id: str
    shop: Shop
    on_change: Callable[[Shop], None] = field(default=lambda shop: None, repr=False)
    owner_turn: int = 0
    last_invocation: str | None = None  # see agent.count_owner_turn
    plan: Plan | None = None
    history: list[list[tuple[str, Undo]]] = field(default_factory=list, repr=False)

    def stage(self, action: Action) -> Plan:
        """Add an action to the pending plan. The same change for the same customer or item
        replaces the earlier one, so "nahi, 300" corrects the amount instead of adding to it."""
        if self.plan is None:
            self.plan = Plan([], self.owner_turn)
        same = [a for a in self.plan.actions if a.key() == action.key()]
        if same and same[0].describe() == action.describe():
            return self.plan  # proposed again unchanged: the owner's answer still counts
        self.plan.actions = [a for a in self.plan.actions if a.key() != action.key()]
        if isinstance(action, NewCustomer):
            self.plan.actions.insert(0, action)
        else:
            self.plan.actions.append(action)
        self.plan.owner_turn = self.owner_turn  # confirmation must come after the latest change
        return self.plan

    def staged(self, kind: type[Action], key: tuple) -> Action | None:
        for a in self.plan.actions if self.plan else []:
            if isinstance(a, kind) and a.key() == key:
                return a
        return None

    def staged_balance(self, customer_id: str) -> int:
        owed = self.shop.ledger.balance(customer_id)
        for a in self.plan.actions if self.plan else []:
            if isinstance(a, Credit) and a.customer_id == customer_id:
                owed += a.amount
            elif isinstance(a, Payment) and a.customer_id == customer_id:
                owed -= a.amount
        return owed

    def cancel(self) -> bool:
        had = self.plan is not None
        self.plan = None
        return had

    def can_commit(self) -> bool:
        return self.plan is not None and self.owner_turn > self.plan.owner_turn

    def commit(self) -> list[str]:
        """Save the pending plan, all or nothing. Raises LedgerError if it cannot."""
        if self.plan is None:
            raise LedgerError("Nothing is waiting to be saved.")
        if not self.can_commit():
            raise LedgerError("The owner has not answered yet.")
        done: list[tuple[str, Undo]] = []
        created: dict[str, str] = {}
        try:
            for a in self.plan.actions:
                done.append((a.describe(), a.apply(self.shop, created)))
        except LedgerError:
            for _, undo in reversed(done):
                undo()
            raise
        try:
            self.on_change(self.shop)
        except Exception as exc:  # could not store it: take the change back, keep the plan
            for _, undo in reversed(done):
                undo()
            raise LedgerError("Could not save right now. Nothing was changed; try again.") from exc
        self.history.append(done)
        self.plan = None
        return [text for text, _ in done]

    def undo(self) -> list[str]:
        """Reverse the last saved plan."""
        if not self.history:
            raise LedgerError("There is nothing to undo.")
        done = self.history.pop()
        for _, undo in reversed(done):
            undo()
        try:
            self.on_change(self.shop)
        except Exception:  # undone here; the stored copy catches up on the next save
            logging.getLogger("munshi.shop").exception("could not store an undo")
        return [text for text, _ in done]

    def snapshot(self) -> dict:
        """What the owner's screen shows."""
        return view(self.shop, self.plan)


def view(shop: Shop, plan: Plan | None = None) -> dict:
    today = shop.today()
    return {
        "shop": {"id": shop.id, "name": shop.name},
        "plan": [a.describe() for a in plan.actions] if plan else [],
        "dues": [
            {"customer": c.display(), "owed": owed, "due": due.isoformat() if due else None}
            for c, owed, due in shop.ledger.dues()
        ],
        "items": [
            {"name": i.name, "price": i.price_label(), "in_stock": i.in_stock}
            for i in sorted(shop.catalogue.items.values(), key=lambda i: i.name.lower())
        ],
        "offers": [o.describe() for o in shop.catalogue.active_offers(today)],
        "hours": shop.catalogue.closed_label(),
        "site": f"/shop/{shop.id}",
        "reminders": due_list(shop.ledger, shop.name, shop.lang, today),
        "visits_today": shop.visits.get(today.isoformat(), 0),
        "today": day_summary(shop, today),
    }


def demo_shop(shop_id: str, today: Callable[[], date] = date.today) -> Shop:
    """A made-up kirana with two customers called Ramesh. No real people."""
    shop = Shop(shop_id, "Sunita Kirana", today=today)
    ledger, t = shop.ledger, today()
    ledger.add_customer("Ramesh", "kirana wale")
    driver = ledger.add_customer("Ramesh", "driver")
    kavita = ledger.add_customer("Kavita")
    imran = ledger.add_customer("Imran")
    ledger.add_credit(driver.id, 350, t - timedelta(days=6), t, "atta, dal")
    ledger.add_credit(kavita.id, 1200, t - timedelta(days=3), t + timedelta(days=4), "ration")
    ledger.add_credit(imran.id, 350, t - timedelta(days=2), t + timedelta(days=1))
    cat = shop.catalogue
    for name, price, unit in [
        ("Atta", 45, "kg"),
        ("Toor dal", 140, "kg"),
        ("Sugar", 44, "kg"),
        ("Paneer", 90, "200g"),
        ("Tomato", 30, "kg"),
        ("Milk", 30, "500ml"),
        ("Eggs", 84, "dozen"),
        ("Bread", 40, "packet"),
    ]:
        cat.add_item(name, price, unit)
    return shop
