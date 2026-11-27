from datetime import date

import pytest

from munshi.dates import parse_due
from munshi.ledger import LedgerError

FRI = date(2026, 11, 27)  # a Friday


@pytest.mark.parametrize(
    "said, expected",
    [
        ("", None),
        ("2026-12-05", date(2026, 12, 5)),
        ("kal", date(2026, 11, 28)),
        ("parso tak", date(2026, 11, 29)),
        ("repu", date(2026, 11, 28)),
        ("Monday", date(2026, 11, 30)),
        ("shukravar tak", date(2026, 12, 4)),  # Friday said on a Friday: next week
        ("Friday", date(2026, 12, 4)),
        ("agle hafte", date(2026, 12, 4)),
        ("aaj", FRI),
    ],
)
def test_spoken_due_dates(said, expected):
    assert parse_due(said, FRI) == expected


def test_unclear_date_asks_again():
    with pytest.raises(LedgerError):
        parse_due("jab paisa aayega", FRI)
