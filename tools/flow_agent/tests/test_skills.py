"""The skills of the flow in a chat, and the guide of the flow against what really runs."""

from __future__ import annotations

import re

import pytest
from nailong_agent_sdk.starter import ToolEvent
from nailong_cli.skills import SkillScope

from tools.flow_agent.chip import RUNNERS, SKILLS, for_a_chat
from tools.flow_gates.__main__ import FLOW
from tools.flow_gates.model import read_flow
from tools.flow_skills.skills import read_skills

from .conftest import call, final, wait_for
from .test_chip import chip  # noqa: F401


def scope_of(name: str) -> SkillScope:
    scope = SkillScope()
    skill = next(item for item in read_skills(SKILLS) if item.name == name)
    scope.activate(for_a_chat(skill.definition))
    return scope


@pytest.mark.parametrize(
    ("skill", "tool", "path", "allowed"),
    [
        ("write-rtl", "write_file", "rtl/array/pe.sv", True),
        ("write-rtl", "edit_file", "tb/tb_pe.sv", True),
        ("write-rtl", "write_file", "constraints/top.sdc", False),
        ("write-rtl", "write_file", "docs/notes.md", False),
        ("synthesize", "write_file", "constraints/top.sdc", True),
        ("write-rtl", "flow_state", "", True),
        ("write-rtl", "run_command", "", False),
    ],
)
def test_a_skill_that_writes_verilog_can_write_it_in_a_chat(skill, tool, path, allowed):
    refused = scope_of(skill).before_tool(ToolEvent(tool, {"path": path}, 0))
    assert (refused is None) == allowed, refused


def test_the_lead_starts_by_name_and_learns_what_comes_next(start, chip):  # noqa: F811
    chat = start(call("flow_state"), final("ok"))
    chat.send("/chip-flow")
    wait_for(chat, "turn_end")
    assert "# Lead the chip flow" in chat.model.seen[0]
    end = wait_for(chat, "tool_end")
    assert end["status"] == "succeeded" and "Next is G1-specification" in end["output"]


def test_the_guide_says_truly_which_tools_run():
    text = (SKILLS.parent / "docs/ic-design/workflow.md").read_text("utf-8")
    told = dict(re.findall(r"^\| G\d [^|]*\| `(\w+)` \|[^|]*\| (yes|no)\b", text, re.M))
    needed = {item.tool for gate in read_flow(FLOW).gates for item in gate.evidence.values()}
    assert told == {name: "yes" if name in RUNNERS else "no" for name in needed}
