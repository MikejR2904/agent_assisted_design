"""Compare the same tasks with and without a skill.

The task is the unit, not the trial: ten trials of one task say little about other tasks. So the
interval comes from drawing tasks again, and a skill counts as better only when it lies above zero.
"""

from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

DRAWS = 5_000
FEWEST = 6


@dataclass(frozen=True)
class Comparison:
    tasks: int
    without: float
    with_skill: float
    low: float
    high: float
    better: list[str]
    worse: list[str]
    usd_without: Decimal | None
    usd_with: Decimal | None

    @property
    def verdict(self) -> str:
        if self.tasks < FEWEST:
            return f"too few tasks to say anything; it takes {FEWEST}"
        if self.without == self.with_skill == 1:
            return "the tasks are too easy to show a difference"
        if self.low > 0:
            return "the skill helps on these tasks"
        if self.high < 0:
            return "the skill hurts on these tasks"
        return "no difference shown"

    def __str__(self) -> str:
        lines = [
            f"tasks: {self.tasks}",
            f"passed without the skill: {self.without:.1%}",
            f"passed with the skill: {self.with_skill:.1%}",
            f"difference: {self.with_skill - self.without:+.1%}, "
            f"95% interval {self.low:+.1%} to {self.high:+.1%}",
            f"better: {', '.join(self.better) or 'none'}",
            f"worse: {', '.join(self.worse) or 'none'}",
        ]
        if self.usd_without is not None and self.usd_with is not None:
            lines.append(f"cost without and with: ${self.usd_without:.4f}, ${self.usd_with:.4f}")
        return "\n".join([*lines, self.verdict])


def compare(trials: Sequence[dict[str, Any]]) -> Comparison:
    """``trials`` hold task, with_skill, passed, and usd where it is known."""

    passed: dict[str, dict[bool, list[bool]]] = defaultdict(lambda: {True: [], False: []})
    for trial in trials:
        passed[trial["task"]][trial["with_skill"]].append(trial["passed"])
    if not passed:
        raise ValueError("there are no trials to compare")
    if uneven := [task for task, two in passed.items() if len(two[True]) != len(two[False])]:
        raise ValueError(f"not as many trials with the skill as without it: {uneven}")
    rates = {
        task: (sum(two[False]) / len(two[False]), sum(two[True]) / len(two[True]))
        for task, two in passed.items()
    }
    gains = {task: after - before for task, (before, after) in rates.items()}
    low, high = _interval(list(gains.values()))
    return Comparison(
        tasks=len(rates),
        without=sum(before for before, _ in rates.values()) / len(rates),
        with_skill=sum(after for _, after in rates.values()) / len(rates),
        low=low,
        high=high,
        better=sorted(task for task, gain in gains.items() if gain > 0),
        worse=sorted(task for task, gain in gains.items() if gain < 0),
        usd_without=_usd(trials, False),
        usd_with=_usd(trials, True),
    )


def _interval(gains: list[float]) -> tuple[float, float]:
    draw = random.Random(0)
    means = sorted(sum(draw.choices(gains, k=len(gains))) / len(gains) for _ in range(DRAWS))
    return means[int(DRAWS * 0.025)], means[int(DRAWS * 0.975) - 1]


def _usd(trials: Sequence[dict[str, Any]], with_skill: bool) -> Decimal | None:
    costs = [trial.get("usd") for trial in trials if trial["with_skill"] is with_skill]
    return None if None in costs else sum((Decimal(str(cost)) for cost in costs), Decimal(0))
