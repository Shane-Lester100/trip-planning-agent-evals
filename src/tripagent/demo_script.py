"""SCRIPTED FAKE MODEL for the offline demo and the tests.

Nothing in this file came from a real model. Every reply below was written by
hand, in the formats Shane's prompts ask for, so the full plan, evaluate and
revise loop runs offline, free and the same way every time. A run with these
replies shows that the plumbing works: parsing, tools, checks and the finish
gate. It says nothing about how good a live model's plans are.

The script follows the same arc as the original course run: the first plan
leaves one activity on the stormy last day, the feedback check fails, and the
agent looks up that day, adds an event with an indoor backup, recalculates the
cost, passes every check and submits.
"""
from __future__ import annotations

import json

from .data import TravelData, port_juniper
from .llm import ScriptedModel

# (activity_id, reasons) per day. Plan 2 adds the market on the stormy day.
PLAN_1: list[tuple[str, list[tuple[str, list[str]]]]] = [
    ("2026-09-14", [
        ("event-2026-09-14-1", ["Matches Nadia's interest in cooking", "Indoor class at lunchtime"]),
        ("event-2026-09-14-3", ["Matches Owen's interests in comedy and reading", "Evening slot after the class"]),
    ]),
    ("2026-09-15", [
        ("event-2026-09-15-0", ["Matches Nadia's interest in technology", "Indoor morning event"]),
        ("event-2026-09-15-1", ["Matches Owen's interest in art and Nadia's interest in photography",
                                "Outdoor walk on a dry, partly cloudy day"]),
        ("event-2026-09-15-3", ["Matches Nadia's interest in cooking and Owen's interest in art", "Indoor evening event"]),
    ]),
    ("2026-09-16", [
        ("event-2026-09-16-3", ["Matches Owen's interest in music and Nadia's interest in technology",
                                "Indoor event, safe in a thunderstorm"]),
    ]),
]
ADDED = ("event-2026-09-16-1", ["Matches Nadia's interest in cooking and Owen's interest in music",
                                "Moves indoors to the Pier 3 Warehouse in case of rain"])
PLAN_2 = PLAN_1[:2] + [("2026-09-16", [ADDED] + PLAN_1[2][1])]

# How the scripted weather judge classifies each activity: (rule, class, label).
WEATHER_VERDICTS: dict[str, tuple[str, str, str]] = {
    "event-2026-09-14-0": ("STEP 3", "OUTDOOR", "IS_COMPATIBLE"),
    "event-2026-09-14-1": ("STEP 2", "INDOOR", "IS_COMPATIBLE"),
    "event-2026-09-14-2": ("STEP 3", "OUTDOOR", "IS_COMPATIBLE"),
    "event-2026-09-14-3": ("STEP 2", "INDOOR", "IS_COMPATIBLE"),
    "event-2026-09-15-0": ("STEP 2", "INDOOR", "IS_COMPATIBLE"),
    "event-2026-09-15-1": ("STEP 3", "OUTDOOR", "IS_COMPATIBLE"),
    "event-2026-09-15-2": ("STEP 3", "OUTDOOR", "IS_COMPATIBLE"),
    "event-2026-09-15-3": ("STEP 2", "INDOOR", "IS_COMPATIBLE"),
    "event-2026-09-16-0": ("STEP 3", "OUTDOOR", "IS_INCOMPATIBLE"),
    "event-2026-09-16-1": ("STEP 1", "INDOOR", "IS_COMPATIBLE"),
    "event-2026-09-16-2": ("STEP 3", "OUTDOOR", "IS_INCOMPATIBLE"),
    "event-2026-09-16-3": ("STEP 2", "INDOOR", "IS_COMPATIBLE"),
    "event-2026-09-17-0": ("STEP 2", "INDOOR", "IS_COMPATIBLE"),
    "event-2026-09-17-1": ("STEP 2", "INDOOR", "IS_COMPATIBLE"),
    "event-2026-09-17-2": ("STEP 3", "OUTDOOR", "IS_INCOMPATIBLE"),
    "event-2026-09-18-0": ("STEP 3", "OUTDOOR", "IS_COMPATIBLE"),
    "event-2026-09-18-1": ("STEP 3", "OUTDOOR", "IS_COMPATIBLE"),
    "event-2026-09-18-2": ("STEP 1", "INDOOR", "IS_COMPATIBLE"),
    "event-2026-09-18-3": ("STEP 3", "OUTDOOR", "IS_COMPATIBLE"),
}

_RULE_TEXT = {
    "STEP 1": "The description says the event moves indoors in case of rain, so the backup rule applies",
    "STEP 2": "The description says the event is held indoors",
    "STEP 3": "The description says the event is outdoors and gives no indoor backup",
}


def build_plan(data: TravelData, city: str, days: list[tuple[str, list[tuple[str, list[str]]]]]) -> dict:
    """A TravelPlan as JSON-ready data, with each activity copied exactly from the source record."""
    itinerary_days, total = [], 0
    for date, picks in days:
        weather = data.weather_for(date, city)
        recs = []
        for activity_id, reasons in picks:
            record = data.activity_by_id(activity_id)
            total += record["price"]
            recs.append({"activity": record, "reasons_for_recommendation": reasons})
        itinerary_days.append({
            "date": date,
            "weather": {k: weather[k] for k in ("temperature", "temperature_unit", "condition")},
            "activity_recommendations": recs,
        })
    return {"city": city, "start_date": days[0][0], "end_date": days[-1][0], "total_cost": total,
            "itinerary_days": itinerary_days}


def planner_reply(plan: dict) -> str:
    return (
        "ANALYSIS:\n\n"
        "Step 1: The trip runs 2026-09-14 to 2026-09-16. Only activities with those dates and IDs from the "
        "Retrieved Activity Data are candidates.\n"
        "Step 2: 2026-09-16 is a thunderstorm day, so the outdoor-only events that day (kayak tour, garden "
        "sketching) are out. The film night is indoors.\n"
        "Step 3: No two picks overlap on any day. Nadia matches 5 activities and Owen matches 4, a "
        "difference of 1.\n"
        "Step 4: 24 + 8 + 16 + 10 + 26 + 12 = 96, within the budget of 120.\n"
        "Step 5: Dates, overlaps, weather, budget, interest coverage, interest balance and at least one "
        "activity per day all check out.\n\n"
        "FINAL OUTPUT:\n\n"
        f"```json\n{json.dumps(plan, indent=2)}\n```"
    )


def agent_replies(plan_1: dict, plan_2: dict) -> list[str]:
    def call(tool: str, arguments: dict) -> str:
        return json.dumps({"tool_name": tool, "arguments": arguments})

    return [
        "THOUGHT:\n"
        "* This is the first step, so there is no run_evals_tool result yet.\n"
        "* I am not allowed to call final_answer_tool. I will evaluate the itinerary first.\n"
        f"ACTION: {call('run_evals_tool', {'travel_plan': plan_1})}",

        "THOUGHT:\n"
        '* The last run_evals_tool result has "success": false.\n'
        "* Failure: the traveler feedback is not fully incorporated, because 2026-09-16 has only one activity.\n"
        "* I am not allowed to call final_answer_tool. I need another activity on 2026-09-16.\n"
        f"ACTION: {call('get_activities_by_date_tool', {'date': '2026-09-16', 'city': 'Port Juniper'})}",

        "THOUGHT:\n"
        '* "success" is still false from the last run_evals_tool call, so final_answer_tool is not allowed.\n'
        "* 2026-09-16 is a thunderstorm day. The kayak tour and the garden sketch session are outdoors with no "
        "backup.\n"
        "* The Pier Market Food Crawl (11:00-12:30) moves indoors in case of rain, does not overlap the film "
        "night, and matches both travelers. It costs 18.\n"
        f"ACTION: {call('calculator_tool', {'input_expression': '96 + 18'})}",

        "THOUGHT:\n"
        "* The new total is 114, within the budget of 120.\n"
        "* I added the market to 2026-09-16 and set total_cost to 114. Now I must run the evaluations again.\n"
        f"ACTION: {call('run_evals_tool', {'travel_plan': plan_2})}",

        "THOUGHT:\n"
        '* The last run_evals_tool result has "success": true and no failures.\n'
        "* I am allowed to call final_answer_tool.\n"
        f"ACTION: {call('final_answer_tool', {'final_output': plan_2})}",
    ]


def weather_replies(data: TravelData) -> dict[str, str]:
    """One scripted weather-judge reply per activity, keyed on the judge's "Activity:" line."""
    replies = {}
    for activity_id, (rule, kind, label) in WEATHER_VERDICTS.items():
        record = data.activity_by_id(activity_id)
        condition = data.weather_for(record["start_time"][:10], data.city)["condition"]
        weather_line = (
            f"The weather is {condition}, which matches a rainy or thunderstorm condition"
            if label == "IS_INCOMPATIBLE" else
            f"The weather is {condition}, which is neither rainy nor thunderstorm" if kind == "OUTDOOR" else
            "Indoor activities are compatible with any weather"
        )
        replies[f"Activity: {record['name']}\n"] = (
            f"REASONING:\n* {_RULE_TEXT[rule]} ({rule}).\n* Activity is classified as {kind}.\n"
            f"* {weather_line}.\n\nFINAL ANSWER: {label}"
        )
    return replies


FEEDBACK_PARTIAL = (
    "ANALYSIS:\n* 2026-09-14: 2 activities, meets the request.\n* 2026-09-15: 3 activities, meets the request.\n"
    "* 2026-09-16: 1 activity, does not meet the request.\n\n"
    "FINAL OUTPUT:\nPARTIALLY_INCORPORATED\n"
    "REASON: The last day has only one activity, so the request is met on two of three days."
)
FEEDBACK_FULL = (
    "ANALYSIS:\n* 2026-09-14: 2 activities.\n* 2026-09-15: 3 activities.\n* 2026-09-16: 2 activities.\n\n"
    "FINAL OUTPUT:\nFULLY_INCORPORATED\n"
    "REASON: Every day now has at least two activities."
)


def scripted_model(data: TravelData | None = None) -> ScriptedModel:
    """The fake model for the Port Juniper demo trip."""
    data = data or port_juniper()
    plan_1, plan_2 = build_plan(data, data.city, PLAN_1), build_plan(data, data.city, PLAN_2)
    return ScriptedModel(
        replies={
            "planner": [planner_reply(plan_1)],
            "revision_agent": agent_replies(plan_1, plan_2),
            # first check, the agent's two run_evals_tool calls, then the re-check
            "feedback_judge": [FEEDBACK_PARTIAL, FEEDBACK_PARTIAL, FEEDBACK_FULL, FEEDBACK_FULL],
        },
        by_marker={"weather_judge": weather_replies(data)},
    )
