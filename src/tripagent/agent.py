"""The itinerary planner and the ReAct revision agent.

``ItineraryPlanner`` sends Shane's chain-of-thought planning prompt, with the
trip request, weather and activities pasted in, and reads the JSON plan that
follows FINAL OUTPUT.

``RevisionAgent`` runs the THOUGHT / ACTION / OBSERVATION loop that Shane's
revision prompt describes. Each reply must end with one ACTION: a JSON tool
call. The loop runs the tool and sends back an OBSERVATION. Shane's prompt
tells the agent it may call ``final_answer_tool`` only right after a
``run_evals_tool`` call that returned ``"success": true``; the loop enforces
the same rule in code, so a plan that has not passed every check on its
latest version cannot be returned.
"""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from enum import Enum

from pydantic import ValidationError

from . import prompts
from .data import TravelData
from .llm import ChatModel
from .models import TravelPlan, VacationInfo
from .tools import TOOL_NAMES, Toolbox

# ------------------------------------------------------------------ planner


class ItineraryPlanner:
    def __init__(self, model: ChatModel, data: TravelData):
        self.model = model
        self.data = data

    def system_prompt(self, vacation_info: VacationInfo) -> str:
        city = vacation_info.destination
        days = [d.isoformat() for d in vacation_info.trip_dates()]
        weather = [w for w in (self.data.weather_for(d, city) for d in days) if w is not None]
        activities = [a for d in days for a in self.data.activities_for(d, city)]
        return prompts.render(
            "itinerary_planner",
            vacation_info=vacation_info.model_dump_json(indent=2),
            travel_plan_schema=json.dumps(TravelPlan.model_json_schema(), indent=2),
            weather_data=json.dumps(weather, indent=2, default=str),
            activity_data=json.dumps(activities, indent=2, default=str),
        )

    def plan(self, vacation_info: VacationInfo) -> TravelPlan:
        messages = [
            {"role": "system", "content": self.system_prompt(vacation_info)},
            {"role": "user", "content": vacation_info.model_dump_json(indent=2)},
        ]
        return parse_travel_plan(self.model.complete(messages, role="planner"))


def parse_travel_plan(reply: str) -> TravelPlan:
    """Read the plan from the ```json block after FINAL OUTPUT (or the whole reply if there is no block)."""
    text = (reply or "").strip()
    if "```json" in text:
        text = text.split("```json")[1].split("```")[0].strip()
    return TravelPlan.model_validate_json(text)


# ------------------------------------------------------- revision prompt


def output_schema(example_activity_id: str) -> dict:
    """The itinerary skeleton Shane's revision prompt uses in its tool examples."""
    return {
        "city": "string",
        "start_date": "YYYY-MM-DD",
        "end_date": "YYYY-MM-DD",
        "total_cost": 0,
        "itinerary_days": [{
            "date": "YYYY-MM-DD",
            "weather": {"temperature": 0, "temperature_unit": "string", "condition": "string"},
            "activity_recommendations": [{
                "activity": {
                    "activity_id": example_activity_id,
                    "name": "string",
                    "start_time": "YYYY-MM-DD HH:MM",
                    "end_time": "YYYY-MM-DD HH:MM",
                    "location": "string",
                    "description": "string",
                    "price": 0,
                    "related_interests": ["art", "cooking"],
                },
                "reasons_for_recommendation": ["string"],
            }],
        }],
    }


def revision_system_prompt(vacation_info: VacationInfo, data: TravelData, traveler_feedback: str) -> str:
    """Shane's ReAct prompt, with this trip's city, first day and examples filled in."""
    city, first_day = vacation_info.destination, vacation_info.date_of_arrival.isoformat()
    examples = data.examples
    return prompts.render(
        "revision_agent",
        example_date=first_day,
        city=city,
        example_day_activities=json.dumps(data.activities_for(first_day, city)),
        output_schema=json.dumps(output_schema(examples.schema_activity_id)),
        traveler_feedback=traveler_feedback,
        travel_plan_schema=json.dumps(TravelPlan.model_json_schema(), indent=2),
        example_forecast=json.dumps(data.weather_for(first_day, city)),
        example_activity=json.dumps(data.activity_by_id(examples.example_activity_id)),
    )


# ------------------------------------------------------- action parsing


class ActionError(ValueError):
    """The reply has no usable ACTION."""


def balanced_json_object(text: str) -> object:
    """Parse the first JSON object in ``text``, closing brackets the model forgot.

    Long tool calls sometimes end with a bracket missing, for example ``]}}}}``
    where ``]}]}}}`` was meant. When a closer does not match the innermost open
    bracket, the brackets opened after its partner are closed first; anything
    still open at the end is closed too. Text after the object is ignored.
    """
    start = text.find("{")
    if start < 0:
        raise ActionError("the ACTION has no JSON object")
    out: list[str] = []
    stack: list[str] = []
    in_string = escaped = False
    for ch in text[start:]:
        if in_string:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch in "{[":
            stack.append(ch)
        elif ch in "}]":
            opener = "{" if ch == "}" else "["
            if opener not in stack:
                continue  # a stray closer
            while stack[-1] != opener:
                out.append("}" if stack.pop() == "{" else "]")
            stack.pop()
            out.append(ch)
            if not stack:
                break
            continue
        out.append(ch)
    out.extend("}" if opener == "{" else "]" for opener in reversed(stack))
    try:
        return json.loads("".join(out))
    except json.JSONDecodeError as exc:
        raise ActionError(f"the ACTION JSON could not be read ({exc.msg})") from exc


def parse_action(reply: str) -> tuple[str, dict]:
    """(tool name, arguments) from the first ``ACTION: {...}`` in a reply."""
    if "ACTION:" not in reply:
        raise ActionError("No ACTION found. End every reply with ACTION: and one JSON tool call.")
    call = balanced_json_object(reply.split("ACTION:", 1)[1])
    if not isinstance(call, dict) or not isinstance(call.get("tool_name"), str):
        raise ActionError('The ACTION must look like {"tool_name": "...", "arguments": {...}}.')
    arguments = call.get("arguments", {})
    if not isinstance(arguments, dict):
        raise ActionError("The ACTION arguments must be a JSON object.")
    return call["tool_name"], arguments


def _to_json(value: object) -> str:
    def default(obj: object) -> object:
        if isinstance(obj, (dt.date, dt.datetime)):
            return obj.isoformat()
        if isinstance(obj, Enum):
            return obj.value
        if isinstance(obj, TravelPlan):
            return obj.model_dump(mode="json")
        return str(obj)

    return json.dumps(value, default=default, ensure_ascii=False)


# -------------------------------------------------------- revision agent


@dataclass
class Step:
    number: int
    reply: str
    tool: str | None = None
    arguments: dict = field(default_factory=dict)
    observation: str | None = None  # None only for the accepted final answer
    result: object = None  # what the tool returned, when it ran


@dataclass
class RevisionResult:
    plan: TravelPlan
    steps: list[Step]


class AgentDidNotFinish(RuntimeError):
    def __init__(self, message: str, steps: list[Step]):
        super().__init__(message)
        self.steps = steps


class RevisionAgent:
    """ReAct loop over the four tools, with a code-level finish gate."""

    def __init__(self, model: ChatModel, toolbox: Toolbox, system_prompt: str, max_steps: int = 15):
        self.model = model
        self.toolbox = toolbox
        self.system_prompt = system_prompt
        self.max_steps = max_steps

    def run(self, plan: TravelPlan) -> RevisionResult:
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": f"Here is the itinerary for revision:\n{plan.model_dump_json()}"},
        ]
        tools = self.toolbox.by_name()
        steps: list[Step] = []
        last_eval: tuple[TravelPlan, bool] | None = None  # (plan, success) from the previous step's run_evals_tool

        for number in range(1, self.max_steps + 1):
            reply = self.model.complete(messages, role="revision_agent")
            messages.append({"role": "assistant", "content": reply})
            step = Step(number, reply)
            steps.append(step)
            evaluated, last_eval = last_eval, None  # the gate only looks one step back

            try:
                step.tool, step.arguments = parse_action(reply)
            except ActionError as exc:
                step.observation = f"OBSERVATION: {exc}"
            else:
                if step.tool == "final_answer_tool":
                    accepted, why = self._gate(step.arguments, evaluated)
                    if accepted is not None:
                        step.result = accepted
                        return RevisionResult(accepted, steps)
                    step.observation = (
                        f"OBSERVATION: final_answer_tool refused: {why}. Call run_evals_tool on this exact "
                        'plan, and call final_answer_tool only after it returns "success": true.'
                    )
                elif step.tool in tools:
                    try:
                        step.result = tools[step.tool](**step.arguments)
                    except (ValidationError, TypeError, ValueError, KeyError) as exc:
                        step.observation = f"OBSERVATION: Tool {step.tool} failed: {exc}"
                    else:
                        step.observation = (
                            f"OBSERVATION: Tool {step.tool} called successfully with response: {_to_json(step.result)}"
                        )
                        if step.tool == "run_evals_tool":
                            submitted = step.arguments["travel_plan"]
                            plan_seen = submitted if isinstance(submitted, TravelPlan) else TravelPlan.model_validate(submitted)
                            last_eval = (plan_seen, bool(step.result["success"]))
                else:
                    step.observation = f"OBSERVATION: Unknown tool {step.tool!r}. Use one of: {', '.join(TOOL_NAMES)}."
            messages.append({"role": "user", "content": step.observation})

        raise AgentDidNotFinish(f"No plan passed run_evals_tool and was submitted within {self.max_steps} steps.", steps)

    @staticmethod
    def _gate(arguments: dict, evaluated: tuple[TravelPlan, bool] | None) -> tuple[TravelPlan | None, str]:
        """Accept the final answer only if the previous step ran run_evals_tool on it and passed."""
        try:
            plan = TravelPlan.model_validate(arguments.get("final_output", arguments))
        except ValidationError as exc:
            return None, f"the plan is not valid ({exc.error_count()} validation errors)"
        if evaluated is None:
            return None, "the previous step was not a run_evals_tool call"
        evaluated_plan, success = evaluated
        if not success:
            return None, 'the last run_evals_tool call returned "success": false'
        if plan != evaluated_plan:
            return None, "this plan is not the one that just passed run_evals_tool"
        return plan, ""
