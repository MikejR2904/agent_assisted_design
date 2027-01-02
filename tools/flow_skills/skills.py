"""Read the skills of the flow, give the ones a gate needs, and find what is wrong with them.

Each skill names its gate. An agent gets the skill of the gate it works towards and the one for
failures, never all of them. The skill that leads through the whole flow names "flow" instead of a
gate. A person calls it in a chat, so no agent of a single gate is given it.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from nailong_agent_sdk.foundations.contracts import SkillContext
from nailong_agent_sdk.starter.skill_files import (
    SkillDefinition,
    load_skill_definition,
    parse_frontmatter,
    skill_context_of,
)

from tools.flow_gates.model import Flow
from tools.spec_gate.model import Specification

ANY = "any"
WHOLE = "flow"
LONGEST = 80
_LINK = re.compile(r"\]\(([^)#:]+)\)")
_ID = re.compile(r"\b(?:REQ-[A-Z]+|TEST|DEC|ASM)-\d{3}\b")
_VALUE = re.compile(r"\{([a-z]\w*(?:\.\w+)+)\}")
_CODE = re.compile(r"`([a-z]+(?:-[a-z]+)+|(?:run|write|check|change)_[a-z_]+)`")


@dataclass(frozen=True)
class Skill:
    definition: SkillDefinition
    gate: str
    status: str

    @property
    def name(self) -> str:
        return self.definition.name

    def texts(self) -> dict[str, str]:
        """The skill and the files beside it."""

        folder = self.definition.path.parent
        found = {"SKILL.md": self.definition.body}
        return found | {name: (folder / name).read_text("utf-8") for name in self.definition.files}


def read_skills(folder: Path) -> list[Skill]:
    """The skills that name a gate. Others in the folder, such as the one for the SDK, are left."""

    found = []
    for path in sorted(folder.glob("*/SKILL.md")):
        about = parse_frontmatter(path.read_text("utf-8"), str(path))[0].get("metadata")
        if isinstance(about, dict) and "gate" in about:
            definition = load_skill_definition(path, "project")
            found.append(Skill(definition, str(about["gate"]), str(about.get("status", ""))))
    return found


def skills_for(skills: Sequence[Skill], gate: str) -> list[SkillContext]:
    """What an agent that works towards ``gate`` is given, for ``Agent(skills=...)``.

    The files beside a skill are included, because not every agent can open them.
    """

    chosen = [skill for skill in skills if skill.gate in {gate, ANY}]
    if not any(skill.gate == gate for skill in chosen):
        raise ValueError(f"no skill names the gate {gate}")
    given = []
    for skill in chosen:
        context = skill_context_of(skill.definition)
        beside = [text for name, text in skill.texts().items() if name != "SKILL.md"]
        body = "\n\n".join([skill.definition.body, *beside])
        given.append(context.model_copy(update={"content": body}))
    return given


def problems(skills: Sequence[Skill], flow: Flow, spec: Specification) -> list[str]:
    """Everything a skill names that does not exist, and tools it could not use at its gate."""

    names = {skill.name for skill in skills}
    known = {*spec.requirements, *spec.tests, *spec.decisions, *spec.assumptions}
    found = []
    for gate in flow.gates:
        if (count := sum(skill.gate == gate.id for skill in skills)) != 1:
            found.append(f"{gate.id} has {count} skills and needs one")
    for skill in skills:
        texts = skill.texts()
        found += [f"{skill.name}: {text}" for text in _of_one(skill, texts, flow)]
        for name, text in texts.items():
            about = f"{skill.name}/{name}"
            found += [f"{about}: there is no {i}" for i in sorted(set(_ID.findall(text)) - known)]
            missing = sorted(set(_VALUE.findall(text)) - set(spec.numbers))
            found += [f"{about}: values.yaml has no {value}" for value in missing]
            for word in sorted(set(_CODE.findall(text))):
                exists = word in names if "-" in word else flow.gate_for(word) != "unknown"
                if not exists:
                    found.append(f"{about}: there is no tool or skill {word}")
    return found


def _of_one(skill: Skill, texts: dict[str, str], flow: Flow) -> list[str]:
    found = []
    if (lines := skill.definition.body.count("\n") + 1) > LONGEST:
        found.append(f"{lines} lines, more than {LONGEST}; move detail into references/")
    if skill.status not in {"draft", "approved"}:
        found.append("status must be draft or approved")
    if "Use " not in skill.definition.description:
        found.append("the description does not say when to use it")
    linked = set(_LINK.findall(texts["SKILL.md"]))
    beside = set(skill.definition.files)
    found += [f"the link {name} leads nowhere" for name in sorted(linked - beside)]
    found += [f"{name} is never mentioned" for name in sorted(beside - linked)]
    order = [gate.id for gate in flow.gates]
    if skill.gate not in {ANY, WHOLE, *order}:
        return [*found, f"there is no gate {skill.gate}"]
    for tool in skill.definition.allowed_tools:
        needed = flow.gate_for(tool)
        if needed == "unknown":
            found.append(f"there is no tool {tool}")
        elif needed and (
            skill.gate in {ANY, WHOLE} or order.index(needed) >= order.index(skill.gate)
        ):
            found.append(f"{tool} only opens after {needed}, too late for this skill")
    return found
