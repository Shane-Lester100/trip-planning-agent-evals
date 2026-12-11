"""Shared fixtures. Everything runs offline on the synthetic Port Juniper data."""
from __future__ import annotations

import copy

import pytest

from tripagent.data import DEMO_FEEDBACK, DEMO_VACATION_INFO, port_juniper
from tripagent.demo_script import PLAN_1, PLAN_2, build_plan, scripted_model
from tripagent.evals import Evaluator
from tripagent.models import VacationInfo
from tripagent.tools import Toolbox


@pytest.fixture
def data():
    return port_juniper()


@pytest.fixture
def vacation_info():
    return VacationInfo.model_validate(copy.deepcopy(DEMO_VACATION_INFO))


@pytest.fixture
def model(data):
    """The scripted fake model: hand-written replies, no API calls."""
    return scripted_model(data)


@pytest.fixture
def plan_1(data) -> dict:
    return build_plan(data, data.city, PLAN_1)


@pytest.fixture
def plan_2(data) -> dict:
    return build_plan(data, data.city, PLAN_2)


@pytest.fixture
def evaluator(vacation_info, data, model):
    return Evaluator(vacation_info, data, model, DEMO_FEEDBACK)


@pytest.fixture
def toolbox(data, evaluator):
    return Toolbox(data, evaluator)
