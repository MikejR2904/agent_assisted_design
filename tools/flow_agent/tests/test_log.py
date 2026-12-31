"""The signed record as a person reads it and takes it along."""

from __future__ import annotations

import json
import zipfile

import pytest

from tools.flow_agent.evidence import evidence
from tools.flow_agent.log import folder_log, log, pack_log, request
from tools.flow_agent.server import Chats, answer
from tools.flow_gates.__main__ import open_gates

from .conftest import call, final, idle, wait_for


@pytest.fixture
def held(start, project):
    """A chat that wrote a file with a person's yes, in two messages."""

    write = call("write_file", path="a.txt", content="one\n" + "x" * 30_000)
    chat = start(write, final("written"), call("read_file", path="a.txt"), final("read"))
    chat.send("write it")
    chat.answer(wait_for(chat, "ask")["id"], "once")
    wait_for(chat, "turn_end")
    idle(chat)
    chat.send("read it")
    wait_for(chat, "turn_end", 2)
    idle(chat)
    return chat


def names(project):
    return [run["run"] for run in evidence(project, "chat")["runs"]][::-1]


def test_a_run_is_shown_turn_by_turn(held, project):
    found = log(project, "chat", names(project)[0])
    assert (found["asked"], found["status"]) == ("write it", "completed")
    first, last = found["turns"]
    [step] = first["calls"]
    assert (step["tool"], step["status"], step["arguments"]["path"]) == (
        "write_file",
        "succeeded",
        "a.txt",
    )
    assert "more characters are in the download" in step["arguments"]["content"]
    assert [(x["answer"], x["authority"]) for x in step["decisions"]] == [("granted", "human")]
    assert [x["path"] for x in step["files"]] == ["a.txt"]
    assert step["ms"] >= 0 and step["waited"] >= 0
    assert first["model"] == "test-model" and first["ms"] >= 0
    assert (last["said"], last["calls"]) == ("written", [])


def test_every_event_of_both_chains_is_there(held, project):
    events = log(project, "chat", names(project)[0])["events"]
    for chain in ("events", "transcript"):
        numbers = [item["n"] for item in events if item["chain"] == chain]
        assert numbers == list(range(1, len(numbers) + 1))
    assert {"tool.call-intended", "approval.granted", "model-turn"} <= {x["type"] for x in events}
    assert all(len(item["payload"]) < 5_000 and item["hash"] for item in events)


def test_what_the_model_was_sent_can_be_read(held, project):
    sent = request(project, "chat", names(project)[1], 1)["request"]
    assert sent["task"]["instructions"] == "read it" and sent["prompt"]
    with pytest.raises(ValueError, match="turn 9 is not on record"):
        request(project, "chat", names(project)[1], 9)


def test_only_runs_of_the_chat_are_given(held, project):
    with pytest.raises(ValueError, match="no run"):
        log(project, "other", names(project)[0])
    given = {"project": str(project), "chat": "../x", "run": "r"}
    with pytest.raises(ValueError, match="cannot name a chat"):
        answer(Chats(), "GET", ["log"], given)


def test_the_log_of_the_gates_is_shown_line_by_line(project):
    (project / "specifications").mkdir()
    open_gates(project)._note({"kind": "refused", "tool": "run_lint"})
    [line] = folder_log(project, "gates")["events"]
    assert (line["type"], line["n"]) == ("refused", 1) and "run_lint" in line["payload"]
    with pytest.raises(ValueError, match="no log 'people'"):
        folder_log(project, "people")


def test_the_download_holds_everything_whole(held, project, tmp_path):
    pack_log(project, "chat", tmp_path / "log.zip")
    with zipfile.ZipFile(tmp_path / "log.zip") as packed:
        there = set(packed.namelist())
        assert {"README.md", "evidence.json", "chat.jsonl", "files/writes.jsonl"} <= there
        for run in ("runs/001", "runs/002"):
            assert {
                f"{run}/{name}" for name in ("log.md", "events.jsonl", "transcript.jsonl")
            } <= there
            assert {
                f"{run}/provenance.json",
                f"{run}/model/turn-001-sent.json",
                f"{run}/results/001.json",
            } <= there
        events = [json.loads(line) for line in packed.read("runs/001/events.jsonl").splitlines()]
        for before, event in zip(events, events[1:], strict=False):
            assert event["previous_event_hash"] == before["integrity_hash"]
        assert "x" * 30_000 in packed.read("runs/001/log.md").decode()
        wrote = json.loads(packed.read("files/writes.jsonl").splitlines()[0])
        assert packed.read(f"files/{wrote['sha256']}").startswith(b"one\n")
        assert json.loads(packed.read("evidence.json"))["state"] == "same"
