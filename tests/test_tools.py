"""The khata tools as the agent uses them, including the jury's cases: two customers with one
name, part payments, corrections, and nothing saved without the owner's "haan"."""

from conftest import desk, owner_speaks

from munshi import tools


def balance(ctx, name, which=""):
    return tools.find_customer(name, which, tool_context=ctx)["owed"]


def test_nothing_is_saved_until_the_owner_says_yes(ctx):
    owner_speaks(ctx)
    result = tools.propose_credit("Kavita", 500, "Friday", tool_context=ctx)
    assert result["status"] == "proposed"
    assert "Kavita: ₹500 on credit" in result["read_back"]
    assert balance(ctx, "Kavita") == 1200  # unchanged

    # The model tries to save in the same breath: refused in code.
    assert tools.confirm_plan(tool_context=ctx)["status"] == "waiting_for_owner"
    assert balance(ctx, "Kavita") == 1200

    owner_speaks(ctx)  # "haan"
    assert tools.confirm_plan(tool_context=ctx)["status"] == "saved"
    assert balance(ctx, "Kavita") == 1700


def test_two_rameshes_ask_which_one(ctx):
    owner_speaks(ctx)
    result = tools.propose_credit("Ramesh", 500, tool_context=ctx)
    assert result["status"] == "ambiguous"
    assert result["options"] == ["Ramesh (kirana wale)", "Ramesh (driver)"]
    assert desk(ctx).plan is None

    owner_speaks(ctx)  # "driver wala"
    result = tools.propose_credit("Ramesh", 500, which="driver", tool_context=ctx)
    assert "Ramesh (driver): ₹500 on credit" in result["read_back"]


def test_a_new_person_with_the_same_name(ctx):
    owner_speaks(ctx)
    result = tools.propose_credit("Ramesh", 200, new_customer_label="doodh wale", tool_context=ctx)
    assert result["new_customer"] is True
    assert "New customer: Ramesh (doodh wale)" in result["read_back"]
    owner_speaks(ctx)
    assert tools.confirm_plan(tool_context=ctx)["status"] == "saved"
    assert balance(ctx, "Ramesh", "doodh wale") == 200


def test_part_payment_tells_what_is_left(ctx):
    owner_speaks(ctx)
    result = tools.propose_payment("Ramesh", 200, which="driver", tool_context=ctx)
    assert "Ramesh (driver) paid ₹200, ₹150 still due" in result["read_back"]
    owner_speaks(ctx)
    tools.confirm_plan(tool_context=ctx)
    found = tools.find_customer("Ramesh", "driver", tool_context=ctx)
    assert found["owed"] == 150
    assert found["due"] is not None  # the due date stays


def test_paying_more_than_owed_is_questioned(ctx):
    owner_speaks(ctx)
    result = tools.propose_payment("Imran", 500, tool_context=ctx)
    assert result["status"] == "more_than_owed"
    assert result["owed"] == 350


def test_a_correction_replaces_the_amount(ctx):
    owner_speaks(ctx)
    tools.propose_credit("Kavita", 500, tool_context=ctx)
    owner_speaks(ctx)  # "nahi, 300"
    result = tools.propose_credit("Kavita", 300, tool_context=ctx)
    assert result["read_back"] == "Kavita: ₹300 on credit"
    # The correction came in a new turn, so a fresh "haan" is still needed.
    assert tools.confirm_plan(tool_context=ctx)["status"] == "waiting_for_owner"


def test_one_sentence_several_changes(ctx):
    owner_speaks(ctx)
    tools.propose_credit("Ramesh", 500, "Friday", which="kirana", tool_context=ctx)
    tools.propose_payment("Kavita", 200, tool_context=ctx)
    owner_speaks(ctx)
    saved = tools.confirm_plan(tool_context=ctx)["saved"]
    assert len(saved) == 3  # credit, its Friday reminder, and the payment
    assert balance(ctx, "Ramesh", "kirana") == 500
    assert balance(ctx, "Kavita") == 1000


def test_new_customer_and_undo(ctx):
    owner_speaks(ctx)
    tools.propose_credit("Suresh", 150, note="cold drink", tool_context=ctx)
    owner_speaks(ctx)
    tools.confirm_plan(tool_context=ctx)
    assert balance(ctx, "Suresh") == 150
    undone = tools.undo_last(tool_context=ctx)
    assert undone["status"] == "undone"
    assert tools.find_customer("Suresh", tool_context=ctx)["status"] == "not_found"
    assert tools.undo_last(tool_context=ctx)["status"] == "error"


def test_cancel_drops_the_plan(ctx):
    owner_speaks(ctx)
    tools.propose_credit("Kavita", 500, tool_context=ctx)
    assert tools.cancel_plan(tool_context=ctx)["status"] == "cancelled"
    owner_speaks(ctx)
    assert tools.confirm_plan(tool_context=ctx)["status"] == "nothing_pending"


def test_unclear_inputs_are_errors_not_guesses(ctx):
    owner_speaks(ctx)
    assert tools.propose_credit("Kavita", 0, tool_context=ctx)["status"] == "error"
    unclear = tools.propose_credit("Kavita", 100, "jab paisa aayega", tool_context=ctx)
    assert unclear["status"] == "error"
    assert tools.propose_payment("Nobody", 100, tool_context=ctx)["status"] == "not_found"


def test_save_is_all_or_nothing(ctx):
    shop = desk(ctx).shop
    owner_speaks(ctx)
    tools.propose_credit("Suresh", 150, tool_context=ctx)
    shop.ledger.add_customer("Suresh")  # someone else adds Suresh first: the save must fail cleanly
    before = len(shop.ledger.entries)
    owner_speaks(ctx)
    assert tools.confirm_plan(tool_context=ctx)["status"] == "error"
    assert len(shop.ledger.entries) == before


def test_dues_for_everyone(ctx):
    result = tools.get_dues(tool_context=ctx)
    assert result["total"] == 350 + 1200 + 350
    assert result["dues"][0]["customer"] == "Ramesh (driver)"  # due today, so first


def test_proposing_the_same_change_again_after_haan_still_saves(ctx):
    """Seen on the first live run: after "haan" the model proposed the same credit again
    before confirming. An unchanged re-proposal must not push the owner's answer back."""
    owner_speaks(ctx)
    tools.propose_credit("Ramesh", 500, "Friday", which="kirana", tool_context=ctx)
    owner_speaks(ctx)  # "haan"
    tools.propose_credit("Ramesh", 500, "Friday", which="kirana", tool_context=ctx)
    assert tools.confirm_plan(tool_context=ctx)["status"] == "saved"
    assert balance(ctx, "Ramesh", "kirana") == 500


def test_a_changed_amount_still_needs_a_new_haan(ctx):
    owner_speaks(ctx)
    tools.propose_credit("Kavita", 500, tool_context=ctx)
    owner_speaks(ctx)
    tools.propose_credit("Kavita", 300, tool_context=ctx)  # changed in the same breath
    refused = tools.confirm_plan(tool_context=ctx)
    assert refused["status"] == "waiting_for_owner"
    assert refused["instruction"].startswith("NOTHING WAS SAVED")
    assert refused["read_back"] == "Kavita: ₹300 on credit"


def test_credit_with_a_due_day_brings_its_reminder_in_one_call(ctx):
    owner_speaks(ctx)
    result = tools.propose_credit("Kavita", 500, "Friday", tool_context=ctx)
    lines = result["read_back"].split("; ")
    assert lines[0].startswith("Kavita: ₹500 on credit, due Fri")
    assert lines[1].startswith("Reminder for Kavita on Fri")


def test_no_reminder_when_the_owner_says_so_or_gives_no_day(ctx):
    owner_speaks(ctx)
    assert (
        "Reminder"
        not in tools.propose_credit("Kavita", 500, "Friday", remind=False, tool_context=ctx)[
            "read_back"
        ]
    )
    tools.cancel_plan(tool_context=ctx)
    assert "Reminder" not in tools.propose_credit("Imran", 100, tool_context=ctx)["read_back"]
