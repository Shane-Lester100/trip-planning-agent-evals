import copy
import datetime as dt

import pytest
from pydantic import ValidationError

from tripagent.data import DEMO_VACATION_INFO
from tripagent.models import Interest, TravelPlan, VacationInfo


def test_trip_request_is_parsed_into_typed_fields(vacation_info):
    assert vacation_info.date_of_arrival == dt.date(2026, 9, 14)
    assert vacation_info.travelers[0].interests[0] is Interest.PHOTOGRAPHY
    assert vacation_info.budget == 120
    assert vacation_info.trip_dates() == [dt.date(2026, 9, 14), dt.date(2026, 9, 15), dt.date(2026, 9, 16)]


@pytest.mark.parametrize(
    "path, bad_value",
    [
        (("travelers", 0, "interests", 0), "skydiving"),  # not in the interest vocabulary
        (("date_of_arrival",), "14/09/2026"),  # not an ISO date
        (("budget",), "a lot"),
        (("travelers", 1, "age"), "unknown"),
    ],
)
def test_invalid_trip_requests_are_rejected(path, bad_value):
    request = copy.deepcopy(DEMO_VACATION_INFO)
    target = request
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = bad_value
    with pytest.raises(ValidationError):
        VacationInfo.model_validate(request)


def test_missing_field_is_rejected():
    request = copy.deepcopy(DEMO_VACATION_INFO)
    del request["destination"]
    with pytest.raises(ValidationError):
        VacationInfo.model_validate(request)


def test_travel_plan_schema_carries_no_extra_descriptions():
    # The schema is pasted into two prompts, so docstrings on the output models would change those prompts.
    schema = TravelPlan.model_json_schema()
    assert list(schema["properties"]) == ["city", "start_date", "end_date", "total_cost", "itinerary_days"]
    assert "description" not in schema
    assert all("description" not in definition for definition in schema["$defs"].values())
    assert schema["$defs"]["Interest"]["enum"][:3] == ["art", "cooking", "comedy"]
