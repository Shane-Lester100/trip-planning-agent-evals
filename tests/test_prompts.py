import hashlib
import re
from pathlib import Path

import pytest

from tripagent import prompts
from tripagent.agent import ItineraryPlanner, revision_system_prompt
from tripagent.data import DEMO_FEEDBACK
from tripagent.evals import EvalContext, total_cost_is_accurate, weather_judge_prompt
from tripagent.models import TravelPlan

PROMPT_DIR = Path(prompts.__file__).parent

# Shane's three prompts are kept exactly as they ran in the original project.
# If you change one on purpose, re-run the evals live and then update its hash here.
ORIGINAL_PROMPTS = {
    "itinerary_planner.md": "c101cd634effd44d7a4dd5ad81e1d5aec31d7c267c6b3f4376465320e8896151",
    "weather_judge.md": "7e7e523d255611a16d0b000a6eef462d805693690c97b8f7d270b5b2648610c6",
    "revision_agent.md": "df7b3b3306ce8052583533908bb34238ceffc9456a73883e9a37da278a9d3145",
}


@pytest.mark.parametrize("name, digest", ORIGINAL_PROMPTS.items())
def test_original_prompts_are_unchanged(name, digest):
    text = (PROMPT_DIR / name).read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(text).hexdigest() == digest, f"{name} differs from the prompt used in the original run"


@pytest.mark.parametrize("name", ["itinerary_planner", "weather_judge", "revision_agent", "feedback_judge"])
def test_templates_hold_no_trip_data(name):
    # City, dates and activity records are filled in at run time, never written into a template.
    text = prompts.load(name)
    assert not re.search(r"\d{4}-\d{2}-\d{2}", text)
    assert "event-" not in text and "Port Juniper" not in text


def test_render_is_strict():
    with pytest.raises(KeyError, match="missing"):
        prompts.render("weather_judge", outdoor_example="x", indoor_example="y")
    with pytest.raises(KeyError, match="unexpected"):
        prompts.render("weather_judge", outdoor_example="x", indoor_example="y", backup_example="z", extra="!")


def test_rendered_prompts_have_no_open_placeholders(vacation_info, data, model):
    rendered = [
        ItineraryPlanner(model, data).system_prompt(vacation_info),
        weather_judge_prompt(data),
        revision_system_prompt(vacation_info, data, DEMO_FEEDBACK),
    ]
    for text in rendered:
        assert not re.search(r"\{\{[a-z_]+\}\}", text)
    _, judge, reviser = rendered
    assert '"city": "Port Juniper"' in reviser and "event-2026-09-14-0" in reviser
    assert data.examples.backup_example in judge


def test_planner_prompt_keeps_the_seven_hard_constraints(vacation_info, data, model):
    text = ItineraryPlanner(model, data).system_prompt(vacation_info)
    constraints = re.findall(r"^(\d)\. ", text.split("HARD CONSTRAINTS:")[1].split("You are NOT allowed to:")[0], re.M)
    assert constraints == ["1", "2", "3", "4", "5", "6", "7"]
    assert "only indoor activities may be selected" in text
    assert "You are NOT allowed to invent, modify, or synthesize activity IDs." in text
    # The planner sees the trip's dates only: 2026-09-17 and later are not in its context.
    assert "event-2026-09-16-3" in text and "event-2026-09-17-0" not in text


def test_weather_judge_has_ordered_rules_and_four_examples(data):
    text = weather_judge_prompt(data)
    positions = [text.index(f"STEP {n}") for n in (1, 2, 3, 4)]
    assert positions == sorted(positions)
    assert "You MUST apply rules in this exact order." in text
    assert re.findall(r"^Example (\d): (IS_\w+)", text, re.M) == [
        ("1", "IS_COMPATIBLE"), ("2", "IS_INCOMPATIBLE"), ("3", "IS_COMPATIBLE"), ("4", "IS_COMPATIBLE")]


def test_revision_prompt_gates_the_final_answer_and_fixes_cost_mismatches(vacation_info, data):
    text = revision_system_prompt(vacation_info, data, DEMO_FEEDBACK)
    assert "NEVER call `final_answer_tool` without the previous iteration being a passed `run_evals_tool`" in text
    assert 'CRITICAL RULE: Calling final_answer_tool when "success": false is a violation of the task.' in text
    assert "You MUST update total_cost to match X (the first number)." in text
    assert f'and the user feedback: "{DEMO_FEEDBACK}"' in text


def test_cost_mismatch_rule_quotes_the_checks_own_message(vacation_info, data, plan_1):
    rule = re.search(r'in the format: "(.+?)"', revision_system_prompt(vacation_info, data, DEMO_FEEDBACK)).group(1)
    pattern = re.escape(rule).replace("X", r"(\d+)").replace("Y", r"(\d+)")
    plan_1["total_cost"] = 100
    message = total_cost_is_accurate(EvalContext(vacation_info, data), TravelPlan.model_validate(plan_1))
    calculated, stated = re.fullmatch(pattern, message).groups()
    assert (calculated, stated) == ("96", "100")  # X is the calculated total, Y the stated one
