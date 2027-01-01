"""Forks side by side, where a number comes from, finding words, and what runs at set times."""

from __future__ import annotations

import hashlib
import json
import shutil
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from nailong_agent_sdk.developer_tools.diagnose import diagnose_run
from nailong_agent_sdk.observability.telemetry_store import TelemetryStore
from nailong_agent_sdk.starter import ModelSetup

from tools.flow_agent import copies
from tools.flow_agent.events import read_events
from tools.flow_agent.forks import forks, keep_fork, look_at
from tools.flow_agent.schedules import Schedules, run_due
from tools.flow_agent.search import search
from tools.flow_agent.server import Chats, answer
from tools.flow_agent.trace import trace

from .conftest import Model, call, final, idle, wait_for

HERE = Path(__file__).parents[3]
GAPS = ("specification", "critical gaps")


@pytest.fixture
def chip(project):
    shutil.copytree(HERE / "specifications", project / "specifications")
    return project


def said_yes(chat, times):
    for number in range(1, times + 1):
        chat.answer(wait_for(chat, "ask", number)["id"], "once")
    wait_for(chat, "turn_end")
    idle(chat)


def test_a_number_leads_to_the_step_the_message_and_the_file(start, chip):
    file = chip / "specifications/design.yaml"
    old = file.read_text("utf-8").splitlines()[0]
    change = call("change_specification", path="design.yaml", old=old, new="# seen\n" + old)
    check = call("check_specification")
    chat = start(change, check, final("done"))
    chat.settings(mode="accept-edits")
    chat.send("mark the design as seen")
    said_yes(chat, 1)
    found = trace(chip, *GAPS)
    assert found["gate"] == "G1-specification" and "critical gaps is" in found["problem"]
    step = found["made"]["step"]
    assert (step["tool"], step["chat"]) == ("check_specification", "chat")
    assert step["asked"] == "mark the design as seen"
    by = {item["path"]: item["by"] for item in found["files"]}
    assert by["specifications/design.yaml"]["tool"] == "change_specification"
    assert by["specifications/design.yaml"]["allowed"] == "once"
    assert by["specifications/values.yaml"] is None
    assert all(item["same"] for item in found["files"])

    edited = file.read_bytes() + b"# by hand\n"
    file.write_bytes(edited)
    line = {
        "path": "specifications/design.yaml",
        "now": hashlib.sha256(edited).hexdigest(),
        "at": "2000-01-01T00:00:00Z",
    }
    (chip / ".nailong/edits.jsonl").write_text(json.dumps(line) + "\n")
    found = trace(chip, *GAPS)
    changed = [item["path"] for item in found["files"] if not item["same"]]
    assert changed == ["specifications/design.yaml"] and found["value"] is None
    chat.model.turns = [check, final("again")]
    chat.send("check again")
    wait_for(chat, "turn_end", 2)
    idle(chat)
    found = trace(chip, *GAPS)
    by = {item["path"]: item["by"] for item in found["files"]}
    assert by["specifications/design.yaml"] == {"editor": True, "at": line["at"]}
    assert found["history"][0]["changed"] == ["specifications/design.yaml"]
    with pytest.raises(ValueError, match="gives a number"):
        trace(chip, "specification", "happiness")


def test_the_limit_leads_to_the_requirement_and_the_decision(chip):
    found = trace(chip, "simulation", "random programs")
    assert found["value"] is None and found["made"] is None and found["files"] == []
    behind = {item["id"]: item["kind"] for item in found["behind"]}
    assert behind["verification.programs"] == "value"
    assert behind["REQ-VERIF-003"] == "requirement"
    found = trace(chip, "synthesis", "cell area")
    assert found["behind"] == [] and "invented product" in found["note"]


def test_forks_stand_side_by_side_and_the_choice_keeps_their_numbers(start, chip):
    chat = start(final("one"))
    chat.send("first")
    wait_for(chat, "turn_end")
    idle(chat)
    assert forks(chip)["chats"] == [] and forks(chip)["folders"] == []
    same = chat.fork()
    own = chat.fork(own_files=True)
    copy = copies.place(chip, own["copy"]) / copies.FILES
    (copy / "model").mkdir(exist_ok=True)
    (copy / "model/x.py").write_text("x")
    found = forks(copy)
    assert found["here"] == own["copy"]
    parents = {item["id"]: (item["parent"], item["copy"]) for item in found["chats"]}
    assert parents == {
        "chat": (None, None),
        same["id"]: ("chat", None),
        own["id"]: ("chat", own["copy"]),
    }
    root, fork = found["folders"]
    assert (root["copy"], fork["copy"], fork["changed"]) == (None, own["copy"], ["model/x.py"])
    area = next(n for n in fork["numbers"] if n["name"] == "cell area")
    assert area["value"] is None and area["report"] == "synthesis"
    assert not found["can_take_back"]
    keep_fork(chip, own["copy"], look_at(chip, own["copy"])["digest"], "it has a model")
    choice = copies.choices(chip)[-1]
    assert [item["copy"] for item in choice["numbers"]] == [None, own["copy"]]
    found = forks(chip)
    assert found["choices"][0]["reason"] == "it has a model" and found["can_take_back"]
    assert (chip / "model/x.py").read_text() == "x"


def test_words_are_found_in_every_chat_and_a_fork_does_not_repeat_them(start, project):
    chat = start(final("The FIFO has a depth of 16 words."))
    chat.send("How deep is the buffer?")
    wait_for(chat, "turn_end")
    idle(chat)
    own = chat.fork(own_files=True)
    (hit,) = search({"project:a": project, "gone": project / "none"}, "fifo BUFFER")
    assert (hit["id"], hit["workspace"]) == ("chat", "project:a")
    assert [place["who"] for place in hit["places"]] == ["you", "agent"]
    assert search({"p": project}, "nothing like it") == []
    path = copies.place(project, own["copy"]) / copies.FILES / copies.CHATS / f"{own['id']}.jsonl"
    line = {"seq": 99, "type": "user", "at": "2099-01-01T00:00:00+00:00", "text": "zebra"}
    path.write_text(path.read_text("utf-8") + json.dumps(line) + "\n", "utf-8")
    (hit,) = search({"p": project}, "zebra")
    assert hit["workspace"] == f"p#{own['copy']}"
    with pytest.raises(ValueError, match="letters to look for"):
        search({"p": project}, " a ")


@pytest.fixture
def chats(project, tmp_path, monkeypatch):
    monkeypatch.setenv("NAILONG_ANCHOR_HOME", str(tmp_path / "anchor"))
    (tmp_path / "home").mkdir()
    model = Model()
    found = Chats(
        environ={"TEST_KEY": "k"},
        home=tmp_path / "home",
        model_factory=lambda config, environ: ModelSetup(model, "scripted", config.model),
    )
    found.model = model
    yield found
    found.close()


ASKED = {"when": "daily 07:00", "prompt": "check", "mode": "plan", "usd": 0.5}


def test_a_schedule_runs_once_in_a_chat_of_its_own_and_asks_nobody(chats, project):
    given = {"project": str(project), **ASKED, "mode": "accept-edits"}
    answer(chats, "POST", ["settings", "schedule"], given)
    now = datetime.now().astimezone()
    assert run_due(chats, chats.schedules, now) == []
    chats.model.turns = [
        call("run_command", command="echo hi"),
        call("ask_user", question="really?"),
        final("did what I could"),
    ]
    later = now + timedelta(days=1)
    (name,) = run_due(chats, chats.schedules, later)
    chat = chats.get(name)
    end = wait_for(chat, "turn_end")
    idle(chat)
    assert end["status"] == "completed"
    assert not [event for event in chat.events.kept if event["type"] in {"ask", "question"}]
    ends = [event for event in chat.events.kept if event["type"] == "tool_end"]
    assert ends[0]["status"] != "succeeded" and "Nobody is there" in ends[0]["output"]
    assert run_due(chats, chats.schedules, later) == []
    (item,) = answer(chats, "GET", ["settings", "schedules"], given)["schedules"]
    assert item["runs"][0]["chat"] == name and item["runs"][0]["state"] == "completed"
    assert chat.about()["budget"] is None


def test_a_run_ends_at_its_limits(chats, project):
    import threading

    never = threading.Event()
    write = call("write_file", path="cpu.v", content="module cpu; endmodule")
    chats.model.turns = [write, never, final("late")]
    chat = chats.open("slow", str(project), "agent-assisted")
    chat.settings(mode="accept-edits")
    chat.send_alone("take your time", 0.5, 3)
    try:
        end = wait_for(chat, "turn_end")
    finally:
        never.set()
    assert end["status"] in {"cancelled", "interrupted", "stopped"}
    notes = [event["text"] for event in chat.events.kept if event["type"] == "notice"]
    assert any(text.startswith("Stopped after") for text in notes)
    [stands] = [text for text in notes if "Where it stands, from the record" in text]
    assert "Files changed: cpu.v" in stands
    root = project / ".nailong" / "workspace"
    with closing(TelemetryStore(root, read_only=True)) as record:
        [run] = record.run_ids_for_event("agent.terminated")
    assert diagnose_run(root, run).terminal.code == "TIME_USED_UP"


@pytest.mark.parametrize(
    ("wrong", "why"),
    [
        ({"prompt": "/loop"}, "command"),
        ({"mode": "bypass"}, "mode is one of"),
        ({"usd": 0}, "limit for each run"),
        ({"when": "sometimes"}, "not a schedule"),
    ],
)
def test_a_schedule_that_cannot_be_right_is_refused(tmp_path, wrong, why):
    with pytest.raises(ValueError, match=why):
        Schedules(tmp_path).add(tmp_path, ASKED | wrong)


def test_a_schedule_can_rest_and_go(tmp_path):
    held = Schedules(tmp_path)
    held.add(tmp_path, ASKED)
    name = held.shown(tmp_path)["schedules"][0]["id"]
    later = datetime.now().astimezone() + timedelta(days=2)
    held.change(name, False)
    assert held.take_due(later) == []
    held.change(name, True)
    assert len(held.take_due(later)) == 1
    held.change(name, None)
    assert held.shown(tmp_path)["schedules"] == []


def test_events_of_a_schedule_are_those_of_a_chat(chats, project):
    chats.model.turns = [final("done")]
    chats.open("one", str(project), "agent-assisted").send_alone("go", 0.5, 60)
    wait_for(chats.get("one"), "turn_end")
    kinds = [event["type"] for event in read_events(project / copies.CHATS / "one.jsonl")]
    assert "user" in kinds and "text" in kinds
