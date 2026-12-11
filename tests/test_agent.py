import json

import pytest

from tripagent.agent import (
    ActionError, AgentDidNotFinish, ItineraryPlanner, RevisionAgent, balanced_json_object, parse_action,
    parse_travel_plan, revision_system_prompt,
)
from tripagent.data import DEMO_FEEDBACK
from tripagent.demo_script import FEEDBACK_FULL, FEEDBACK_PARTIAL, planner_reply, weather_replies
from tripagent.llm import ScriptedModel
from tripagent.models import TravelPlan
from tripagent.pipeline import run_trip
from tripagent.tools import Toolbox


def action(tool: str, **arguments) -> str:
    return f"THOUGHT:\n* scripted step\nACTION: {json.dumps({'tool_name': tool, 'arguments': arguments})}"


def agent_with(replies, data, vacation_info, feedback_replies=(), max_steps=15):
    """A revision agent whose model is a scripted fake with the given agent and judge replies."""
    from tripagent.evals import Evaluator

    model = ScriptedModel(replies={"revision_agent": list(replies), "feedback_judge": list(feedback_replies)},
                          by_marker={"weather_judge": weather_replies(data)})
    evaluator = Evaluator(vacation_info, data, model, DEMO_FEEDBACK)
    prompt = revision_system_prompt(vacation_info, data, DEMO_FEEDBACK)
    return RevisionAgent(model, Toolbox(data, evaluator), prompt, max_steps=max_steps), model


# ---------------------------------------------------------------- planner


def test_planner_reply_is_parsed_into_a_travel_plan(data, vacation_info, plan_1):
    model = ScriptedModel(replies={"planner": [planner_reply(plan_1)]})
    plan = ItineraryPlanner(model, data).plan(vacation_info)
    assert plan == TravelPlan.model_validate(plan_1)
    assert plan.total_cost == 96 and len(plan.activities()) == 6


def test_plan_without_a_code_fence_is_read_too(plan_1):
    assert parse_travel_plan(json.dumps(plan_1)).total_cost == 96


# ---------------------------------------------------------- action parsing


def test_action_json_with_a_missing_bracket_is_repaired():
    # The original run's long tool calls ended with "]}]}}}}" where "]}]}]}}}" was meant.
    broken = 'ACTION: {"tool_name": "run_evals_tool", "arguments": {"travel_plan": {"days": [{"recs": [{"r": ["x"]}]}}}}'
    tool, arguments = parse_action(broken)
    assert tool == "run_evals_tool"
    assert arguments == {"travel_plan": {"days": [{"recs": [{"r": ["x"]}]}]}}


def test_text_after_the_action_object_is_ignored():
    assert balanced_json_object('{"a": "brace } in a string", "b": [1, 2]} trailing words') == \
        {"a": "brace } in a string", "b": [1, 2]}


@pytest.mark.parametrize("reply", ["THOUGHT: no action here", "ACTION: none", 'ACTION: {"arguments": {}}',
                                   'ACTION: {"tool_name": "calculator_tool", "arguments": [1]}'])
def test_unusable_actions_raise(reply):
    with pytest.raises(ActionError):
        parse_action(reply)


# ------------------------------------------------------------ whole run


def test_scripted_run_follows_plan_check_revise_recheck(vacation_info, data, model):
    run = run_trip(vacation_info, data, model, DEMO_FEEDBACK)
    assert run.first_plan.total_cost == 96
    assert run.first_report.outcome() == {
        "dates_match_request": True, "total_cost_is_accurate": True, "activities_exist_in_data": True,
        "interests_covered": True, "within_budget": True, "weather_compatible": True, "feedback_incorporated": False}
    assert [s.tool for s in run.revision.steps] == [
        "run_evals_tool", "get_activities_by_date_tool", "calculator_tool", "run_evals_tool", "final_answer_tool"]
    assert run.revision.steps[2].result == 114.0
    assert run.final_plan.total_cost == 114 <= vacation_info.budget
    assert [len(d.activity_recommendations) for d in run.final_plan.itinerary_days] == [2, 3, 2]
    assert run.final_report.success and run.final_report.passed_count == 7
    assert model.remaining() == {}


def test_observations_use_the_wording_the_prompt_expects(vacation_info, data, model):
    run = run_trip(vacation_info, data, model, DEMO_FEEDBACK)
    first = run.revision.steps[0].observation
    assert first.startswith("OBSERVATION: Tool run_evals_tool called successfully with response: {")
    assert json.loads(first.split("response: ", 1)[1])["success"] is False


# ------------------------------------------------------------ the gate


def test_final_answer_before_any_evaluation_is_refused(data, vacation_info, plan_2):
    agent, _ = agent_with([action("final_answer_tool", final_output=plan_2),
                           action("run_evals_tool", travel_plan=plan_2),
                           action("final_answer_tool", final_output=plan_2)],
                          data, vacation_info, feedback_replies=[FEEDBACK_FULL])
    result = agent.run(TravelPlan.model_validate(plan_2))
    assert "refused: the previous step was not a run_evals_tool call" in result.steps[0].observation
    assert len(result.steps) == 3 and result.plan == TravelPlan.model_validate(plan_2)


def test_final_answer_after_a_failed_evaluation_is_refused(data, vacation_info, plan_1):
    agent, _ = agent_with([action("run_evals_tool", travel_plan=plan_1),
                           action("final_answer_tool", final_output=plan_1)],
                          data, vacation_info, feedback_replies=[FEEDBACK_PARTIAL], max_steps=2)
    with pytest.raises(AgentDidNotFinish) as info:
        agent.run(TravelPlan.model_validate(plan_1))
    assert 'returned "success": false' in info.value.steps[1].observation


def test_final_answer_must_be_the_plan_that_passed(data, vacation_info, plan_1, plan_2):
    agent, _ = agent_with([action("run_evals_tool", travel_plan=plan_2),
                           action("final_answer_tool", final_output=plan_1)],
                          data, vacation_info, feedback_replies=[FEEDBACK_FULL], max_steps=2)
    with pytest.raises(AgentDidNotFinish) as info:
        agent.run(TravelPlan.model_validate(plan_1))
    assert "not the one that just passed" in info.value.steps[1].observation


def test_final_answer_must_come_right_after_the_passing_evaluation(data, vacation_info, plan_2):
    agent, _ = agent_with([action("run_evals_tool", travel_plan=plan_2),
                           action("calculator_tool", input_expression="96 + 18"),
                           action("final_answer_tool", final_output=plan_2)],
                          data, vacation_info, feedback_replies=[FEEDBACK_FULL], max_steps=3)
    with pytest.raises(AgentDidNotFinish) as info:
        agent.run(TravelPlan.model_validate(plan_2))
    assert "previous step was not a run_evals_tool call" in info.value.steps[2].observation


def test_agent_mistakes_come_back_as_observations(data, vacation_info, plan_1):
    agent, _ = agent_with(["THOUGHT: I will just think.",
                           action("weather_tool", date="2026-09-16"),
                           action("calculator_tool", expression="1 + 1"),
                           action("calculator_tool", input_expression="import os")],
                          data, vacation_info, max_steps=4)
    with pytest.raises(AgentDidNotFinish) as info:
        agent.run(TravelPlan.model_validate(plan_1))
    observations = [s.observation for s in info.value.steps]
    assert "No ACTION found" in observations[0]
    assert "Unknown tool 'weather_tool'" in observations[1]
    assert "Tool calculator_tool failed" in observations[2] and "Tool calculator_tool failed" in observations[3]
