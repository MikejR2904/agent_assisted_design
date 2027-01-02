"""The gates of a folder as a person sees them, and what a person can do about them.

The page shows every number with the limit it has to keep. In a folder without ``specifications/``
the same gates are shown as a plan, because nothing holds there. Deciding needs the passphrase of a
role, which this module passes on and never writes down.
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from tools.flow_gates.__main__ import FLOW, open_gates
from tools.flow_gates.gates import Gates, Problem, Verdict
from tools.flow_gates.model import COMPARE, Evidence, Gate, read_flow
from tools.flow_gates.people import join, unlock, with_key
from tools.flow_gates.signed import signing
from tools.flow_tools.runner import NEEDS, missing
from tools.flow_tools.work import jobs

from .assumed import doubts as assumed_wrongly
from .assumed import untested
from .chip import RUNNERS
from .contain import doubts
from .next_step import next_step

NEWEST = 40


def board(project: Path) -> dict[str, Any]:
    if not (project / "specifications").is_dir():
        flow = read_flow(FLOW)
        plan = [_gate(gate, None, None, set(), []) for gate in flow.gates]
        return {
            "in_force": False,
            "note": flow.note,
            "gates": plan,
            "history": [],
            "jobs": [],
            "assumed": [],
            "next": None,
        }
    gates = open_gates(project)
    records, may_sign = gates.log.read(), with_key(project)
    shown = [
        _gate(gates.flow.gate(verdict.gate), verdict, gates, may_sign, records)
        for verdict in gates.verdicts()
    ]
    for gate, points in zip(shown, gates.reviews().values(), strict=True):
        gate["review"] = [asdict(point) for point in points]
        gate["since"] = gates.since_signed(gate["id"])
    history = [_happened(record) for record in reversed(records[-NEWEST:])]
    waiting = [
        _job(job, gates) for job in jobs(project) if job["state"] == "waits" and "why" not in job
    ]
    for name, text in {**assumed_wrongly(project, gates), **doubts(project, gates)}.items():
        for gate in shown:
            for report in gate["reports"]:
                if report["name"] == name:
                    report["doubt"] = text
    return {
        "in_force": True,
        "note": gates.flow.note,
        "gates": shown,
        "history": history,
        "jobs": waiting,
        "assumed": untested(project),
        "next": next_step(gates),
    }


def _job(job: dict[str, Any], gates: Gates) -> dict[str, Any]:
    """A job that waits for its result. ``fits`` is False once a file it was made from changed."""

    fits = gates.inputs(job["evidence"]) == job["files"]
    return {key: job[key] for key in ("id", "tool", "evidence", "at")} | {"fits": fits}


def decide(project: Path, given: dict[str, Any], **where: Path) -> dict[str, Any]:
    """Sign for a role. ``state`` is the state the person looked at, so nothing newer is signed."""

    asked = {key: given.get(key) for key in ("gate", "role", "passphrase", "state")}
    if missing := [key for key, value in asked.items() if not isinstance(value, str) or not value]:
        raise ValueError(f"{', '.join(missing)}: missing")
    approved, waived = given.get("approved"), given.get("waived") or {}
    answers = given.get("answers") or {}
    reason = str(given.get("reason") or "").strip()
    if not isinstance(approved, bool):
        raise ValueError('"approved" must be true or false')
    if not isinstance(waived, dict) or not all(isinstance(why, str) for why in waived.values()):
        raise ValueError('"waived" must give a reason for each number')
    if not isinstance(answers, dict) or not all(isinstance(it, str) for it in answers.values()):
        raise ValueError('"answers" must give a text for each question of the review')
    if not approved and not reason:
        raise ValueError("say why the gate is sent back")
    signer = unlock(asked["role"], asked["passphrase"], **where)
    open_gates(project, sign=signing(project)).decide(
        asked["gate"],
        signer,
        digest=asked["state"],
        approved=approved,
        waive=waived,
        reason=reason,
        answers=answers,
    )
    return board(project)


def let_sign(project: Path, role: str, passphrase: str, **where: Path) -> None:
    roles = {name for gate in read_flow(FLOW).gates for name in gate.signed_by}
    if role not in roles:
        raise ValueError(f'no gate is signed by "{role}"; the roles are {sorted(roles)}')
    if not (project / "specifications").is_dir():
        raise ValueError(f"{project} has no specifications/ folder, so there is nothing to sign")
    join(project, role, passphrase, **where)


def _gate(
    gate: Gate,
    verdict: Verdict | None,
    gates: Gates | None,
    may_sign: set[str],
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    shown: dict[str, Any] = {
        "id": gate.id,
        "title": gate.title,
        "asks": gate.asks,
        "opens": gate.opens,
        "locks": gate.locks,
        "signers": [{"role": role, "has_key": role in may_sign} for role in gate.signed_by],
        "open": verdict is not None and verdict.open,
        "lets_run": verdict is not None and verdict.lets_run,
        "review": [
            {"id": name, "asks": item.asks, "look": []} for name, item in gate.review.items()
        ],
        "since": None,
        "state": verdict.state if verdict else "planned",
        "why": verdict.why if verdict else "",
        "digest": verdict.digest if verdict else "",
        "reports": [_report(name, item, verdict, gates) for name, item in gate.evidence.items()],
        "decision": None,
    }
    if verdict and verdict.signed_by:
        for record in reversed(records):
            if record["kind"] == "decision" and record["state"] == verdict.digest:
                keys = ("approved", "waived", "reason", "review", "at")
                shown["decision"] = {"by": verdict.signed_by, **{key: record[key] for key in keys}}
                break
    return shown


def _report(
    name: str, item: Evidence, verdict: Verdict | None, gates: Gates | None
) -> dict[str, Any]:
    problem: Problem | None = None
    if verdict:
        found = [p for p in verdict.problems if p.about == name and not p.can_be_waived]
        problem = found[0] if found else None
    numbers = []
    for label, measure in item.measures.items():
        limit = gates.limit_of(measure) if gates else measure.limit
        value = verdict.values.get(label) if verdict else None
        numbers.append(
            {
                "name": label,
                "value": value,
                "must": measure.must,
                "limit": measure.limit if limit is None else limit,
                "unit": measure.unit,
                "source": measure.source,
                "good": None
                if value is None or not isinstance(limit, int | float)
                else COMPARE[measure.must](value, limit),
                "waived": bool(verdict and label in verdict.waived),
            }
        )
    missed = any(number["good"] is False and not number["waived"] for number in numbers)
    state = "planned" if verdict is None else problem.kind if problem else "good"
    return {
        "name": name,
        "file": item.report,
        "made_from": item.made_from,
        "tool": item.tool,
        "in_chat": item.tool in RUNNERS,
        "not_here": missing(item.tool) if item.tool in NEEDS else [],
        "state": "limit" if missed and problem is None else state,
        "text": problem.text.removeprefix(f"{name}: ") if problem else "",
        "doubt": "",
        "numbers": numbers,
    }


def _happened(record: dict[str, Any]) -> dict[str, Any]:
    kind, good = record["kind"], True
    if kind == "report":
        good = not record.get("missed")
        text = f"{record['tool']} wrote the report on {record['evidence']}"
        text += " on another computer" if "where" in record else ""
        text += "" if good else f", which misses {len(record['missed'])}"
        text += ", counted again after a choice was taken back" if "again" in record else ""
    elif kind == "failed":
        good, text = (
            False,
            f"{record['tool']} failed, so there is no report on {record['evidence']}",
        )
    elif kind == "refused":
        good, text = False, f"{record['tool']} was refused by {record['gate']}"
    elif kind == "decision":
        good = record["approved"]
        text = f"{record['source']['identifier']} "
        text += f"completed {record['gate']}" if good else f"sent {record['gate']} back"
        text += f" with an exception for {', '.join(record['waived'])}" if record["waived"] else ""
        text += f": {record['reason']}" if record["reason"] else ""
    else:
        text = kind
    return {"at": record["at"], "kind": kind, "good": good, "text": text}
