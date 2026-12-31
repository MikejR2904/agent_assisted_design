"""The signed record of a folder, read to check what the page shows.

What a chat shows comes from a plain file that any program can change. What the agent did is also in
the signed record of nailong: the task, every call with the digest of its arguments, every answer
to a request, and every file that was written. Its checkpoints lie outside the folder.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from nailong_agent_sdk.agent.continuity import arguments_digest
from nailong_agent_sdk.agent.evidence_profile import local_assurance, verify_local_run
from nailong_agent_sdk.agent.retention import TERMINAL_EVENT_TYPE
from nailong_agent_sdk.agent.run_checkpointer import RunHeadCheckpointer
from nailong_agent_sdk.agent.runtime import AgentRuntimeServices
from nailong_agent_sdk.foundations.errors import AgentSdkError
from nailong_agent_sdk.observability.run_checkpoints import CheckpointVerdict
from nailong_agent_sdk.observability.sinks import anchored_run_ids

from tools.flow_gates.signed import RECORDED, WORKSPACE

from .copies import COPIES, RECORD, root_of

LEDGER = ".agent-telemetry/telemetry.sqlite3"
WRITES = ".agent-artifacts/history/writes.jsonl"
SESSION = re.compile(r"^(.+)-[0-9a-f]{6}$")
CUT = re.compile(r"\n… \d+ more characters$")


@dataclass
class Call:
    """One call as the signed record has it."""

    tool: str
    at: str
    arguments: str
    status: str = ""
    answers: list[dict[str, Any]] = field(default_factory=list)
    wrote: dict[str, str] = field(default_factory=dict)


@dataclass
class Run:
    id: str
    session: str
    at: str
    asked: str
    ended: bool
    calls: dict[str, list[Call]]

    @property
    def chat(self) -> str:
        found = SESSION.match(self.session)
        return found.group(1) if found else self.session


class Record:
    """Open it with ``records_of`` or ``record_at``, which also close it."""

    def __init__(self, services: AgentRuntimeServices) -> None:
        self._services = services
        self._runs: dict[str, Run | None] = {}
        self._problems: dict[str, list[str]] = {}
        self._writes: dict[tuple[str, str], dict[str, str]] | None = None

    def run_ids(self) -> list[str]:
        ends = {TERMINAL_EVENT_TYPE}
        return [
            item.run_id for item in self._services.telemetry.run_activity(terminal_event_types=ends)
        ]

    def run(self, name: str) -> Run | None:
        """What a run was asked and did. None when the record does not have it."""

        if name not in self._runs:
            self._runs[name] = self._read(name)
        return self._runs[name]

    @property
    def folder(self) -> Path:
        return self._services.run_root

    def events(self, name: str) -> list[dict[str, Any]]:
        """Every signed event of a run, in order."""

        held = self._services.telemetry.iter_events(name)
        return [event.model_dump(mode="json") for event in held]

    def entries(self, name: str) -> list[dict[str, Any]]:
        """Every line of the transcript of a run: what the model answered and each tool gave."""

        held = self._services.audit_logs.iter_entries(name)
        return [entry.model_dump(mode="json") for entry in held]

    def _read(self, name: str) -> Run | None:
        events = list(self._services.telemetry.iter_events(name))
        if not events:
            return None
        told = {"session": "", "asked": ""}
        for entry in self._services.audit_logs.iter_entries(name):
            if entry.event_type == "task-received":
                told["asked"] = str(entry.payload.get("task_instructions") or "")
                bounds = (entry.payload.get("scope") or {}).get("boundaries") or {}
                told["session"] = str(bounds.get("project_id") or "")
                break
        calls: dict[str, list[Call]] = defaultdict(list)
        for event in events:
            held, step = event.payload, str(event.payload.get("tool_call_id") or "")
            if event.event_type == "tool.call-intended":
                at = str(event.occurred_at_utc)
                calls[step].append(Call(held["tool"], at, held["arguments_sha256"]))
            elif event.event_type == "tool.call-completed" and calls[step]:
                calls[step][-1].status = str(held["result_status"])
            elif event.event_type.startswith("approval.") and calls[step]:
                calls[step][-1].answers.append(
                    {
                        "at": str(event.occurred_at_utc),
                        "answer": event.event_type.removeprefix("approval."),
                        "by": str(held.get("decided_by") or ""),
                        "authority": str(held.get("decision_authority") or ""),
                    }
                )
        for step, made in calls.items():
            for call in made:
                call.wrote = self._written().get((name, step), {})
        return Run(
            name,
            told["session"],
            str(events[0].occurred_at_utc),
            told["asked"],
            any(event.event_type == TERMINAL_EVENT_TYPE for event in events),
            dict(calls),
        )

    def _written(self) -> dict[tuple[str, str], dict[str, str]]:
        """The digest that each call left in each file."""

        if self._writes is None:
            self._writes = defaultdict(dict)
            path = self._services.run_root / WRITES
            lines = path.read_text("utf-8").splitlines() if path.is_file() else []
            for line in lines:
                try:
                    item = json.loads(line)
                    by = item["manifest"]
                    key = (str(by["agent_run_id"]), str(by["tool_call_id"]))
                except (ValueError, KeyError, TypeError):
                    continue
                gone = item["kind"] == "deleted"
                self._writes[key][item["relative_path"]] = "" if gone else item["sha256"]
        return self._writes

    def writers(self, held: dict[str, set[Any]]) -> list[tuple[str, str]]:
        """The calls that left one of these contents in one of these files."""

        return [
            by
            for by, files in self._written().items()
            if any(files.get(name) in digests for name, digests in held.items())
        ]

    def problems(self, name: str) -> list[str]:
        """What is wrong with the record of a run. Every check of ``/verify`` is made."""

        if name not in self._problems:
            try:
                found = verify_local_run(self._services, name).findings
                self._problems[name] = [f"{x.check}: {x.detail}" for x in found if not x.ok]
            except (AgentSdkError, OSError, ValueError) as error:
                self._problems[name] = [str(error)]
        return self._problems[name]

    def holds(self, name: str) -> bool:
        """Whether a signed line of the flow is as it was signed. Such a run has no agent in it, so
        its checkpoint is all there is to check."""

        held, services = self._services.checkpointer, self._services
        if held is None:
            return False
        try:
            found = held.check(services.run_root, services.telemetry, services.audit_logs, name)
        except (AgentSdkError, OSError, ValueError):
            return False
        return found.ok and found.verification.verdict is CheckpointVerdict.MATCHES

    def gone(self) -> list[str]:
        """Runs that a checkpoint or a transcript names, and that have no events any more."""

        held = self._services.checkpointer
        named = set(anchored_run_ids(held.sink) or []) if held else set()
        named |= set(self._services.audit_logs.run_ids())
        return sorted(named - set(self.run_ids()))

    def flow(self) -> list[dict[str, Any]]:
        """What was signed about the logs of the flow, with the run that holds each."""

        store = self._services.telemetry
        found = []
        for name in store.run_ids_for_event(RECORDED):
            for event in store.list_events(name, event_types=[RECORDED]):
                found.append({**event.payload, "in": name, "at": str(event.occurred_at_utc)})
        return sorted(found, key=lambda item: item["at"])

    def assurance(self) -> dict[str, Any] | None:
        found = local_assurance(self._services)
        return None if found is None else found.model_dump(mode="json")


@contextmanager
def record_at(folder: Path, was_at: Path | None = None) -> Iterator[Record | None]:
    """The signed record in a folder. ``was_at`` is where it lay when it was signed, because the
    checkpoints are kept under that name."""

    if not (folder / LEDGER).is_file():
        yield None
        return
    given = {} if was_at is None else {"checkpointer": RunHeadCheckpointer.local(was_at)}
    services = AgentRuntimeServices.open(folder, **given)
    try:
        yield Record(services)
    finally:
        services.telemetry.close()
        services.audit_logs.close()


@contextmanager
def records_of(project: Path) -> Iterator[Records]:
    found = Records(project)
    try:
        yield found
    finally:
        found.close()


class Records:
    """The signed records of a folder and its forks, each opened when something in it is asked
    for."""

    def __init__(self, project: Path) -> None:
        self._root, _ = root_of(project)
        self._open: dict[str | None, tuple[Any, Record | None]] = {}

    def of(self, copy: str | None) -> Record | None:
        if copy not in self._open:
            place = self._root if copy is None else self._root / COPIES / copy / "files"
            folder, was_at = place / WORKSPACE, None
            if copy is not None and not folder.is_dir():
                was_at = folder
                folder = self._root / COPIES / copy / RECORD / WORKSPACE.name
            held = record_at(folder, was_at)
            self._open[copy] = (held, held.__enter__())
        return self._open[copy][1]

    def close(self) -> None:
        for held, _ in self._open.values():
            held.__exit__(None, None, None)
        self._open = {}

    def compare(
        self, copy: str | None, start: dict[str, Any], end: dict[str, Any] | None
    ) -> dict[str, Any]:
        """Whether a step of a chat is what the signed record says. ``apart`` names what differs."""

        run = start.get("run")
        if not run or not start.get("step"):
            return {"state": "unlinked", "run": run, "apart": []}
        record = self.of(copy)
        held = record.run(run) if record else None
        if record is None or held is None:
            return {"state": "missing", "run": run, "apart": []}
        if problems := record.problems(run):
            return {"state": "broken", "run": run, "apart": problems}
        calls = held.calls.get(start["step"], [])
        differences = [_apart(call, start, end) for call in calls]
        apart = min(differences, key=len) if differences else ["the record has no such step"]
        return {"state": "differs" if apart else "same", "run": run, "apart": apart}


def _apart(call: Call, start: dict[str, Any], end: dict[str, Any] | None) -> list[str]:
    found = []
    if call.tool != start["tool"]:
        found.append(f"the tool was {call.tool}")
    given = start["arguments"]
    cut = any(isinstance(value, str) and CUT.search(value) for value in given.values())
    if not cut and arguments_digest(given) != call.arguments:
        found.append("it was given other arguments")
    if end is None or end["status"] == "not run":
        return found
    if call.status and call.status != end["status"]:
        found.append(f"it ended with {call.status}")
    for file in end["files"]:
        written = call.wrote.get(file["path"])
        now = file.get("now") or ""
        if written is None:
            found.append(f"no write of {file['path']} is on record")
        elif written != now:
            found.append(f"it left other content in {file['path']}")
    return found


def asked_apart(shown: str, signed: str) -> bool:
    """Whether a message was changed. nailong adds the files that a message names with @."""

    shown, signed = shown.strip(), signed.strip()
    return shown != signed and not ("@" in shown and shown in signed)
