import datetime as dt

import pytest

from tripagent.models import TravelPlan
from tripagent.tools import TOOL_NAMES, calculate


@pytest.mark.parametrize("expression, expected", [("110 + 15", 125.0), ("(10+10)/2", 10.0), ("96 + 18", 114.0),
                                                  ("-3 * 2", -6.0), ("7 // 2 + 2 ** 3", 11.0)])
def test_calculator_does_arithmetic(expression, expected):
    assert calculate(expression) == expected


@pytest.mark.parametrize("expression", ["__import__('os').system('echo hi')", "price * 2", "2 ** 1000", "1 +", ""])
def test_calculator_refuses_anything_else(expression):
    with pytest.raises(ValueError):
        calculate(expression)


def test_activities_lookup_returns_validated_records(toolbox):
    activities = toolbox.get_activities_by_date_tool("2026-09-16", "Port Juniper")
    assert [a["activity_id"] for a in activities] == [f"event-2026-09-16-{i}" for i in range(4)]
    assert activities[1]["start_time"] == dt.datetime(2026, 9, 16, 11, 0)
    assert activities[1]["related_interests"] == ["cooking", "music"]


@pytest.mark.parametrize("date, city", [("2026-09-16", "Elsewhere"), ("2030-01-01", "Port Juniper")])
def test_activities_lookup_is_empty_outside_the_data(toolbox, date, city):
    assert toolbox.get_activities_by_date_tool(date, city) == []


def test_run_evals_tool_reports_success_and_failures_only(toolbox, plan_1, plan_2):
    # The scripted feedback judge replies PARTIALLY, PARTIALLY, FULLY, FULLY, in that order.
    first = toolbox.run_evals_tool(plan_1)
    assert set(first) == {"success", "failures"}
    assert first["success"] is False and len(first["failures"]) == 1
    assert first["failures"][0].startswith("Traveler feedback is not fully incorporated")
    toolbox.run_evals_tool(plan_1)
    assert toolbox.run_evals_tool(plan_2) == {"success": True, "failures": []}


def test_final_answer_tool_returns_a_travel_plan(toolbox, plan_2):
    assert isinstance(toolbox.final_answer_tool(plan_2), TravelPlan)


def test_tool_names_match_the_revision_prompt(toolbox):
    assert list(toolbox.by_name()) == list(TOOL_NAMES) == [
        "calculator_tool", "get_activities_by_date_tool", "run_evals_tool", "final_answer_tool"]
