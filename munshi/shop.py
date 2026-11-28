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

from .ledger import Ledger, LedgerError
from .text import normalise

Undo = Callable[[], None]


@dataclass
class Shop:
    id: str
    name: str
    ledger: Ledger = field(default_factory=Ledger)
    sheet_id: str = ""  # the owner's Google Sheet that mirrors the credit book, if any
    today: Callable[[], date] = field(default=date.today, repr=False, compare=False)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "sheet_id": self.sheet_id,
            "ledger": self.ledger.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict, today: Callable[[], date] = date.today) -> Shop:
        return cls(
            data["id"],
            data.get("name", data["id"]),
            ledger=Ledger.from_dict(data.get("ledger", {})),
            sheet_id=data.get("sheet_id", ""),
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
    plan: Plan | None = None
    history: list[list[tuple[str, Undo]]] = field(default_factory=list, repr=False)

    def stage(self, action: Action) -> Plan:
        """Add an action to the pending plan. The same change for the same customer or item
        replaces the earlier one, so "nahi, 300" corrects the amount instead of adding to it."""
        if self.plan is None:
            self.plan = Plan([], self.owner_turn)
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
        return {
            "shop": {"id": self.shop.id, "name": self.shop.name},
            "plan": [a.describe() for a in self.plan.actions] if self.plan else [],
            "dues": [
                {"customer": c.display(), "owed": owed, "due": due.isoformat() if due else None}
                for c, owed, due in self.shop.ledger.dues()
            ],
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
    return shop
