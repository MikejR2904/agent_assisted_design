"""Check the skills of the flow, or test them on small questions. Run from the root.

    python -m tools.flow_skills check
    python -m tools.flow_skills show GATE            what an agent at this gate is given
    python -m tools.flow_skills try --model NAME --prices INPUT OUTPUT [--trials 3]

"try" calls a paid model through OpenRouter and needs OPENROUTER_API_KEY. Prices are in dollars for
a million tokens. It first says how many calls it will make, and asks.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

from nailong_agent_sdk.agent.cost_model import PriceTable, TokenPrice
from nailong_agent_sdk.starter import openai_chat

from tools.flow_gates.__main__ import FLOW
from tools.flow_gates.model import read_flow
from tools.flow_metrics.compare import compare
from tools.spec_gate.model import read

from .skills import problems, read_skills, skills_for
from .trial import keep, read_tasks, run_trials

RESULTS = Path(__file__).parent / "results"


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="flow_skills", description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--root", type=Path, default=Path())
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    commands.add_parser("show").add_argument("gate")
    trying = commands.add_parser("try")
    trying.add_argument("--model", required=True)
    trying.add_argument("--prices", nargs=2, type=Decimal, required=True)
    trying.add_argument("--trials", type=int, default=3)
    asked = parser.parse_args(arguments)
    try:
        skills = read_skills(asked.root / "skills")
        if asked.command == "show":
            print("\n\n".join(item.content for item in skills_for(skills, asked.gate)))
            return 0
        found = problems(skills, read_flow(FLOW), read(asked.root / "specifications"))
        print("\n".join([*found, f"{len(skills)} skills, {len(found)} problems"]))
        drafts = [skill.name for skill in skills if skill.status == "draft"]
        if drafts:
            print(f"Not approved yet: {', '.join(drafts)}")
        if found or asked.command == "check":
            return 1 if found else 0
        return _try(asked, skills)
    except (OSError, ValueError) as error:
        print(f"flow_skills: {error}", file=sys.stderr)
        return 1


def _try(asked: argparse.Namespace, skills: list) -> int:
    if not (key := os.environ.get("OPENROUTER_API_KEY")):
        raise ValueError("OPENROUTER_API_KEY is not set")
    tasks = read_tasks()
    calls = len(tasks) * 2 * asked.trials
    if input(f"This makes at least {calls} paid calls to {asked.model}. Go on? [y/N] ") != "y":
        return 1
    model = openai_chat(
        base_url="https://openrouter.ai/api/v1",
        api_key=key,
        model=asked.model,
        provider="openrouter",
        parameters={"max_tokens": 8_000},
    )
    price = TokenPrice(
        input_per_million=asked.prices[0],
        cached_input_per_million=asked.prices[0],
        output_per_million=asked.prices[1],
    )
    prices = PriceTable({("openrouter", asked.model): price})
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        trials = asyncio.run(
            run_trials(model, skills, tasks, Path(folder), trials=asked.trials, prices=prices)
        )
    path = RESULTS / f"{asked.model.replace('/', '-').replace(':', '-')}.jsonl"
    keep(path, trials, asked.model)
    print(f"{compare(trials)}\nEvery answer is in {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
