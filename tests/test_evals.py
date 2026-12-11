import pytest

from tripagent.data import DEMO_FEEDBACK
from tripagent.evals import (
    EvalContext, Evaluator, JudgeReplyError, activities_exist_in_data, dates_match_request,
    interests_covered, read_feedback_verdict, read_weather_verdict, total_cost_is_accurate, within_budget,
)
from tripagent.llm import ScriptedModel
from tripagent.models import TravelPlan

as_plan = TravelPlan.model_validate


@pytest.fixture
def ctx(vacation_info, data):
    return EvalContext(vacation_info, data)


def test_first_plan_passes_every_code_check(ctx, plan_1):
    plan = as_plan(plan_1)
    for check in (dates_match_request, total_cost_is_accurate, activities_exist_in_data, interests_covered, within_budget):
        assert check(ctx, plan) is None, check.__name__


def test_dates_must_match_the_request(ctx, plan_1):
    plan_1["start_date"] = "2026-09-13"
    assert "do not match the trip dates" in dates_match_request(ctx, as_plan(plan_1))


def test_stated_cost_must_equal_the_sum_of_prices(ctx, plan_1):
    plan_1["total_cost"] = 100
    assert total_cost_is_accurate(ctx, as_plan(plan_1)) == \
        "Stated total cost does not match calculated total cost: 96 != 100"


def test_budget_is_enforced(ctx, plan_1):
    plan_1["total_cost"] = 121
    assert within_budget(ctx, as_plan(plan_1)) == "Total cost 121 is over the budget of 120"


def test_invented_activity_is_caught(ctx, plan_1):
    plan_1["itinerary_days"][0]["activity_recommendations"][0]["activity"]["activity_id"] = "event-2026-09-14-9"
    assert "['event-2026-09-14-9']" in activities_exist_in_data(ctx, as_plan(plan_1))


def test_reworded_activity_is_caught(ctx, plan_1):
    activity = plan_1["itinerary_days"][0]["activity_recommendations"][0]["activity"]
    activity["description"] = activity["description"].replace("grilled", "fried")
    assert "differ from the source record: ['event-2026-09-14-1']" in activities_exist_in_data(ctx, as_plan(plan_1))


def test_every_traveler_needs_a_matching_activity(ctx, plan_1, data):
    garden = data.activity_by_id("event-2026-09-16-2")  # art and gardening: Owen matches, Nadia does not
    plan_1["itinerary_days"] = plan_1["itinerary_days"][2:]
    plan_1["itinerary_days"][0]["activity_recommendations"] = [{"activity": garden, "reasons_for_recommendation": []}]
    assert interests_covered(ctx, as_plan(plan_1)) == "No activity matches the interests of: ['Nadia']"


def test_weather_judge_is_asked_about_every_activity_on_every_day(vacation_info, data, model, plan_2):
    report = Evaluator(vacation_info, data, model, DEMO_FEEDBACK).run(as_plan(plan_2))
    weather_calls = [reply for role, reply in model.calls if role == "weather_judge"]
    assert len(weather_calls) == 7
    assert report.outcome()["weather_compatible"] is True


def test_outdoor_activity_in_a_thunderstorm_fails(vacation_info, data, model, plan_1):
    garden = data.activity_by_id("event-2026-09-16-2")  # outdoors, no covered space, on the stormy day
    plan_1["itinerary_days"][2]["activity_recommendations"].insert(0, {"activity": garden, "reasons_for_recommendation": []})
    plan_1["total_cost"] += garden["price"]
    report = Evaluator(vacation_info, data, model, None).run(as_plan(plan_1))
    assert [name for name, ok in report.outcome().items() if not ok] == ["weather_compatible"]
    assert report.failures == ["Activities that do not suit the day's weather: ['Botanic Garden Sketch Session']"]


def test_feedback_check_runs_only_when_there_is_feedback(vacation_info, data, model):
    assert len(Evaluator(vacation_info, data, model, None).check_names) == 6
    assert Evaluator(vacation_info, data, model, DEMO_FEEDBACK).check_names[-1] == "feedback_incorporated"


def test_unreadable_judge_reply_fails_the_check(vacation_info, data, plan_2):
    mumbling = ScriptedModel(by_marker={"weather_judge": {"Activity:": "It depends on the weather."}},
                             replies={"feedback_judge": ["FINAL OUTPUT:\nFULLY_INCORPORATED"]})
    report = Evaluator(vacation_info, data, mumbling, DEMO_FEEDBACK).run(as_plan(plan_2))
    assert report.outcome()["weather_compatible"] is False
    assert "no clear verdict" in report.failures[0]


@pytest.mark.parametrize("reply, expected", [
    ("FINAL ANSWER: IS_COMPATIBLE", True),
    ("FINAL ANSWER:\nIS_INCOMPATIBLE", False),
    ("REASONING: not IS_INCOMPATIBLE, because it moves indoors.\nFINAL ANSWER: IS_COMPATIBLE", True),
])
def test_weather_verdict_reads_the_final_answer(reply, expected):
    assert read_weather_verdict(reply) is expected


@pytest.mark.parametrize("reply", ["FINAL ANSWER: [IS_COMPATIBLE, IS_INCOMPATIBLE]", "I am not sure."])
def test_weather_verdict_must_be_single(reply):
    with pytest.raises(JudgeReplyError):
        read_weather_verdict(reply)


def test_feedback_verdict():
    assert read_feedback_verdict("ANALYSIS: fine\nFINAL OUTPUT:\nFULLY_INCORPORATED\nREASON: ok")[0] is True
    assert read_feedback_verdict("FINAL OUTPUT:\nPARTIALLY_INCORPORATED\nREASON: day 3")[0] is False
    with pytest.raises(JudgeReplyError):
        read_feedback_verdict("FULLY_INCORPORATED")
