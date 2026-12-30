"""See what the flow has learned, and decide on it. Run from the root of the repository.

python -m tools.flow_lessons                         cases and lessons
python -m tools.flow_lessons accept L-001 --as NAME [--why REASON]
python -m tools.flow_lessons reject L-001 --as NAME --why REASON
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from nailong_agent_sdk.foundations.errors import AgentSdkError

from tools.flow_gates.__main__ import open_gates
from tools.flow_gates.signed import signing

from .lessons import FIELDS, Lessons


def shown(lessons: Lessons) -> str:
    lines = ["Cases, from the gate log:"]
    for case in lessons.cases():
        end = "not repaired yet"
        if case.repaired:
            changed = "unknown" if case.changed is None else ", ".join(case.changed) or "nothing"
            end = f"passed after {case.runs} runs; changed: {changed}"
        lines.append(f"  {case.id} ({case.gate}): {'; '.join(case.missed)}. {end}")
    lines.append("Lessons:")
    for lesson in lessons.all():
        held = sum(item["held"] for item in lesson["outcomes"])
        failed = len(lesson["outcomes"]) - held
        lines.append(f"  {lesson['id']} {lesson['status']}, {lesson['gate']}, by {lesson['by']}")
        lines += [f"    {field}: {lesson[field]}" for field in FIELDS]
        lines.append(f"    from {', '.join(lesson['cases'])}")
        lines.append(f"    given {lesson['given']} times, held {held}, failed {failed}")
    return "\n".join(lines)


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="flow_lessons")
    parser.add_argument("--root", type=Path, default=Path())
    commands = parser.add_subparsers(dest="command")
    for name in ("accept", "reject"):
        command = commands.add_parser(name)
        command.add_argument("lesson")
        command.add_argument("--as", dest="person", required=True)
        command.add_argument("--why", default="")
    asked = parser.parse_args(arguments)
    try:
        lessons = Lessons(open_gates(asked.root, sign=signing(asked.root)))
        if asked.command:
            digest = lessons.get(asked.lesson)["digest"]
            accept = asked.command == "accept"
            lessons.decide(asked.lesson, asked.person, digest, accept, asked.why)
        print(shown(lessons))
    except (AgentSdkError, OSError, ValueError) as error:
        print(f"flow_lessons: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
