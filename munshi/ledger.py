"""The shop's credit book (khata): customers, credit given, payments received.

Pure Python with no I/O, so every rule here is tested without a model or a network.
Amounts are whole rupees.
"""

from __future__ import annotations

import itertools
import re
from dataclasses import asdict, dataclass, field, fields
from datetime import date

from .text import match, normalise


def _known(cls: type, raw: dict) -> dict:
    """Only the fields this version knows, so older or newer saved data still loads."""
    names = {f.name for f in fields(cls) if not f.name.startswith("_")}
    return {k: v for k, v in raw.items() if k in names}


def next_id(ids: list[str]) -> int:
    """The next free number after ids like "c3", "e12"."""
    numbers = [int(m.group()) for i in ids if (m := re.search(r"\d+", i))]
    return max(numbers, default=0) + 1


class LedgerError(ValueError):
    """A change the shop refuses (bad amount, unknown customer, paying more than owed)."""


@dataclass
class Customer:
    id: str
    name: str
    label: str = ""  # how the owner tells two customers apart: "kirana wale", "driver"

    def display(self) -> str:
        return f"{self.name} ({self.label})" if self.label else self.name


@dataclass
class Entry:
    id: str
    customer_id: str
    kind: str  # "credit" or "payment"
    amount: int
    day: date
    due: date | None = None
    note: str = ""


@dataclass
class Ledger:
    customers: dict[str, Customer] = field(default_factory=dict)
    entries: list[Entry] = field(default_factory=list)
    _ids: itertools.count = field(default_factory=lambda: itertools.count(1), repr=False)

    def _next(self, prefix: str) -> str:
        return f"{prefix}{next(self._ids)}"

    # ---- saving and loading -------------------------------------------------------

    def to_dict(self) -> dict:
        return {
            "customers": [asdict(c) for c in self.customers.values()],
            "entries": [
                {**asdict(e), "day": e.day.isoformat(), "due": e.due.isoformat() if e.due else None}
                for e in self.entries
            ],
        }

    @classmethod
    def from_dict(cls, data: dict) -> Ledger:
        ledger = cls()
        for raw in data.get("customers", []):
            c = Customer(**_known(Customer, raw))
            ledger.customers[c.id] = c
        for raw in data.get("entries", []):
            e = Entry(**_known(Entry, raw))
            e.day = date.fromisoformat(raw["day"])
            e.due = date.fromisoformat(raw["due"]) if raw.get("due") else None
            ledger.entries.append(e)
        ids = [*ledger.customers, *(e.id for e in ledger.entries)]
        ledger._ids = itertools.count(next_id(ids))
        return ledger

    # ---- customers ----------------------------------------------------------------

    def add_customer(self, name: str, label: str = "") -> Customer:
        name = name.strip()
        if not name:
            raise LedgerError("A customer needs a name.")
        label = label.strip()
        for c in self.customers.values():
            if normalise(c.name) == normalise(name) and normalise(c.label) == normalise(label):
                raise LedgerError(f"{c.display()} is already in the book.")
        customer = Customer(self._next("c"), name, label)
        self.customers[customer.id] = customer
        return customer

    def remove_customer(self, customer_id: str) -> None:
        if any(e.customer_id == customer_id for e in self.entries):
            raise LedgerError("Cannot remove a customer who has entries.")
        self.customers.pop(customer_id, None)

    def find(self, name: str, which: str = "") -> list[Customer]:
        """Customers matching a spoken name, narrowed by a label hint when the owner gives one.

        Never guesses between two people: both come back, and the owner is asked.
        """
        exact = match(self.customers.values(), name, lambda c: c.name)
        hint = normalise(which)
        if hint and len(exact) > 1:
            narrowed = [
                c for c in exact if hint in normalise(c.label) or normalise(c.label) in hint
            ]
            if narrowed:
                return narrowed
        return exact

    # ---- money --------------------------------------------------------------------

    def balance(self, customer_id: str) -> int:
        total = 0
        for e in self.entries:
            if e.customer_id == customer_id:
                total += e.amount if e.kind == "credit" else -e.amount
        return total

    def due_date(self, customer_id: str) -> date | None:
        """The due date of the latest credit, while anything is still owed.

        A part payment keeps the date: '₹200 of ₹500' still leaves ₹300 due on Friday.
        """
        if self.balance(customer_id) <= 0:
            return None
        credits = [e for e in self.entries if e.customer_id == customer_id and e.kind == "credit"]
        dated = [e.due for e in credits if e.due]
        return max(dated) if dated else None

    def _check(self, customer_id: str, amount: int) -> None:
        if customer_id not in self.customers:
            raise LedgerError("Unknown customer.")
        if not isinstance(amount, int) or amount <= 0:
            raise LedgerError("The amount must be a whole number of rupees above zero.")

    def add_credit(
        self, customer_id: str, amount: int, day: date, due: date | None = None, note: str = ""
    ) -> Entry:
        self._check(customer_id, amount)
        entry = Entry(self._next("e"), customer_id, "credit", amount, day, due, note.strip())
        self.entries.append(entry)
        return entry

    def add_payment(self, customer_id: str, amount: int, day: date) -> Entry:
        self._check(customer_id, amount)
        owed = self.balance(customer_id)
        if amount > owed:
            name = self.customers[customer_id].display()
            raise LedgerError(f"{name} owes ₹{owed}, less than ₹{amount}.")
        entry = Entry(self._next("e"), customer_id, "payment", amount, day)
        self.entries.append(entry)
        return entry

    def remove_entry(self, entry_id: str) -> None:
        self.entries = [e for e in self.entries if e.id != entry_id]

    def dues(self) -> list[tuple[Customer, int, date | None]]:
        """Everyone who owes money, soonest due first (no due date last)."""
        rows = [
            (c, self.balance(c.id), self.due_date(c.id))
            for c in self.customers.values()
            if self.balance(c.id) > 0
        ]
        return sorted(rows, key=lambda r: (r[2] is None, r[2] or date.max, -r[1]))
