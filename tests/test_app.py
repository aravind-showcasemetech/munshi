from datetime import date
from types import SimpleNamespace

from fastapi.testclient import TestClient

from munshi import agent
from munshi.state import REGISTRY

CORE = {"confirm_plan", "cancel_plan", "undo_last"}


def names(a):
    return {t.__name__ for t in a.tools}


def test_voice_agent_holds_every_tool_group():
    voice = agent.build_voice_agent()
    assert voice.sub_agents == []
    assert {"propose_credit", "propose_stock", "propose_reminder", "get_day_summary"} <= names(
        voice
    )
    assert CORE <= names(voice)


def test_text_agent_has_four_specialists_each_able_to_save():
    root = agent.build_text_agent()
    by_name = {a.name: a for a in root.sub_agents}
    assert set(by_name) == {"khata", "catalogue", "reminders", "summary"}
    assert "propose_credit" in names(by_name["khata"])
    assert "propose_stock" in names(by_name["catalogue"])
    assert "propose_reminder" in names(by_name["reminders"])
    assert "get_day_summary" in names(by_name["summary"])
    assert all(CORE <= names(a) for a in root.sub_agents)
    assert "propose_credit" not in names(root)  # the root only routes


def test_root_agent_is_the_text_agent_built_on_demand():
    assert agent.root_agent.name == "munshi" and len(agent.root_agent.sub_agents) == 4


def test_instructions_know_today():
    provider = agent.build_voice_agent().instruction
    assert date.today().isoformat() in provider(None)


def test_one_owner_message_is_one_turn_however_many_agents_answer():
    REGISTRY.reset()
    session = SimpleNamespace(id="turns", user_id="demo-turns")
    first = SimpleNamespace(session=session, invocation_id="inv-1")
    agent.count_owner_turn(first)
    agent.count_owner_turn(first)  # a specialist taking over the same message
    desk = REGISTRY.desk("turns", "demo-turns")
    assert desk.owner_turn == 1
    agent.count_owner_turn(SimpleNamespace(session=session, invocation_id="inv-2"))
    assert desk.owner_turn == 2
    REGISTRY.reset()


def test_web_page_is_served():
    from munshi.server import app

    client = TestClient(app)
    assert client.get("/healthz").json() == {"ok": True}
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/favicon.ico").headers["content-type"].startswith("image/svg")


def test_landing_page_and_owner_app_have_their_own_addresses():
    from munshi.server import app

    client = TestClient(app)
    landing = client.get("/").text
    assert "A voice clerk for every small shop." in landing
    assert 'href="/app?shop=demo"' in landing and 'href="/shop/demo"' in landing
    assert "\u2014" not in landing  # house style: no em dashes in text people read
    assert 'id="msg"' in client.get("/app").text or "Hold to talk" in client.get("/app").text


def test_silence_markers_never_reach_the_screen():
    from munshi.server import clean_transcript

    assert clean_transcript("<no speech>{pause}") == ""
    assert clean_transcript("<no speech>") == ""
    assert clean_transcript("Theek hai, {pause} save ho gaya.") == "Theek hai,  save ho gaya."
    assert clean_transcript("Ramesh ne 500 diye") == "Ramesh ne 500 diye"
    assert clean_transcript("...") == "" and clean_transcript(" … ") == ""


def test_instructions_ask_for_names_in_english_letters():
    text = agent.build_voice_agent().instruction(None)
    assert "English letters" in text and "रमेश" in text


def test_the_text_agents_can_call_their_model_in_another_location(monkeypatch):
    from google.adk.models import Gemini

    monkeypatch.delenv("MUNSHI_MODEL_LOCATION", raising=False)
    assert agent.text_llm() == "test-text-model"
    monkeypatch.setenv("MUNSHI_MODEL_LOCATION", "global")
    root = agent.build_text_agent()
    for a in [root, *root.sub_agents]:
        assert isinstance(a.model, Gemini) and a.model.client_kwargs == {"location": "global"}
