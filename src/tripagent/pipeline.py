"""Plan, evaluate, revise, re-check: the whole run in one call."""
from __future__ import annotations

from dataclasses import dataclass

from .agent import ItineraryPlanner, RevisionAgent, RevisionResult, revision_system_prompt
from .data import TravelData
from .evals import EvalReport, Evaluator
from .llm import ChatModel
from .models import TravelPlan, VacationInfo
from .tools import Toolbox


@dataclass
class TripRun:
    vacation_info: VacationInfo
    first_plan: TravelPlan
    first_report: EvalReport
    revision: RevisionResult
    final_report: EvalReport

    @property
    def final_plan(self) -> TravelPlan:
        return self.revision.plan


def run_trip(vacation_info: VacationInfo, data: TravelData, model: ChatModel, traveler_feedback: str,
             max_steps: int = 15) -> TripRun:
    """Draft a plan, check it, let the agent revise it until the checks pass, then check the result again."""
    first_plan = ItineraryPlanner(model, data).plan(vacation_info)
    evaluator = Evaluator(vacation_info, data, model, traveler_feedback)
    first_report = evaluator.run(first_plan)
    agent = RevisionAgent(model, Toolbox(data, evaluator),
                          revision_system_prompt(vacation_info, data, traveler_feedback), max_steps=max_steps)
    revision = agent.run(first_plan)
    final_report = evaluator.run(revision.plan)
    return TripRun(vacation_info, first_plan, first_report, revision, final_report)


def _count(plan: TravelPlan) -> str:
    per_day = ", ".join(str(len(day.activity_recommendations)) for day in plan.itinerary_days)
    return f"{len(plan.activities())} activities ({per_day} per day)"


def summarize(run: TripRun) -> str:
    """A plain-text account of the run."""
    vi = run.vacation_info
    lines = [
        f"Trip: {vi.destination}, {vi.date_of_arrival} to {vi.date_of_departure}, "
        f"{len(vi.travelers)} travelers, budget {vi.budget}",
        "",
        f"1. First plan: {_count(run.first_plan)}, total cost {run.first_plan.total_cost}",
        f"2. Checks on the first plan: {run.first_report.passed_count} of {len(run.first_report.results)} passed",
    ]
    lines += [f"   FAIL {r.name}: {' '.join(r.message.split())}" for r in run.first_report.results if not r.passed]
    lines.append("3. Revision agent (ReAct):")
    for step in run.revision.steps:
        if step.tool == "run_evals_tool" and isinstance(step.result, dict):
            outcome = f"success={str(step.result['success']).lower()}, {len(step.result['failures'])} failure(s)"
        elif step.tool == "get_activities_by_date_tool" and isinstance(step.result, list):
            outcome = f"{len(step.result)} activities on {step.arguments.get('date')}"
        elif step.tool == "calculator_tool" and step.result is not None:
            outcome = f"{step.arguments.get('input_expression')} = {step.result}"
        elif step.tool == "final_answer_tool" and step.observation is None:
            outcome = "accepted"
        else:
            outcome = (step.observation or "").removeprefix("OBSERVATION: ")[:90]
        lines.append(f"   step {step.number}  {str(step.tool):28s} {outcome}")
    final = run.final_plan
    lines += [
        f"4. Revised plan: {_count(final)}, total cost {final.total_cost} of {vi.budget}",
        f"5. Checks on the revised plan: {run.final_report.passed_count} of {len(run.final_report.results)} passed",
    ]
    lines += [f"   {'PASS' if r.passed else 'FAIL'} {r.name}" for r in run.final_report.results]
    return "\n".join(lines)
