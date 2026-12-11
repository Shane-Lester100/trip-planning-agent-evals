"""The four tools the revision agent can call.

Tool and argument names match the ones Shane's revision prompt teaches the
model: ``calculator_tool(input_expression)``, ``get_activities_by_date_tool
(date, city)``, ``run_evals_tool(travel_plan)`` and ``final_answer_tool
(final_output)``. The activities lookup is Shane's tool; the other three are
small stand-ins.
"""
from __future__ import annotations

import ast
import operator
from typing import Callable

from .data import TravelData
from .evals import EvalReport, Evaluator
from .models import Activity, TravelPlan

TOOL_NAMES = ("calculator_tool", "get_activities_by_date_tool", "run_evals_tool", "final_answer_tool")

_BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
           ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def calculate(expression: str) -> float:
    """Evaluate plain arithmetic ("110 + 15", "(10+10)/2") and return a float.

    The expression is parsed with ``ast`` and only numbers, parentheses and
    + - * / // % ** are allowed, so nothing reaches ``eval``.
    """

    def walk(node: ast.AST) -> float:
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
            return _UNARY[type(node.op)](walk(node.operand))
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            left, right = walk(node.left), walk(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 64:
                raise ValueError("exponent too large")
            return _BINARY[type(node.op)](left, right)
        raise ValueError(f"only arithmetic is allowed: {expression!r}")

    try:
        tree = ast.parse(str(expression).strip(), mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"not an arithmetic expression: {expression!r}") from exc
    return float(walk(tree.body))


class Toolbox:
    """The agent's tools, bound to one trip's data and evaluator."""

    def __init__(self, data: TravelData, evaluator: Evaluator):
        self.data = data
        self.evaluator = evaluator
        self.last_report: EvalReport | None = None

    def calculator_tool(self, input_expression: str) -> float:
        """Evaluates a mathematical expression and returns the result as a float."""
        return calculate(input_expression)

    def get_activities_by_date_tool(self, date: str, city: str) -> list[dict]:
        """Gets all the activities given a date and city

        Args:
            date (str): The date to retrieve activities for, in "YYYY-MM-DD" format
                (e.g., "2026-09-14").
            city (str): The name of the city where activities are taking place
                (e.g., "Port Juniper").

        Returns:
            List[dict] that contains the following schema:
                activity_id: str,
                name: str,
                start_time: YYYY-MM-DD HH:MM
                end_time YYYY-MM-DD HH:MM
                location: str,
                description: str
                price: int
                related_interests: [str, str]
        """
        resp = self.data.activities_for(date=date, city=city)
        return [Activity.model_validate(activity).model_dump() for activity in resp]

    def run_evals_tool(self, travel_plan: dict | TravelPlan) -> dict:
        """Runs every evaluation check on a travel plan and returns success and the failures."""
        plan = travel_plan if isinstance(travel_plan, TravelPlan) else TravelPlan.model_validate(travel_plan)
        self.last_report = self.evaluator.run(plan)
        return {"success": self.last_report.success, "failures": self.last_report.failures}

    def final_answer_tool(self, final_output: dict | TravelPlan) -> TravelPlan:
        """Returns the final travel plan."""
        return final_output if isinstance(final_output, TravelPlan) else TravelPlan.model_validate(final_output)

    def by_name(self) -> dict[str, Callable]:
        return {name: getattr(self, name) for name in TOOL_NAMES}
