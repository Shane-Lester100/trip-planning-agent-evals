"""Run the demo trip: ``python -m tripagent``.

By default the run is offline: synthetic Port Juniper data and a scripted fake
model, so it is free and prints the same result every time. ``--live`` swaps
in a real model through the OpenAI API (reads OPENAI_API_KEY; costs money).
"""
from __future__ import annotations

import argparse
import json
import sys

from .data import DEMO_FEEDBACK, DEMO_VACATION_INFO, port_juniper
from .demo_script import scripted_model
from .llm import MissingAPIKeyError, OpenAIChatModel
from .models import VacationInfo
from .pipeline import run_trip, summarize


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tripagent", description="Plan, evaluate and revise a trip.")
    parser.add_argument("--live", action="store_true",
                        help="call a live model instead of the scripted fake (needs OPENAI_API_KEY)")
    parser.add_argument("--show-plan", action="store_true", help="also print the revised plan as JSON")
    args = parser.parse_args(argv)

    data = port_juniper()
    vacation_info = VacationInfo.model_validate(DEMO_VACATION_INFO)
    if args.live:
        try:
            model = OpenAIChatModel()
        except MissingAPIKeyError as exc:
            print(exc, file=sys.stderr)
            return 2
        print("Live run: replies come from a real model and will differ from run to run.\n")
    else:
        model = scripted_model(data)
        print("Offline demo: synthetic Port Juniper data and a scripted fake model (no API calls).\n")

    run = run_trip(vacation_info, data, model, DEMO_FEEDBACK)
    print(summarize(run))
    if args.show_plan:
        print()
        print(json.dumps(run.final_plan.model_dump(mode="json"), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
