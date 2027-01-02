"""Whether each gate is open, worked out anew from the files every time it is asked.

Nothing here stores "approved". A gate is open when all of this holds at once: the gate before it is
open, every report was written by its tool and not touched since, the files it was made from are
still the same, each number keeps its limit, and a person who may sign it has answered the
questions of its review and signed exactly this state. Good reports never complete a gate. Change a
file and the gate shuts, with every gate after it. Tools that a gate locks stop when it opens, until
a person says no to it again.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from nailong_agent_sdk.foundations.hashing import canonical_hash, sha256_hex
from nailong_agent_sdk.foundations.jcs import jcs_bytes
from nailong_agent_sdk.observability.signers import CheckpointSigner
from nailong_agent_sdk.observability.telemetry_models import DecisionSource, TelemetryAuthority
from nailong_agent_sdk.starter import ToolEvent
from nailong_agent_sdk.starter.chain_log import ChainedLog
from nailong_agent_sdk.tools.decision_signatures import ApproverKeys, signed_source

from tools.spec_gate.model import read_numbers

from .kept import keep
from .model import COMPARE, Evidence, Flow, Gate, Measure

SHORTEST_ANSWER = 20
Review = dict[str, dict[str, str]]


@dataclass(frozen=True)
class Point:
    """Something the person who signs has to answer. ``look`` are files that help to."""

    id: str
    asks: str
    look: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Problem:
    about: str
    kind: str
    text: str

    @property
    def can_be_waived(self) -> bool:
        """Only a number a person has seen. A missing or old report is made again, not excused."""

        return self.kind == "limit"


@dataclass(frozen=True)
class Verdict:
    gate: str
    state: str
    digest: str
    problems: list[Problem] = field(default_factory=list)
    values: dict[str, float | None] = field(default_factory=dict)
    waived: list[str] = field(default_factory=list)
    signed_by: str | None = None
    why: str = ""
    lets_run: bool = False
    """Whether the tools it opens may run. That can be before a person completed it."""

    @property
    def open(self) -> bool:
        return self.state == "open"


class Gates:
    def __init__(
        self,
        flow: Flow,
        root: Path,
        log: Path,
        keys: ApproverKeys,
        step: Callable[[ToolEvent], dict[str, Any]] | None = None,
        sign: Callable[[str, dict[str, Any]], None] | None = None,
        raised: Callable[[Gates], dict[str, list[Point]]] | None = None,
    ) -> None:
        """``step`` says where a call came from, and goes into the record of its report. ``sign``
        gets each record after it was written. ``raised`` gives what the state of the work adds to
        the questions of each gate."""

        self.flow = flow
        self.root = root
        self.log = ChainedLog(log, "The gate log")
        self._keys = keys
        self._step = step or (lambda event: {})
        self.sign = sign or (lambda log, record: None)
        self._raised = raised or (lambda gates: {})
        self._told: dict[str, dict[str, Any]] = {}
        self._before: dict[str, dict[str, tuple[dict[str, str], int]]] = {}

    def verdicts(self) -> list[Verdict]:
        records = self.log.read()
        found: list[Verdict] = []
        for gate in self.flow.gates:
            found.append(self._judge(gate, found[-1] if found else None, records))
        return found

    def verdict(self, name: str) -> Verdict:
        self.flow.gate(name)
        return next(item for item in self.verdicts() if item.gate == name)

    # What the agent runs into.

    def before_tool(self, event: ToolEvent) -> str | None:
        """Refuse a tool whose gate is shut, and say what would open it."""

        needed = self.flow.gate_for(event.tool)
        if needed == "unknown":
            return f'"{event.tool}" is in no gate of the flow, so it may not run.'
        if needed is not None and not (verdict := self.verdict(needed)).lets_run:
            self._note({"kind": "refused", "tool": event.tool, "gate": needed})
            return f'"{event.tool}" waits for gate {needed}: {explain(verdict)}'
        for name in self.flow.locked_by(event.tool):
            if self.verdict(name).open:
                self._note({"kind": "refused", "tool": event.tool, "gate": name})
                return (
                    f'"{event.tool}" is locked by gate {name}. Only a person can reopen it. '
                    "Say what you would change and why."
                )
        self._before[_call(event)] = {
            name: (self._inputs(item), self._written(item))
            for name, item in self._made_by(event.tool)
        }
        return None

    def after_tool(self, event: ToolEvent) -> None:
        """Write down which report a tool made and from which files. The agent has no part in it."""

        before = self._before.pop(_call(event), None)
        told = self._told.pop(event.tool, {})
        if before is None:
            return
        if event.result is None or event.result.status != "succeeded":
            for name, _ in self._made_by(event.tool):
                about = {"kind": "failed", "evidence": name, "tool": event.tool}
                made_from = before.get(name, ({}, 0))[0]
                keep(self.root, made_from)
                self._note({**about, **self._step(event), **told, "made_from": made_from})
            return
        for name, item in self._made_by(event.tool):
            inputs, written = before.get(name, ({}, 0))
            if self._written(item) != written and inputs == self._inputs(item):
                about = {"arguments": canonical_hash(event.arguments), **self._step(event), **told}
                self._report(name, item, inputs, about)

    def tell(self, tool: str, **about: Any) -> None:
        """What the tool that runs now knows of its run: its version and the files it wrote. It goes
        into the record of the report."""

        self._told[tool] = about

    def bring_in(
        self, name: str, content: bytes, made_from: dict[str, str], about: dict[str, Any]
    ) -> Verdict:
        """Take a report that its tool wrote on another computer. ``made_from`` are the files it
        was given there; they must be the ones that are here now."""

        gate, item = self._evidence(name)
        needed = self.flow.gate_for(item.tool)
        if needed is not None and not (verdict := self.verdict(needed)).lets_run:
            raise ValueError(f'"{item.tool}" waits for gate {needed}: {explain(verdict)}')
        if changed := _differences(made_from, self._inputs(item)):
            raise ValueError(
                f"{', '.join(changed[:3])} changed since the files were taken there, so the "
                f"{name} report is about another design; run it again"
            )
        path = self.root / item.report
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        self._report(name, item, made_from, about)
        return self.verdict(gate.id)

    def files(self) -> list[str]:
        """The files the gates know: every report, and what the reports are made from."""

        items = [item for gate in self.flow.gates for item in gate.evidence.values()]
        found = {name for item in items for name in self._inputs(item)}
        found |= {item.report for item in items if (self.root / item.report).is_file()}
        return sorted(found)

    def inputs(self, name: str) -> dict[str, str]:
        """The files a report is made from, with the digest each has now."""

        return self._inputs(self._evidence(name)[1])

    def _evidence(self, name: str) -> tuple[Gate, Evidence]:
        for gate in self.flow.gates:
            if name in gate.evidence:
                return gate, gate.evidence[name]
        raise ValueError(f'no gate has a report on "{name}"')

    def _report(
        self, name: str, item: Evidence, made_from: dict[str, str], about: dict[str, Any]
    ) -> None:
        record: dict[str, Any] = {
            "kind": "report",
            "evidence": name,
            "tool": item.tool,
            **about,
            "report": sha256_hex((self.root / item.report).read_bytes()),
            "made_from": made_from,
        }
        keep(self.root, {**made_from, item.report: record["report"]})
        values: dict[str, float | None] = {}
        _, problems = self._look(name, item, [record], values)
        missed = [f"{found.kind}: {found.about}" for found in problems]
        self._note({**record, "values": values, "missed": missed})

    def _note(self, record: dict[str, Any]) -> None:
        at = datetime.now(UTC).isoformat(timespec="seconds")
        self.sign("gates", self.log.append({**record, "at": at}))

    # What a person does.

    def reviews(self) -> dict[str, list[Point]]:
        """For each gate what a person has to answer before they sign it."""

        raised = self._raised(self)
        return {
            gate.id: [
                *(
                    Point(name, item.asks, self._there(item.look))
                    for name, item in gate.review.items()
                ),
                *raised.get(gate.id, []),
            ]
            for gate in self.flow.gates
        }

    def since_signed(self, name: str) -> dict[str, Any] | None:
        """What changed since a person last approved the gate. None when nobody has."""

        gate, records = self.flow.gate(name), self.log.read()
        for place in range(len(records) - 1, -1, -1):
            record = records[place]
            if (record["kind"], record.get("gate")) == ("decision", name) and record["approved"]:
                break
        else:
            return None
        files: set[str] = set()
        for evidence, item in gate.evidence.items():
            made = [
                r for r in records[:place] if (r["kind"], r.get("evidence")) == ("report", evidence)
            ]
            if made:
                files.update(_differences(made[-1]["made_from"], self._inputs(item)))
        return {"at": record["at"], "files": sorted(files)}

    def message(
        self,
        name: str,
        digest: str,
        approved: bool,
        waived: dict[str, str],
        reason: str,
        review: Review,
    ) -> bytes:
        return jcs_bytes(
            {
                "kind": "gate-decision",
                "flow": self.flow.name,
                "gate": name,
                "state": digest,
                "approved": approved,
                "waived": waived,
                "reason": reason,
                "review": review,
            }
        )

    def decide(
        self,
        name: str,
        signer: CheckpointSigner,
        *,
        digest: str,
        approved: bool = True,
        waive: dict[str, str] | None = None,
        reason: str = "",
        answers: dict[str, str] | None = None,
    ) -> Verdict:
        """Record the signed decision on the state ``digest``, the one the person looked at.

        To approve, ``answers`` has an answer to each point of the review, and ``reason`` says why
        this is enough. ``approved=False`` sends the gate back, which also reopens what it locked.
        """

        waived, review = waive or {}, {}
        now = self.verdict(name)
        if digest != now.digest:
            raise ValueError(f"{name} has changed since you looked at it; look again")
        if approved:
            if now.state == "waits":
                raise ValueError(f"{name} cannot be approved: {now.why}")
            left = [p for p in now.problems if p.about not in waived or not p.can_be_waived]
            if left:
                raise ValueError(f"{name} cannot be approved: {'; '.join(p.text for p in left)}")
            if empty := [item for item, reason in waived.items() if not reason.strip()]:
                raise ValueError(f"a waiver needs a reason: {empty}")
            review = _reviewed(name, self.reviews()[name], answers or {})
        message = self.message(name, digest, approved, waived, reason, review)
        source = signed_source(message, signer)
        if problem := self._unsigned(
            self.flow.gate(name), source, digest, approved, waived, reason, review
        ):
            raise ValueError(f"{name}: {problem}")
        self._note(
            {
                "kind": "decision",
                "gate": name,
                "state": digest,
                "approved": approved,
                "waived": waived,
                "reason": reason,
                "review": review,
                "source": source.model_dump(mode="json", exclude_none=True),
            }
        )
        return self.verdict(name)

    # How a gate is judged.

    def _judge(self, gate: Gate, earlier: Verdict | None, records: list[dict[str, Any]]) -> Verdict:
        problems: list[Problem] = []
        values: dict[str, float | None] = {}
        seen: dict[str, Any] = {}
        for name, item in gate.evidence.items():
            seen[name], found = self._look(name, item, records, values)
            problems += found
        digest = canonical_hash(
            {
                "rules": gate.model_dump(mode="json"),
                "evidence": seen,
                "earlier": earlier.digest if earlier else None,
            }
        )
        if earlier is not None and not earlier.open:
            why = f"gate {earlier.gate} is not open"
            return Verdict(gate.id, "waits", digest, problems, values, why=why)
        decision, ignored = self._decision(gate, digest, records)
        waived = decision["waived"] if decision and decision["approved"] else {}
        left = [p for p in problems if p.about not in waived or not p.can_be_waived]
        if decision and not decision["approved"]:
            state = "sent back"
        elif left:
            state = "not ready"
        else:
            state = "open" if decision else "needs a person"
        by = decision["source"]["identifier"] if decision else None
        if state == "sent back":
            ignored = decision["reason"]
        lets_run = state == "open" or (gate.opens_on == "reports" and state == "needs a person")
        return Verdict(gate.id, state, digest, left, values, sorted(waived), by, ignored, lets_run)

    def _look(
        self,
        name: str,
        item: Evidence,
        records: list[dict[str, Any]],
        values: dict[str, float | None],
    ) -> tuple[Any, list[Problem]]:
        path = self.root / item.report
        made = [r for r in records if r["kind"] == "report" and r["evidence"] == name]
        if not path.is_file() or not made:
            return None, [Problem(name, "missing", f"{name}: {item.tool} has not made a report")]
        last, content = made[-1], path.read_bytes()
        seen: dict[str, Any] = {"report": sha256_hex(content), "made_from": self._inputs(item)}
        if seen["report"] != last["report"]:
            text = f"{name}: {item.report} was changed after {item.tool} wrote it"
            return seen, [Problem(name, "touched", text)]
        if changed := _differences(last["made_from"], seen["made_from"]):
            text = f"{name}: made before {', '.join(changed[:3])} changed; run {item.tool} again"
            return seen, [Problem(name, "old", text)]
        report = content.decode("utf-8", errors="replace")
        if not re.search(item.says_it_finished, report, re.MULTILINE):
            return seen, [Problem(name, "unfinished", f"{name}: {item.tool} did not finish")]
        found = []
        for label, measure in item.measures.items():
            value = values[label] = measure.read(report)
            limit = self.limit_of(measure)
            if isinstance(measure.limit, str):
                seen[f"limit of {label}"] = limit
            if value is None:
                found.append(Problem(name, "unread", f"{name}: the report gives no {label}"))
            elif limit is None:
                text = f"{name}: the specification gives no {measure.limit} for {label}"
                found.append(Problem(name, "unread", text))
            elif not COMPARE[measure.must](value, limit):
                text = (
                    f"{name}: {label} is {value:g} {measure.unit}".rstrip()
                    + f" and must be {measure.must} {limit:g} ({measure.source})"
                )
                found.append(Problem(label, "limit", text))
        return seen, found

    def limit_of(self, measure: Measure) -> float | None:
        """The number a measure has to keep. None when the specification does not give it."""

        if not isinstance(measure.limit, str):
            return measure.limit
        try:
            number = read_numbers(self.root / "specifications").get(measure.limit)
        except (OSError, ValueError):
            return None
        return None if number is None else float(number)

    def _decision(
        self, gate: Gate, digest: str, records: list[dict[str, Any]]
    ) -> tuple[dict[str, Any] | None, str]:
        """The last valid decision about this very state, and why others do not count."""

        ignored = ""
        for record in reversed(records):
            if record["kind"] != "decision" or record["gate"] != gate.id:
                continue
            if record["state"] != digest:
                ignored = ignored or "something changed since it was signed"
                continue
            source = DecisionSource.model_validate(record["source"])
            problem = self._unsigned(
                gate,
                source,
                digest,
                record["approved"],
                record["waived"],
                record["reason"],
                record.get("review", {}),
            )
            if problem is None:
                return record, ""
            ignored = problem
        return None, ignored

    def _unsigned(
        self,
        gate: Gate,
        source: DecisionSource,
        digest: str,
        approved: bool,
        waived: dict[str, str],
        reason: str,
        review: Review,
    ) -> str | None:
        if source.authority is not TelemetryAuthority.HUMAN:
            return "only a person can decide a gate"
        if source.identifier not in gate.signed_by:
            return f'"{source.identifier}" may not sign it; {gate.signed_by} may'
        if approved and not reason.strip():
            return "say why this is enough to complete it"
        if approved and (left := [item for item in gate.review if item not in review]):
            return f"the review leaves out {', '.join(left)}"
        message = self.message(gate.id, digest, approved, waived, reason, review)
        return self._keys.problem(source, message)

    def _there(self, patterns: list[str]) -> list[str]:
        found = [p for pattern in patterns for p in sorted(self.root.glob(pattern)) if p.is_file()]
        return [path.relative_to(self.root).as_posix() for path in dict.fromkeys(found)]

    def _made_by(self, tool: str) -> list[tuple[str, Evidence]]:
        items = [pair for gate in self.flow.gates for pair in gate.evidence.items()]
        return [(name, item) for name, item in items if item.tool == tool]

    def _written(self, item: Evidence) -> int:
        """When the report was written, so that one left from an earlier run is not taken as new."""

        path = self.root / item.report
        return path.stat().st_mtime_ns if path.is_file() else 0

    def _inputs(self, item: Evidence) -> dict[str, str]:
        found = {
            path.relative_to(self.root).as_posix(): sha256_hex(path.read_bytes())
            for pattern in item.made_from
            for path in self.root.glob(pattern)
            if path.is_file() and path != self.root / item.report
        }
        return dict(sorted(found.items()))


def _reviewed(gate: str, points: list[Point], answers: dict[str, str]) -> Review:
    """The questions with the answers, as they are signed. An answer has to say something."""

    given = {name: " ".join(text.split()) for name, text in answers.items()}
    if unknown := sorted(set(given) - {point.id for point in points}):
        raise ValueError(f"{gate}: the review does not ask about {', '.join(unknown)}")
    if short := [p.id for p in points if len(given.get(p.id, "")) < SHORTEST_ANSWER]:
        raise ValueError(
            f"{gate}: say what you looked at and found, in {SHORTEST_ANSWER} characters or more, "
            f"about {', '.join(short)}"
        )
    if len({text.casefold() for text in given.values()}) < len(given):
        raise ValueError(f"{gate}: two answers of the review are the same")
    return {point.id: {"asks": point.asks, "answer": given[point.id]} for point in points}


def explain(verdict: Verdict) -> str:
    parts = [verdict.state, *(problem.text for problem in verdict.problems)]
    if verdict.why:
        parts.append(verdict.why)
    return "; ".join(parts) + "."


def _call(event: ToolEvent) -> str:
    return canonical_hash({"tool": event.tool, "arguments": event.arguments})


def _differences(old: dict[str, str], new: dict[str, str]) -> list[str]:
    return sorted(name for name in {*old, *new} if old.get(name) != new.get(name))
