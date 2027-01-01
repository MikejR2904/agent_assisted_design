"""What the agent carries from chat to chat, and what it learned: to look at and to decide on.

Nothing here is written by the page itself. A person pins a rule, or decides on what an agent
proposed, and that goes through the same stores as in the nailong command and tools/flow_lessons.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from nailong_cli.discoveries import DiscoveryStore
from nailong_cli.journal import project_journals
from nailong_cli.knowledge import KnowledgeBase
from nailong_cli.lessons import Lessons
from nailong_cli.memory import load_memory
from nailong_cli.notes import NotesStore
from nailong_cli.past_errors import PastErrors
from nailong_cli.pins import Pins
from nailong_cli.recall import Recall
from nailong_cli.run_status import RunStatus
from nailong_cli.wiki import Wiki

from tools.flow_gates.__main__ import open_gates
from tools.flow_gates.signed import signing
from tools.flow_lessons.lessons import Lessons as ChipLessons
from tools.flow_skills.skills import read_skills
from tools.spec_gate.model import read

from .chip import SKILLS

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
        shown["skills"] = [
            {"name": skill.name, "gate": skill.gate, "status": skill.status}
            | {"description": skill.definition.description}
            for skill in read_skills(SKILLS)
        ]
        return {"lessons": lessons, "errors": errors, "changed": self.changed(), **shown}

    def changed(self) -> list[dict[str, str]]:
        """The files of what was learned that something else changed. They are not used."""

        found = []
        for journal in project_journals(self.project / ".nailong"):
            if (why := journal.problem()) is not None:
                shown = journal.path.relative_to(self.project).as_posix()
                found.append({"file": shown, "what": journal.what, "why": why})
        return found

    def accept_changed(self, file: str) -> None:
        """A person looked at a changed file and says that it is right as it is now."""

        for journal in project_journals(self.project / ".nailong"):
            if journal.path.relative_to(self.project).as_posix() == file:
                journal.trust()
                return
        raise ValueError(f"{file} is not a file of what was learned")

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
