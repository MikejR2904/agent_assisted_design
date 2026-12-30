"""What the chats of a folder took, counted from their own records.

A number nobody measured is None and never zero: money spent without a known price is counted as
calls without a price, beside the sum.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterable
from decimal import Decimal
from pathlib import Path
from typing import Any

from tools.flow_gates.__main__ import open_gates
from tools.flow_metrics.measure import measure

from .events import read_events

SMALL_TASKS = Path(".nailong/small-tasks.jsonl")
CHIP = {
    "flow__gates_open__count": "Gates open",
    "flow__first_pass__rate": "Checks that passed the first time",
    "flow__time__hours": "Hours from the first to the last check",
    "human__approvals__count": "Approvals",
    "human__sent_back__count": "Sent back",
    "human__waivers__count": "Limits missed and accepted",
    "agent__refused__count": "Steps a gate refused",
}
TOKENS = ("input_tokens", "output_tokens")


def usage(project: Path, files: Iterable[Path]) -> dict[str, Any]:
    """``files`` are the records of the chats that are counted."""

    total = _empty()
    models: dict[str, dict[str, Any]] = defaultdict(_empty)
    days: dict[str, dict[str, Any]] = defaultdict(_empty)
    held = 0
    for path in files:
        events = read_events(path)
        held += any(e["type"] == "user" and "copied" not in e for e in events)
        model, apart = "unknown", False
        for event in events:
            if event["type"] in {"turn_start", "settings"}:
                model = event.get("model") or model
                apart = event.get("counted_apart", apart)
            if "copied" in event:
                continue
            for counted in (total, models[model], days[event["at"][:10]]):
                _count(counted, event, apart)
    for line in _small_tasks(project):
        for counted in (total, models[line["model"]], days[line["at"][:10]]):
            _pay(counted, line["usd"])
            _add_tokens(counted, line)
            counted["small"] += 1
    return {
        "chats": held,
        "total": _said(total),
        "models": [{"name": name, **_said(item)} for name, item in models.items() if _any(item)],
        "days": [{"day": day, **_said(item)} for day, item in sorted(days.items()) if _any(item)],
        "chip": _chip(project),
    }


def note_small_task(project: Path, line: dict[str, Any]) -> None:
    path = project / SMALL_TASKS
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(line) + "\n")


def _count(counted: dict[str, Any], event: dict[str, Any], apart: bool) -> None:
    """``apart``: what a turn cost, with its helpers, is in an event of its own after it."""

    kind = event["type"]
    if kind == "turn_end":
        counted["turns"] += 1
        counted["finished"] += event["status"] in {"completed", "succeeded"}
        counted["seconds"] += event.get("seconds") or 0
        counted["calls"] += event.get("steps") or 0
        cost = event.get("cost")
        cost = cost if isinstance(cost, dict) else {}
        _add_tokens(counted, cost)
        if not apart:
            _pay(counted, cost.get("total"))
    elif kind == "paid":
        _pay(counted, event["usd"])
        counted["unpriced"] += event["unpriced"]
    elif kind == "tool_end":
        counted["steps"] += 1
        counted["failed"] += event["status"] != "succeeded"
    elif kind == "answered":
        counted["declined"] += event["choice"] == "no"
        counted["allowed"] += event["choice"] in {"once", "session", "always"}


def _empty() -> dict[str, Any]:
    whole = ("turns", "finished", "seconds", "calls", "steps", "failed", "allowed", "declined")
    return {**dict.fromkeys((*whole, "unpriced", "small", *TOKENS), 0), "usd": Decimal(0)}


def _pay(counted: dict[str, Any], usd: Any) -> None:
    if usd is None:
        counted["unpriced"] += 1
    else:
        counted["usd"] += Decimal(str(usd))


def _add_tokens(counted: dict[str, Any], cost: dict[str, Any]) -> None:
    for name in TOKENS:
        counted[name] += cost.get(name) or 0


def _any(counted: dict[str, Any]) -> bool:
    return bool(counted["turns"] or counted["small"])


def _said(counted: dict[str, Any]) -> dict[str, Any]:
    return {**counted, "usd": str(counted["usd"]), "seconds": round(counted["seconds"], 1)}


def _small_tasks(project: Path) -> list[dict[str, Any]]:
    path = project / SMALL_TASKS
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def _chip(project: Path) -> list[dict[str, Any]]:
    if not (project / "specifications").is_dir():
        return []
    found = measure(open_gates(project))
    return [{"name": name, "value": found[key], "of": key} for key, name in CHIP.items()]
