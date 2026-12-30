"""Why a number of a report failed, as far as an experiment showed it.

A cause is proven when the failure repeats, putting a change back makes the number good, and no part
of that change can be left out. What the change was for is not known from it: a stricter test that
finds an old fault looks the same as a new fault.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from nailong_agent_sdk.starter.chain_log import ChainedLog

from tools.flow_gates.gates import Gates

CHECKS = ("tb/", "formal/", "specifications/", "model/", "constraints/")


class Causes:
    def __init__(self, gates: Gates) -> None:
        self._gates = gates
        self.log = ChainedLog(gates.root / ".gates/causes.jsonl", "The log of causes")

    def all(self) -> list[dict[str, Any]]:
        return self.log.read()

    def get(self, name: str) -> dict[str, Any]:
        for record in self.all():
            if record["id"] == name:
                return record
        raise ValueError(f"there is no cause {name}")

    def of(self, wanted: dict[str, str]) -> dict[str, Any] | None:
        """What was last found about this failure."""

        for record in reversed(self.all()):
            if all(record[key] == value for key, value in wanted.items()):
                return record
        return None

    def add(self, **about: Any) -> dict[str, Any]:
        at = datetime.now(UTC).isoformat(timespec="seconds")
        name = f"C-{uuid.uuid4().hex[:6]}"
        record = self.log.append({"kind": "cause", "id": name, "at": at, **about})
        self._gates.sign("causes", record)
        return record


def draft(cause: dict[str, Any], line: str = "") -> dict[str, str]:
    """A first text of a lesson from a proven cause, for a person to correct. It says what the
    experiment showed and guesses nothing. ``line`` is one that the failing report has and the good
    one has not."""

    names = named(cause["sets"])
    files, tool = ", ".join(names), cause["tool"].replace("_", " ")
    number = f'"{cause["number"]}" in the {cause["evidence"]} report'
    were = "was" if len(names) == 1 else "were"
    text = f"{number} went from {_of(cause['from'])} to {_of(cause['to'])} "
    text += f"when {files} {were} changed. Putting the change back made it good again."
    if any(name.startswith(CHECKS) for name in names):
        text += " The change is in what checks the design, so it may have shown an older fault."
    signs = f"{number} fails after a change of {files}."
    return {
        "cause": text,
        "signs": f"{signs} The report says: {line[:300]}" if line else signs,
        "do": f"{tool.capitalize()} right after each change of {files}, before you build on it.",
        "limits": f"Seen once, in {cause['id']}. Another change of the same files may be harmless.",
    }


def _of(value: float | None) -> str:
    return "no number" if value is None else f"{value:g}"


def named(sets: Sequence[Sequence[str]]) -> list[str]:
    return sorted({name for names in sets for name in names})
