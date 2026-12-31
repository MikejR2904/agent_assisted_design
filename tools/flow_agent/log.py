"""The signed record itself, to read and to take along: every turn, call, answer, file and event.

``evidence.py`` says whether the record holds. This shows what is in it. Nothing comes from the
plain file of the chat, except in the download, where that file lies beside the record.
"""

from __future__ import annotations

import json
import zipfile
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from nailong_agent_sdk.agent.model_replay import RecordedTurn, load_recorded_run
from nailong_agent_sdk.developer_tools.prov_export import export_prov
from nailong_agent_sdk.foundations.errors import AgentSdkError
from nailong_agent_sdk.foundations.hashing import canonical_hash
from nailong_agent_sdk.memory.context_projection import FileToolResultJournal
from nailong_agent_sdk.starter.chain_log import ChainedLog

from .copies import CHATS, root_of
from .events import read_events
from .evidence import evidence, turns_of
from .record import WRITES, Call, Record, Run, records_of
from .versions import LOG

LONGEST = 20_000
LONGEST_EVENT = 4_000
HASHES = {"hash", "previous_hash"}
FLOW = {
    "gates": ".gates/log.jsonl",
    "lessons": ".gates/lessons.jsonl",
    "causes": ".gates/causes.jsonl",
    "extensions": LOG.as_posix(),
}
ABOUT = """# The record of a chat

Made by Nailong on {at}.

| File | What |
| --- | --- |
| `evidence.json` | Whether each run agreed with its signatures when this was made, who decided what, and what the check cannot catch. |
| `chat.jsonl` | The chat as the page shows it. This file is not signed. |
| `runs/N/log.md` | One message and the work on it, to read. |
| `runs/N/events.jsonl` | Every signed event. Each line holds the hash of the one before it. |
| `runs/N/transcript.jsonl` | What the model answered and what each tool was given and gave back, chained in the same way. |
| `runs/N/model/` | Exactly what the model was sent and what it answered, turn by turn. |
| `runs/N/results/` | What each tool was given and gave back, whole. The transcript shortens long ones and keeps their digest. |
| `runs/N/provenance.json` | What was made from what, by whom and who allowed it, in the W3C PROV format. |
| `files/` | Every version of a file that the agent wrote, named by its digest. `files/writes.jsonl` says which is which. |
| `flow/` | The logs of the gates, lessons and causes of the folder. |

The key that signs stays on the computer of the chat. Whoever has only these files can recompute the hashes, but cannot
check the signatures.

**Look before you share it.** It holds the messages, the instructions of the agent and the contents of files.
"""  # noqa: E501


def log(project: Path, chat: str, name: str) -> dict[str, Any]:
    """One run of a chat: its turns to read, and every event as it was recorded."""

    with _runs(project, chat) as runs:
        record, run = _find(runs, name)
        return {
            **_about(run, record.events(name)),
            "turns": _cut(_turns(record, run), LONGEST),
            "events": [_short(item) for item in _all(record, name)],
        }


def request(project: Path, chat: str, name: str, turn: int) -> dict[str, Any]:
    """What the model was sent in one turn."""

    with _runs(project, chat) as runs:
        record, _ = _find(runs, name)
        if held := _recorded(record, name).get(turn):
            return {"turn": turn, "request": held.request}
    raise ValueError(f"the request of turn {turn} is not on record")


def folder_log(project: Path, name: str) -> dict[str, Any]:
    """Every line of the log of the gates, the lessons or the causes."""

    if name not in FLOW:
        raise ValueError(f"there is no log {name!r}, only {', '.join(FLOW)}")
    lines = ChainedLog(project / FLOW[name], f"The log of {name}").read()
    return {
        "events": [
            _short(
                {
                    "chain": name,
                    "n": number,
                    "at": line["at"],
                    "type": line["kind"],
                    "hash": line["hash"],
                    "payload": {k: v for k, v in line.items() if k not in HASHES},
                }
            )
            for number, line in enumerate(lines, 1)
        ]
    }


@contextmanager
def _runs(project: Path, chat: str) -> Iterator[list[tuple[Record, Run]]]:
    """The runs of a chat, the oldest first, with those that the chat does not show."""

    _, copy = root_of(project)
    events = read_events(project / CHATS / f"{chat}.jsonl")
    own = [event for event in events if "copied" not in event]
    places = {copy, *(turn["copy"] for turn in turns_of(own, copy))}
    with records_of(project) as records:
        found = []
        for record in filter(None, map(records.of, places)):
            for name in record.run_ids():
                run = record.run(name)
                if run is not None and run.chat == chat:
                    found.append((record, run))
        yield sorted(found, key=lambda item: item[1].at)


def _find(runs: list[tuple[Record, Run]], name: str) -> tuple[Record, Run]:
    for record, run in runs:
        if run.id == name:
            return record, run
    raise ValueError(f"the signed record of this chat has no run {name}")


def _about(run: Run, events: list[dict[str, Any]]) -> dict[str, Any]:
    ends = [event for event in events if event["event_type"] == "agent.terminated"]
    told = ends[-1]["payload"].get("details") or {} if ends else {}
    return {
        "run": run.id,
        "asked": run.asked,
        "at": run.at,
        "ended": ends[-1]["occurred_at_utc"] if ends else None,
        "status": str(told.get("status") or "") if ends else "not ended",
        "reason": str(told.get("reason") or ""),
    }


# The turns.


def _turns(record: Record, run: Run) -> list[dict[str, Any]]:
    events, entries = record.events(run.id), record.entries(run.id)
    found: dict[int, dict[str, Any]] = {}
    began: dict[int, dict[str, Any]] = {}

    def turn(number: int) -> dict[str, Any]:
        empty = {"at": "", "ms": None, "model": "", "usage": {}, "reasoning": 0}
        lists = {"failed": [], "said": "", "calls": []}
        return found.setdefault(number, {"turn": number, "request": False, **empty, **lists})

    for event in events:
        held = event["payload"]
        if event["event_type"] == "agent.turn-started":
            began[held["iteration"]] = event
            turn(held["iteration"])["at"] = event["occurred_at_utc"]
        elif event["event_type"] == "model.turn-recorded":
            shown = turn(held["turn"])
            shown |= {
                "request": True,
                "ms": _between(began.get(held["turn"]), event),
                "model": held.get("model") or "",
                "usage": held.get("usage") or {},
                "reasoning": held.get("reasoning_chars") or 0,
            }
        elif event["event_type"] == "model.call-failed":
            turn(held["turn"])["failed"].append(f"{held['error_type']}: {held['message']}")
    spent, recorded = _spent(events), _recorded(record, run.id)
    journal = FileToolResultJournal(record.folder, read_only=True)
    made = {name: list(calls) for name, calls in run.calls.items()}
    for entry in entries:
        held, number = entry["payload"], entry["iteration"]
        if entry["event_type"] == "model-turn":
            whole = recorded.get(number)
            said = whole.response["turn"] if whole else held.get("turn") or {}
            turn(number)["said"] = str(
                (said.get("output") or {}).get("answer")
                or said.get("reason")
                or ("" if said else held.get("preview"))
                or ""
            )
        elif entry["event_type"] == "tool-result":
            name = held["tool_call_id"]
            call = made[name].pop(0) if made.get(name) else None
            times = spent[name].pop(0) if spent[name] else {"ms": None, "waited": None}
            if held.get("truncated"):
                held = _result(journal, held) or {**held, "result": {"output": held["preview"]}}
            turn(number)["calls"].append(_call(held, entry, call) | times)
    return [found[number] for number in sorted(found)]


def _recorded(record: Record, name: str) -> dict[int, RecordedTurn]:
    """What the model was sent and answered, whole. A turn that is not kept any more is absent."""

    try:
        return {held.envelope.turn: held for held in load_recorded_run(record.folder, name)}
    except (AgentSdkError, OSError, ValueError):
        return {}


def _result(journal: FileToolResultJournal, held: dict[str, Any]) -> dict[str, Any] | None:
    """The whole of a call that the transcript shortened, when it is still what was signed."""

    try:
        found = journal.read(str(held["result_handle_id"]))
        call, result = found["call"], found["result"]
    except (AgentSdkError, OSError, ValueError, KeyError, TypeError):
        return None
    if canonical_hash(found) != held.get("result_content_hash"):
        return None
    about = {"tool": call["name"], "tool_call_id": call["id"]}
    return {**about, "arguments": call["arguments"], "result": result}


def _call(held: dict[str, Any], entry: dict[str, Any], call: Call | None) -> dict[str, Any]:
    result = held.get("result") or {}
    return {
        "tool": held["tool"],
        "at": call.at if call else entry["occurred_at_utc"],
        "arguments": held.get("arguments") or {},
        "status": str(result.get("status") or ""),
        "output": _text(result.get("output")),
        "error": _text(result.get("error")),
        "decisions": [
            {"at": x["at"], "answer": x["answer"], "by": x["by"], "authority": x["authority"]}
            for x in (call.answers if call else [])
        ],
        "files": [{"path": k, "digest": v} for k, v in (call.wrote if call else {}).items()],
    }


def _spent(events: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """How long each call took, and how much of that it waited for an answer."""

    found: dict[str, list[dict[str, Any]]] = defaultdict(list)
    began: dict[str, Any] = {}
    waited: dict[str, int] = {}
    for event in events:
        name = str(event["payload"].get("tool_call_id") or "")
        if event["event_type"] == "tool.call-intended":
            began[name] = event
        elif event["event_type"] in {"approval.granted", "approval.denied"} and name in began:
            waited[name] = _between(began[name], event) or 0
        elif event["event_type"] == "tool.call-completed":
            whole = _between(began.pop(name, None), event)
            wait = waited.pop(name, None)
            ms = None if whole is None else whole - (wait or 0)
            found[name].append({"ms": ms, "waited": wait})
    return found


def _between(start: dict[str, Any] | None, end: dict[str, Any]) -> int | None:
    if start is None:
        return None
    return round((end["occurred_at_monotonic_ns"] - start["occurred_at_monotonic_ns"]) / 1e6)


def _text(value: Any) -> str:
    if value is None or isinstance(value, str):
        return value or ""
    return json.dumps(value, indent=1, ensure_ascii=False)


def _cut(value: Any, longest: int) -> Any:
    if isinstance(value, str) and len(value) > longest:
        return f"{value[:longest]}\n… {len(value) - longest} more characters are in the download"
    if isinstance(value, dict):
        return {key: _cut(item, longest) for key, item in value.items()}
    return [_cut(item, longest) for item in value] if isinstance(value, list) else value


# Every event.


def _all(record: Record, name: str) -> list[dict[str, Any]]:
    """Both chains of a run in the order of their times."""

    chains = {"events": record.events(name), "transcript": record.entries(name)}
    found = [
        {
            "chain": chain,
            "n": item["sequence"],
            "at": item["occurred_at_utc"],
            "type": item["event_type"],
            "hash": item["integrity_hash"],
            "payload": item["payload"],
        }
        for chain, items in chains.items()
        for item in items
    ]
    return sorted(found, key=lambda item: datetime.fromisoformat(item["at"]))


def _short(item: dict[str, Any]) -> dict[str, Any]:
    text = json.dumps(item["payload"], indent=1, ensure_ascii=False)
    return {**item, "payload": _cut(text, LONGEST_EVENT)}


# The download.


def pack_log(project: Path, chat: str, file: Path) -> None:
    """Write everything about a chat into one zip file."""

    at = datetime.now(UTC).isoformat(timespec="seconds")
    with (
        zipfile.ZipFile(file, "x", zipfile.ZIP_DEFLATED) as packed,
        _runs(project, chat) as runs,
    ):
        packed.writestr("README.md", ABOUT.format(at=at))
        packed.writestr("evidence.json", _json(evidence(project, chat)))
        plain = project / CHATS / f"{chat}.jsonl"
        if plain.is_file():
            packed.write(plain, "chat.jsonl")
        for name, place in FLOW.items():
            path = project / place
            if path.is_file():
                packed.write(path, f"flow/{name}.jsonl")
        for number, (record, run) in enumerate(runs, 1):
            _pack_run(packed, f"runs/{number:03}", record, run)
        _pack_files(packed, runs)


def _pack_run(packed: zipfile.ZipFile, place: str, record: Record, run: Run) -> None:
    events, entries = record.events(run.id), record.entries(run.id)
    packed.writestr(f"{place}/log.md", _to_read(_about(run, events), _turns(record, run)))
    packed.writestr(f"{place}/events.jsonl", _lines(events))
    packed.writestr(f"{place}/transcript.jsonl", _lines(entries))
    try:
        for held in load_recorded_run(record.folder, run.id):
            name = f"{place}/model/turn-{held.envelope.turn:03}"
            packed.writestr(f"{name}-sent.json", _json(held.request))
            packed.writestr(f"{name}-answer.json", _json(held.response))
        journal = FileToolResultJournal(record.folder, read_only=True)
        for number, handle in enumerate(journal.handles_of(run.id), 1):
            packed.writestr(f"{place}/results/{number:03}.json", _json(journal.read(handle)))
        packed.writestr(
            f"{place}/provenance.json", _json(export_prov(record.folder, run.id, record.folder))
        )
    except (AgentSdkError, OSError, ValueError) as error:
        packed.writestr(f"{place}/not-complete.txt", f"Something is missing here: {error}\n")


def _pack_files(packed: zipfile.ZipFile, runs: list[tuple[Record, Run]]) -> None:
    lines, there = [], set()
    for folder in dict.fromkeys(record.folder for record, _ in runs):
        names = {run.id for record, run in runs if record.folder == folder}
        path = folder / WRITES
        for line in path.read_text("utf-8").splitlines() if path.is_file() else []:
            try:
                item = json.loads(line)
                writer = item["manifest"]["agent_run_id"]
            except (ValueError, KeyError, TypeError):
                continue
            if writer not in names:
                continue
            lines.append(line)
            digest = str(item.get("sha256") or "")
            held = folder / ".agent-artifacts/content" / digest
            if digest and digest not in there and held.is_file():
                there.add(digest)
                packed.write(held, f"files/{digest}")
    if lines:
        packed.writestr("files/writes.jsonl", "\n".join(lines) + "\n")


def _json(value: Any) -> str:
    return json.dumps(value, indent=1, ensure_ascii=False)


def _lines(items: list[dict[str, Any]]) -> str:
    return "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in items)


def _to_read(about: dict[str, Any], turns: list[dict[str, Any]]) -> str:
    found = [f"# {about['asked'].splitlines()[0] if about['asked'] else about['run']}", ""]
    found += [f"Run `{about['run']}`, from {about['at']} to {about['ended'] or 'no end'}."]
    found += [f"It ended as: {' '.join(filter(None, [about['status'], about['reason']]))}.", ""]
    found += ["## Asked", "", _fenced(about["asked"]), ""]
    for turn in turns:
        told = [turn["model"], _seconds(turn["ms"]), *_counted(turn["usage"])]
        found += [f"## Turn {turn['turn']}", "", f"{turn['at']} {', '.join(filter(None, told))}"]
        found += [f"\nThe model call failed: {text}" for text in turn["failed"]]
        for call in turn["calls"]:
            took = ", ".join(filter(None, [call["status"], _seconds(call["ms"])]))
            found += ["", f"### {call['tool']}: {took}", "", _fenced(_json(call["arguments"]))]
            found += [
                f"\n{x['at']}: {x['answer']} by {x['by'] or 'nobody'} ({x['authority'] or 'rule'})"
                for x in call["decisions"]
            ]
            found += [f"\nWrote `{x['path']}` ({x['digest'] or 'deleted'})" for x in call["files"]]
            found += [f"\n{_fenced(text)}" for text in (call["output"], call["error"]) if text]
        if turn["said"]:
            found += ["", turn["said"]]
        found.append("")
    return "\n".join(found)


def _fenced(text: str) -> str:
    mark = "```"
    while mark in text:
        mark += "`"
    return f"{mark}\n{text}\n{mark}"


def _seconds(ms: int | None) -> str:
    return "" if ms is None else f"{ms / 1000:.1f} s"


def _counted(usage: dict[str, Any]) -> list[str]:
    return [f"{value} {key.replace('_', ' ')}" for key, value in usage.items() if value]
