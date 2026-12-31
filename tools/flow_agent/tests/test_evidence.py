"""Whether what a chat shows is checked against the signed record, and what the checks find."""

from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path

import pytest
from nailong_agent_sdk.agent.runtime import AgentRuntimeServices

from tools.flow_agent.evidence import evidence
from tools.flow_agent.trace import trace
from tools.flow_gates.__main__ import open_gates
from tools.flow_gates.signed import signing

from .conftest import call, final, idle, wait_for

HERE = Path(__file__).parents[3]
GAPS = ("specification", "critical gaps")
LEDGER = ".nailong/workspace/.agent-telemetry/telemetry.sqlite3"


@pytest.fixture
def held(start, project):
    """A chat that changed the specification with a person's yes, and then checked it."""

    shutil.copytree(HERE / "specifications", project / "specifications")
    old = (project / "specifications/design.yaml").read_text("utf-8").splitlines()[0]
    change = call("change_specification", path="design.yaml", old=old, new="# seen\n" + old)
    chat = start(change, call("check_specification"), final("done"))
    chat.settings(mode="accept-edits")
    chat.send("mark the design as seen")
    chat.answer(wait_for(chat, "ask")["id"], "once")
    wait_for(chat, "turn_end")
    idle(chat)
    return chat


def rewrite(project, name, change):
    """Change the plain file of a chat, as any program could."""

    path = project / f".nailong/chats/{name}.jsonl"
    lines = [json.loads(line) for line in path.read_text("utf-8").splitlines()]
    kept = [line for line in lines if change(line) is not False]
    path.write_text("".join(json.dumps(line) + "\n" for line in kept), "utf-8")


def test_a_chat_that_nobody_touched_agrees_with_its_signed_record(held, project):
    found = evidence(project, "chat")
    assert found["state"] == "same", found["runs"]
    [run] = found["runs"]
    assert (run["steps"], run["asked"]) == (2, "mark the design as seen")
    assert run["problems"] == run["apart"] == []
    [decided] = found["decisions"]
    assert (decided["by"], decided["person"], decided["yes"]) == (
        "the person at the page",
        True,
        True,
    )
    assert (decided["what"], decided["about"]) == ("change_specification", "design.yaml")
    [log] = found["folder"]["logs"]
    assert (log["records"], log["older"], log["problems"]) == (1, 0, [])
    assert found["folder"]["gone"] == []
    assert found["assurance"]["level"] == "local"
    assert any("another computer" in text for text in found["assurance"]["cannot_catch"])
    made = trace(project, *GAPS)["made"]["step"]
    assert made["record"]["state"] == "same" and made["record"]["run"] == run["run"]


def test_a_message_that_was_changed_in_the_chat_file_shows(held, project):
    def other(line):
        if line["type"] == "user":
            line["text"] = "delete the design"

    rewrite(project, "chat", other)
    found = evidence(project, "chat")
    assert found["state"] == "differs"
    assert found["runs"][0]["apart"] == ["You asked for something else: mark the design as seen"]
    record = trace(project, *GAPS)["made"]["step"]["record"]
    assert record["state"] == "differs" and "mark the design as seen" in record["apart"][0]


def test_a_step_that_was_changed_or_taken_out_shows(held, project):
    def other(line):
        if line["type"] == "tool_start" and line["tool"] == "change_specification":
            line["arguments"]["new"] = "nothing"
        if line["type"] == "tool_end" and line["files"]:
            line["files"][0]["now"] = "0" * 64
        return line.get("tool") != "check_specification"

    rewrite(project, "chat", other)
    apart = evidence(project, "chat")["runs"][0]["apart"]
    assert "change_specification: it was given other arguments" in apart
    assert "check_specification: the chat does not show this step" in apart
    assert any("left other content in specifications/design.yaml" in text for text in apart)


def test_a_whole_turn_taken_out_of_the_chat_is_still_found(held, project):
    rewrite(project, "chat", lambda line: line["type"] in {"settings", "session"})
    found = evidence(project, "chat")
    assert found["state"] == "hidden" and found["runs"][0]["asked"] == "mark the design as seen"
    assert found["decisions"][0]["yes"]


def test_a_changed_or_removed_signed_record_shows(held, project):
    run = evidence(project, "chat")["runs"][0]["run"]
    held.close()
    with sqlite3.connect(project / LEDGER) as store:
        store.execute("update events set status='denied' where event_type='approval.granted'")
        text = "update events set event_json=replace(event_json,'granted','denied')"
        store.execute(f"{text} where event_type='approval.granted'")
    store.close()
    assert evidence(project, "chat")["state"] == "broken"
    with sqlite3.connect(project / LEDGER) as store:
        store.execute("delete from events where run_id=?", (run,))
    store.close()
    found = evidence(project, "chat")
    assert found["state"] == "missing" and run in found["folder"]["gone"]


def test_a_line_that_was_put_into_the_gate_log_or_taken_out_shows(project):
    shutil.copytree(HERE / "specifications", project / "specifications")
    gates = open_gates(project, sign=signing(project))
    for tool in ("run_lint", "run_simulation"):
        gates._note({"kind": "refused", "tool": tool, "gate": "G1"})
    open_gates(project)._note({"kind": "refused", "tool": "x", "gate": "G1"})
    log = project / ".gates/log.jsonl"
    [found] = evidence(project, "none")["folder"]["logs"]
    assert "was not signed" in found["problems"][0] and len(found["problems"]) == 1
    log.write_text(log.read_text("utf-8").splitlines(True)[0], "utf-8")
    [found] = evidence(project, "none")["folder"]["logs"]
    assert len(found["problems"]) == 1 and "was signed and is gone" in found["problems"][0]


def test_a_line_that_somebody_signed_without_the_key_does_not_hold(project, monkeypatch):
    shutil.copytree(HERE / "specifications", project / "specifications")
    monkeypatch.setattr(AgentRuntimeServices, "checkpoint_run", lambda self, name, final: None)
    open_gates(project, sign=signing(project))._note({"kind": "refused", "tool": "x"})
    [found] = evidence(project, "none")["folder"]["logs"]
    assert len(found["problems"]) == 1 and "does not hold" in found["problems"][0]


def test_a_chat_from_before_the_record_was_linked_says_so(held, project):
    def older(line):
        for name in ("run", "step"):
            line.pop(name, None)

    rewrite(project, "chat", older)
    assert trace(project, *GAPS)["made"]["step"]["record"]["state"] == "unlinked"


def test_a_repeated_read_that_was_skipped_is_no_difference(start, project):
    (project / "a.txt").write_text("x\n")
    again = [call("read_file", path="a.txt"), call("read_file", path="a.txt")]
    again[1]["call"]["id"] = "c-again"
    chat = start(*again, final("read"))
    chat.send("read it twice")
    wait_for(chat, "turn_end")
    idle(chat)
    told = [e["text"] for e in chat.events.kept if e["type"] == "notice"]
    assert any("skipped a repeated read_file" in text for text in told)
    assert evidence(project, "chat")["state"] == "same"
