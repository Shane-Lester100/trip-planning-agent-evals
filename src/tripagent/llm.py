"""Chat-model access behind one small interface.

Everything that needs a model calls ``model.complete(messages, role=...)``.
``role`` names the caller: ``planner``, ``revision_agent``, ``weather_judge``
or ``feedback_judge``.

* ``ScriptedModel`` is a fake for offline runs and tests. It returns replies
  written in advance and never calls an API.
* ``OpenAIChatModel`` calls a live model. It reads the key from the
  ``OPENAI_API_KEY`` environment variable and does not keep it.
"""
from __future__ import annotations

import os
from typing import Callable, Mapping, Protocol, Sequence

Message = Mapping[str, str]

# The models the original run used: a mid-size model for planning and the
# agent, the smallest for the weather judge (called once per activity), and
# the largest for the traveler-feedback judge.
DEFAULT_MODELS = {
    "planner": "gpt-4.1-mini",
    "revision_agent": "gpt-4.1-mini",
    "weather_judge": "gpt-4.1-nano",
    "feedback_judge": "gpt-4.1",
}


class ChatModel(Protocol):
    def complete(self, messages: Sequence[Message], *, role: str) -> str:
        """Return the assistant's reply to ``messages``."""
        ...


def last_user_message(messages: Sequence[Message]) -> str:
    for message in reversed(messages):
        if message.get("role") == "user":
            return message.get("content", "")
    return ""


# -------------------------------------------------------------- scripted


class ScriptExhausted(RuntimeError):
    """The scripted model was asked for more replies than it was given."""


class ScriptedModel:
    """A fake chat model that returns replies written in advance.

    It does no reasoning. For each role it can hold:

    * ``replies[role]``: a queue, served in order, one reply per call.
    * ``by_marker[role]``: a lookup from a marker string to a reply. The first
      marker found in the latest user message wins. The weather judge uses
      this, keyed on its "Activity: <name>" line, because it is called once
      per activity on every evaluation run.

    Every call is logged in ``calls`` as (role, reply).
    """

    def __init__(
        self,
        replies: Mapping[str, Sequence[str]] | None = None,
        by_marker: Mapping[str, Mapping[str, str]] | None = None,
    ):
        self._queues = {role: list(items) for role, items in (replies or {}).items()}
        self._lookups = {role: dict(table) for role, table in (by_marker or {}).items()}
        self.calls: list[tuple[str, str]] = []

    def complete(self, messages: Sequence[Message], *, role: str) -> str:
        user = last_user_message(messages)
        for marker, reply in self._lookups.get(role, {}).items():
            if marker in user:
                self.calls.append((role, reply))
                return reply
        queue = self._queues.get(role)
        if not queue:
            raise ScriptExhausted(f"no scripted reply left for role {role!r}; last user message: {user[:200]!r}")
        reply = queue.pop(0)
        self.calls.append((role, reply))
        return reply

    def remaining(self) -> dict[str, int]:
        """Queued replies not yet served, by role."""
        return {role: len(queue) for role, queue in self._queues.items() if queue}


# ------------------------------------------------------------------ live


class MissingAPIKeyError(RuntimeError):
    """Live mode was requested but OPENAI_API_KEY is not set."""


class OpenAIChatModel:
    """Live backend for an OpenAI-compatible chat completions endpoint.

    The OpenAI client reads the key from the ``OPENAI_API_KEY`` environment
    variable itself (and ``OPENAI_BASE_URL``, if set). This class only checks
    that the variable is set; it never stores or prints the key. The
    ``openai`` package is imported here only, so offline use does not need it
    (``pip install -e ".[live]"`` adds it).
    """

    def __init__(self, models: Mapping[str, str] | None = None, client_factory: Callable | None = None):
        if not os.environ.get("OPENAI_API_KEY", "").strip():
            raise MissingAPIKeyError("Live mode needs an API key in the OPENAI_API_KEY environment variable.")
        if client_factory is None:
            from openai import OpenAI  # imported only for live runs

            client_factory = OpenAI
        self._client = client_factory()  # reads OPENAI_API_KEY itself
        self.models = {**DEFAULT_MODELS, **(models or {})}

    def complete(self, messages: Sequence[Message], *, role: str) -> str:
        response = self._client.chat.completions.create(
            model=self.models[role], messages=[dict(m) for m in messages]
        )
        return response.choices[0].message.content or ""
