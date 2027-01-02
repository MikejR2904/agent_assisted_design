"""What the work takes for granted and nobody has shown, for the agent and for who signs a gate.

There are two lists. The specification has its own, settled by a person. The agents of the chats
write down what they assume as they work, and a test or a person settles that. A gate can open with
open assumptions, because some can only be tested later, but the person who signs sees them.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from nailong_cli.assumptions import Assumptions

from tools.flow_gates.gates import Gates, Point
from tools.spec_gate.model import Assumption, read

FOR_THE_AGENT = """\
What the specification takes for granted and nobody has shown:
{lines}
Before you build on one, write it down with assumption_state, with its ASM number in relied_on_by,
and test it when you can. Only a person settles it in the specification. In relied_on_by, name files
by their path in the project: then the reports made from them are marked if it turns out wrong."""
STATUS = {"active": "open", "validated": "held", "invalidated": "broken"}


def kept(project: Path) -> Assumptions:
    """Those of the chats, to read. What kinds fail is not looked up here."""

    folder = project / ".nailong/assumptions"
    return Assumptions(folder, folder, project=project)


def of_the_specification(project: Path) -> list[Assumption]:
    """None while the specification cannot be read: its own check says why."""

    try:
        return list(read(project / "specifications").assumptions.values())
    except (OSError, ValueError):
        return []


def in_the_specification(project: Path) -> list[dict[str, Any]]:
    return [
        {
            "id": item.id,
            "from": "specification",
            "text": item.text,
            "kind": item.criticality.lower(),
            "status": STATUS[item.status],
            "wrong_if": "",
            "if_wrong": item.if_false,
            "look_again": item.look_again_when,
            "why": item.evidence or "",
            "by": "",
            "found_by": item.said_by,
            "rests_on_it": [],
        }
        for item in of_the_specification(project)
    ]


def untested(project: Path) -> list[dict[str, str]]:
    """What a person who signs now takes for granted too, and what is known to be wrong."""

    found = [
        {"id": item["id"], "text": item["text"], "status": item["status"]}
        for item in in_the_specification(project)
        if item["status"] != "held"
    ]
    return found + [
        {"id": item["id"], "text": item["text"], "status": item["status"]}
        for item in kept(project).listing()
        if item["status"] == "open"
    ]


def for_the_agent(project: Path) -> list[str]:
    lines = [
        f"- {item.id}, {item.criticality.lower()}"
        f"{', WRONG' if item.status == 'invalidated' else ''}: {item.text} "
        f"If it is wrong: {item.if_false}"
        for item in of_the_specification(project)
        if item.status != "validated"
    ]
    return [FOR_THE_AGENT.format(lines="\n".join(lines))] if lines else []


def doubts(project: Path, gates: Gates) -> dict[str, str]:
    """For each report that counts now: the wrong assumption that a file it was made from rests on.
    It ends when a report is made from the file as it was changed since."""

    broken = [item for item in kept(project).listing() if item["status"] == "broken"]
    if not broken:
        return {}
    newest = {r["evidence"]: r["made_from"] for r in gates.log.read() if r["kind"] == "report"}
    found: dict[str, str] = {}
    for name, made_from in newest.items():
        for item in broken:
            files = item["history"][-1].get("files", {})
            if same := [path for path, digest in files.items() if made_from.get(path) == digest]:
                found[name] = (
                    f"{', '.join(same)} rests on {item['id']}, which was wrong: {item['text']}"
                )
    return found


def raised(gates: Gates) -> dict[str, list[Point]]:
    """What the work itself asks whoever signs: each report in doubt, and what nobody has shown."""

    from .contain import doubts as built_on_a_cause

    project = gates.root
    open_ones = ", ".join(item["id"] for item in untested(project))
    doubted = {**doubts(project, gates), **built_on_a_cause(project, gates)}
    found: dict[str, list[Point]] = {}
    for gate in gates.flow.gates:
        points = [
            Point(
                f"doubt about {name}",
                f"The {name} report is in doubt: {doubted[name]}. Why does it still count?",
                [item.report],
            )
            for name, item in gate.evidence.items()
            if name in doubted
        ]
        if open_ones:
            asks = (
                f"Nobody has shown {open_ones}, or it is known to be wrong. What happens to this "
                "step if it is wrong?"
            )
            points.append(Point("taken for granted", asks))
        found[gate.id] = points
    return found
