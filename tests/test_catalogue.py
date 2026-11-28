"""Catalogue and website changes, including the hero sentence from the pitch."""

from datetime import date

import pytest
from conftest import desk, owner_speaks

from munshi import tools
from munshi import tools_catalogue as cat
from munshi.catalogue import Catalogue, parse_closed_days
from munshi.ledger import LedgerError


def items(ctx):
    return {i["name"]: i for i in desk(ctx).snapshot()["items"]}


def test_the_hero_sentence_three_jobs_one_haan(ctx):
    """ "Ramesh ne 500 ka saaman udhaar liya, Friday tak dega. Paneer khatam, site se hata do." """
    owner_speaks(ctx)
    tools.propose_credit("Ramesh", 500, "Friday", which="kirana", tool_context=ctx)
    result = cat.propose_stock("paneer", False, tool_context=ctx)
    assert "Ramesh (kirana wale): ₹500 on credit" in result["read_back"]
    assert "Reminder for Ramesh (kirana wale) on" in result["read_back"]  # from the same call
    assert "Paneer: out of stock on the website" in result["read_back"]
    assert items(ctx)["Paneer"]["in_stock"] is True  # nothing changes before "haan"

    owner_speaks(ctx)  # "haan": three jobs, one confirmation
    assert len(tools.confirm_plan(tool_context=ctx)["saved"]) == 3
    assert items(ctx)["Paneer"]["in_stock"] is False

    tools.undo_last(tool_context=ctx)  # "galti ho gayi": both come back
    assert items(ctx)["Paneer"]["in_stock"] is True
    assert tools.find_customer("Ramesh", "kirana", tool_context=ctx)["owed"] == 0


def test_price_change_says_what_it_was(ctx):
    owner_speaks(ctx)
    result = cat.propose_price("Tomato", 40, "kilo", tool_context=ctx)
    assert result["read_back"] == "Tomato: ₹40/kg (was ₹30/kg)"
    owner_speaks(ctx)
    tools.confirm_plan(tool_context=ctx)
    assert items(ctx)["Tomato"]["price"] == "₹40/kg"


def test_a_price_for_an_unlisted_item_adds_it(ctx):
    owner_speaks(ctx)
    result = cat.propose_price("Cold drink", 40, "bottle", tool_context=ctx)
    assert result["new_item"] is True
    assert result["read_back"] == "New item: Cold drink, ₹40/bottle"
    owner_speaks(ctx)
    tools.confirm_plan(tool_context=ctx)
    assert items(ctx)["Cold drink"]["price"] == "₹40/bottle"


def test_out_of_stock_for_an_unlisted_item_asks_first(ctx):
    owner_speaks(ctx)
    assert cat.propose_stock("Biscuit", False, tool_context=ctx)["status"] == "not_found"
    assert desk(ctx).plan is None


def test_offers_start_and_end(ctx):
    owner_speaks(ctx)
    result = cat.propose_offer("Diwali pe 10% off", "parso", tool_context=ctx)
    assert result["read_back"].startswith("New offer on the website: Diwali pe 10% off, until")
    owner_speaks(ctx)
    tools.confirm_plan(tool_context=ctx)
    assert desk(ctx).snapshot()["offers"][0].startswith("Diwali pe 10% off")

    owner_speaks(ctx)
    assert cat.propose_end_offer("diwali", tool_context=ctx)["read_back"] == (
        "End offer: Diwali pe 10% off"
    )
    owner_speaks(ctx)
    tools.confirm_plan(tool_context=ctx)
    assert desk(ctx).snapshot()["offers"] == []


def test_closed_on_sunday(ctx):
    owner_speaks(ctx)
    assert cat.propose_closed_days("Sunday band", tool_context=ctx)["read_back"] == (
        "Closed on Sunday"
    )
    owner_speaks(ctx)
    tools.confirm_plan(tool_context=ctx)
    assert desk(ctx).snapshot()["hours"] == "Closed on Sunday"


@pytest.mark.parametrize(
    "said, days",
    [("Sunday band", [6]), ("Monday aur Tuesday", [0, 1]), ("roz khula", []), ("ravivar", [6])],
)
def test_closed_days_from_speech(said, days):
    assert parse_closed_days(said) == days


def test_unclear_closed_days_ask_again():
    with pytest.raises(LedgerError):
        parse_closed_days("jab mann kare")


def test_catalogue_round_trip():
    c = Catalogue()
    c.add_item("Atta", 45, "kilo")
    c.add_offer("10% off", date(2026, 12, 1))
    c.closed_days = [6]
    again = Catalogue.from_dict(c.to_dict())
    assert again.to_dict() == c.to_dict()
    assert again.add_item("Rice", 60, "kg").id not in c.items
    assert again.is_open(date(2026, 11, 28)) and not again.is_open(date(2026, 11, 29))
