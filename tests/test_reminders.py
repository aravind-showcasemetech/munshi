"""Payment reminders: staged with credit, drafted politely, sent by the owner from WhatsApp."""

from datetime import date, timedelta
from urllib.parse import unquote

from conftest import desk, owner_speaks
from fastapi.testclient import TestClient

from munshi import tools
from munshi import tools_reminders as rem
from munshi.ledger import Customer
from munshi.reminders import draft
from munshi.state import REGISTRY


def due_today(ctx):
    return desk(ctx).snapshot()["reminders"]


def test_credit_with_a_due_day_and_its_reminder_in_one_read_back(ctx):
    owner_speaks(ctx)
    tools.propose_credit("Kavita", 500, "kal", tool_context=ctx)
    result = rem.propose_reminder("Kavita", tool_context=ctx)
    tomorrow = REGISTRY.today() + timedelta(days=1)
    assert f"Reminder for Kavita on {tomorrow:%a %d %b}" in result["read_back"]
    owner_speaks(ctx)
    assert len(tools.confirm_plan(tool_context=ctx)["saved"]) == 2


def test_reminder_for_a_new_customer_in_the_same_plan(ctx):
    owner_speaks(ctx)
    tools.propose_credit("Suresh", 150, "Friday", tool_context=ctx)
    result = rem.propose_reminder("Suresh", tool_context=ctx)
    assert "Reminder for Suresh on" in result["read_back"]
    owner_speaks(ctx)
    assert tools.confirm_plan(tool_context=ctx)["status"] == "saved"


def test_due_reminder_has_a_polite_message_and_a_whatsapp_link(ctx):
    owner_speaks(ctx)
    rem.propose_reminder("Ramesh", "aaj", which="driver", tool_context=ctx)
    owner_speaks(ctx)
    tools.confirm_plan(tool_context=ctx)
    [row] = due_today(ctx)
    assert row["customer"] == "Ramesh (driver)" and row["owed"] == 350
    assert row["text"].startswith("Namaste Ramesh ji, Sunita Kirana se yaad dilana tha: ₹350 baaki")
    assert row["link"].startswith("https://wa.me/?text=")  # no number: WhatsApp asks whom
    assert "Namaste Ramesh ji" in unquote(row["link"])


def test_no_reminder_once_paid(ctx):
    owner_speaks(ctx)
    rem.propose_reminder("Ramesh", "aaj", which="driver", tool_context=ctx)
    tools.propose_payment("Ramesh", 350, which="driver", tool_context=ctx)
    owner_speaks(ctx)
    tools.confirm_plan(tool_context=ctx)
    assert due_today(ctx) == []


def test_a_new_date_replaces_the_open_reminder_and_undo_restores_it(ctx):
    owner_speaks(ctx)
    rem.propose_reminder("Kavita", "aaj", tool_context=ctx)
    owner_speaks(ctx)
    tools.confirm_plan(tool_context=ctx)
    owner_speaks(ctx)
    rem.propose_reminder("Kavita", "Monday", tool_context=ctx)
    owner_speaks(ctx)
    tools.confirm_plan(tool_context=ctx)
    assert len(desk(ctx).shop.ledger.reminders) == 1 and due_today(ctx) == []
    tools.undo_last(tool_context=ctx)
    assert [r["customer"] for r in due_today(ctx)] == ["Kavita"]


def test_unknown_customer_is_not_reminded(ctx):
    owner_speaks(ctx)
    assert rem.propose_reminder("Nobody", tool_context=ctx)["status"] == "not_found"


def test_messages_in_three_languages():
    due = date(2026, 12, 4)
    hi = draft(Customer("c1", "Ramesh"), 300, due, "Sunita Kirana", "hi")
    te = draft(Customer("c1", "Ravi", lang="te"), 300, due, "Sunita Kirana", "hi")
    en = draft(Customer("c1", "Anna"), 300, None, "Sunita Kirana", "en")
    assert hi == (
        "Namaste Ramesh ji, Sunita Kirana se yaad dilana tha: ₹300 baaki hai, 04 Dec tak. "
        "Dhanyavaad!"
    )
    assert te.startswith("Namaskaram Ravi garu") and "04 Dec lopu" in te
    assert en == "Hello Anna, a reminder from Sunita Kirana: ₹300 is due. Thank you!"


def test_owner_marks_a_reminder_sent_from_the_app(ctx, monkeypatch):
    from munshi.server import app

    owner_speaks(ctx)
    rem.propose_reminder("Kavita", "aaj", tool_context=ctx)
    owner_speaks(ctx)
    tools.confirm_plan(tool_context=ctx)
    rid = due_today(ctx)[0]["id"]

    monkeypatch.setenv("MUNSHI_OWNER_KEY", "secret-key")
    c = TestClient(app)
    assert c.get("/api/state?shop=demo-test").status_code == 403
    assert c.post(f"/api/reminders/{rid}/sent?shop=demo-test&key=wrong").status_code == 403
    after = c.post(
        f"/api/reminders/{rid}/sent?shop=demo-test", headers={"X-Munshi-Key": "secret-key"}
    )
    assert after.status_code == 200 and after.json()["reminders"] == []
    assert c.post("/api/reminders/nope/sent?shop=demo-test&key=secret-key").status_code == 404
