"""The one Python server the platform talks to: the SDK's tools and those of the chip flow.

The SDK knows nothing about gates or lessons. This adds them to its server, so that the backend
keeps one connection, and the same two credentials decide who may read, work and approve.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from nailong_agent_sdk.mcp.authority import McpOperation

from tools.flow_gates.__main__ import open_gates
from tools.flow_gates.gates import Gates, explain
from tools.flow_gates.signed import signing
from tools.flow_lessons.lessons import Lessons
from tools.flow_skills.skills import read_skills
from tools.spec_gate.model import read


def flow_tools(root: Path, gates: Gates | None = None) -> Callable[[Any, Any], None]:
    gates = gates or open_gates(root, sign=signing(root))
    lessons = Lessons(gates)

    def register(server: Any, ctx: Any) -> None:
        @ctx.tool(server, "get_flow_state", operation=McpOperation.READ)
        def get_flow_state() -> dict[str, Any]:
            """The gates of the chip flow, worked out anew, and what keeps each one shut."""
            titles = {gate.id: gate.title for gate in gates.flow.gates}
            found = [
                {
                    "id": verdict.gate,
                    "title": titles[verdict.gate],
                    "state": verdict.state,
                    "open": verdict.open,
                    "lets_run": verdict.lets_run,
                    "detail": explain(verdict),
                    "values": verdict.values,
                    "signed_by": verdict.signed_by,
                }
                for verdict in gates.verdicts()
            ]
            return {"ok": True, "result": {"gates": found}}

        @ctx.tool(server, "get_flow_memory", operation=McpOperation.READ)
        def get_flow_memory() -> dict[str, Any]:
            """What agents of the flow are given and what was learned: decisions, skills, cases
            and lessons."""
            decisions = read(root / "specifications").decisions.values()
            result = {
                "decisions": [
                    {
                        "id": item.id,
                        "question": item.question,
                        "default": item.default,
                        "status": item.status,
                        "approved_by": item.approved_by,
                    }
                    for item in decisions
                ],
                "skills": [
                    {
                        "name": skill.name,
                        "gate": skill.gate,
                        "status": skill.status,
                        "description": skill.definition.description,
                    }
                    for skill in read_skills(root / "skills")
                ],
                "cases": [{**vars(case), "repaired": case.repaired} for case in lessons.cases()],
                "lessons": lessons.all(),
            }
            return {"ok": True, "result": result}

        @ctx.tool(server, "propose_lesson")
        def propose_lesson(
            by: str, cause: str, signs: str, do: str, limits: str, cases: list[str]
        ) -> dict[str, Any]:
            """Propose a lesson from two or more repaired cases. It counts once a person accepts."""
            text = {"cause": cause, "signs": signs, "do": do, "limits": limits}
            return {"ok": True, "result": lessons.propose(by, cases, **text)}

        @ctx.tool(server, "report_lesson_outcome")
        def report_lesson_outcome(
            lesson_id: str, case: str, held: bool, what: str
        ) -> dict[str, Any]:
            """Report whether an accepted lesson held in a later case."""
            return {"ok": True, "result": lessons.outcome(lesson_id, case, held, what)}

        @ctx.tool(server, "decide_lesson", operation=McpOperation.APPROVAL)
        def decide_lesson(
            lesson_id: str,
            accept: bool,
            reason: str = "",
            state_hash: str | None = None,
            issued_at_utc: str | None = None,
            approver_label: str | None = None,
        ) -> dict[str, Any]:
            """Accept or reject a lesson. state_hash is the digest of the lesson as it was shown."""
            with ctx.gate.decide(
                "decide_lesson",
                subject=f'lesson "{lesson_id}"',
                approved=accept,
                binding_field="state_hash",
                expected=state_hash,
                actual=lambda: lessons.get(lesson_id)["digest"],
                issued_at_utc=issued_at_utc,
                label=approver_label,
                reason=reason or None,
            ) as receipt:
                by = approver_label or receipt.principal_id
                digest = state_hash or lessons.get(lesson_id)["digest"]
                decided = lessons.decide(lesson_id, by, digest, accept, reason)
            return {"ok": True, "result": decided, **receipt.fields()}

    return register
