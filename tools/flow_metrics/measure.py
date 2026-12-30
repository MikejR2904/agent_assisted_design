"""Numbers about one run of the flow, from the gate log and the list of agent runs.

A number that was never measured is None. It is never written as zero.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from nailong_agent_sdk.starter import Answer

from tools.flow_gates.gates import Gates

RUNS = ".gates/runs.jsonl"
Metrics = dict[str, float | None]


def note_run(root: Path, answer: Answer, task: str, **about: str) -> None:
    """Keep what one run of an agent took. ``about`` can name the model, the gate or the skills."""

    path = root / RUNS
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps({**taken(answer), "task": task, **about}) + "\n")


def taken(answer: Answer) -> dict[str, Any]:
    cost = answer.cost or {}
    return {
        "finished": answer.ok,
        "steps": answer.steps,
        "input_tokens": cost.get("input_tokens"),
        "output_tokens": cost.get("output_tokens"),
        "usd": cost.get("total"),
    }


def read_runs(root: Path) -> list[dict[str, Any]]:
    path = root / RUNS
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def measure(gates: Gates) -> Metrics:
    records = gates.log.read()
    verdicts = {verdict.gate: verdict for verdict in gates.verdicts()}
    found: Metrics = {"flow__gates_open__count": sum(v.open for v in verdicts.values())}
    first_passes: list[bool] = []
    for gate in gates.flow.gates:
        for name, item in gate.evidence.items():
            start = f"{_plain(gate.id)}__{_plain(name)}"
            tries = [r for r in records if r.get("evidence") == name and "again" not in r]
            good = [_good(record) for record in tries]
            found[f"{start}__runs__count"] = len(tries)
            found[f"{start}__runs_to_pass__count"] = good.index(True) + 1 if True in good else None
            found[f"{start}__broken_again__count"] = (
                sum(a is True and b is False for a, b in zip(good, good[1:], strict=False))
                if tries
                else None
            )
            if good and good[0] is not None:
                first_passes.append(good[0])
            for label in item.measures:
                history = [
                    value for r in tries if (value := r.get("values", {}).get(label)) is not None
                ]
                found[f"{start}__{_plain(label)}"] = verdicts[gate.id].values.get(label)
                found[f"{start}__{_plain(label)}__drift"] = (
                    history[-1] - history[0] if len(history) > 1 else None
                )
    found["flow__first_pass__rate"] = _share(first_passes)
    found["flow__time__hours"] = _hours(records)
    return found | _people(records) | _agent(records, read_runs(gates.root), found)


def _good(record: dict[str, Any]) -> bool | None:
    """Whether a run gave a report inside its limits; None for a log from before that was kept."""

    if record["kind"] == "failed":
        return False
    return None if "missed" not in record else not record["missed"]


def _people(records: list[dict[str, Any]]) -> Metrics:
    decided = [record for record in records if record["kind"] == "decision"]
    return {
        "human__approvals__count": sum(record["approved"] for record in decided),
        "human__sent_back__count": sum(not record["approved"] for record in decided),
        "human__waivers__count": sum(len(record["waived"]) for record in decided),
        "human__correction__rate": _share([not record["approved"] for record in decided]),
    }


def _agent(records: list[dict[str, Any]], runs: list[dict[str, Any]], found: Metrics) -> Metrics:
    usd = _sum(runs, "usd")
    opened = found["flow__gates_open__count"]
    return {
        "agent__refused__count": sum(record["kind"] == "refused" for record in records),
        "agent__runs__count": len(runs),
        "agent__finished__rate": _share([run["finished"] for run in runs]),
        "agent__steps__count": _sum(runs, "steps"),
        "agent__input_tokens__count": _sum(runs, "input_tokens"),
        "agent__output_tokens__count": _sum(runs, "output_tokens"),
        "agent__cost__usd": usd,
        "agent__cost_per_open_gate__usd": usd / opened if usd is not None and opened else None,
    }


def _sum(runs: list[dict[str, Any]], name: str) -> float | None:
    """The sum, or None when one run did not report it: a partial sum would look too good."""

    values = [run.get(name) for run in runs]
    if not values or None in values:
        return None
    return float(sum(Decimal(str(value)) for value in values))


def _share(flags: Sequence[bool]) -> float | None:
    return sum(flags) / len(flags) if flags else None


def _hours(records: list[dict[str, Any]]) -> float | None:
    held = [datetime.fromisoformat(record["at"]) for record in records if "at" in record]
    return (max(held) - min(held)).total_seconds() / 3600 if len(held) > 1 else None


def _plain(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def shown(metrics: Metrics, everything: bool = False) -> str:
    kept = {k: v for k, v in metrics.items() if everything or v is not None}
    lines = [f"{name}: {'not measured' if v is None else f'{v:g}'}" for name, v in kept.items()]
    if left := len(metrics) - len(kept):
        lines.append(f"{left} more were not measured; --all lists them.")
    return "\n".join(lines)
