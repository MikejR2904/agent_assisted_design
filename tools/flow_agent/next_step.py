"""What comes next on the way to a chip, and who has to do it.

Worked out from the gates and from the tools that are really there, so that nobody starts a step
that cannot end. ``nobody`` means that the flow asks for a report no program of this repository
writes yet.
"""

from __future__ import annotations

from typing import Any

from tools.flow_gates.gates import Gates, Problem, Verdict
from tools.flow_gates.model import Gate
from tools.flow_skills.skills import read_skills
from tools.flow_tools.runner import NEEDS, missing

from .chip import RUNNERS, SKILLS


def next_step(gates: Gates) -> dict[str, Any] | None:
    """The gate that comes next, its skill and its steps. None when every gate is complete."""

    verdicts = gates.verdicts()
    at = next((n for n, verdict in enumerate(verdicts) if not verdict.open), None)
    if at is None:
        return None
    steps = _steps(gates, verdicts[at])
    now = at
    if verdicts[at].lets_run and at + 1 < len(verdicts):
        now = at + 1
        steps += _steps(gates, verdicts[now])
    skill = next((s for s in read_skills(SKILLS) if s.gate == verdicts[now].gate), None)
    return {
        "gate": verdicts[at].gate,
        "works_on": verdicts[now].gate,
        "skill": f"/{skill.name}" if skill else "",
        "steps": steps,
    }


def not_connected(gate: Gate) -> list[str]:
    """The tools whose report the gate needs and that no program here runs."""

    return [item.tool for item in gate.evidence.values() if item.tool not in RUNNERS]


def told(found: dict[str, Any] | None) -> str:
    if found is None:
        return "Every gate is complete."
    who = {"agent": "the agent", "person": "the person", "nobody": "not possible yet"}
    lines = [f"Next is {found['gate']}."]
    lines += [f"- {who[step['who']]}: {step['text']}" for step in found["steps"]]
    if found["skill"]:
        lines.append(f"The skill for {found['works_on']} is {found['skill']}.")
    return "\n".join(lines)


def _steps(gates: Gates, verdict: Verdict) -> list[dict[str, str]]:
    gate, steps = gates.flow.gate(verdict.gate), []
    if verdict.state == "sent back":
        steps.append(_step("agent", f"repair what the person sent back: {verdict.why}"))
    steps += [_about(gates, gate, problem) for problem in verdict.problems]
    if verdict.state == "needs a person":
        by = " or ".join(gate.signed_by)
        steps.append(
            _step("person", f"read the files of {gate.id}, answer its review and sign as {by}")
        )
    return steps


def _about(gates: Gates, gate: Gate, problem: Problem) -> dict[str, str]:
    item = gate.evidence.get(problem.about)
    if item is None:
        return _step("agent", f"{problem.text}. Repair the cause, or ask the person")
    if item.tool not in RUNNERS:
        return _step("nobody", f"{item.tool} is not connected, so {item.report} cannot be made")
    if problem.kind in {"unread", "unfinished"}:
        return _step("agent", problem.text)
    text = f"run {item.tool} for the report on {problem.about}"
    if not any(path.is_file() for path in gates.root.glob(item.made_from[0])):
        text = f"write {item.made_from[0].partition('/')[0]}/, which is empty, then {text}"
    if item.tool in NEEDS and (gone := missing(item.tool)):
        text += f". {', '.join(gone)} is not on this computer, so this makes a job for another one"
    return _step("agent", text)


def _step(who: str, text: str) -> dict[str, str]:
    return {"who": who, "text": text}
