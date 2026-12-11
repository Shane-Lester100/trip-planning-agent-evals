"""Data models.

``VacationInfo`` is the validated trip request. ``TravelPlan`` and its parts
are what the planner writes and what every evaluation check reads.

The output models carry comments, not docstrings, on purpose: pydantic copies
class docstrings into the JSON schema, and that schema is pasted into the
planner and revision-agent prompts. Keeping it free of extra text keeps the
prompts exactly as they were in the original run.
"""
from __future__ import annotations

import datetime as dt
from enum import Enum

from pydantic import BaseModel


# The interest vocabulary shared by travelers and activities. No docstring, so
# the "Interest" entry in the JSON schema stays a bare list of values.
class Interest(str, Enum):
    ART = "art"
    COOKING = "cooking"
    COMEDY = "comedy"
    DANCING = "dancing"
    FITNESS = "fitness"
    GARDENING = "gardening"
    HIKING = "hiking"
    MOVIES = "movies"
    MUSIC = "music"
    PHOTOGRAPHY = "photography"
    READING = "reading"
    SPORTS = "sports"
    TECHNOLOGY = "technology"
    THEATRE = "theatre"
    TENNIS = "tennis"
    WRITING = "writing"


# ---------------------------------------------------------------- input


class Traveler(BaseModel):
    """One traveler. Interests must come from the ``Interest`` vocabulary."""

    name: str
    age: int
    interests: list[Interest]


class VacationInfo(BaseModel):
    """The trip request, validated before any model is called.

    Dates arrive as ``YYYY-MM-DD`` strings and are parsed into dates; an
    unknown interest, a malformed date or a missing field raises a
    ``pydantic.ValidationError``.
    """

    travelers: list[Traveler]
    destination: str
    date_of_arrival: dt.date
    date_of_departure: dt.date
    budget: int

    def trip_dates(self) -> list[dt.date]:
        """Every date from arrival to departure, both included."""
        days = (self.date_of_departure - self.date_of_arrival).days
        return [self.date_of_arrival + dt.timedelta(days=i) for i in range(days + 1)]


# --------------------------------------------------------------- output


class Weather(BaseModel):
    temperature: float
    temperature_unit: str
    condition: str


class Activity(BaseModel):
    activity_id: str
    name: str
    start_time: dt.datetime
    end_time: dt.datetime
    location: str
    description: str
    price: int
    related_interests: list[Interest]


class ActivityRecommendation(BaseModel):
    activity: Activity
    reasons_for_recommendation: list[str]


class ItineraryDay(BaseModel):
    date: dt.date
    weather: Weather
    activity_recommendations: list[ActivityRecommendation]


class TravelPlan(BaseModel):
    city: str
    start_date: dt.date
    end_date: dt.date
    total_cost: int
    itinerary_days: list[ItineraryDay]

    def activities(self) -> list[Activity]:
        """Every activity in the plan, in day order."""
        return [rec.activity for day in self.itinerary_days for rec in day.activity_recommendations]
