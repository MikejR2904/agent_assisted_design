"""Talk with an agent about the specification until you can lock it. Run from the root.

    python -m tools.spec_studio --as YOUR-NAME [--model NAME] [--session NAME] [--skill]

What you type goes to the agent. These are for you alone:

    /gate                  what still keeps the specification open
    /settle DEC-003        approve a decision with its default
    /settle ASM-002 WHY    confirm an assumption
    /broke ASM-002 WHY     say that an assumption is wrong
    /lock [NUMBER=REASON]  answer the review, sign and lock; a reason excuses one missed limit
    /reopen REASON         unlock it again; every later gate shuts
    /quit

--skill gives the agent the skill of this gate from skills/, a draft until you approve it.
It needs OPENROUTER_API_KEY, and the key of the role: python -m tools.flow_gates key architect
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from getpass import getpass
from pathlib import Path

from nailong_agent_sdk.foundations.errors import AgentSdkError
from nailong_agent_sdk.foundations.hashing import canonical_hash, sha256_hex
from nailong_agent_sdk.starter import openai_chat

from tools.flow_gates.__main__ import ask_review, open_gates, shown
from tools.flow_gates.people import unlock
from tools.flow_gates.signed import signing
from tools.flow_lessons.lessons import Lessons
from tools.flow_skills.skills import read_skills, skills_for

from .behaviours import Behaviours
from .studio import GATE, Studio, said

ROLE = "architect"


class Asker:
    """Ask before programs an agent wrote run here, once for each state of the folder."""

    def __init__(self, root: Path) -> None:
        self._folder = root / "model"
        self._allowed: set[str] = set()

    def __call__(self, found: Behaviours) -> bool:
        files = [path for path in sorted(self._folder.rglob("*")) if path.is_file()]
        state = canonical_hash({str(path): sha256_hex(path.read_bytes()) for path in files})
        if state in self._allowed:
            return True
        programs = sorted({item.program for item in found.behaviours})
        print(f"\nThe agent wants to run these programs of model/ here: {', '.join(programs)}")
        if input("Look at them first. Run them? [y/N] ").strip().lower() not in {"y", "yes"}:
            return False
        self._allowed.add(state)
        return True


def command(studio: Studio, person: str, line: str) -> str:
    name, _, rest = line.partition(" ")
    rest = rest.strip()
    match name:
        case "/gate":
            return shown(studio.gates, GATE)
        case "/settle":
            what, _, evidence = rest.partition(" ")
            return f"Settled: {studio.settle(what, person, evidence)}"
        case "/broke":
            what, _, evidence = rest.partition(" ")
            return f"Wrong: {studio.settle(what, person, evidence, holds=False)}"
        case "/lock":
            digest = studio.gates.verdict(GATE).digest
            print(f"{studio.to_look_at()}\n{shown(studio.gates, GATE)}")
            waive = dict([rest.partition("=")[::2]]) if rest else {}
            answers, why = ask_review(studio.gates, GATE)
            signer = unlock(ROLE, getpass(f"Passphrase of {ROLE} to lock this: "))
            studio.lock(signer, digest, person, waive, answers, why)
            return "Locked. The Verilog can be written now."
        case "/reopen":
            if not rest:
                raise ValueError("say why: /reopen REASON")
            studio.reopen(unlock(ROLE, getpass(f"Passphrase of {ROLE}: ")), rest)
            return "Open again. Raise the version in design.yaml before you lock it next."
    raise ValueError(f"there is no command {name}; see python -m tools.spec_studio --help")


async def talk(studio: Studio, asked: argparse.Namespace) -> None:
    model = openai_chat(
        base_url="https://openrouter.ai/api/v1",
        api_key=os.environ.get("OPENROUTER_API_KEY", ""),
        model=asked.model,
        provider="openrouter",
        parameters={"max_tokens": 16_000},
    )
    skills = skills_for(read_skills(asked.root / "skills"), GATE) if asked.skill else []
    skills += Lessons(studio.gates).give(GATE)
    agent = studio.agent(model, asked.root / ".gates/studio", skills=skills)
    known = asked.session in agent.sessions()
    session = agent.resume(asked.session) if known else agent.session(asked.session)
    print(shown(studio.gates, GATE))
    while (line := input("\n> ").strip()) != "/quit":
        if not line:
            continue
        try:
            if line.startswith("/"):
                print(command(studio, asked.person, line))
                continue
            answer = await session.run(line)
            print(said(answer.output) if answer.ok else f"It stopped: {answer.reason}")
        except (AgentSdkError, OSError, ValueError) as error:
            print(f"{error}")


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="spec_studio", description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--as", dest="person", required=True)
    parser.add_argument("--model", default="deepseek/deepseek-v4.1-flash")
    parser.add_argument("--session", default="specification")
    parser.add_argument("--root", type=Path, default=Path())
    parser.add_argument("--skill", action="store_true")
    asked = parser.parse_args()
    if not os.environ.get("OPENROUTER_API_KEY"):
        print("spec_studio: OPENROUTER_API_KEY is not set", file=sys.stderr)
        return 1
    studio = Studio(asked.root, open_gates(asked.root, sign=signing(asked.root)), Asker(asked.root))
    try:
        asyncio.run(talk(studio, asked))
    except (EOFError, KeyboardInterrupt):
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
