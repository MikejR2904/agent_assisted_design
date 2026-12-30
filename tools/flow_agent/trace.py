"""Follow one number back: to the report that gives it, the step that made the report, the files it
was made from, the steps that wrote those files, and the decisions behind its limit.

Files are matched by what they hold. A step counts as the origin of a file only when it left exactly
the bytes the report was made from. What nobody recorded is said to be unknown.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tools.flow_gates.__main__ import open_gates
from tools.flow_gates.gates import Gates, Verdict
from tools.flow_gates.model import COMPARE, Gate, Measure
from tools.spec_gate.model import Specification, read

from .copies import CHATS, COPIES, FILES, RECORD, root_of
from .events import read_events
from .record import Records, asked_apart, records_of

EDITS = Path(".nailong/edits.jsonl")
NAMED = re.compile(r"\b(?:REQ-[A-Z]+|DEC|ASM|TEST)-\d{3}\b")
LONGEST = 600


@dataclass(frozen=True)
class Wrote:
    path: str
    now: str | None
    at: str
    by: dict[str, Any]


def trace(project: Path, report: str, number: str) -> dict[str, Any]:
    if not (project / "specifications").is_dir():
        raise ValueError(f"{project} has no specifications/ folder, so no gate holds there")
    gates = open_gates(project)
    gate = next((g for g in gates.flow.gates if report in g.evidence), None)
    if gate is None or number not in gate.evidence[report].measures:
        raise ValueError(f'no report on "{report}" gives a number "{number}"')
    records = gates.log.read()
    made = [r for r in records if r["kind"] == "report" and r["evidence"] == report]
    verdict = gates.verdict(gate.id)
    with records_of(project) as signed:
        steps = Steps(project, signed)
        return _traced(project, gates, gate, report, number, records, made, verdict, steps)


def _traced(
    project: Path,
    gates: Gates,
    gate: Gate,
    report: str,
    number: str,
    records: list[dict[str, Any]],
    made: list[dict[str, Any]],
    verdict: Verdict,
    steps: Steps,
) -> dict[str, Any]:
    item, measure = gate.evidence[report], gate.evidence[report].measures[number]
    history = _history(made, number, measure, gates.limit_of(measure))
    last = made[-1] if made else None
    return {
        "gate": gate.id,
        "report": report,
        "number": number,
        "file": item.report,
        "tool": item.tool,
        "value": verdict.values.get(number),
        "unit": measure.unit,
        "must": measure.must,
        "limit": gates.limit_of(measure),
        "source": measure.source,
        "problem": next((p.text for p in verdict.problems if p.about in {report, number}), ""),
        "made": None if last is None else _made(last, steps),
        "files": [] if last is None else _files(gates, report, last, steps),
        "behind": _behind(project, measure),
        "note": gates.flow.note if measure.unit else "",
        "history": list(reversed(history)),
        "turned": _turned(history, steps),
        "decision": _decision(records, gate.id, verdict.digest),
    }


def _made(record: dict[str, Any], steps: Steps) -> dict[str, Any]:
    return {
        "at": record["at"],
        "step": steps.step(record.get("chat"), record.get("call")),
        "where": record.get("where"),
        "tools": record.get("tools"),
        "from_fork": record.get("from_fork"),
    }


def _files(gates: Gates, report: str, record: dict[str, Any], steps: Steps) -> list[dict[str, Any]]:
    now = gates.inputs(report)
    return [
        {
            "path": path,
            "digest": digest[:12],
            "same": now.get(path) == digest,
            "by": steps.wrote(path, digest, record["at"]),
        }
        for path, digest in record["made_from"].items()
    ]


def _history(
    made: list[dict[str, Any]], number: str, measure: Measure, limit: float | None
) -> list[dict[str, Any]]:
    """What each run gave, and which files were different from the run before."""

    found: list[dict[str, Any]] = []
    before: dict[str, str] | None = None
    for record in made:
        if "again" in record:
            continue
        files, value = record["made_from"], record.get("values", {}).get(number)
        found.append(
            {
                "at": record["at"],
                "value": value,
                "good": None
                if value is None or limit is None
                else COMPARE[measure.must](value, limit),
                "changed": []
                if before is None
                else sorted(n for n in {*before, *files} if before.get(n) != files.get(n)),
                "files": files,
            }
        )
        before = files
    return found


def _turned(history: list[dict[str, Any]], steps: Steps) -> dict[str, Any] | None:
    """The last time a good number went bad, with what changed in between: where to look first, and
    no proof of the cause."""

    for early, late in reversed(list(zip(history, history[1:], strict=False))):
        if early["good"] and late["good"] is False:
            return {
                "from": early["value"],
                "to": late["value"],
                "at": late["at"],
                "files": [
                    {"path": path, "by": steps.wrote(path, late["files"].get(path), late["at"])}
                    for path in late["changed"]
                ],
            }
    return None


def _decision(records: list[dict[str, Any]], gate: str, digest: str) -> dict[str, Any] | None:
    for record in reversed(records):
        if record["kind"] == "decision" and record["gate"] == gate:
            return {
                "by": record["source"]["identifier"],
                "at": record["at"],
                "approved": record["approved"],
                "reason": record["reason"],
                "waived": record["waived"],
                "about_this": record["state"] == digest,
            }
    return None


# What the limit rests on.


def _behind(project: Path, measure: Measure) -> list[dict[str, Any]]:
    """Requirements, values and decisions of the specification that the limit names."""

    try:
        spec = read(project / "specifications")
    except (OSError, ValueError):
        return []
    waiting = NAMED.findall(measure.source)
    if isinstance(measure.limit, str):
        waiting.insert(0, measure.limit)
    found: dict[str, dict[str, Any]] = {}
    while waiting:
        name = waiting.pop(0)
        if name not in found and (told := _told(spec, name)):
            found[name] = told
            waiting += told.pop("rests_on")
    return list(found.values())


def _told(spec: Specification, name: str) -> dict[str, Any] | None:
    if name in spec.values:
        value = spec.values[name]
        text = f"{spec.numbers.get(name)} {value.unit}, from: {value.source}"
        return {"id": name, "kind": "value", "text": text, "rests_on": value.decided_by}
    if name in spec.requirements:
        needed = spec.requirements[name]
        text = f"{spec.told(needed.text)} From: {needed.source}"
        rests_on = [*needed.decided_by, *needed.assumes]
        return {"id": name, "kind": "requirement", "text": text, "rests_on": rests_on}
    if name in spec.decisions:
        choice = spec.decisions[name]
        by = f"approved by {choice.approved_by}" if choice.approved_by else "still open"
        text = f"{choice.question} {choice.default} ({by})"
        return {"id": name, "kind": "decision", "text": text, "rests_on": []}
    if name in spec.assumptions:
        assumed = spec.assumptions[name]
        text = f"{assumed.text} ({assumed.status})"
        return {"id": name, "kind": "assumption", "text": text, "rests_on": []}
    if name in spec.tests:
        test = spec.tests[name]
        return {
            "id": name,
            "kind": "test",
            "text": f"{test.text} {test.passes_when}",
            "rests_on": [],
        }
    return None


# Who did it.


class Steps:
    """Every step of every chat of a folder and its forks, by its number and by what it wrote."""

    def __init__(self, project: Path, signed: Records) -> None:
        self._root, _ = root_of(project)
        self._signed = signed
        self._chats: dict[str, list[dict[str, Any]]] = {}
        self._in: dict[str, str | None] = {}
        for path in self._records():
            self._chats[path.stem] = read_events(path)
            self._in[path.stem] = root_of(path.parents[2])[1]
        self._wrote: dict[str, list[Wrote]] = {}
        for chat, events in self._chats.items():
            for event in events:
                if event["type"] == "tool_end" and "copied" not in event:
                    for file in event["files"]:
                        by = {"chat": chat, "call": event["call"]}
                        self._add(Wrote(file["path"], file.get("now"), event["at"], by))
        for edit in _edits(project):
            self._add(Wrote(edit["path"], edit["now"], edit["at"], {"editor": True}))

    def _records(self) -> list[Path]:
        copies = self._root / COPIES
        folders = [
            *copies.glob(f"*/{FILES}/{CHATS.as_posix()}"),
            *copies.glob(f"*/{RECORD}/chats"),
            self._root / CHATS,
        ]
        return [path for folder in folders for path in folder.glob("*.jsonl")]

    def _add(self, wrote: Wrote) -> None:
        self._wrote.setdefault(wrote.path, []).append(wrote)

    def writes(self, path: str) -> list[Wrote]:
        return self._wrote.get(path, [])

    def wrote(self, path: str, digest: str | None, until: str) -> dict[str, Any] | None:
        """The step that left these bytes in the file, the last one before the report was made."""

        found = [w for w in self._wrote.get(path, []) if w.now == digest and before(w.at, until)]
        if not found or digest is None:
            return None
        last = max(found, key=lambda wrote: wrote.at)
        if "editor" in last.by:
            return {"editor": True, "at": last.at}
        return self.step(last.by["chat"], last.by["call"])

    def step(self, chat: str | None, call: int | None) -> dict[str, Any] | None:
        """One step with the message that led to it, what the agent said before it, and whether a
        person allowed it."""

        events = self._chats.get(chat or "")
        if not events or call is None:
            return None
        step = next((e for e in events if e["seq"] == call and e["type"] == "tool_start"), None)
        if step is None:
            return None
        earlier = [event for event in events if event["seq"] < call]
        turn = next((e for e in reversed(earlier) if e["type"] == "turn_start"), None)
        since = turn["seq"] if turn else 0
        asked = next((e for e in reversed(earlier) if e["type"] == "user"), None)
        said = [e["text"] for e in earlier if e["type"] == "text" and e["seq"] > since]
        first = next((e for e in events if e["type"] == "user" and "copied" not in e), asked)
        end = next((e for e in events if e["type"] == "tool_end" and e["call"] == call), None)
        place = step.get("elsewhere", self._in[chat or ""])
        record = self._signed.compare(place, step, end)
        held = self._signed.of(place) if record["state"] in {"same", "differs"} else None
        run = held.run(step["run"]) if held else None
        users = [e["text"] for e in earlier if e["type"] == "user"]
        if run is not None and all(asked_apart(text, run.asked) for text in users):
            about = f"you asked for something else: {run.asked[:LONGEST]}"
            record = {**record, "state": "differs", "apart": [*record["apart"], about]}
        return {
            "chat": chat,
            "title": " ".join(first["text"].split())[:80] if first else "",
            "seq": call,
            "tool": step["tool"],
            "at": step["at"],
            "asked": asked["text"][:LONGEST] if asked else "",
            "said": said[-1][-LONGEST:] if said else "",
            "allowed": _allowed(events, call, end["seq"] if end else None),
            "record": record,
        }


def _allowed(events: list[dict[str, Any]], call: int, end: int | None) -> str | None:
    """What the person answered when this step asked. None when it did not ask."""

    inside = [e for e in events if call < e["seq"] < (end or call)]
    asks = {event["id"] for event in inside if event["type"] == "ask"}
    answers = [e for e in inside if e["type"] == "answered" and e["id"] in asks]
    return answers[-1]["choice"] if answers else None


def before(one: str, other: str) -> bool:
    """Compared by whole seconds: the records of the gates have no more."""

    return one[:19] <= other[:19]


def _edits(project: Path) -> list[dict[str, Any]]:
    path = project / EDITS
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]
