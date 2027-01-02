"""What the agent carries from chat to chat, and what it learned: to look at and to decide on.

Nothing here is written by the page itself. A person pins a rule, or decides on what an agent
proposed, and that goes through the same stores as in the nailong command and tools/flow_lessons.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from nailong_cli.assumptions import KINDS, Assumptions
from nailong_cli.discoveries import DiscoveryStore
from nailong_cli.journal import Journal, project_journals
from nailong_cli.knowledge import KnowledgeBase
from nailong_cli.lessons import Lessons
from nailong_cli.memory import load_memory
from nailong_cli.notes import NotesStore
from nailong_cli.past_errors import PastErrors
from nailong_cli.pins import Pins
from nailong_cli.places import user_directory
from nailong_cli.recall import Recall
from nailong_cli.run_status import RunStatus
from nailong_cli.wiki import Wiki

from tools.flow_gates.__main__ import open_gates
from tools.flow_gates.signed import signing
from tools.flow_lessons.lessons import Lessons as ChipLessons
from tools.flow_skills.skills import read_skills
from tools.spec_gate.model import read
from tools.spec_studio.studio import Studio

from .assumed import in_the_specification
from .chip import SKILLS

SAYS = {True: "held", False: "broken"}
FIELDS = ("cause", "signs", "do", "limits")


class Learned:
    def __init__(self, project: Path, home: Path, workspace: Path) -> None:
        kept = project / ".nailong"
        self.project = project
        self._home = home
        self._workspace = workspace
        self._status = RunStatus(workspace, kept / "status")
        self.pins = Pins(project, home)
        self.findings = DiscoveryStore(kept / "discoveries", project)
        self.findings.run_status = self._status
        self._wiki = Wiki(kept / "wiki", project)
        self._wiki.run_status = self._status
        recall = Recall(workspace, self._status)
        self.lessons = Lessons(kept / "lessons", recall)
        self._errors = PastErrors(kept / "errors", self._status)
        self.lessons.errors = self._errors
        self.assumptions = Assumptions(
            kept / "assumptions",
            user_directory(home) / "assumptions",
            project=project,
            status=self._status,
        )

    def memory(self, listed: tuple[str, ...] = ()) -> dict[str, Any]:
        kept = self.project / ".nailong"
        notes = NotesStore(self._workspace / "notes")
        sources = KnowledgeBase(kept / "knowledge", {"project": self.project}, self._workspace)
        stale = self._wiki.stale_pages()
        return {
            "pins": [vars(pin) for pin in self.pins.listing()],
            "files": [
                {"path": str(file.path), "from": file.label, "characters": len(file.text)}
                for file in load_memory(self.project, self._home, listed)
            ],
            "findings": [
                {**row, "claim": self.findings.get(row["id"])["claim"]}
                for row in self.findings.listing("all")
            ],
            "notes": [notes.read(title) for title in notes.titles()],
            "wiki": [{"name": name, "stale": name in stale} for name in self._wiki.names()],
            "sources": sources.listing(),
        }

    def decide_finding(self, ident: str, accept: bool, why: str) -> None:
        if not accept and not why.strip():
            raise ValueError("say why")
        if not accept:
            self.findings.reject(ident, why)
            return
        self.findings.accept(ident, why, self.findings.get(ident)["conflicts_with"])

    def learning(self) -> dict[str, Any]:
        lessons = [
            {
                **{field: item[field] for field in FIELDS},
                "id": item["id"],
                "from": "chat",
                "about": "",
                "status": item["status"],
                "why": item.get("withdrawn_because") or item.get("why") or "",
                "cases": [
                    case.get("error") or f"turn {case['turn']}: {case['quote']}"
                    for case in item["cases"]
                ],
                "used": len(self.lessons.built_on(item["id"])),
                "held": sum(outcome["held"] for outcome in item["outcomes"]),
                "failed": sum(not outcome["held"] for outcome in item["outcomes"]),
                "digest": "",
            }
            for item in self.lessons.listing()
        ]
        errors = [
            {
                "id": item["id"],
                "text": item["reason"],
                "cause": item.get("cause", ""),
                "repaired": "fixed_by" in item,
                "note": "",
            }
            for item in self._errors.listing()
        ]
        shown: dict[str, Any] = {"chip": self._is_chip, "decisions": [], "unread": ""}
        if self._is_chip:
            lessons += [self._chip_lesson(item) for item in self._chip.all()]
            errors += [_case(case) for case in self._chip.cases()]
            try:
                shown["decisions"] = self._decisions()
            except (OSError, ValueError) as error:
                shown["unread"] = str(error)
        shown["assumptions"] = [*self._assumed(), *in_the_specification(self.project)]
        shown["kinds"] = self._kinds()
        shown["skills"] = [
            {"name": skill.name, "gate": skill.gate, "status": skill.status}
            | {"description": skill.definition.description}
            for skill in read_skills(SKILLS)
        ]
        return {"lessons": lessons, "errors": errors, "changed": self.changed(), **shown}

    def changed(self) -> list[dict[str, str]]:
        """The files of what was learned that something else changed. They are not used."""

        found = []
        for shown, journal in self._journals():
            if (why := journal.problem()) is not None:
                found.append({"file": shown, "what": journal.what, "why": why})
        return found

    def accept_changed(self, file: str) -> None:
        """A person looked at a changed file and says that it is right as it is now."""

        for shown, journal in self._journals():
            if shown == file:
                journal.trust()
                return
        raise ValueError(f"{file} is not a file of what was learned")

    def _journals(self) -> list[tuple[str, Journal]]:
        """Those of the folder, and the one that all folders of the person share."""

        found = [
            (journal.path.relative_to(self.project).as_posix(), journal)
            for journal in project_journals(self.project / ".nailong")
        ]
        shared = self.assumptions.kinds_journal
        return [*found, (shared.path.as_posix(), shared)]

    def _assumed(self) -> list[dict[str, Any]]:
        """What the agents of this folder took for granted, the open ones first."""

        record = self.assumptions.record()
        found = [
            {
                "id": item["id"],
                "from": "chat",
                "text": item["text"],
                "kind": KINDS[item["kind"]],
                "status": item["status"],
                "wrong_if": item["wrong_if"],
                "why": item["why"],
                "by": item["history"][-1]["by"] if item["history"] else "",
                "found_by": item["found_by"],
                "rests_on_it": item["relied_on_by"],
                "chance": round(record.chance(item["kind"]), 2),
                "lost": item["rework_minutes"],
                "test": item["test_minutes"],
            }
            for item in self.assumptions.listing()
        ]
        return sorted(found, key=lambda item: item["status"] != "open")

    def _kinds(self) -> dict[str, Any]:
        record = self.assumptions.record()
        rows = [
            {
                "kind": what,
                "here": record.here[kind],
                "elsewhere": record.elsewhere[kind],
                "chance": round(record.chance(kind), 2),
            }
            for kind, what in KINDS.items()
            if record.here[kind][1] or record.elsewhere[kind][1]
        ]
        return {"rows": rows, "carries_over": round(record.carries_over, 2)}

    def decide_assumption(self, given: dict[str, Any]) -> None:
        """A person says that one holds or is wrong, or takes that back."""

        name, holds, why = given.get("id"), given.get("holds"), str(given.get("why") or "").strip()
        if not isinstance(name, str) or not isinstance(holds, bool | None):
            raise ValueError("say which assumption, and whether it holds")
        if given.get("from") == "specification":
            by = str(given.get("by") or "").strip()
            if holds is None or not by:
                raise ValueError("say whether it holds, what shows it, and your name")
            Studio(self.project, open_gates(self.project), lambda _: False).settle(
                name, by, why, holds
            )
            return
        if holds is not None and not why:
            raise ValueError("say what shows it")
        self.assumptions.decide(name, "open" if holds is None else SAYS[holds], why)

    def _decisions(self) -> list[dict[str, Any]]:
        found = read(self.project / "specifications").decisions.values()
        return [
            {"id": d.id, "question": d.question, "default": d.default, "status": d.status}
            for d in found
        ]

    def decide_lesson(self, given: dict[str, Any]) -> None:
        name, accept, why = given.get("id"), given.get("accept"), str(given.get("why") or "")
        if not isinstance(name, str) or not isinstance(accept, bool):
            raise ValueError("say which lesson, and whether it is accepted")
        if not accept and not why.strip():
            raise ValueError("say why")
        if given.get("from") == "chip":
            by, digest = str(given.get("by") or ""), str(given.get("digest") or "")
            self._chip.decide(name, by, digest, accept, why)
        elif accept:
            self.lessons.accept(name, why)
        else:
            self.lessons.reject(name, why)

    @property
    def _is_chip(self) -> bool:
        return (self.project / "specifications").is_dir()

    @property
    def _chip(self) -> ChipLessons:
        if not self._is_chip:
            raise ValueError("this folder has no chip flow")
        return ChipLessons(open_gates(self.project, sign=signing(self.project)))

    @staticmethod
    def _chip_lesson(item: dict[str, Any]) -> dict[str, Any]:
        held = sum(outcome["held"] for outcome in item["outcomes"])
        return {
            **{field: item[field] for field in FIELDS},
            "id": item["id"],
            "from": "chip",
            "about": item["gate"],
            "status": item["status"],
            "why": item.get("why", ""),
            "cases": item["cases"],
            "used": item["given"],
            "held": held,
            "failed": len(item["outcomes"]) - held,
            "digest": item["digest"],
        }


def _case(case: Any) -> dict[str, Any]:
    changed = "unknown" if case.changed is None else ", ".join(case.changed) or "nothing"
    note = f"passed after {case.runs} runs; changed: {changed}" if case.repaired else ""
    return {
        "id": case.id,
        "text": f"{case.tool}: {'; '.join(case.missed)}",
        "cause": "",
        "repaired": case.repaired,
        "note": note,
    }
