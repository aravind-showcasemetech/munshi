import pytest

from scripts.ask_agent import lines_from_event, resource_name


def test_the_engine_can_be_given_as_an_id_or_a_name():
    full = "projects/p/locations/us-central1/reasoningEngines/123"
    assert resource_name("123", "p", "us-central1") == full
    assert resource_name("reasoningEngines/123", "p", "us-central1") == full
    assert resource_name(full, "x", "y") == full
    with pytest.raises(SystemExit):
        resource_name("munshi", "p", "us-central1")


def test_events_print_the_words_and_the_tools_called():
    event = {
        "author": "khata",
        "content": {
            "parts": [{"function_call": {"name": "propose_credit"}}, {"text": " Theek hai? "}]
        },
    }
    assert lines_from_event(event) == ["  [khata calls propose_credit]", "khata: Theek hai?"]
    assert lines_from_event({"author": "munshi"}) == []


def test_errors_from_the_agent_are_printed():
    event = {"author": "munshi", "error_code": "404", "error_message": "model not found"}
    assert lines_from_event(event) == ["munshi: [error 404] model not found"]
