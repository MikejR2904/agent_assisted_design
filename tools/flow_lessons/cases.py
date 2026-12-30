"""What the gate log can teach from: a check that failed, and what had changed when it passed."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any


@dataclass(frozen=True)
class Case:
    id: str
    gate: str
    tool: str
    failed_at: str
    missed: list[str]
    runs: int = 1
    passed_at: str | None = None
    changed: list[str] | None = None

    @property
    def repaired(self) -> bool:
        return self.passed_at is not None


def read_cases(records: Sequence[dict[str, Any]], gates: dict[str, str]) -> list[Case]:
    """A case begins with a failed run and ends with the next good one of the same check.

    ``gates`` gives the gate of each check. The files that changed are a fact of the log. Which of
    the changes was the repair is not.
    """

    found: list[Case] = []
    for name, gate in gates.items():
        case: Case | None = None
        before: dict[str, str] | None = None
        number = 0
        for record in records:
            if record.get("evidence") != name:
                continue
            missed = record.get("missed")
            if record["kind"] == "failed":
                missed = ["the tool did not finish"]
            if missed:
                if case is None:
                    number += 1
                    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
                    case = Case(f"{slug}-{number}", gate, record["tool"], record["at"], missed)
                else:
                    case = replace(case, runs=case.runs + 1, missed=missed)
                before = record.get("made_from")
            elif case is not None and missed is not None:
                now = record["made_from"]
                changed = None if before is None else _changed(before, now)
                found.append(
                    replace(case, runs=case.runs + 1, passed_at=record["at"], changed=changed)
                )
                case = None
        if case is not None:
            found.append(case)
    return sorted(found, key=lambda item: item.failed_at)


def _changed(before: dict[str, str], now: dict[str, str]) -> list[str]:
    return sorted(name for name in {*before, *now} if before.get(name) != now.get(name))
