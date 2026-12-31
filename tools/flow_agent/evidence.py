"""What can be trusted of a chat: whether its record is whole, who decided what, and what the checks
cannot catch."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from nailong_agent_sdk.foundations.errors import AgentSdkError

from tools.flow_gates.__main__ import open_gates
from tools.flow_gates.signed import digest_of
from tools.flow_lessons.causes import Causes
from tools.flow_lessons.lessons import Lessons

from .copies import CHATS, root_of
from .events import read_events
from .record import Record, Records, Run, asked_apart, records_of
from .versions import log_of

LOGS = {
    "gates": "the log of the gates",
    "lessons": "the log of lessons",
    "causes": "the log of causes",
    "extensions": "the log of tools, hooks and servers",
}
OF_THE_FLOW = [
    "A file that a person saved in the editor, or that another program changed. It is noted, and "
    "not signed.",
    "A result from another computer that is not what the tool said there. It rests on the word of "
    "the person who brought it.",
    "What a chip tool read or did inside its own run, beyond the files it was given.",
]
LONGEST = 300
_SKIPPED = re.compile(r"skipped a repeated (\w+) ")


def evidence(project: Path, chat: str) -> dict[str, Any]:
    """``project`` is the folder the chat works in."""

    root, copy = root_of(project)
    events = read_events(project / CHATS / f"{chat}.jsonl")
    own = [event for event in events if "copied" not in event]
    with records_of(project) as records:
        record = records.of(copy)
        runs, decisions = _of_chat(chat, own, copy, records)
        flow = _of_folder(project, record)
        assurance = (record.assurance() if record else None) or {}
        if (project / "specifications").is_dir():
            decisions += _at_the_gates(project)
            if record:
                decisions += _answers(record, chat)
    states = Counter(run["state"] for run in runs)
    worst = next((s for s in ("broken", "missing", "differs", "hidden") if states[s]), None)
    return {
        "chat": chat,
        "state": worst or ("same" if runs else "empty"),
        "runs": runs,
        "copied": len(events) - len(own),
        "decisions": sorted(decisions, key=lambda item: item["at"], reverse=True),
        "folder": flow,
        "assurance": {
            "level": assurance.get("level"),
            "store": assurance.get("store", ""),
            "cannot_catch": [*assurance.get("cannot_catch", []), *OF_THE_FLOW],
        },
    }


# The runs of the chat.


def _of_chat(
    chat: str, events: Sequence[dict[str, Any]], copy: str | None, records: Records
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    turns = turns_of(events, copy)
    ends = {event["call"]: event for event in events if event["type"] == "tool_end"}
    found, decisions = [], []
    seen: set[str] = set()
    for turn in turns:
        record = records.of(turn["copy"])
        for name in turn["runs"]:
            seen.add(name)
            run = record.run(name) if record else None
            shown = _run(name, run, record.problems(name) if record and run else [])
            if run is not None:
                shown["apart"] = _differences(turn, name, run, ends, records)
                decisions += _asked_for(run, turn)
                if shown["state"] == "same" and shown["apart"]:
                    shown["state"] = "differs"
            found.append({**shown, "seq": turn["seq"], "asked": turn["asked"][:LONGEST]})
    for place in {copy, *(turn["copy"] for turn in turns)}:
        record = records.of(place)
        for name in record.run_ids() if record else []:
            run = None if name in seen else record.run(name)
            if run is not None and run.chat == chat:
                shown = _run(name, run, record.problems(name))
                if shown["state"] == "same":
                    shown["state"] = "hidden"
                decisions += _asked_for(run, None)
                found.append({**shown, "seq": None, "asked": run.asked[:LONGEST]})
    return sorted(found, key=lambda run: run["at"], reverse=True), decisions


def turns_of(events: Sequence[dict[str, Any]], copy: str | None) -> list[dict[str, Any]]:
    """The turns of a chat with the runs they name and the steps they show."""

    found: list[dict[str, Any]] = []
    said: list[str] = []
    for event in events:
        kind = event["type"]
        if kind == "user":
            said.append(event["text"])
        elif kind == "turn_start":
            place = event.get("elsewhere", copy)
            about = {"seq": event["seq"], "copy": place, "at": event["at"]}
            asked = said[-1] if said else ""
            found.append({**about, "asked": asked, "said": list(said), "runs": [], "steps": []})
            found[-1]["skipped"] = Counter()
        elif found and kind == "notice" and (told := _SKIPPED.search(event["text"])):
            found[-1]["skipped"][told[1]] += 1
        elif found and kind in {"tool_start", "turn_end"}:
            if kind == "tool_start":
                found[-1]["steps"].append(event)
            if (name := event.get("run")) and name not in found[-1]["runs"]:
                found[-1]["runs"].append(name)
    return found


def _run(name: str, run: Run | None, problems: list[str]) -> dict[str, Any]:
    return {
        "run": name,
        "state": _state(run, problems),
        "at": run.at if run else "",
        "ended": run is None or run.ended,
        "steps": sum(map(len, run.calls.values())) if run else 0,
        "problems": problems,
        "apart": [],
    }


def _state(run: Run | None, problems: list[str]) -> str:
    if run is None:
        return "missing"
    if not run.ended:
        return "open"
    return "broken" if problems else "same"


def _differences(
    turn: dict[str, Any], name: str, run: Run, ends: dict[int, Any], records: Records
) -> list[str]:
    found = []
    if all(asked_apart(text, run.asked) for text in turn["said"]):
        found.append(f"You asked for something else: {run.asked[:LONGEST]}")
    steps = [step for step in turn["steps"] if step.get("run") == name]
    for step in steps:
        told = records.compare(turn["copy"], step, ends.get(step["seq"]))
        if told["state"] == "differs":
            found += [f"{step['tool']}: {text}" for text in told["apart"]]
    shown = Counter(step.get("step") for step in steps)
    for step, calls in run.calls.items():
        if len(calls) > shown[step]:
            if turn["skipped"][calls[0].tool] > 0:
                # The chat says that this read was not done again, instead of showing a step.
                turn["skipped"][calls[0].tool] -= 1
                continue
            found.append(f"{calls[0].tool}: the chat does not show this step")
    return found


# Who decided.


def _asked_for(run: Run, turn: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Each request to go on with a step, and what was answered."""

    shown = {step.get("step"): step for step in turn["steps"]} if turn else {}
    found = []
    for name, calls in run.calls.items():
        for call in calls:
            for answer in call.answers:
                if answer["authority"] or answer["answer"] in {"granted", "denied"}:
                    step = shown.get(name)
                    found.append(
                        {
                            "at": answer["at"],
                            "by": answer["by"] or "nobody",
                            "person": answer["authority"] == "human",
                            "yes": answer["answer"] == "granted",
                            "what": call.tool,
                            "about": _subject(step) if step else "",
                            "seq": step["seq"] if step else None,
                            "signed": True,
                        }
                    )
    return found


def _subject(step: dict[str, Any]) -> str:
    given = step["arguments"]
    return str(given.get("path") or given.get("command") or "")[:LONGEST]


def _answers(record: Record, chat: str) -> list[dict[str, Any]]:
    """Whether tests and programs of the chip might run here."""

    return [
        {
            "at": item["at"],
            "by": "the person at the page",
            "person": True,
            "yes": item["choice"] == "once",
            "what": item["tool"],
            "about": str(item.get("what") or "")[:LONGEST],
            "seq": item.get("call"),
            "signed": record.holds(item["in"]),
        }
        for item in record.flow()
        if item["log"] == "answers" and item.get("chat") == chat
    ]


def _at_the_gates(project: Path) -> list[dict[str, Any]]:
    try:
        records = open_gates(project).log.read()
    except AgentSdkError:
        return []
    return [
        {
            "at": record["at"],
            "by": record["source"]["identifier"],
            "person": True,
            "yes": record["approved"],
            "what": record["gate"],
            "about": record["reason"],
            "seq": None,
            "signed": True,
        }
        for record in records
        if record["kind"] == "decision"
    ]


# The logs of the folder.


def _of_folder(project: Path, record: Record | None) -> dict[str, Any]:
    """Whether the logs of the flow say what was signed, and whether runs are missing."""

    signed = record.flow() if record else []
    logs = [("extensions", log_of(project))]
    if (project / "specifications").is_dir():
        gates = open_gates(project)
        logs += [("gates", gates.log), ("lessons", Lessons(gates).log)]
        logs += [("causes", Causes(gates).log)]
    return {
        "logs": [_log(name, log, signed, record) for name, log in logs if log.exists()],
        "gone": record.gone() if record else [],
    }


def _log(
    name: str, log: Any, signed: list[dict[str, Any]], record: Record | None
) -> dict[str, Any]:
    about: dict[str, Any] = {
        "id": name,
        "name": LOGS[name],
        "records": 0,
        "older": 0,
        "problems": [],
    }
    try:
        lines = log.read()
    except AgentSdkError as error:
        return {**about, "problems": [str(error)]}
    held = {item["digest"]: item for item in signed if item["log"] == name}
    known = [digest_of(line) in held for line in lines]
    first = known.index(True) if True in known else len(known)
    problems = [
        f"The line of {line['at']} ({line['kind']}) was not signed"
        for line, good in zip(lines[first:], known[first:], strict=True)
        if not good
    ]
    there = {digest_of(line) for line in lines}
    problems += [
        f"A line of {item['at'][:19]} ({item.get('kind')}) was signed and is gone"
        for digest, item in held.items()
        if digest not in there
    ]
    if record is not None:
        for item in held.values():
            if not record.holds(item["in"]):
                problems.append(f"The signature of the line of {item['at'][:19]} does not hold")
    return {**about, "records": len(lines), "older": first, "problems": problems}
