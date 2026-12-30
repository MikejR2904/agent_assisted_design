"""What was built on a change that was later shown to be wrong.

A report, a decision or a fork is named when it holds the file as it was while the number failed.
Being named means that it has to be looked at again, not that it is wrong.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from nailong_agent_sdk.developer_tools.trace_impact import trace_impact
from nailong_agent_sdk.foundations.hashing import sha256_hex

from tools.flow_gates.gates import Gates
from tools.flow_gates.model import COMPARE
from tools.flow_gates.signed import WORKSPACE, digest_of
from tools.flow_lessons.causes import Causes, named
from tools.flow_lessons.lessons import Lessons

from .copies import COPIES, FILES, listed, root_of
from .record import records_of


def reached(project: Path, gates: Gates, cause: dict[str, Any]) -> dict[str, Any]:
    records = gates.log.read()
    files = named(cause["sets"])
    places = {digest_of(record): place for place, record in reversed(list(enumerate(records)))}
    start, turn = places.get(cause["good_run"], 0), places.get(cause["bad_run"], 0)
    end = _repaired(gates, records, cause, turn)
    inside = records[start + 1 : end]
    wrong = _wrong(records[turn:end], cause, files)
    reports = {}
    for record in inside:
        if record["kind"] != "report" or record["evidence"] == cause["evidence"]:
            continue
        if _holds(record["made_from"], wrong):
            reports[record["evidence"]] = {
                "report": record["evidence"],
                "at": record["at"],
                "passed": not record["missed"],
                "now": _is_now(gates, records, record),
            }
    decisions, seen = [], False
    for record in inside:
        if record["kind"] == "report":
            seen = seen or _holds(record["made_from"], wrong)
        elif record["kind"] == "decision" and record["approved"] and seen:
            by = record["source"]["identifier"]
            decisions.append({"gate": record["gate"], "by": by, "at": record["at"]})
    root, _ = root_of(project)
    forks = [
        told["id"]
        for told in listed(root)
        if told["state"] == "open"
        and _holds(_now(root / COPIES / told["id"] / FILES, files), wrong)
    ]
    cases = {
        lesson["id"]
        for lesson in Lessons(gates).all()
        if lesson["status"] == "accepted"
        and lesson["proven"] != cause["id"]
        and any(_met(gates, name, reports) for name in lesson["cases"])
    }
    return {
        "repaired": None if end is None else records[end]["at"],
        "still": _holds(_now(project, files), wrong),
        "reports": list(reports.values()),
        "decisions": decisions,
        "forks": forks,
        "lessons": sorted(cases),
        "chats": _readers(project, cause, wrong),
    }


def doubts(project: Path, gates: Gates) -> dict[str, str]:
    """For each report that counts now: the change it holds that was shown to be wrong."""

    found: dict[str, str] = {}
    for cause in Causes(gates).all():
        if cause["verdict"] != "proven":
            continue
        about = reached(project, gates, cause)
        for item in about["reports"]:
            if item["now"] and about["still"]:
                files = ", ".join(named(cause["sets"]))
                found[item["report"]] = (
                    f"made with the change of {files} that made {cause['evidence']} fail"
                )
    return found


def _repaired(
    gates: Gates, records: list[dict[str, Any]], cause: dict[str, Any], turn: int
) -> int | None:
    """The place of the first run after the bad one that made the number good again."""

    measure = gates.flow.gate(cause["gate"]).evidence[cause["evidence"]].measures[cause["number"]]
    limit = gates.limit_of(measure)
    for place, record in enumerate(records[turn:], turn):
        if record["kind"] == "report" and record["evidence"] == cause["evidence"]:
            value = record.get("values", {}).get(cause["number"])
            if value is not None and limit is not None and COMPARE[measure.must](value, limit):
                return place
    return None


def _wrong(
    records: list[dict[str, Any]], cause: dict[str, Any], files: list[str]
) -> dict[str, set[str | None]]:
    """What each blamed file held while the number failed. A later change on top of the wrong one
    is wrong too, until the number is good."""

    found: dict[str, set[str | None]] = {name: {cause["bad"].get(name)} for name in files}
    for record in records:
        if record["kind"] == "report" and record["evidence"] == cause["evidence"]:
            for name in files:
                if (held := record["made_from"].get(name)) != cause["good"].get(name):
                    found[name].add(held)
    return found


def _holds(made_from: dict[str, Any], wrong: dict[str, set[str | None]]) -> bool:
    return any(name in made_from and made_from[name] in held for name, held in wrong.items())


def _now(folder: Path, files: list[str]) -> dict[str, str | None]:
    return {
        name: sha256_hex((folder / name).read_bytes()) if (folder / name).is_file() else None
        for name in files
    }


def _is_now(gates: Gates, records: list[dict[str, Any]], record: dict[str, Any]) -> bool:
    """Whether this is the report that its gate reads."""

    name = record["evidence"]
    last = [r for r in records if r["kind"] == "report" and r["evidence"] == name][-1]
    return last is record and gates.inputs(name) == record["made_from"]


def _met(gates: Gates, case: str, reports: dict[str, Any]) -> bool:
    """Whether a case ended with a report that holds the wrong change."""

    held = next((item for item in Lessons(gates).cases() if item.id == case), None)
    return held is not None and any(held.passed_at == item["at"] for item in reports.values())


def _readers(
    project: Path, cause: dict[str, Any], wrong: dict[str, set[str | None]]
) -> list[dict[str, Any]]:
    """The chats whose agent read a blamed file as the wrong step left it, and what they wrote
    after that."""

    found: dict[str, dict[str, Any]] = {}
    with records_of(project) as records:
        record = records.of(root_of(project)[1])
        if record is None:
            return []
        workspace = project / WORKSPACE
        for run, step in record.writers({n: held - {None} for n, held in wrong.items()}):
            try:
                impact = trace_impact(workspace, project, run, tool_call_id=step)
            except (ValueError, OSError):
                continue
            wrote: dict[str, set[str]] = {}
            for item in impact.artifacts:
                wrote.setdefault(item.writer.agent_run_id or "", set()).add(item.path)
            for item in impact.exposed:
                reader = record.run(item.run_id)
                if reader is None or not reader.session:
                    continue
                held = found.setdefault(reader.chat, {"chat": reader.chat, "files": set()})
                held["files"] |= wrote.get(item.run_id, set()) - set(wrong)
    return [{"chat": item["chat"], "files": sorted(item["files"])} for item in found.values()]
