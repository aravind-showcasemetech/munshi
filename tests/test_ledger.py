from datetime import date

import pytest

from munshi.ledger import Ledger, LedgerError

TODAY = date(2026, 11, 27)
FRIDAY = date(2026, 12, 4)


def book():
    ledger = Ledger()
    a = ledger.add_customer("Ramesh", "kirana wale")
    b = ledger.add_customer("Ramesh", "driver")
    k = ledger.add_customer("Kavita")
    return ledger, a, b, k


def test_part_payment_keeps_due_date_and_leaves_the_rest():
    ledger, a, _, _ = book()
    ledger.add_credit(a.id, 500, TODAY, FRIDAY)
    ledger.add_payment(a.id, 200, TODAY)
    assert ledger.balance(a.id) == 300
    assert ledger.due_date(a.id) == FRIDAY


def test_paying_in_full_clears_the_due_date():
    ledger, a, _, _ = book()
    ledger.add_credit(a.id, 500, TODAY, FRIDAY)
    ledger.add_payment(a.id, 500, TODAY)
    assert ledger.balance(a.id) == 0
    assert ledger.due_date(a.id) is None


def test_paying_more_than_owed_is_refused():
    ledger, a, _, _ = book()
    ledger.add_credit(a.id, 100, TODAY)
    with pytest.raises(LedgerError):
        ledger.add_payment(a.id, 150, TODAY)


@pytest.mark.parametrize("amount", [0, -5])
def test_amount_must_be_positive(amount):
    ledger, a, _, _ = book()
    with pytest.raises(LedgerError):
        ledger.add_credit(a.id, amount, TODAY)


def test_two_customers_with_one_name_are_both_returned():
    ledger, a, b, _ = book()
    assert {c.id for c in ledger.find("ramesh")} == {a.id, b.id}


def test_the_owners_words_pick_one():
    ledger, _, b, _ = book()
    assert [c.id for c in ledger.find("Ramesh", "driver wala")] == [b.id]


def test_a_close_spelling_still_matches():
    ledger, _, _, k = book()
    assert [c.id for c in ledger.find("Kavitha")] == [k.id]


def test_unknown_name_matches_nobody():
    ledger, *_ = book()
    assert ledger.find("Suresh") == []


def test_same_name_and_label_twice_is_refused():
    ledger, *_ = book()
    with pytest.raises(LedgerError):
        ledger.add_customer("ramesh", "Driver")


def test_dues_soonest_first():
    ledger, a, b, k = book()
    ledger.add_credit(a.id, 100, TODAY, FRIDAY)
    ledger.add_credit(k.id, 900, TODAY, TODAY)
    ledger.add_credit(b.id, 50, TODAY)
    assert [c.id for c, _, _ in ledger.dues()] == [k.id, a.id, b.id]
