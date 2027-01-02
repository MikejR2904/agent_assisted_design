"""What ``flow.yaml`` holds: the gates in order, what each needs to see, and which tools wait."""

from __future__ import annotations

import re
from collections.abc import Callable
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Literal

import yaml
from nailong_agent_sdk.foundations.contracts import StrictModel
from pydantic import Field, model_validator

COMPARE: dict[str, Callable[[float, float], bool]] = {
    "<=": lambda value, limit: value <= limit,
    ">=": lambda value, limit: value >= limit,
    "==": lambda value, limit: value == limit,
}


class Measure(StrictModel):
    """One number in a report and the limit it has to keep.

    A limit given as a name, such as ``verification.programs``, is that value of the specification.
    """

    find: str | None = None
    count: str | None = None
    must: Literal["<=", ">=", "=="]
    limit: float | str
    unit: str = ""
    source: str = Field(min_length=1)

    @model_validator(mode="after")
    def one_way_to_read_it(self) -> Measure:
        if (self.find is None) == (self.count is None):
            raise ValueError("a measure needs either find or count, and not both")
        if self.find is not None and re.compile(self.find).groups != 1:
            raise ValueError(f"find needs exactly one group for the number: {self.find}")
        return self

    def read(self, report: str) -> float | None:
        """The number, or None when the report does not give it. None never counts as zero."""

        if self.count is not None:
            return float(len(re.findall(self.count, report, re.MULTILINE)))
        found = re.findall(self.find or "", report, re.MULTILINE)
        try:
            return float(found[-1]) if found else None
        except ValueError:
            return None


class Evidence(StrictModel):
    """A report that one tool writes. ``made_from`` are the files it depends on."""

    report: str
    tool: str
    made_from: list[str] = Field(min_length=1)
    says_it_finished: str
    measures: dict[str, Measure] = Field(default_factory=dict)


class Question(StrictModel):
    """What the person who signs has to answer in writing, and the files that answer it."""

    asks: str = Field(min_length=1)
    look: list[str] = Field(default_factory=list)


class Gate(StrictModel):
    """Only a person completes a gate. ``opens`` run from then on and ``locks`` stop. With
    ``opens_on: reports`` its tools run as soon as its reports are good, before anybody signed, but
    no later gate can be signed before this one."""

    id: str
    title: str
    asks: str
    opens_on: Literal["signature", "reports"] = "signature"
    review: dict[str, Question] = Field(min_length=1)
    opens: list[str] = Field(default_factory=list)
    locks: list[str] = Field(default_factory=list)
    signed_by: list[str] = Field(min_length=1)
    evidence: dict[str, Evidence] = Field(min_length=1)


class Flow(StrictModel):
    name: str
    note: str = ""
    always: list[str] = Field(default_factory=list)
    gates: list[Gate] = Field(min_length=1)

    @model_validator(mode="after")
    def can_be_passed(self) -> Flow:
        """A gate may not need a report from a tool that this gate or a later one opens."""

        names = [gate.id for gate in self.gates]
        if len(set(names)) != len(names):
            raise ValueError(f"two gates have the same id: {names}")
        for place, gate in enumerate(self.gates):
            for name, item in gate.evidence.items():
                needed = self.gate_for(item.tool)
                if needed == "unknown":
                    raise ValueError(f"{gate.id}: no gate opens the tool {item.tool} of {name}")
                if needed is not None and names.index(needed) >= place:
                    raise ValueError(
                        f"{gate.id} can never pass: {name} comes from {item.tool}, "
                        f"which only opens after {needed}"
                    )
            for name in gate.locks:
                needed = self.gate_for(name)
                if needed == "unknown" or (needed and names.index(needed) >= place):
                    raise ValueError(f"{gate.id} locks {name}, which could not run before it")
        return self

    def locked_by(self, tool: str) -> list[str]:
        return [g.id for g in self.gates if any(fnmatchcase(tool, name) for name in g.locks)]

    def gate_for(self, tool: str) -> str | None:
        """The gate that opens ``tool``, None for a free tool, "unknown" for one not listed."""

        if any(fnmatchcase(tool, pattern) for pattern in self.always):
            return None
        for gate in self.gates:
            if any(fnmatchcase(tool, pattern) for pattern in gate.opens):
                return gate.id
        return "unknown"

    def gate(self, name: str) -> Gate:
        for gate in self.gates:
            if gate.id == name:
                return gate
        raise ValueError(f"there is no gate {name}; the gates are {[g.id for g in self.gates]}")


def read_flow(path: Path) -> Flow:
    return Flow.model_validate(yaml.safe_load(path.read_text("utf-8")))
