"""What a page gets to see and may do in one chat. The model is scripted."""

from __future__ import annotations

import json
import threading
import time

import pytest

from tools.flow_agent.copies import chat_files
from tools.flow_agent.usage import usage

from .conftest import call, final, idle, kinds, wait_for


def ends(chat):
    return [event for event in chat.events.kept if event["type"] == "tool_end"]


def test_a_message_becomes_steps_with_a_diff_and_an_answer(start, project):
    (project / "a.v").write_text("module a;\nendmodule\n")
    chat = start(
        call("read_file", path="a.v"),
        call("edit_file", path="a.v", old_text="module a;", new_text="module b;"),
        final("Renamed it."),
    )
    chat.send("rename the module")
    ask = wait_for(chat, "ask")
    assert ask["tool"] == "edit_file" and ask["subject"] == "a.v"
    assert "module b;" not in (project / "a.v").read_text()
    chat.answer(ask["id"], "once")
    end = wait_for(chat, "turn_end")
    idle(chat)
    assert end["status"] == "completed"
    assert (project / "a.v").read_text() == "module b;\nendmodule\n"
    read, edited = ends(chat)
    assert read["files"] == []
    (change,) = edited["files"]
    assert (change["how"], change["added"], change["removed"]) == ("changed", 1, 1)
    assert "-module a;" in change["diff"] and "+module b;" in change["diff"]
    assert wait_for(chat, "text")["text"] == "Renamed it."


def test_a_no_goes_to_the_agent_with_the_reason(start, project):
    chat = start(call("write_file", path="x.txt", content="hi"), final("I left it."))
    chat.send("write it")
    chat.answer(wait_for(chat, "ask")["id"], "no", "use y.txt")
    wait_for(chat, "turn_end")
    assert not (project / "x.txt").exists()
    assert "use y.txt" in chat.model.seen[1]
    assert ends(chat)[0]["status"] != "succeeded"


def test_yes_for_the_session_is_not_asked_again_in_the_next_message(start, project):
    chat = start(
        call("write_file", path="x.txt", content="1"),
        final("one"),
        call("write_file", path="y.txt", content="2"),
        final("two"),
    )
    chat.send("first")
    chat.answer(wait_for(chat, "ask")["id"], "session")
    wait_for(chat, "turn_end")
    idle(chat)
    chat.send("second")
    wait_for(chat, "turn_end", 2)
    assert kinds(chat).count("ask") == 1
    assert (project / "y.txt").read_text() == "2"


def test_the_next_message_knows_the_one_before(start):
    chat = start(final("Forty-two."), final("As I said."))
    chat.send("what is the width?")
    wait_for(chat, "turn_end")
    chat.send("say it again")
    wait_for(chat, "turn_end", 2)
    assert "Forty-two." in chat.model.seen[1]


def test_a_message_while_it_works_reaches_it_at_the_next_step(start):
    go = threading.Event()
    chat = start(go, call("list_files"), final("ok"))
    chat.send("look around")
    wait_for(chat, "turn_start")
    while not chat.model.seen:
        time.sleep(0.02)
    assert chat.send("only the Verilog") == "steer"
    go.set()
    wait_for(chat, "turn_end")
    assert "only the Verilog" in chat.model.seen[1]


def test_a_queued_message_waits_for_its_turn(start):
    go = threading.Event()
    chat = start(go, final("one"), final("two"))
    chat.send("first")
    wait_for(chat, "turn_start")
    assert chat.send("second", "queue") == "queue"
    assert kinds(chat).count("user") == 1
    go.set()
    wait_for(chat, "turn_end", 2)
    assert [e["text"] for e in chat.events.kept if e["type"] == "text"] == ["one", "two"]


def test_stop_gives_back_what_was_not_sent(start):
    chat = start(threading.Event(), final("never"))
    chat.send("first")
    wait_for(chat, "turn_start")
    chat.send("second", "queue")
    assert chat.about()["queued"] == ["second"]
    assert chat.stop() == ["second"]
    wait_for(chat, "turn_end")
    assert chat.about()["queued"] == []
    assert kinds(chat).count("user") == 1


def test_stop_while_it_asks_leaves_the_file_alone(start, project):
    chat = start(call("write_file", path="x.txt", content="hi"), final("never"))
    chat.send("write it")
    wait_for(chat, "ask")
    chat.stop()
    end = wait_for(chat, "turn_end")
    assert end["status"] != "completed"
    assert not (project / "x.txt").exists()


def test_a_question_waits_for_the_person(start):
    chat = start(call("ask_human_question", question="Signed or not?"), final("Signed then."))
    chat.send("design it")
    asked = wait_for(chat, "question")
    assert asked["text"] == "Signed or not?"
    chat.reply(asked["id"], "signed")
    wait_for(chat, "turn_end")
    assert "signed" in chat.model.seen[1]


def test_without_a_person_in_the_loop_nobody_is_asked(start, project):
    chat = start(
        call("write_file", path="x.txt", content="hi"),
        call("run_command", command="python -c 1"),
        final("done"),
        condition="nhil",
    )
    chat.send("go")
    wait_for(chat, "turn_end")
    assert (project / "x.txt").exists()
    assert "ask" not in kinds(chat)
    assert ends(chat)[1]["status"] != "succeeded"


def test_going_back_takes_away_files_and_conversation(start, project):
    chat = start(
        call("write_file", path="x.txt", content="1"),
        final("first answer"),
        call("write_file", path="x.txt", content="2"),
        final("second answer"),
        final("third answer"),
    )
    chat.settings(mode="accept-edits")
    chat.send("one")
    wait_for(chat, "turn_end")
    idle(chat)
    chat.send("two")
    wait_for(chat, "turn_end", 2)
    idle(chat)
    assert [item["path"] for item in chat.changes()] == ["x.txt"]
    second = wait_for(chat, "turn_start", 2)
    assert chat.plan_rewind(second["seq"])["restore"] == ["x.txt"]
    chat.rewind(second["seq"], files=True, conversation=True)
    assert (project / "x.txt").read_text() == "1"
    chat.redo()
    assert (project / "x.txt").read_text() == "2"
    chat.send("three")
    wait_for(chat, "turn_end", 3)
    assert "first answer" in chat.model.seen[-1]
    assert "second answer" not in chat.model.seen[-1]
    assert wait_for(chat, "rewound")["to"] == second["prompt"]


def test_a_fork_knows_what_came_before_and_leaves_the_first_chat_alone(start, project):
    chat = start(
        call("write_file", path="x.txt", content="1"),
        final("first answer"),
        final("second answer"),
        final("third answer"),
    )
    chat.settings(mode="accept-edits")
    for number, text in enumerate(("one", "two"), 1):
        chat.send(text)
        wait_for(chat, "turn_end", number)
        idle(chat)
    before = list(chat.events.kept)
    name = chat.fork(wait_for(chat, "turn_start", 2)["seq"])["id"]
    whole = chat.fork()["id"]
    assert chat.events.kept == before

    fork = start(final("another answer"), name=name)
    assert [e["text"] for e in fork.events.kept if e["type"] == "user"] == ["one"]
    assert fork.about()["mode"] == "accept-edits"
    assert fork.changes() == []
    copied = wait_for(fork, "turn_start")
    with pytest.raises(ValueError, match="fork again"):
        fork.rewind(copied["seq"], files=True, conversation=True)
    fork.send("two, but otherwise")
    wait_for(fork, "turn_end", 2)
    idle(fork)
    assert "first answer" in fork.model.seen[0] and "second answer" not in fork.model.seen[0]

    again = start(final("x"), name=fork.fork(copied["seq"])["id"])
    assert "user" not in kinds(again)
    chat.send("three")
    wait_for(chat, "turn_end", 3)
    assert "another answer" not in chat.model.seen[-1]
    copy = start(final("y"), name=whole)
    copy.send("go on")
    wait_for(copy, "turn_end", 3)
    assert "second answer" in copy.model.seen[0]
    counted = usage(project, chat_files(project))
    assert (counted["chats"], counted["total"]["turns"]) == (3, 5)


def test_a_fork_of_a_chat_that_went_back_follows_what_is_still_said(start):
    chat = start(final("first answer"), final("second answer"), final("third answer"))
    for number, text in enumerate(("one", "two"), 1):
        chat.send(text)
        wait_for(chat, "turn_end", number)
        idle(chat)
    second = wait_for(chat, "turn_start", 2)
    chat.rewind(second["seq"], files=False, conversation=True)
    chat.send("three")
    wait_for(chat, "turn_end", 3)
    idle(chat)
    fork = start(final("x"), name=chat.fork()["id"])
    fork.send("go on")
    wait_for(fork, "turn_end", 4)
    seen = fork.model.seen[0]
    assert "first answer" in seen and "third answer" in seen and "second answer" not in seen


def test_one_file_can_be_put_back(start, project):
    (project / "old.txt").write_text("old")
    chat = start(
        call("write_file", path="new.txt", content="n"),
        call("write_file", path="old.txt", content="changed"),
        final("ok"),
    )
    chat.settings(mode="accept-edits")
    chat.send("go")
    wait_for(chat, "turn_end")
    idle(chat)
    chat.revert("old.txt")
    assert (project / "old.txt").read_text() == "old"
    assert [item["path"] for item in chat.changes()] == ["new.txt"]
    with pytest.raises(ValueError, match="not among the changes"):
        chat.revert("../elsewhere.txt")


def test_commands_answer_in_the_chat_and_those_of_the_terminal_are_refused(start):
    chat = start()
    chat.send("/mode plan")
    idle(chat)
    assert wait_for(chat, "settings")["mode"] == "plan"
    assert "/mode" in chat.commands() and "/exit" not in chat.commands()
    with pytest.raises(ValueError, match="belongs to the terminal"):
        chat.send("/exit")
    with pytest.raises(ValueError, match="no command /nonsense"):
        chat.send("/nonsense")


def test_a_chat_goes_on_after_the_program_was_closed(start):
    chat = start(final("The width is 8."))
    chat.send("what is the width?")
    wait_for(chat, "turn_end")
    chat.close()
    again = start(final("8, as before."))
    assert kinds(again)[: len(kinds(chat))] == kinds(chat)
    again.send("and now?")
    wait_for(again, "turn_end", 2)
    assert "The width is 8." in again.model.seen[0]


def test_the_thinking_of_the_model_is_not_kept(start, project):
    from nailong_agent_sdk.agent.model import ModelReasoningDelta

    chat = start(final("ok"))
    chat.send("go")
    wait_for(chat, "turn_end")
    chat._line.on_stream(ModelReasoningDelta(text="a private thought"))
    kept = (project / ".nailong/chats/chat.jsonl").read_text("utf-8")
    assert "a private thought" not in kept
    assert all("private" not in str(event) for event in chat.events.kept)


def test_a_condition_without_an_agent_starts_none(start):
    with pytest.raises(ValueError, match="has no agent"):
        start(condition="manual")


def test_what_a_chat_has_spent_counts_after_a_restart(start, project):
    chats = project / ".nailong/chats"
    chats.mkdir()
    paid = [{"seq": 1, "type": "paid", "at": "2026-12-31T00:00:00+00:00", "usd": "0.12"}]
    paid += [{**paid[0], "seq": 2, "copied": True}]
    lines = "\n".join(json.dumps({**item, "unpriced": 0}) for item in paid)
    (chats / "chat.jsonl").write_text(lines + "\n")
    assert start(final("hi")).about()["spent"] == "0.12"


def test_an_answer_in_its_json_form_after_some_words_is_shown_once_and_plain(start):
    from nailong_agent_sdk.agent.model import ModelTextDelta

    chat = start(final("All right."))
    inner = chat.model.next_turn

    async def speaks_first(context):
        said = 'All tests pass.\n\n{"type":"final","output":{"status":"complete","answer":"x"}}'
        for at in range(0, len(said), 7):
            chat._line.on_stream(ModelTextDelta(text=said[at : at + 7]))
        return await inner(context)

    chat.model.next_turn = speaks_first
    chat.send("go")
    wait_for(chat, "turn_end")
    texts = [event["text"] for event in chat.events.kept if event["type"] == "text"]
    assert texts == ["All tests pass.", "All right."]
