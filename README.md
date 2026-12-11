<div align="center">

# Trip-Planning Agent That Checks Its Own Work

**Itineraries that pass seven automated checks before the agent is allowed to finish**

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-2.x-E92063?logo=pydantic&logoColor=white)
![OpenAI](https://img.shields.io/badge/OpenAI-GPT--4.1-412991?logo=openai&logoColor=white)
![Tests](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)
![Context](https://img.shields.io/badge/built-2026-555555)

</div>

In the original run, the planner's first itinerary cost 110 of a 130 budget but failed one of seven automated checks: the travelers wanted at least two activities a day, and the last day had one. The ReAct revision agent looked up that day's events, added one with an indoor backup for the forecast thunderstorm, recalculated the cost and re-ran the checks, finishing at 125 of 130 with all seven passing. It can't finish any other way: its prompt, and the loop around it, accept a final answer only right after a passing evaluation.

## At a glance
| | |
|---|---|
| **Problem** | An LLM can draft a trip that reads well and still breaks hard rules: over budget, an outdoor event in a thunderstorm, an event that doesn't exist, or a traveler's request ignored. |
| **Approach** | A chain-of-thought planner with seven hard constraints drafts the plan from weather and event data. Seven checks test it, five in code and two LLM judges. A ReAct agent with four tools revises the plan and may finish only after the checks pass. |
| **Result** | Original 2026 run on the course's mock data: the first plan cost 110 and failed 1 of 7 checks (the last day had one activity). The revised plan cost 125 of a 130 budget and passed 7 of 7. |
| **Stack** | Python, Pydantic, OpenAI chat models (GPT-4.1, GPT-4.1-mini, GPT-4.1-nano), pytest |
| **Context** | Built in 2026 during Udacity's Agentic AI Nanodegree. Udacity's starter code is replaced by small stand-ins written from scratch, and the course's mock data by a synthetic city, Port Juniper. |

## How it works
```mermaid
flowchart LR
    A["Trip request<br/>validated by Pydantic"] --> B["Planner<br/>chain of thought,<br/>7 hard constraints"]
    D[("Weather and<br/>activity data")] --> B
    B --> C["Revision agent<br/>ReAct loop"]
    C -->|run_evals_tool| E{"All 7 checks<br/>pass?"}
    E -->|"no: failures"| F["Look up activities,<br/>recalculate cost"]
    F --> C
    E -->|yes| G["final_answer_tool"]
    G --> H["Final plan"]
```
1. **Validate the request.** Pydantic checks the travelers, interests, dates and budget before any model is called.
2. **Plan.** My planner prompt pastes in the forecast and the activity calendar and walks the model through five analysis steps against seven hard constraints: an activity every day, dates inside the trip, no overlaps, indoor-only on rainy or stormy days, every traveler matched and balanced within one, total within budget, and only activity IDs that exist in the data.
3. **Revise in a ReAct loop.** Each turn, the agent writes a THOUGHT and one ACTION, a JSON tool call. The loop runs the tool and replies with an OBSERVATION. The tools are `run_evals_tool`, `get_activities_by_date_tool`, `calculator_tool` and `final_answer_tool`.
4. **Check.** `run_evals_tool` runs seven checks: dates, cost arithmetic, budget, activities copied exactly from real records, interests covered, weather fit and the traveler's feedback. The last two are LLM judges. My weather judge applies ordered rules (indoor backup, then indoor, then outdoor) with four worked examples.
5. **Finish only on a pass.** `final_answer_tool` is accepted only right after `run_evals_tool` returns `"success": true`. My prompt says so, and the loop enforces it in code, for that exact plan. For a cost mismatch, the prompt tells the agent to copy the calculated total, not guess a new one.

## Results
**Original 2026 run on the course's mock data**

| Stage | Activities per day | Total cost (budget 130) | Checks passed |
|---|---|---|---|
| First plan, from the planner | 2 / 3 / 1 | 110 | 6 of 7: the feedback check failed because the last day had one activity |
| Revised plan, from the agent | 2 / 3 / 2 | 125 | 7 of 7 |

The agent took five steps: `run_evals_tool` (failed on feedback), `get_activities_by_date_tool` for the last day, `calculator_tool` (110 + 15 = 125), `run_evals_tool` (passed), then `final_answer_tool`. The last day had a thunderstorm forecast, so it picked an outdoor event whose description says it moves indoors in case of rain, and the weather judge cleared it. Source: the saved outputs of the original notebook, from one run with GPT-4.1-mini as planner and agent, GPT-4.1-nano as weather judge and GPT-4.1 as feedback judge.

Before publishing, I replayed that run's recorded model replies through the original notebook code and through this package, pointed at the same course data (kept locally; it isn't in this repo). Both produced the same plans, costs, tool calls and check results, and my three prompts matched the originals character for character.

**Offline demo, re-checked in this repo (scripted fake model, synthetic data)**

| Stage | Activities per day | Total cost (budget 120) | Checks passed |
|---|---|---|---|
| First plan | 2 / 3 / 1 | 96 | 6 of 7: the feedback check failed |
| Revised plan | 2 / 3 / 2 | 114 | 7 of 7 |

The demo's replies are written by hand, so these numbers show the loop working end to end, not model quality.

## Quick start
```bash
git clone https://github.com/Shane-Lester100/trip-planning-agent-evals.git
cd trip-planning-agent-evals
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m tripagent     # offline demo: synthetic data, scripted fake model, no API key
pytest -q               # 73 offline tests
```

To run with a live model instead (costs money, and replies vary from run to run), install the extra and set the key in your environment. The code reads `OPENAI_API_KEY` and never stores it.
```bash
pip install -e ".[live]"
python -m tripagent --live
```

## Project structure
```text
trip-planning-agent-evals/
├── src/tripagent/
│   ├── prompts/
│   │   ├── itinerary_planner.md   # my chain-of-thought planner prompt, 7 hard constraints
│   │   ├── weather_judge.md       # my LLM-judge prompt: ordered rules, 4 worked examples
│   │   ├── revision_agent.md      # my ReAct prompt: finish only after run_evals_tool passes
│   │   └── feedback_judge.md      # stand-in judge for the traveler's feedback
│   ├── models.py         # Pydantic input validation and the plan schema
│   ├── data.py           # in-memory weather and activities API, synthetic Port Juniper data
│   ├── agent.py          # planner and ReAct revision agent, with the finish gate
│   ├── tools.py          # activities lookup, calculator, run-evals and final-answer tools
│   ├── evals.py          # the 7 checks: 5 in code, 2 LLM judges
│   ├── llm.py            # model interface: live OpenAI client and scripted fake
│   ├── pipeline.py       # plan, check, revise, re-check
│   ├── demo_script.py    # the scripted fake model's hand-written replies
│   └── __main__.py       # python -m tripagent
├── tests/                # offline pytest suite
└── pyproject.toml
```

## Design decisions
- **The agent has to prove its work.** I made a passing `run_evals_tool` the only way to finish. The prompt forbids `final_answer_tool` otherwise, and the loop refuses it unless the previous step passed on that exact plan, so a prompt slip can't ship an unchecked plan.
- **Code where there's one right answer, judges where reading is needed.** Cost, budget, dates, interests and activity IDs are arithmetic and lookups. Only weather fit and the traveler's feedback need someone to read free text, so only those use an LLM, and the weather judge, called once per activity, runs on the smallest model.
- **Ordered rules for the weather judge.** Descriptions mix signals, like an outdoor market that moves indoors if it rains. I gave the judge rules in strict priority, backup first, then indoor, then outdoor, plus four worked examples of the tricky cases.
- **No invented activities.** The planner must copy each activity exactly from the retrieved data, and a check compares every copy with its source record. That catches a made-up event or a quietly changed price.
- **Prompts kept as they ran.** I kept my 2026 prompts word for word rather than polishing them, and a test pins them by hash, so the replay against the original run stays valid. Any edit should come with a fresh live run.
- **Offline by default.** The demo and tests use a scripted fake model and synthetic data, so they're free, finish in seconds and need no key.

## What I'd do next
- Run many live trips (different cities, budgets and weather) and report pass rates per check and revision steps per trip, instead of one run.
- Score both LLM judges against hand-labeled cases to measure how often they're wrong.
- Tidy the prompts (a few typos, and a list of bad-weather conditions in the judge prompt that was never filled in), then re-measure on live runs.
- Log tokens and latency per step to see what each revision costs.

---
<sub>Built by <b>Shane Lester</b>, data analytics director building AI products for pricing, billing and data quality. <a href="https://www.linkedin.com/in/shane-l">LinkedIn</a> · <a href="https://github.com/Shane-Lester100">GitHub</a></sub>
