"""Forks with files of their own: made, kept, taken back and removed. All in a temporary folder."""

from __future__ import annotations

import subprocess
from types import SimpleNamespace

import pytest
from nailong_agent_sdk.starter import ModelSetup, ToolEvent
from nailong_cli.journal import Journal

from tools.flow_agent import copies
from tools.flow_agent.chat import CHATS, Chat
from tools.flow_agent.events import read_events
from tools.flow_gates.__main__ import open_gates

from .conftest import Model, call, final, idle, wait_for

GAPS = "specifications/generated/gap-report.yaml"


def git(folder, *arguments):
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *arguments],
        cwd=folder,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


@pytest.fixture
def repository(project):
    (project / ".gitignore").write_bytes(b"secret.txt\nreports/\n.nailong/\n")
    (project / "a.v").write_bytes(b"module a;\r\nendmodule\r\n")
    git(project, "init", "-q")
    git(project, "config", "core.autocrlf", "true")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "first")
    return project


def files(root, told):
    return root / copies.COPIES / told["id"] / copies.FILES


def test_a_copy_has_the_same_bytes_and_what_is_not_committed(repository):
    (repository / "new.v").write_bytes(b"new\n")
    (repository / "a.v").write_bytes(b"module a2;\r\nendmodule\n")
    (repository / "secret.txt").write_text("key")
    (repository / "reports").mkdir()
    (repository / "reports/lint.rpt").write_bytes(b"errors: 0\n")
    told = copies.make(repository, "c", [], {})
    there = files(repository, told)
    for name in ("a.v", "new.v", "reports/lint.rpt"):
        assert (there / name).read_bytes() == (repository / name).read_bytes()
    assert not (there / "secret.txt").exists()
    assert (there / ".nailong/config.toml").is_file()
    assert told["branch"] == f"nailong/fork-{told['id']}"
    assert git(there, "branch", "--show-current").strip() == told["branch"]
    assert git(there, "status", "--porcelain").split() == ["M", "a.v", "??", "new.v"]
    assert git(repository, "status", "--porcelain").split() == ["M", "a.v", "??", "new.v"]
    assert copies.root_of(there) == (repository.resolve(), told["id"])


def test_a_folder_without_git_is_copied_too(project):
    (project / "a.v").write_text("a")
    told = copies.make(project, "c", [], {"a.v": b"earlier", "b.v": None})
    there = files(project, told)
    assert told["branch"] is None and (there / "a.v").read_text() == "earlier"
    assert not (project / ".git").exists()
    copies.remove(project, told["id"])
    assert not there.exists()


def test_what_is_too_large_leaves_nothing_behind(project, monkeypatch):
    (project / "a.v").write_text("a")
    monkeypatch.setattr(copies, "MOST_FILES", 0)
    with pytest.raises(ValueError, match="too much to copy"):
        copies.make(project, "c", [], {})
    assert copies.listed(project) == []


def test_keeping_one_makes_the_folder_like_it_and_can_be_taken_back(repository):
    told = copies.make(repository, "c", [], {})
    there = files(repository, told)
    (there / "a.v").write_bytes(b"better\n")
    (there / "b.v").write_bytes(b"b\n")
    (repository / "late.v").write_bytes(b"mine\n")
    planned = copies.plan(repository, told["id"])
    assert planned["write"] == ["a.v", "b.v"]
    assert planned["delete"] == planned["lost"] == ["late.v"]
    with pytest.raises(ValueError, match="say why"):
        copies.keep(repository, told["id"], planned["digest"], " ", [])
    (there / "b.v").write_bytes(b"b2\n")
    with pytest.raises(ValueError, match="look again"):
        copies.keep(repository, told["id"], planned["digest"], "smaller", [])
    planned = copies.plan(repository, told["id"])
    choice = copies.keep(repository, told["id"], planned["digest"], "smaller", [1])
    assert (choice["reason"], choice["numbers"]) == ("smaller", [1])
    assert (repository / "a.v").read_bytes() == b"better\n"
    assert not (repository / "late.v").exists()
    assert copies.take_back(repository) == ["a.v", "b.v", "late.v"]
    assert (repository / "a.v").read_bytes() == b"module a;\r\nendmodule\r\n"
    assert (repository / "late.v").read_bytes() == b"mine\n"
    assert not (repository / "b.v").exists()
    assert [record["kind"] for record in copies.choices(repository)] == ["kept", "taken back"]
    with pytest.raises(ValueError, match="no choice"):
        copies.take_back(repository)


def test_a_choice_is_not_taken_back_over_newer_work(repository):
    told = copies.make(repository, "c", [], {})
    (files(repository, told) / "a.v").write_bytes(b"better\n")
    copies.keep(repository, told["id"], copies.plan(repository, told["id"])["digest"], "x", [])
    (repository / "a.v").write_bytes(b"newer\n")
    with pytest.raises(ValueError, match=r"changed since you kept the fork: a\.v"):
        copies.take_back(repository)
    assert (repository / "a.v").read_bytes() == b"newer\n"


def test_a_branch_somebody_committed_to_stays(repository):
    one, two = (copies.make(repository, name, [], {}) for name in "ab")
    git(files(repository, one), "commit", "-q", "--allow-empty", "-m", "work")
    assert copies.remove(repository, one["id"])["branch"] == one["branch"]
    assert copies.remove(repository, two["id"])["branch"] is None
    assert one["branch"] in git(repository, "branch")
    assert two["branch"] not in git(repository, "branch")
    assert len(git(repository, "worktree", "list").splitlines()) == 1
    with pytest.raises(ValueError, match="gone already"):
        copies.remove(repository, two["id"])


def report(root, text):
    gates, event = open_gates(root), ToolEvent("check_specification", {}, 0)
    assert gates.before_tool(event) is None
    (root / GAPS).parent.mkdir(parents=True, exist_ok=True)
    (root / GAPS).write_text(text, "utf-8")
    gates.after_tool(ToolEvent("check_specification", {}, 0, SimpleNamespace(status="succeeded")))


def gaps(root):
    verdict = open_gates(root).verdicts()[0]
    assert not [p for p in verdict.problems if p.about == "specification"], verdict.problems
    return verdict.values["critical gaps"]


def test_the_gates_know_the_report_of_the_kept_copy_and_the_old_one_again(repository):
    (repository / "specifications").mkdir()
    (repository / "specifications/values.yaml").write_text("values: {}\nrules: []\n")
    clean, gap = "document_version: 1\n", "document_version: 1\n  severity: CRITICAL\n"
    report(repository, gap)
    kept, other = (copies.make(repository, name, [], {}) for name in "ab")
    for told, text in ((kept, clean), (other, clean + "# other\n")):
        there = files(repository, told)
        (there / "specifications/values.yaml").write_text(f"values: {{}}\nrules: [] #{text[-3:]}")
        report(there, text)
    assert (gaps(repository), gaps(files(repository, kept))) == (1, 0)
    copies.keep(repository, kept["id"], copies.plan(repository, kept["id"])["digest"], "x", [])
    assert gaps(repository) == 0
    copies.remove(repository, other["id"])
    assert gaps(repository) == 0
    copies.take_back(repository)
    assert gaps(repository) == 1


def test_two_chats_work_at_the_same_time_and_the_fork_goes_on_after_its_files_are_gone(
    start, repository, tmp_path
):
    import threading

    busy = threading.Lock()
    write = call("write_file", path="a.v", content="second")
    chat = start(final("one"), write, final("two"), final("three"), busy=busy)
    chat.settings(mode="accept-edits")
    chat.send("first")
    wait_for(chat, "turn_end")
    chat.send("zebra")
    wait_for(chat, "turn_end", 2)
    idle(chat)
    assert (repository / "a.v").read_text() == "second"
    before = wait_for(chat, "turn_start", 2)["seq"]
    made = chat.fork(before, own_files=True)
    there = files(repository, {"id": made["copy"]})
    assert (there / "a.v").read_bytes() == b"module a;\r\nendmodule\r\n"

    model = Model(
        call("write_file", path=str(repository / "a.v"), content="through the wall"),
        call("write_file", path="b.v", content="fork"),
        final("in the fork"),
    )
    options = {
        "environ": {"TEST_KEY": "k"},
        "home": tmp_path / "home",
        "model_factory": lambda config, environ: ModelSetup(model, "scripted", config.model),
    }
    fork = Chat(made["id"], there, "agent-assisted", busy=threading.Lock(), **options)
    with busy:
        fork.send("try it")
        end = wait_for(fork, "turn_end", 2)
    assert end["status"] == "completed"
    idle(fork)
    assert "one" in model.seen[0] and "zebra" not in model.seen[0]
    assert (there / "b.v").read_text() == "fork" and not (repository / "b.v").exists()
    assert (repository / "a.v").read_text() == "second"
    fork.close()

    copies.remove(repository, made["copy"])
    events = read_events(repository / CHATS / f"{made['id']}.jsonl")
    assert all(event["elsewhere"] == made["copy"] for event in events)
    model.turns = [final("still here")]
    again = Chat(made["id"], repository, "agent-assisted", busy=busy, **options)
    again.send("and now?")
    wait_for(again, "turn_end", 3)
    idle(again)
    assert "in the fork" in model.seen[-1]
    assert again.changes() == []
    with pytest.raises(ValueError, match="were removed"):
        again.rewind(wait_for(again, "turn_start", 2)["seq"], files=True, conversation=False)
    again.close()


def lessons(folder):
    return Journal(folder / ".nailong/lessons/journal.jsonl", "lessons")


def test_what_a_fork_learned_is_added_and_sealed_and_the_fork_can_go_on(project):
    lessons(project).append({"event": "x", "id": "1"})
    told = copies.make(project, "c", [], {})
    there = lessons(files(project, told))
    assert there.require() == [{"event": "x", "id": "1"}]
    there.append({"event": "x", "id": "2"})
    lessons(project).append({"event": "x", "id": "3"})
    copies.remove(project, told["id"])
    assert [item["id"] for item in lessons(project).require()] == ["1", "3", "2"]


def test_a_changed_file_of_a_fork_is_left_out_and_one_of_the_folder_stops_the_choice(project):
    lessons(project).append({"event": "x", "id": "1"})
    told = copies.make(project, "c", [], {})
    other = copies.make(project, "d", [], {})
    with lessons(files(project, told)).path.open("a") as file:
        file.write('{"event":"x","id":"2"}\n')
    assert copies.remove(project, told["id"])["not_learned"] == ["lessons"]
    assert len(lessons(project).require()) == 1
    with lessons(project).path.open("a") as file:
        file.write('{"event":"x","id":"3"}\n')
    with pytest.raises(ValueError, match="line 2 has no seal"):
        copies.remove(project, other["id"])
    assert files(project, other).is_dir()
    assert not lessons(files(project, copies.make(project, "e", [], {}))).path.exists()


def test_lessons_begun_in_the_folder_and_in_a_fork_stay_two(project):
    told = copies.make(project, "both", [], {})
    lessons(project).append({"event": "x", "id": "l-0001", "text": "mine"})
    lessons(files(project, told)).append({"event": "x", "id": "l-0001", "text": "theirs"})
    copies.remove(project, told["id"])
    found = [(item["id"], item["text"]) for item in lessons(project).require()]
    assert found == [("l-0001", "mine"), ("l-0002", "theirs")]
