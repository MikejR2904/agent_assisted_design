"""What a coding agent needs to know and may do when the project is a chip.

A folder with ``specifications/`` follows the gates of tools/flow_gates. The agent then changes the
specification and the model with the tools made for them, which keep a person's decisions out of its
hands. The other folders of the flow open with their gate, and reports are written by their tool.
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from nailong_agent_sdk.foundations.hashing import canonical_hash
from nailong_agent_sdk.starter import ToolEvent, tool
from nailong_agent_sdk.starter.skill_files import SkillDefinition
from nailong_cli.factory import Parts

from tools.flow_gates.__main__ import open_gates
from tools.flow_gates.gates import Gates, explain
from tools.flow_gates.people import drop_strangers, listed
from tools.flow_gates.signed import signing
from tools.flow_lessons.lessons import Lessons
from tools.flow_skills.skills import read_skills
from tools.flow_tools.work import TOOLS, chip_tools, missing
from tools.spec_studio.behaviours import Behaviours
from tools.spec_studio.studio import Studio

from .assumed import for_the_agent
from .fence import MADE_BY_THE_FLOW, OPENED_BY, Fence, folder_of
from .timeline import touched

SKILLS = Path(__file__).parents[2] / "skills"
OWN_TOOLS = {
    "specifications": "write_specification or change_specification",
    "model": "write_model or change_model",
}
WRITERS = {"write_specification", "change_specification", "write_model", "change_model"}
COMMANDS = {"run_command", "start_background", "shell_run"}
SIGNING = re.compile(
    r"flow_gates|flow-gates|spec_studio|\.gates\b|let_sign|people\.yaml", re.IGNORECASE
)
# A skill names the tools of the flow. In a chat the coding tools write, each only in its folder.
WRITES = {
    "write_rtl": ("rtl",),
    "write_testbench": ("tb", "formal"),
    "write_constraints": ("constraints",),
}
RUNNERS = {"check_specification", "run_model", *TOOLS}

ABOUT = """\
This project is a chip that goes through gates, in order. Good reports only make a gate ready. It is
complete when a person has answered the questions of its review and signed, and then its files are
locked. You cannot sign, and you never say that a gate is complete or passed before flow_state says
"open". The state when this chat started:
{state}

- When a gate waits for the person, help them to doubt it: for each question of the review name the
  files and lines to look at, what speaks against signing, and what you did not check. Do not write
  the answers for them, also not when asked.

- flow_state gives the state now and what comes next, for whom. A step "not possible yet" has no
  tool: say so at once and do not replace it with something of your own.
- When a gate stops you, say what would open it. Never look for a way around it, also not with a
  command.
- Change specifications/ with write_specification and change_specification and model/ with
  write_model and change_model. The paths of these tools start below that folder.
- After a change of the specification run check_specification, and run_model when model/ changed.
- run_lint and run_elaboration check rtl/, and run_simulation runs the tests of tb/tests.yaml.
  run_fault_check plants the faults of tb/faults.yaml and sees whether the tests notice.
  run_formal proves the assertions of formal/proofs.yaml.
- run_synthesis makes the netlist from rtl/ and constraints/, and run_equivalence compares it with
  rtl/. When a tool is not installed here, it
  makes a job for another computer instead of a report.
- A choice the person has not made is an open decision with a default. Never call it settled.
- A tool that a person added, or one of an MCP server, writes only to the folders it names, and
  only when their gate is open. Anything else it changes there is put back.
- reports/, netlist/ and layout/ are written by the tools of the flow and never by hand. Say it
  plainly when a tool is not installed. Never give a number that no tool reported."""


ON_THE_BENCH = """\
This folder holds Verilog and follows no gates. The Verilog of the design belongs in rtl/, tests in
tb/, and tb/tests.yaml lists the tests:

    tests:
      - {{id: TEST-001, top: tb_name, files: [tb_name.sv]}}

{tools} work here. Each writes its report to reports/. A test prints "compared: N",
"differences: N" and, when it is content, "result: pass", and ends with $finish. It should compare
with numbers that do not come from the design itself. Never say that something works when no tool
showed it."""


def add_skills(parts: Parts, folder: Path = SKILLS) -> None:
    """Offer the skills of the chip flow. A draft runs only when the person types its name."""

    known = {item.name for item in parts.skills}
    for skill in read_skills(folder):
        if skill.name not in known and skill.name not in parts.config.skills_off:
            draft = skill.status != "approved"
            shown = for_a_chat(skill.definition)
            parts.skills.append(dataclasses.replace(shown, manual_only=draft))


def for_a_chat(skill: SkillDefinition) -> SkillDefinition:
    """The skill with the names that its tools have in a chat. One without a list stays free."""

    if not skill.allowed_tools:
        return skill
    allowed = ["flow_state"]
    for name in skill.allowed_tools:
        if folders := WRITES.get(name):
            edits = ("write_file", "edit_file")
            allowed += [f"{edit}({folder}/*)" for folder in folders for edit in edits]
        else:
            allowed.append(name)
    return dataclasses.replace(skill, allowed_tools=tuple(allowed))


def follow_the_flow(
    parts: Parts,
    project: Path,
    may_run: Callable[[Behaviours], bool],
    may_simulate: Callable[[str, list[str]], bool],
    step: Callable[[ToolEvent], dict[str, Any]] | None = None,
) -> Gates:
    """Put the gates, the tools and the accepted lessons of the flow into a chat. ``step`` says
    where a tool was called from, for the record of its report."""

    gates = open_gates(project, step=step, sign=signing(project))
    lessons = Lessons(gates)
    guard = Guard(gates, parts, project)
    made = [_asking(item) for item in Studio(project, gates, may_run).tools()]
    made += chip_tools(
        gates, may_simulate, lambda name: step(ToolEvent(name, {}, 0)) if step else {}
    )
    found = [_state_tool(gates), *made, *map(_of_the_chip, lessons.tools("workbench-chat"))]
    if parts.custom_tools is not None:
        parts.custom_tools.tools.extend(found)
        parts.custom_tools.sources.update({item.name: "chip flow" for item in found})
    parts.around_tools = guard.around
    parts.hooks_before.append(guard.before)
    parts.hooks_after.append(guard.after)
    verdicts = gates.verdicts()
    now = next((item.gate for item in verdicts if not item.open), verdicts[-1].gate)
    texts = [ABOUT.format(state="\n".join(f"- {v.gate}: {v.state}" for v in verdicts))]
    texts += for_the_agent(project)
    texts += [lesson.content for lesson in lessons.give(now)]
    parts.system_append = "\n\n".join([*filter(None, [parts.system_append]), *texts])
    return gates


def put_on_the_bench(
    parts: Parts, project: Path, may_simulate: Callable[[str, list[str]], bool]
) -> list[str]:
    """Lint, elaboration and simulation for a folder with Verilog and without gates, as far as the
    tools are installed. Gives their names."""

    is_verilog = any((project / name).is_dir() for name in ("rtl", "tb"))
    here = [name for name in TOOLS if not missing(name)] if is_verilog else []
    if here and parts.custom_tools is not None:
        found = [
            item for item in chip_tools(open_gates(project), may_simulate) if item.name in here
        ]
        parts.custom_tools.tools.extend(found)
        parts.custom_tools.sources.update({name: "Verilog tools" for name in here})
        text = ON_THE_BENCH.format(tools=", ".join(here))
        parts.system_append = "\n\n".join(filter(None, [parts.system_append, text]))
    return here


class Guard:
    """Holds the agent to the gates. A command of the shell is not held to folders, but it may not
    touch who signs: it may not name the gates, and a key it added counts for nothing."""

    def __init__(self, gates: Gates, parts: Parts, project: Path) -> None:
        self._gates = gates
        self._parts = parts
        self._checkpoints = parts.checkpoints
        self._fence = Fence(project, self._writes_of, self._refused)
        self._project = project
        self._may_sign: dict[str, dict[str, str]] = {}

    def around(self, item: Any) -> Any:
        return (
            self._fence.around(item)
            if not hasattr(item, "name") or self._is_added(item.name)
            else item
        )

    def before(self, event: ToolEvent) -> str | None:
        if event.tool in COMMANDS:
            if SIGNING.search(str(event.arguments)):
                return (
                    "Gates and the keys to sign them are for the person only, so no command may "
                    "name them. flow_state gives the state."
                )
            self._may_sign[_call(event)] = listed(self._project)
        if self._is_added(event.tool):
            if refused := self._fence.shut(event.tool):
                return refused
            self._checkpoints.before_tool(ToolEvent("run_command", {}, 0))
            return None
        if event.tool in RUNNERS or event.tool.startswith("chip_"):
            self._fence.others_write(MADE_BY_THE_FLOW)
        if event.tool in WRITERS | RUNNERS or self._is_of_the_flow(event.tool):
            if refused := self._gates.before_tool(event):
                return refused
            self._keep_for_undo(event)
            self._fence.others_write(folder_of(path) for path in touched(event))
            return None
        for path in touched(event):
            if refused := self._about(path):
                return refused
        self._fence.others_write(folder_of(path) for path in touched(event))
        return None

    def after(self, event: ToolEvent) -> None:
        if (before := self._may_sign.pop(_call(event), None)) is not None:
            drop_strangers(self._project, before)
        if self._is_of_the_flow(event.tool):
            self._gates.after_tool(event)

    def _is_of_the_flow(self, name: str) -> bool:
        """The coding tools share no name with the flow, except reading, which is always free."""

        return self._gates.flow.gate_for(name) not in {None, "unknown"} or name in RUNNERS

    def _is_added(self, name: str) -> bool:
        """Whether a person added the tool, or an MCP server gave it."""

        return is_added(self._parts, name)

    def _writes_of(self, name: str) -> tuple[str, ...] | None:
        if name.startswith("mcp__"):
            server = name.removeprefix("mcp__").partition("__")[0]
            named = self._parts.config.mcp_servers.get(server, {}).get("writes")
            return None if named is None else tuple(named)
        custom = self._parts.custom_tools
        return None if custom is None else custom.writes.get(name)

    def _refused(self, tool: str, folder: str) -> str | None:
        return self._gates.before_tool(ToolEvent(tool, {"path": folder}, 0))

    def _about(self, path: str) -> str | None:
        folder = folder_of(path)
        if ".." in Path(path).parts or Path(path).is_absolute():
            return f"{path}: give the path inside the project, without .. in it"
        if folder in OWN_TOOLS:
            return f"{path}: change {folder}/ with {OWN_TOOLS[folder]}"
        if folder in MADE_BY_THE_FLOW:
            return f"{path}: {folder}/ is written by the tools of the flow and not by hand"
        if folder in OPENED_BY:
            return self._gates.before_tool(ToolEvent(OPENED_BY[folder], {"path": path}, 0))
        return None

    def _keep_for_undo(self, event: ToolEvent) -> None:
        for path in touched(event):
            self._checkpoints.before_tool(ToolEvent("write_file", {"path": path}, 0))
        if event.tool in RUNNERS:
            self._checkpoints.before_tool(ToolEvent("run_command", {}, 0))


def _call(event: ToolEvent) -> str:
    return canonical_hash({"tool": event.tool, "arguments": event.arguments})


def is_added(parts: Parts, name: str) -> bool:
    if name.startswith("mcp__"):
        return True
    custom = parts.custom_tools
    source = "" if custom is None else custom.sources.get(name, "")
    return source.startswith(("user: ", "project: "))


def _asking(item: Any) -> Any:
    return dataclasses.replace(item, needs_approval=True) if item.name in WRITERS else item


def _of_the_chip(item: Any) -> Any:
    """A chat has lesson tools of its own, for what it learns outside the flow."""

    definition = item.definition.model_copy(update={"name": f"chip_{item.name}"})
    return dataclasses.replace(item, definition=definition)


def _state_tool(gates: Gates) -> Any:
    @tool(read_only=True)
    def flow_state() -> dict[str, str]:
        """The gates of the chip flow, worked out anew, what keeps each one shut, what the person is
        asked before they sign, and under "next" what comes next and who has to do it."""
        from .next_step import next_step, told

        found = {verdict.gate: explain(verdict) for verdict in gates.verdicts()}
        for verdict in gates.verdicts():
            if verdict.state == "needs a person":
                asked = " ".join(point.asks for point in gates.reviews()[verdict.gate])
                found[verdict.gate] += f" The person is asked: {asked}"
        return {"next": told(next_step(gates)), **found}

    return flow_state
