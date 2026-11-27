"""The shop's credit book (khata): customers, credit given, payments received.

Pure Python with no I/O, so every rule here is tested without a model or a network.
Amounts are whole rupees.
"""

from __future__ import annotations

import difflib
import itertools
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date


class LedgerError(ValueError):
    """A change the credit book refuses (bad amount, unknown customer, paying more than owed)."""


def normalise(text: str) -> str:
    """Lower-case, strip accents and punctuation, collapse spaces: 'Ramesh-ji ' -> 'ramesh ji'."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^\w\s]", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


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

        Exact matches (after normalising) win; otherwise close spellings count, so a
        transcription of 'Rames' still finds 'Ramesh'. Never guesses between two people.
        """
        wanted = normalise(name)
        if not wanted:
            return []
        exact = [c for c in self.customers.values() if normalise(c.name) == wanted]
        if not exact:
            exact = [
                c
                for c in self.customers.values()
                if difflib.SequenceMatcher(None, normalise(c.name), wanted).ratio() >= 0.8
            ]
        hint = normalise(which)
        if hint and len(exact) > 1:
            narrowed = [c for c in exact if hint in normalise(c.label) or normalise(c.label) in hint]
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

    def add_credit(self, customer_id: str, amount: int, day: date, due: date | None = None,
                   note: str = "") -> Entry:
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
