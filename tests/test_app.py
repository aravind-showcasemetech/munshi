from datetime import date
from types import SimpleNamespace

from fastapi.testclient import TestClient

from munshi.agent import count_owner_turn, instruction, root_agent
from munshi.state import REGISTRY


def test_agent_has_the_khata_tools():
    names = {t.__name__ for t in root_agent.tools}
    assert {"propose_credit", "propose_payment", "confirm_plan", "undo_last"} <= names


def test_instruction_knows_today():
    assert date.today().isoformat() in instruction(None)


def test_each_text_turn_counts_as_the_owner_speaking():
    REGISTRY.reset()
    context = SimpleNamespace(session=SimpleNamespace(id="turns", user_id="demo-turns"))
    count_owner_turn(context)
    assert REGISTRY.desk("turns", "demo-turns").owner_turn == 1
    REGISTRY.reset()


def test_web_page_is_served():
    from munshi.server import app

    client = TestClient(app)
    assert client.get("/healthz").json() == {"ok": True}
    assert "Hold to talk" in client.get("/").text
    assert client.get("/static/app.js").status_code == 200
