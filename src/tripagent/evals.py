"""The seven evaluation checks and the evaluator that runs them.

Five checks have one right answer, so they are plain code. Two need someone to
read free text, so an LLM judge makes the call:

* weather compatibility uses Shane's judge prompt (``prompts/weather_judge.md``):
  ordered rules for classifying an activity as indoor or outdoor, then a
  verdict for the day's weather, with four worked examples;
* traveler feedback uses a stand-in judge prompt (``prompts/feedback_judge.md``).

Checks run in a fixed order and report a message when they fail. The agent
sees only ``success`` and the list of failure messages.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from . import prompts
from .data import TravelData
from .llm import ChatModel
from .models import Activity, TravelPlan, VacationInfo


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    message: str = ""


@dataclass
class EvalReport:
    results: list[CheckResult] = field(default_factory=list)

    @property
    def success(self) -> bool:
        return all(r.passed for r in self.results)

    @property
    def failures(self) -> list[str]:
        return [r.message for r in self.results if not r.passed]

    @property
    def passed_count(self) -> int:
        return sum(r.passed for r in self.results)

    def outcome(self) -> dict[str, bool]:
        return {r.name: r.passed for r in self.results}


@dataclass
class EvalContext:
    vacation_info: VacationInfo
    data: TravelData
    model: ChatModel | None = None
    traveler_feedback: str | None = None


# ----------------------------------------------------------- code checks


def dates_match_request(ctx: EvalContext, plan: TravelPlan) -> str | None:
    vi = ctx.vacation_info
    if plan.start_date != vi.date_of_arrival or plan.end_date != vi.date_of_departure:
        return (f"Plan dates {plan.start_date} to {plan.end_date} do not match the trip dates "
                f"{vi.date_of_arrival} to {vi.date_of_departure}")
    if plan.start_date > plan.end_date:
        return f"Plan starts after it ends: {plan.start_date} > {plan.end_date}"
    return None


def total_cost_is_accurate(ctx: EvalContext, plan: TravelPlan) -> str | None:
    calculated = sum(a.price for a in plan.activities())
    if calculated != int(plan.total_cost):
        # The revision prompt's COST MISMATCH RULE quotes this exact wording:
        # X is the calculated total, Y is the stated total_cost.
        return f"Stated total cost does not match calculated total cost: {calculated} != {int(plan.total_cost)}"
    return None


def activities_exist_in_data(ctx: EvalContext, plan: TravelPlan) -> str | None:
    """Anti-hallucination: every activity must be a real record, copied exactly."""
    unknown, altered = [], []
    for activity in plan.activities():
        record = ctx.data.activity_by_id(activity.activity_id)
        if record is None:
            unknown.append(activity.activity_id)
        elif Activity.model_validate(record) != activity:
            altered.append(activity.activity_id)
    if unknown or altered:
        return f"Activity IDs not in the data: {unknown}. Activities that differ from the source record: {altered}"
    return None


def interests_covered(ctx: EvalContext, plan: TravelPlan) -> str | None:
    unmatched = [
        t.name for t in ctx.vacation_info.travelers
        if not any(set(t.interests) & set(a.related_interests) for a in plan.activities())
    ]
    if unmatched:
        return f"No activity matches the interests of: {unmatched}"
    return None


def within_budget(ctx: EvalContext, plan: TravelPlan) -> str | None:
    if int(plan.total_cost) > ctx.vacation_info.budget:
        return f"Total cost {plan.total_cost} is over the budget of {ctx.vacation_info.budget}"
    return None


# ----------------------------------------------------------- judge checks


class JudgeReplyError(ValueError):
    """The judge's reply has no readable verdict."""


def weather_judge_prompt(data: TravelData) -> str:
    ex = data.examples
    return prompts.render("weather_judge", outdoor_example=ex.outdoor_example,
                          indoor_example=ex.indoor_example, backup_example=ex.backup_example)


def read_weather_verdict(reply: str) -> bool:
    """True for IS_COMPATIBLE, False for IS_INCOMPATIBLE.

    Only the text after the last "FINAL ANSWER:" counts (the whole reply if
    there is none), so labels mentioned while reasoning are ignored.
    """
    tail = reply.rsplit("FINAL ANSWER:", 1)[-1]
    compatible, incompatible = "IS_COMPATIBLE" in tail, "IS_INCOMPATIBLE" in tail
    if compatible != incompatible:
        return compatible
    raise JudgeReplyError(f"no single weather verdict in: {tail.strip()[:200]!r}")


def weather_compatible(ctx: EvalContext, plan: TravelPlan) -> str | None:
    """Ask the weather judge about every activity, on every day."""
    if ctx.model is None:
        raise ValueError("the weather check needs a chat model")
    system = weather_judge_prompt(ctx.data)
    incompatible, unreadable = [], []
    for day in plan.itinerary_days:
        for rec in day.activity_recommendations:
            a = rec.activity
            user = f"Activity: {a.name}\nDescription: {a.description}\nWeather Condition: {day.weather.condition}"
            reply = ctx.model.complete([{"role": "system", "content": system}, {"role": "user", "content": user}],
                                       role="weather_judge")
            try:
                if not read_weather_verdict(reply):
                    incompatible.append(a.name)
            except JudgeReplyError:
                unreadable.append(a.name)
    problems = []
    if incompatible:
        problems.append(f"Activities that do not suit the day's weather: {incompatible}")
    if unreadable:
        problems.append(f"Weather judge gave no clear verdict for: {unreadable}")
    return ". ".join(problems) or None


def read_feedback_verdict(reply: str) -> tuple[bool, str]:
    """(fully incorporated?, the verdict text after the last "FINAL OUTPUT:")."""
    if "FINAL OUTPUT:" not in reply:
        raise JudgeReplyError(f"no FINAL OUTPUT section in: {reply.strip()[:200]!r}")
    tail = reply.rsplit("FINAL OUTPUT:", 1)[-1].strip()
    return "FULLY_INCORPORATED" in tail, tail


def feedback_incorporated(ctx: EvalContext, plan: TravelPlan) -> str | None:
    if ctx.model is None:
        raise ValueError("the feedback check needs a chat model")
    user = f"Traveler feedback: {ctx.traveler_feedback}\n\nRevised travel plan (JSON):\n{plan.model_dump_json()}"
    reply = ctx.model.complete(
        [{"role": "system", "content": prompts.load("feedback_judge")}, {"role": "user", "content": user}],
        role="feedback_judge",
    )
    try:
        fully, verdict = read_feedback_verdict(reply)
    except JudgeReplyError as exc:
        return f"Feedback judge gave no clear verdict: {exc}"
    return None if fully else f"Traveler feedback is not fully incorporated. Judge said: {verdict}"


# -------------------------------------------------------------- evaluator

Check = Callable[[EvalContext, TravelPlan], "str | None"]

CHECKS: tuple[tuple[str, Check], ...] = (
    ("dates_match_request", dates_match_request),
    ("total_cost_is_accurate", total_cost_is_accurate),
    ("activities_exist_in_data", activities_exist_in_data),
    ("interests_covered", interests_covered),
    ("within_budget", within_budget),
    ("weather_compatible", weather_compatible),
    ("feedback_incorporated", feedback_incorporated),
)


class Evaluator:
    """Runs the checks in order. The feedback check runs only when there is feedback."""

    def __init__(self, vacation_info: VacationInfo, data: TravelData, model: ChatModel | None,
                 traveler_feedback: str | None = None):
        self.ctx = EvalContext(vacation_info, data, model, traveler_feedback)

    @property
    def check_names(self) -> list[str]:
        return [name for name, _ in self._active()]

    def _active(self) -> list[tuple[str, Check]]:
        return [(n, fn) for n, fn in CHECKS if n != "feedback_incorporated" or self.ctx.traveler_feedback]

    def run(self, plan: TravelPlan) -> EvalReport:
        results = []
        for name, check in self._active():
            message = check(self.ctx, plan)
            results.append(CheckResult(name, message is None, message or ""))
        return EvalReport(results)
