"""A chat in a chip project: the gates hold for the coding tools too, and undo covers its tools."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

import pytest

from tools.flow_gates.people import drop_strangers, join, listed
from tools.flow_tools import runner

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


@pytest.fixture
def bench(project, monkeypatch):
    """A folder with Verilog and no gates, and stand-ins for the tools."""

    for name, text in {
        "rtl/a.sv": "module a; endmodule\n",
        "tb/t.sv": "module t; endmodule\n",
        "tb/tests.yaml": "tests:\n  - {id: TEST-001, top: t, files: [t.sv]}\n",
    }.items():
        (project / name).parent.mkdir(exist_ok=True)
        (project / name).write_text(text)
    monkeypatch.setattr(runner.shutil, "which", lambda name: name)
    monkeypatch.setattr(
        runner, "_start", lambda *_: (0, "compared: 3\ndifferences: 0\nresult: pass\n")
    )
    return project


def test_a_folder_with_verilog_and_no_gates_has_the_tools_and_no_gate(start, bench):
    chat, (lint, ran) = results(start, call("run_lint"), call("run_simulation"))
    assert "errors: 0" in lint["output"]
    assert "failed: 0" in ran["output"] and "not run: 0" in ran["output"]
    assert (bench / "reports/simulation.rpt").is_file()
    ask = wait_for(chat, "ask")
    assert (ask["tool"], ask["subject"]) == ("run_simulation", "TEST-001: tb/t.sv")
    assert "follows no gates" in chat.model.seen[0]


def test_another_folder_has_no_tools_for_chips(start):
    chat, _ = results(start)
    assert "follows no gates" not in chat.model.seen[0] and "run_lint" not in chat.model.seen[0]


def test_the_reason_for_a_no_reaches_the_agent(start, bench):
    chat = start(call("run_simulation"), final("ok"))
    chat.send("go")
    chat.answer(wait_for(chat, "ask")["id"], "no", "list the real tests")
    wait_for(chat, "turn_end")
    assert "They said: list the real tests" in chat.model.seen[1]


@pytest.mark.parametrize(
    "text",
    ["python -m tools.flow_gates key architect", "cat .gates/people.yaml", "ls ~/.flow-gates"],
)
def test_no_command_of_the_agent_may_name_the_gates(start, project, text):
    (project / "specifications").mkdir()
    _, (end,) = results(start, call("run_command", command=text))
    assert end["status"] != "succeeded" and "for the person only" in str(end)


def test_a_key_that_a_command_added_counts_for_nothing(project, tmp_path):
    join(project, "architect", "a long phrase", tmp_path / "keys")
    before = listed(project)
    path = project / ".gates/people.yaml"
    path.write_text(path.read_text("utf-8") + "rtl-lead: " + "0" * 64 + "\n", "utf-8")
    join(project, "physical-lead", "a long phrase", tmp_path / "keys")
    drop_strangers(project, before)
    assert sorted(listed(project)) == ["architect", "physical-lead"]
    path.write_text("architect: " + "0" * 64 + "\n", "utf-8")
    drop_strangers(project, before)
    assert listed(project) == before
