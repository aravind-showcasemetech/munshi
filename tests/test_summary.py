"""The day's summary and the nightly job."""

from datetime import timedelta

from conftest import desk, owner_speaks
from fastapi.testclient import TestClient

from munshi import tools
from munshi import tools_catalogue as cat
from munshi import tools_summary as summ
from munshi.state import REGISTRY


def test_summary_after_a_day_at_the_counter(ctx):
    owner_speaks(ctx)
    tools.propose_credit("Kavita", 500, tool_context=ctx)
    tools.propose_payment("Imran", 200, tool_context=ctx)
    cat.propose_stock("Paneer", False, tool_context=ctx)
    owner_speaks(ctx)
    tools.confirm_plan(tool_context=ctx)

    s = summ.get_day_summary(tool_context=ctx)
    assert s["credit_given"] == 500 and s["collected"] == 200
    assert s["total_owed"] == 350 + 1700 + 150
    assert s["due_today"] == [{"customer": "Ramesh (driver)", "owed": 350}]
    assert s["out_of_stock"] == ["Paneer"]
    assert s["overdue"] == []


def test_unpaid_dues_become_overdue(ctx):
    in_two_days = (REGISTRY.today() + timedelta(days=2)).isoformat()
    s = summ.get_day_summary(in_two_days, tool_context=ctx)
    assert [o["customer"] for o in s["overdue"]] == ["Ramesh (driver)", "Imran"]


def test_kal_means_yesterday_for_a_summary(ctx):
    s = summ.get_day_summary("kal", tool_context=ctx)
    assert s["day"] == (REGISTRY.today() - timedelta(days=1)).isoformat()
    assert summ.get_day_summary("someday", tool_context=ctx)["status"] == "error"


def test_owner_view_has_todays_summary(ctx):
    assert desk(ctx).snapshot()["today"]["customers_owing"] == 3


def test_nightly_job_needs_its_token_and_stores_summaries(ctx, monkeypatch):
    from munshi.server import app

    c = TestClient(app)
    REGISTRY.shop("demo-test")
    monkeypatch.delenv("MUNSHI_TASK_TOKEN", raising=False)
    assert c.post("/tasks/daily").status_code == 403  # no token configured: always refused
    monkeypatch.setenv("MUNSHI_TASK_TOKEN", "t0ken")
    assert c.post("/tasks/daily", headers={"X-Munshi-Task-Token": "nope"}).status_code == 403
    ok = c.post("/tasks/daily", headers={"X-Munshi-Task-Token": "t0ken"})
    assert ok.status_code == 200 and ok.json()["shops"] >= 1
    stored = REGISTRY.store.load("demo-test")["summaries"]
    assert REGISTRY.today().isoformat() in stored
