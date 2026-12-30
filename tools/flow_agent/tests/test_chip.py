"""A chat in a chip project: the gates hold for the coding tools too, and undo covers its tools."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

import pytest

from .conftest import call, final, idle, wait_for

HERE = Path(__file__).parents[3]


@pytest.fixture
def chip(project):
    shutil.copytree(HERE / "specifications", project / "specifications")
    return project


def results(start, *turns):
    chat = start(*turns, final("done"))
    chat.settings(mode="accept-edits")
    chat.send("go")
    asked = 0
    while True:
        kinds = [event["type"] for event in chat.events.kept]
        if "turn_end" in kinds:
            break
        if kinds.count("ask") > asked:
            asked += 1
            chat.answer(wait_for(chat, "ask", asked)["id"], "once")
        time.sleep(0.02)
    idle(chat)
    return chat, [event for event in chat.events.kept if event["type"] == "tool_end"]


def test_the_verilog_waits_for_the_first_gate(start, chip):
    _, (end,) = results(start, call("write_file", path="rtl/top.v", content="module top;"))
    assert end["status"] != "succeeded"
    assert "G1-specification" in end["output"]
    assert not (chip / "rtl").exists()


@pytest.mark.parametrize(
    ("path", "says"),
    [
        ("specifications/values.yaml", "write_specification"),
        ("reports/model.rpt", "not by hand"),
        (".gates/log.jsonl", "not by hand"),
        ("docs/../reports/model.rpt", "inside the project"),
        ("Reports/model.rpt", "not by hand"),
    ],
)
def test_the_coding_tools_do_not_reach_what_the_flow_writes(start, chip, path, says):
    _, (end,) = results(start, call("write_file", path=path, content="x"))
    assert end["status"] != "succeeded" and says in end["output"]


def test_other_files_are_free(start, chip):
    _, (end,) = results(start, call("write_file", path="docs/notes.md", content="x"))
    assert end["status"] == "succeeded"


def test_a_change_of_the_specification_is_asked_shown_and_can_be_undone(start, chip):
    file = chip / "specifications/design.yaml"
    before = file.read_text("utf-8")
    old = before.splitlines()[0]
    turn = call("change_specification", path="design.yaml", old=old, new="# seen\n" + old)
    chat, (end,) = results(start, turn)
    assert end["status"] == "succeeded", end["output"]
    assert wait_for(chat, "ask")["tool"] == "change_specification"
    assert end["files"][0]["path"] == "specifications/design.yaml"
    assert file.read_text("utf-8").startswith("# seen")
    chat.rewind(wait_for(chat, "turn_start")["seq"], files=True, conversation=False)
    assert file.read_text("utf-8") == before


def test_checking_the_specification_makes_its_report(start, chip):
    shutil.rmtree(chip / "specifications/generated", ignore_errors=True)
    _, (end, state) = results(start, call("check_specification"), call("flow_state"))
    assert end["status"] == "succeeded", end["output"]
    assert "gap-report.yaml was changed" not in state["output"]
    assert "check_specification has not made a report" not in state["output"]


def test_a_draft_skill_runs_only_when_the_person_types_it(start, chip):
    chat = start(final("ok"))
    assert "/write-rtl" in chat.commands()
    chat.send("go")
    wait_for(chat, "turn_end")
    assert "- write-rtl:" not in chat.model.seen[0]
    assert "G1-specification: " in chat.model.seen[0]


def test_the_lesson_tools_of_the_flow_do_not_clash_with_those_of_the_chat(start, chip):
    chat, (end,) = results(start, call("chip_lesson_cases"))
    assert end["status"] == "succeeded"
    assert not any("is skipped" in str(event) for event in chat.events.kept)
