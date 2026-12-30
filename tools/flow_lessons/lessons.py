"""Lessons of the flow: an agent proposes, a person decides, and later cases can upset them.

A lesson rests on at least two repaired cases of the gate log, or on one cause that an experiment
showed. Once accepted it is given to agents
that work towards its gate. Each use is reported with the case it met; one failure marks the lesson
as disputed, and it is then no longer given.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from nailong_agent_sdk.foundations.contracts import SkillContext
from nailong_agent_sdk.foundations.hashing import canonical_hash
from nailong_agent_sdk.starter import tool
from nailong_agent_sdk.starter.chain_log import ChainedLog

from tools.flow_gates.gates import Gates

from .cases import Case, read_cases
from .causes import Causes

FIELDS = ("cause", "signs", "do", "limits")
FEWEST, LONGEST = 2, 600


class Lessons:
    def __init__(self, gates: Gates) -> None:
        self._gates = gates
        self.log = ChainedLog(gates.root / ".gates/lessons.jsonl", "The lesson log")

    def cases(self) -> list[Case]:
        checks = {name: gate.id for gate in self._gates.flow.gates for name in gate.evidence}
        return read_cases(self._gates.log.read(), checks)

    def all(self) -> list[dict[str, Any]]:
        found: dict[str, dict[str, Any]] = {}
        for record in self.log.read():
            kind, name = record["kind"], record["id"]
            if kind == "proposed":
                kept = ("id", "at", "by", "gate", "cases", *FIELDS)
                found[name] = {key: record[key] for key in kept}
                found[name]["proven"] = record.get("proven", "")
                found[name] |= {"status": "proposed", "given": 0, "outcomes": []}
                continue
            lesson = found[name]
            if kind == "given":
                lesson["given"] += 1
            elif kind == "outcome":
                lesson["outcomes"].append({k: record[k] for k in ("at", "case", "held", "what")})
                if not record["held"] and lesson["status"] == "accepted":
                    lesson["status"] = "disputed"
            else:
                lesson |= {"status": kind, "decided_by": record["by"], "why": record["why"]}
        for lesson in found.values():
            shown = {key: value for key, value in lesson.items() if key != "given"}
            lesson["digest"] = canonical_hash(shown)
        return list(found.values())

    def get(self, name: str) -> dict[str, Any]:
        found = {lesson["id"]: lesson for lesson in self.all()}
        if name not in found:
            raise ValueError(f"there is no lesson {name}; there are {sorted(found)}")
        return found[name]

    # What an agent does.

    def propose(
        self, by: str, cases: Sequence[str], *, proven: str = "", **text: str
    ) -> dict[str, Any]:
        """``proven`` names a cause that an experiment showed. One case is then enough."""

        for field in FIELDS:
            if not 1 <= len(text[field].strip()) <= LONGEST:
                raise ValueError(f"{field} needs 1 to {LONGEST} characters")
        known = {case.id: case for case in self.cases()}
        named = sorted(set(cases))
        if proven:
            return self._from_cause(by, proven, known, text)
        if missing := [name for name in named if name not in known]:
            raise ValueError(f"the gate log has no case {', '.join(missing)}")
        if left := [name for name in named if not known[name].repaired]:
            raise ValueError(f"{', '.join(left)}: not repaired yet, so nothing is learned from it")
        if len(named) < FEWEST:
            raise ValueError(f"a lesson needs {FEWEST} different cases; one is only a finding")
        if len(gates := {known[name].gate for name in named}) > 1:
            raise ValueError(f"the cases belong to different gates: {', '.join(sorted(gates))}")
        name = f"L-{len(self.all()) + 1:03}"
        body = {field: text[field].strip() for field in FIELDS}
        self._note("proposed", name, by=by, gate=gates.pop(), cases=named, **body)
        return self.get(name)

    def _from_cause(
        self, by: str, proven: str, known: dict[str, Case], text: dict[str, str]
    ) -> dict[str, Any]:
        cause = Causes(self._gates).get(proven)
        if cause["verdict"] != "proven":
            raise ValueError(f"{proven} is not proven, so nothing is learned from it")
        if old := next((x["id"] for x in self.all() if x["proven"] == proven), None):
            raise ValueError(f"{old} was drawn from {proven} already")
        tool, at = cause["tool"], cause["bad_at"]
        cases = [
            c.id
            for c in known.values()
            if (c.gate, c.tool) == (cause["gate"], tool)
            and c.failed_at <= at
            and (c.passed_at is None or at <= c.passed_at)
        ]
        name = f"L-{len(self.all()) + 1:03}"
        body = {field: text[field].strip() for field in FIELDS}
        about = {"gate": cause["gate"], "cases": cases, "proven": proven}
        self._note("proposed", name, by=by, **about, **body)
        return self.get(name)

    def outcome(self, name: str, case: str, held: bool, what: str) -> dict[str, Any]:
        lesson = self.get(name)
        if lesson["status"] not in {"accepted", "disputed"}:
            raise ValueError(f"{name} is {lesson['status']}; only an accepted lesson is tested")
        met = next((item for item in self.cases() if item.id == case), None)
        if met is None:
            raise ValueError(f"the gate log has no case {case}")
        if met.gate != lesson["gate"]:
            raise ValueError(f"{case} belongs to {met.gate} and {name} to {lesson['gate']}")
        if case in lesson["cases"]:
            raise ValueError(f"{name} was drawn from {case}, which cannot test it")
        if any(item["case"] == case for item in lesson["outcomes"]):
            raise ValueError(f"{case} was reported for {name} before")
        if held and not met.repaired:
            raise ValueError(f"{case} is not repaired, so {name} has not held there")
        if not what.strip():
            raise ValueError("say what happened")
        self._note("outcome", name, case=case, held=held, what=what.strip()[:LONGEST])
        return self.get(name)

    def tools(self, by: str) -> list[Any]:
        def lesson_cases() -> list[dict[str, Any]]:
            """List failed checks, what they missed, and which files changed before they passed."""
            return [vars(case) for case in self.cases()]

        def lesson_propose(
            cause: str, signs: str, do: str, limits: str, cases: list[str]
        ) -> dict[str, Any]:
            """Propose a lesson when two or more repaired cases had the same cause. signs says how
            to recognise it, do what to do, limits where it may not hold. A person decides on it."""
            return self.propose(by, cases, cause=cause, signs=signs, do=do, limits=limits)

        def lesson_outcome(id: str, case: str, held: bool, what: str) -> dict[str, Any]:
            """Report whether a lesson you followed held in a new case, and what happened."""
            return self.outcome(id, case, held, what)

        return [tool(item) for item in (lesson_cases, lesson_propose, lesson_outcome)]

    # What the flow does for an agent.

    def give(self, gate: str) -> list[SkillContext]:
        """The accepted lessons of a gate, for ``Agent(skills=...)``. That they were given is kept;
        whether they were followed is not known from it."""

        found = []
        for lesson in self.all():
            if lesson["status"] != "accepted" or lesson["gate"] != gate:
                continue
            self._note("given", lesson["id"])
            seen = [*lesson["cases"], *filter(None, [lesson["proven"]])]
            lines = [f"Lesson {lesson['id']}, seen in {', '.join(seen)}."]
            lines += [f"{field.capitalize()}: {lesson[field]}" for field in FIELDS]
            lines.append("Check the signs before you follow it, and report the outcome.")
            found.append(
                SkillContext(
                    id=f"lesson-{lesson['id']}",
                    version=lesson["digest"][:12],
                    content="\n".join(lines),
                )
            )
        return found

    # What only a person does.

    def decide(self, name: str, by: str, digest: str, accept: bool, why: str = "") -> dict:
        lesson = self.get(name)
        if digest != lesson["digest"]:
            raise ValueError(f"{name} has changed since you looked at it; look again")
        if lesson["status"] == "rejected" or (accept and lesson["status"] == "accepted"):
            raise ValueError(f"{name} is {lesson['status']} already")
        if not by.strip():
            raise ValueError("a decision needs the name of a person")
        if not why.strip() and (not accept or lesson["status"] == "disputed"):
            raise ValueError("say why")
        self._note("accepted" if accept else "rejected", name, by=by, why=why.strip())
        return self.get(name)

    def _note(self, kind: str, name: str, **about: Any) -> None:
        at = datetime.now(UTC).isoformat(timespec="seconds")
        record = self.log.append({"kind": kind, "id": name, "at": at, **about})
        self._gates.sign("lessons", record)
