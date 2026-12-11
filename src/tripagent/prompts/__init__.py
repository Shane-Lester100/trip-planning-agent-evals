"""Prompt templates and a strict renderer.

Where each prompt comes from:

* ``itinerary_planner.md``, ``weather_judge.md`` and ``revision_agent.md`` are
  Shane Lester's prompts from the original course project, kept word for word,
  typos and spacing included, so this code sends the same text the original
  run did. The only edits: the spots that quoted the course's mock data (city,
  dates, example activities and forecast, the trip request, the JSON schema)
  are ``{{placeholders}}``, filled from whichever dataset is loaded.
* ``feedback_judge.md`` is a stand-in written for this repo.

Single braces are plain text. ``{INCLIMATE_WEATHER_CONDITIONS}`` in the
weather judge is part of the original wording: that prompt was never an
f-string, so the model saw those exact characters, and it still does.
"""
from __future__ import annotations

import re
from pathlib import Path

_DIR = Path(__file__).parent
_PLACEHOLDER = re.compile(r"\{\{([a-z_]+)\}\}")


def load(name: str) -> str:
    """Template text, without the single newline that ends the file."""
    text = (_DIR / f"{name}.md").read_text(encoding="utf-8")
    return text[:-1] if text.endswith("\n") else text


def placeholders(name: str) -> set[str]:
    return set(_PLACEHOLDER.findall(load(name)))


def render(name: str, **values: object) -> str:
    """Fill every ``{{placeholder}}``. A missing or unexpected value raises KeyError."""
    template = load(name)
    needed = set(_PLACEHOLDER.findall(template))
    missing, unexpected = needed - values.keys(), values.keys() - needed
    if missing or unexpected:
        raise KeyError(f"prompt {name!r}: missing {sorted(missing)}, unexpected {sorted(unexpected)}")
    return _PLACEHOLDER.sub(lambda m: str(values[m.group(1)]), template)
