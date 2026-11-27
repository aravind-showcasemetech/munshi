"""One shop's live state: the credit book, the plan waiting for a "haan", and undo history.

The confirmation rule lives here, in code, not only in the prompt: a plan proposed during
the owner's turn N can be saved only after the owner has spoken again (turn N+1 or later).
The model cannot save a change in the same breath it proposed it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta

from .ledger import Ledger, LedgerError, normalise


@dataclass
class Action:
    kind: str  # "new_customer", "credit" or "payment"
    name: str
    label: str = ""
    customer_id: str | None = None  # None while the customer is new (created on save)
    amount: int = 0
    due: date | None = None
    note: str = ""
    remaining: int | None = None  # for payments: still owed afterwards

    def who(self) -> str:
        return f"{self.name} ({self.label})" if self.label else self.name

    def key(self) -> tuple[str, str]:
        return (self.kind, self.customer_id or normalise(self.who()))

    def describe(self) -> str:
        if self.kind == "new_customer":
            return f"New customer: {self.who()}"
        if self.kind == "credit":
            due = f", due {self.due:%a %d %b}" if self.due else ""
            note = f" ({self.note})" if self.note else ""
            return f"{self.who()}: ₹{self.amount} on credit{note}{due}"
        return f"{self.who()} paid ₹{self.amount}, ₹{self.remaining} still due"


@dataclass
class Plan:
    actions: list[Action]
    owner_turn: int

    def read_back(self) -> str:
        return "; ".join(a.describe() for a in self.actions)


@dataclass
class ShopSession:
    shop_id: str
    ledger: Ledger
    today: Callable[[], date] = date.today
    owner_turn: int = 0
    plan: Plan | None = None
    history: list[list[tuple[str, str, str]]] = field(default_factory=list)  # (kind, id, text)

    # ---- staging ------------------------------------------------------------------

    def stage(self, action: Action) -> Plan:
        """Add an action to the pending plan. The same kind for the same customer replaces
        the earlier one, so "nahi, 300" corrects the amount instead of adding a second entry."""
        if self.plan is None:
            self.plan = Plan([], self.owner_turn)
        self.plan.actions = [a for a in self.plan.actions if a.key() != action.key()]
        if action.kind == "new_customer":
            self.plan.actions.insert(0, action)
        else:
            self.plan.actions.append(action)
        self.plan.owner_turn = self.owner_turn  # confirmation must come after the latest change
        return self.plan

    def staged_new_customer(self, name: str) -> Action | None:
        if not self.plan:
            return None
        for a in self.plan.actions:
            if a.kind == "new_customer" and normalise(a.name) == normalise(name):
                return a
        return None

    def staged_balance(self, customer_id: str) -> int:
        owed = self.ledger.balance(customer_id)
        for a in self.plan.actions if self.plan else []:
            if a.customer_id == customer_id and a.kind == "credit":
                owed += a.amount
            elif a.customer_id == customer_id and a.kind == "payment":
                owed -= a.amount
        return owed

    def cancel(self) -> bool:
        had = self.plan is not None
        self.plan = None
        return had

    # ---- saving -------------------------------------------------------------------

    def can_commit(self) -> bool:
        return self.plan is not None and self.owner_turn > self.plan.owner_turn

    def commit(self) -> list[str]:
        """Save the pending plan, all or nothing. Raises LedgerError if it cannot."""
        if self.plan is None:
            raise LedgerError("Nothing is waiting to be saved.")
        if not self.can_commit():
            raise LedgerError("The owner has not answered yet.")
        done: list[tuple[str, str, str]] = []
        created: dict[str, str] = {}  # normalised display name -> new customer id
        try:
            for a in self.plan.actions:
                if a.kind == "new_customer":
                    c = self.ledger.add_customer(a.name, a.label)
                    created[normalise(a.who())] = c.id
                    done.append(("customer", c.id, a.describe()))
                    continue
                cid = a.customer_id or created.get(normalise(a.who()))
                if cid is None:
                    raise LedgerError(f"No customer for {a.who()}.")
                if a.kind == "credit":
                    e = self.ledger.add_credit(cid, a.amount, self.today(), a.due, a.note)
                else:
                    e = self.ledger.add_payment(cid, a.amount, self.today())
                done.append(("entry", e.id, a.describe()))
        except LedgerError:
            self._reverse(done)
            raise
        self.history.append(done)
        self.plan = None
        return [text for _, _, text in done]

    def _reverse(self, done: list[tuple[str, str, str]]) -> None:
        for kind, ref, _ in reversed(done):
            if kind == "entry":
                self.ledger.remove_entry(ref)
            else:
                self.ledger.remove_customer(ref)

    def undo(self) -> list[str]:
        """Reverse the last saved plan."""
        if not self.history:
            raise LedgerError("There is nothing to undo.")
        done = self.history.pop()
        self._reverse(done)
        return [text for _, _, text in done]

    # ---- views --------------------------------------------------------------------

    def snapshot(self) -> dict:
        """What the screen shows: the pending plan and who owes what."""
        return {
            "plan": [a.describe() for a in self.plan.actions] if self.plan else [],
            "dues": [
                {"customer": c.display(), "owed": owed, "due": due.isoformat() if due else None}
                for c, owed, due in self.ledger.dues()
            ],
        }


def demo_shop(shop_id: str, today: Callable[[], date] = date.today) -> ShopSession:
    """A made-up kirana with two customers called Ramesh. No real people."""
    ledger = Ledger()
    t = today()
    r1 = ledger.add_customer("Ramesh", "kirana wale")
    r2 = ledger.add_customer("Ramesh", "driver")
    kavita = ledger.add_customer("Kavita")
    imran = ledger.add_customer("Imran")
    ledger.add_credit(r2.id, 350, t - timedelta(days=6), t, "atta, dal")
    ledger.add_credit(kavita.id, 1200, t - timedelta(days=3), t + timedelta(days=4), "monthly ration")
    ledger.add_credit(imran.id, 350, t - timedelta(days=2), t + timedelta(days=1))
    del r1  # known customer, nothing owed yet
    return ShopSession(shop_id, ledger, today)


_SHOPS: dict[str, ShopSession] = {}


def shop_for(session_id: str) -> ShopSession:
    """The shop behind a conversation. Day 2: a demo shop per session, kept in memory."""
    if session_id not in _SHOPS:
        _SHOPS[session_id] = demo_shop(session_id)
    return _SHOPS[session_id]


def forget(session_id: str) -> None:
    _SHOPS.pop(session_id, None)
