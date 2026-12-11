"""The command-line demo and the two model backends, all offline."""
import types

import pytest

from tripagent.__main__ import main
from tripagent.llm import MissingAPIKeyError, OpenAIChatModel, ScriptedModel, ScriptExhausted


def test_offline_demo_prints_the_whole_loop(capsys):
    assert main([]) == 0
    out = capsys.readouterr().out
    assert "scripted fake model (no API calls)" in out
    assert "1. First plan: 6 activities (2, 3, 1 per day), total cost 96" in out
    assert "2. Checks on the first plan: 6 of 7 passed" in out
    assert "FAIL feedback_incorporated" in out
    assert "step 5  final_answer_tool" in out and "accepted" in out
    assert "4. Revised plan: 7 activities (2, 3, 2 per day), total cost 114 of 120" in out
    assert "5. Checks on the revised plan: 7 of 7 passed" in out


def test_live_mode_without_a_key_stops_cleanly(monkeypatch, capsys):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert main(["--live"]) == 2
    assert "OPENAI_API_KEY" in capsys.readouterr().err


def test_live_backend_maps_roles_to_models_without_a_network(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "placeholder-for-test")
    seen = []

    def create(model, messages):
        seen.append(model)
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content="ok"))])

    fake_client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
    live = OpenAIChatModel(client_factory=lambda: fake_client)
    for role in ("planner", "revision_agent", "weather_judge", "feedback_judge"):
        assert live.complete([{"role": "user", "content": "hi"}], role=role) == "ok"
    assert seen == ["gpt-4.1-mini", "gpt-4.1-mini", "gpt-4.1-nano", "gpt-4.1"]


def test_live_backend_needs_the_environment_variable(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(MissingAPIKeyError):
        OpenAIChatModel(client_factory=lambda: None)


def test_scripted_model_serves_in_order_then_stops():
    fake = ScriptedModel(replies={"planner": ["one", "two"]}, by_marker={"weather_judge": {"Activity: A\n": "yes"}})
    assert fake.complete([{"role": "user", "content": "x"}], role="planner") == "one"
    assert fake.complete([{"role": "user", "content": "Activity: A\nDescription: d"}], role="weather_judge") == "yes"
    assert fake.complete([{"role": "user", "content": "x"}], role="planner") == "two"
    with pytest.raises(ScriptExhausted):
        fake.complete([{"role": "user", "content": "x"}], role="planner")
