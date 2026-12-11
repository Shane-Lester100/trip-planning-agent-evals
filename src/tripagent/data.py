"""Travel data: an in-memory weather and activities API, plus a synthetic city.

``TravelData`` answers the three questions the agent needs: the forecast for a
date, the activities on a date, and the source record for an activity ID.

Port Juniper is invented for this repo. Every venue, event, description and
price below is synthetic. Descriptions say plainly whether an event is indoors,
outdoors, or outdoors with an indoor backup, because that is what the weather
judge reads.
"""
from __future__ import annotations

import copy
import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class PromptExamples:
    """Records the prompts quote as examples.

    The weather judge's few-shot examples need an outdoor description with no
    backup, an indoor one, and an outdoor one with an indoor backup. The
    revision agent's prompt shows one activity record and uses one activity_id
    in its itinerary skeleton.
    """

    outdoor_example: str
    indoor_example: str
    backup_example: str
    example_activity_id: str
    schema_activity_id: str


class TravelData:
    """Weather forecasts and an activity calendar for one city."""

    def __init__(self, city: str, forecasts: list[dict], activities: list[dict], examples: PromptExamples):
        self.city = city
        self._forecasts = {f["date"]: f for f in forecasts}
        self._activities = list(activities)
        self._by_id = {a["activity_id"]: a for a in self._activities}
        self.examples = examples

    def _covers(self, city: str) -> bool:
        return city == self.city

    def weather_for(self, date: str | dt.date, city: str) -> dict | None:
        """The forecast record for one date, or None if the city or date is not covered."""
        if not self._covers(city):
            return None
        record = self._forecasts.get(str(date))
        return copy.deepcopy(record) if record else None

    def activities_for(self, date: str | dt.date, city: str) -> list[dict]:
        """Every activity that starts on ``date`` (YYYY-MM-DD) in ``city``."""
        if not self._covers(city):
            return []
        day = str(date)
        return [copy.deepcopy(a) for a in self._activities if a["start_time"].startswith(day)]

    def activity_by_id(self, activity_id: str) -> dict | None:
        """The source record for an activity ID, or None if no such activity exists."""
        record = self._by_id.get(activity_id)
        return copy.deepcopy(record) if record else None


# --------------------------------------------------------- Port Juniper

CITY = "Port Juniper"


def _forecast(date: str, temperature: int, condition: str, description: str) -> dict:
    return {"date": date, "city": CITY, "temperature": temperature, "temperature_unit": "celsius",
            "condition": condition, "description": description}


def _activity(activity_id: str, name: str, start: str, end: str, location: str,
              description: str, price: int, interests: list[str]) -> dict:
    day = activity_id[len("event-"):len("event-") + 10]
    return {"activity_id": activity_id, "name": name, "start_time": f"{day} {start}", "end_time": f"{day} {end}",
            "location": location, "description": description, "price": price, "related_interests": interests}


FORECASTS: list[dict] = [
    _forecast("2026-09-14", 24, "clear",
              "Sunny and dry, with a light breeze off the harbor. A good day to be outside."),
    _forecast("2026-09-15", 22, "partly cloudy",
              "Clouds drift over the bay through the day, with no rain expected."),
    _forecast("2026-09-16", 18, "thunderstorm",
              "Thunderstorms roll in from the west by late morning, bringing heavy rain and gusty wind into the evening."),
    _forecast("2026-09-17", 17, "rainy",
              "Steady rain from morning to night, heaviest after lunch."),
    _forecast("2026-09-18", 21, "clear",
              "Clear skies return once the storms move out to sea."),
]

ACTIVITIES: list[dict] = [
    # 2026-09-14, clear
    _activity("event-2026-09-14-0", "Harbor Sunrise Photo Walk", "07:00", "09:00", "Juniper Pier, Port Juniper",
              "Walk the length of Juniper Pier at sunrise with a local photographer who shares tips on framing "
              "fishing boats in the early light. This is an outdoor event, so bring a warm layer.",
              12, ["photography", "hiking"]),
    _activity("event-2026-09-14-1", "Dockside Fish Taco Class", "11:30", "13:00",
              "Saltbox Kitchen, 4 Wharf Row, Port Juniper",
              "Cook and eat a lunch of grilled fish tacos with fresh salsa, led by the Saltbox Kitchen chef. "
              "Held indoors in the Saltbox teaching kitchen, with all ingredients provided.",
              24, ["cooking"]),
    _activity("event-2026-09-14-2", "Lighthouse Park Jazz", "15:00", "17:00", "Cape Lantern Park, Port Juniper",
              "A jazz trio plays on the lawn beside the Cape Lantern lighthouse, under the open sky. Bring a "
              "blanket. This is an outdoor concert with no covered seating.",
              15, ["music"]),
    _activity("event-2026-09-14-3", "Open Mic at The Tin Cup", "19:30", "21:30",
              "The Tin Cup Cafe, 18 Ferry Lane, Port Juniper",
              "Comedians, poets and storytellers take turns at the microphone in a small harbor-side cafe. "
              "Sign up to perform or just listen. Indoor event.",
              8, ["comedy", "reading", "writing"]),
    # 2026-09-15, partly cloudy
    _activity("event-2026-09-15-0", "Robotics Makers Morning", "09:00", "11:00",
              "Foundry Lab, 210 Mill Street, Port Juniper",
              "Local makers demo small robots and 3D-printed parts, then help visitors program a simple rover. "
              "Held indoors at the Foundry Lab.",
              16, ["technology"]),
    _activity("event-2026-09-15-1", "Mural Alley Sketch Walk", "11:30", "13:00", "Old Rope Street, Port Juniper",
              "A guided walk past the murals of Old Rope Street, with stops to sketch and photograph each wall. "
              "This is an outdoor walking tour.",
              10, ["art", "photography"]),
    _activity("event-2026-09-15-2", "Juniper Ridge Trail Hike", "14:00", "17:00",
              "Juniper Ridge Trailhead, Port Juniper",
              "A guided 8 km hike along the ridge above town, with wide views across the bay. Outdoor event; "
              "wear sturdy shoes.",
              6, ["hiking", "fitness"]),
    _activity("event-2026-09-15-3", "Pasta and Paint Night", "18:30", "20:30",
              "Studio Brava, 9 Canal Street, Port Juniper",
              "Make fresh pasta with a chef, then paint a still life of the table while it cooks. Held indoors "
              "at Studio Brava, with all materials included.",
              26, ["art", "cooking"]),
    # 2026-09-16, thunderstorm
    _activity("event-2026-09-16-0", "Inlet Kayak Tour", "08:00", "10:00", "Juniper Inlet Boathouse, Port Juniper",
              "Paddle the calm water of Juniper Inlet with a guide and look for harbor seals. Outdoor event on "
              "open water.",
              28, ["sports", "fitness"]),
    _activity("event-2026-09-16-1", "Pier Market Food Crawl", "11:00", "12:30", "Pier Plaza, Port Juniper",
              "Taste your way through the Wednesday food market while street musicians play. The market is held "
              "outdoors on Pier Plaza; in case of rain, the market will move indoors to the Pier 3 Warehouse.",
              18, ["cooking", "music"]),
    _activity("event-2026-09-16-2", "Botanic Garden Sketch Session", "14:00", "16:00",
              "Port Juniper Botanic Garden",
              "Sketch flowers and trees among the open-air garden beds with a botanical illustrator. Outdoor "
              "event with no covered space.",
              9, ["art", "gardening"]),
    _activity("event-2026-09-16-3", "Indie Film and Synth Night", "19:00", "21:30",
              "Bayside Cinema, 2 Harbor Road, Port Juniper",
              "Short indie science fiction films with a live synthesizer score, followed by a talk with the "
              "filmmakers about the gear they used. Indoor event at the Bayside Cinema.",
              12, ["movies", "music", "technology"]),
    # 2026-09-17, rainy
    _activity("event-2026-09-17-0", "Lantern Press Poetry Workshop", "10:00", "12:00",
              "Lantern Press Bookshop, 31 Quay Street, Port Juniper",
              "Write short poems from a visiting poet's prompts, then share them over tea in the bookshop's back "
              "room. Notebooks and pens are provided. (Indoor event)",
              14, ["writing", "reading"]),
    _activity("event-2026-09-17-1", "Wheel-Throwing Pottery Class", "13:00", "15:00",
              "Kiln & Co., 5 Clay Lane, Port Juniper",
              "Learn to center clay and throw a small bowl on the potter's wheel. Held indoors at the Kiln & Co. "
              "studio; aprons provided.",
              22, ["art"]),
    _activity("event-2026-09-17-2", "Evening Sailing Lesson", "17:00", "19:00",
              "Juniper Yacht Club Dock, Port Juniper",
              "Learn to trim sails and steer a small keelboat with an instructor. Outdoor event on the water.",
              30, ["sports"]),
    # 2026-09-18, clear
    _activity("event-2026-09-18-0", "Community Garden Workday", "09:00", "11:00",
              "Elm Street Community Garden, Port Juniper",
              "Help plant fall vegetables and learn composting basics from the garden volunteers. Outdoor event; "
              "gloves provided.",
              0, ["gardening"]),
    _activity("event-2026-09-18-1", "Bayview Park Tennis Mixer", "12:00", "14:00", "Bayview Park Courts, Port Juniper",
              "Rotate through friendly doubles games with players of every level on the outdoor courts at Bayview "
              "Park. Rackets are available to borrow, and a live DJ keeps the pace up. Good for tennis and "
              "fitness fans.",
              10, ["tennis", "fitness", "music"]),
    _activity("event-2026-09-18-2", "Salsa in the Square", "17:00", "19:00", "Market Square, Port Juniper",
              "Dance to a live salsa band under string lights in Market Square, with a short lesson for beginners "
              "at the start. The event is held outdoors; in case of rain, we move indoors to the Market Hall "
              "ballroom.",
              12, ["dancing", "music"]),
    _activity("event-2026-09-18-3", "Harbor Steps Street Theatre", "19:30", "21:30",
              "Harbor Steps Amphitheater, Port Juniper",
              "A traveling troupe performs short comic plays on the stone seats of the open-air Harbor Steps "
              "amphitheater. This is an outdoor performance with no covered seating.",
              5, ["theatre", "comedy"]),
]

_BY_ID = {a["activity_id"]: a for a in ACTIVITIES}

EXAMPLES = PromptExamples(
    outdoor_example=_BY_ID["event-2026-09-18-3"]["description"],
    indoor_example=_BY_ID["event-2026-09-17-0"]["description"],
    backup_example=_BY_ID["event-2026-09-18-2"]["description"],
    example_activity_id="event-2026-09-18-1",
    schema_activity_id="event-2026-09-14-1",
)

DEMO_VACATION_INFO: dict = {
    "travelers": [
        {"name": "Nadia", "age": 34, "interests": ["photography", "cooking", "hiking", "technology"]},
        {"name": "Owen", "age": 29, "interests": ["music", "art", "comedy", "reading"]},
    ],
    "destination": CITY,
    "date_of_arrival": "2026-09-14",
    "date_of_departure": "2026-09-16",
    "budget": 120,
}

DEMO_FEEDBACK = "I want to have at least two activities per day."


def port_juniper() -> TravelData:
    """The synthetic Port Juniper dataset used by the demo and the tests."""
    return TravelData(CITY, copy.deepcopy(FORECASTS), copy.deepcopy(ACTIVITIES), EXAMPLES)
