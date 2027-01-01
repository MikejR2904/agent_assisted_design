"""The settings page: services and keys, helpers, memory, learning, usage and git."""

from __future__ import annotations

import tomllib

import pytest

from tools.flow_agent.server import Chats, answer
from tools.flow_gates.tests.test_flow_gates import Bench
from tools.flow_lessons.lessons import Lessons

from .conftest import Model, final, idle, wait_for

OLD_WAY = """\
# written by nailong --setup
provider = "openai-compatible"
base_url = "openrouter"
model = "small/one"
api_key_env = "ROUTER_KEY"
"""


@pytest.fixture
def keys(monkeypatch):
    """A credential store that is only in memory."""

    held: dict[str, str] = {}
    monkeypatch.setattr("nailong_cli.credentials.lookup", held.get)
    monkeypatch.setattr("nailong_cli.credentials.store", held.__setitem__)
    monkeypatch.setattr(
        "nailong_cli.credentials.forget", lambda name: held.pop(name, None) is not None
    )
    monkeypatch.setattr("nailong_cli.credentials.backend_name", lambda: "in memory")
    return held


@pytest.fixture
def page(tmp_path, keys, monkeypatch):
    from nailong_agent_sdk.starter import ModelSetup

    monkeypatch.setenv("NAILONG_ANCHOR_HOME", str(tmp_path / "anchor"))
    project, home = tmp_path / "folder", tmp_path / "home"
    project.mkdir()
    file = home / ".config/nailong/config.toml"
    file.parent.mkdir(parents=True)
    file.write_text(OLD_WAY, encoding="utf-8")
    model = Model()
    asked = []

    def factory(config, environ):
        asked.append(config.model_ref)
        return ModelSetup(model, "scripted", config.model)

    chats = Chats(home=home, environ={}, model_factory=factory)

    class Page:
        def get(self, part, **given):
            return answer(chats, "GET", ["settings", part], {"project": str(project), **given})

        def post(self, part, **given):
            return answer(chats, "POST", ["settings", part], {"project": str(project), **given})

    page = Page()
    page.file, page.folder, page.home, page.chats = file, project, home, chats
    page.model, page.asked = model, asked
    yield page
    chats.close()


def test_a_settings_file_without_services_is_shown_as_one_service(page, keys):
    shown = page.get("models")
    assert (shown["service"], shown["model"]) == ("openrouter", "small/one")
    assert [item["key"] for item in shown["services"]] == ["missing"]
    assert page.file.read_text(encoding="utf-8") == OLD_WAY
    page.post("service", name="lab", base_url="http://localhost:8000/v1")
    data = tomllib.loads(page.file.read_text(encoding="utf-8"))
    assert data["service"] == "openrouter" and "base_url" not in data
    assert set(data["services"]) == {"openrouter", "lab"}
    assert page.file.read_text(encoding="utf-8").startswith("# written by")


def test_a_key_is_saved_and_never_shown(page, keys):
    page.post("key", name="openrouter", key="  sk-secret  ")
    assert keys == {"ROUTER_KEY": "sk-secret"}
    shown = page.get("models")
    assert shown["services"][0]["key"] == "saved" and "sk-secret" not in repr(shown)
    assert "sk-secret" not in page.file.read_text(encoding="utf-8")
    page.post("forget-key", name="openrouter")
    assert keys == {}


def test_models_are_chosen_with_their_service(page):
    page.post("service", name="lab", base_url="http://localhost:8000/v1")
    price = {"input_per_million": 1.0, "cached_input_per_million": 1.0, "output_per_million": 2.0}
    page.post("use", model="lab:qwen:7b", small_model="openrouter:tiny", prices={"qwen:7b": price})
    shown = page.get("models")
    assert (shown["service"], shown["model"]) == ("lab", "qwen:7b")
    assert shown["here"]["model"] == "lab:qwen:7b" and shown["prices"] == {"qwen:7b": price}
    with pytest.raises(ValueError, match="in use"):
        page.post("remove-service", name="openrouter")
    page.post("use", small_model="")
    page.post("remove-service", name="openrouter")
    assert [item["name"] for item in page.get("models")["services"]] == ["lab"]


def test_what_nailong_refuses_is_not_kept(page):
    before = page.file.read_bytes()
    with pytest.raises(ValueError):
        page.post("work", values={"max_steps": -3})
    with pytest.raises(ValueError, match="not encrypted"):
        page.post("service", name="far", base_url="http://far.example/v1")
    with pytest.raises(ValueError, match="password"):
        page.post("service", name="far", base_url="https://me:pw@far.example/v1")
    assert page.file.read_bytes() == before


def test_git_can_be_kept_from_the_agent(page):
    assert page.get("git")["git"] == {"commit": "ask", "push": "ask"}
    page.post("git", name="push", allowed="never")
    assert page.get("git")["git"] == {"commit": "ask", "push": "never"}
    page.post("git", name="push", allowed="ask")
    assert "rules" not in tomllib.loads(page.file.read_text(encoding="utf-8"))


def test_a_helper_is_written_once_and_used_everywhere(page):
    helper = {
        "name": "reviewer",
        "description": "Reviews: every change",
        "instructions": "Read it.",
        "tools": "read-only",
    }
    page.post("agent", place="here", **helper)
    with pytest.raises(ValueError, match="already"):
        page.post("agent", place="here", **helper)
    page.post("agent", place="everywhere", model="lab:big", steps=9, **helper)
    found = {item["place"]: item for item in page.get("agents")["helpers"]}
    assert found["here"]["counts"] and not found["everywhere"]["counts"]
    assert (found["everywhere"]["model"], found["everywhere"]["steps"]) == ("lab:big", 9)
    assert found["here"]["description"] == "Reviews: every change"
    page.post("remove-agent", place="here", name="reviewer")
    assert [item["counts"] for item in page.get("agents")["helpers"]] == [True]


def test_changing_a_helper_keeps_what_the_page_does_not_show(page):
    folder = page.folder / ".nailong/agents"
    folder.mkdir(parents=True)
    path = folder / "x.md"
    path.write_text("---\nname: x\ndescription: d\ntemperature: 0.2\n---\nold\n", encoding="utf-8")
    page.post(
        "agent", place="here", new=False, name="x", description="e", instructions="i", tools="all"
    )
    text = path.read_text(encoding="utf-8")
    assert "temperature" in text and text.endswith("i\n") and "old" not in text


def test_rules_are_pinned_and_removed_by_a_person(page):
    page.post("pin", text="Always use non-blocking assignments", scope="project")
    [pin] = page.get("memory")["pins"]
    assert pin["scope"] == "project"
    page.post("unpin", id=pin["id"])
    assert page.get("memory")["pins"] == []
    assert page.get("learning")["lessons"] == []


def test_a_chat_takes_new_settings_before_its_next_message(page):
    page.post("service", name="lab", base_url="http://localhost:8000/v1")
    page.model.turns = [final("one"), final("two"), final("three")]
    where = ("one", str(page.folder), "agent-assisted")
    first = page.chats.open(*where)
    first.send("hello")
    wait_for(first, "turn_end")
    idle(first)
    page.post("use", model="lab:new")
    second = page.chats.open(*where)
    assert second is not first and second.about()["model"] == "lab:new"
    second.settings(model="openrouter:mine")
    page.post("work", values={"max_steps": 30})
    third = page.chats.open(*where)
    assert third.about()["model"] == "openrouter:mine"
    third.send("again")
    wait_for(third, "turn_end", times=2)
    idle(third)
    counted = page.get("usage")
    assert counted["chats"] == 1 and counted["total"]["turns"] == 2
    assert counted["total"]["unpriced"] == 2 and counted["total"]["usd"] == "0"
    assert {item["name"] for item in counted["models"]} == {
        "openrouter:small/one",
        "openrouter:mine",
    }


def test_a_small_task_uses_the_small_model_and_is_counted(page):
    page.post("use", small_model="openrouter:tiny")
    page.model.turns = [{"type": "final", "output": {"text": "Add the adder"}}]
    given = {"project": str(page.folder), "instructions": "Say it.", "text": "diff", "kind": "git"}
    assert answer(page.chats, "POST", ["small"], given) == {"text": "Add the adder"}
    assert page.asked[-1] == "openrouter:tiny"
    total = page.get("usage")["total"]
    assert (total["small"], total["unpriced"], total["turns"]) == (1, 1, 0)


def test_a_lesson_of_the_chip_flow_is_decided_by_a_named_person(page):
    bench = Bench(page.folder).up_to(1)
    for number in range(2):
        good = bench.reports["run_lint"]
        bench.reports["run_lint"] = "errors: 3\nlint finished"
        bench.call("run_lint")
        bench.reports["run_lint"] = good
        bench.call("write_rtl", text=f"repair {number}\n")
        bench.call("run_lint")
    text = {"cause": "c", "signs": "s", "do": "d", "limits": "l"}
    Lessons(bench.gates).propose("designer", ["lint-1", "lint-2"], **text)
    shown = page.get("learning")
    assert "decisions.yaml" in shown["unread"] and len(shown["errors"]) == 2
    [lesson] = shown["lessons"]
    given = {"id": "L-001", "from": "chip", "accept": True, "digest": lesson["digest"]}
    with pytest.raises(ValueError, match="name of a person"):
        page.post("lesson", **given)
    page.post("lesson", by="Ada", **given)
    assert page.get("learning")["lessons"][0]["status"] == "accepted"
    assert {item["of"] for item in page.get("usage")["chip"]} >= {"flow__gates_open__count"}


def test_a_file_changed_by_something_else_is_shown_and_a_person_can_accept_it(page):
    path = page.folder / ".nailong/lessons/journal.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"event":"x","id":"l-1"}\n', encoding="utf-8")
    [changed] = page.get("learning")["changed"]
    assert changed["file"] == ".nailong/lessons/journal.jsonl" and "no" in changed["why"]
    with pytest.raises(ValueError, match="is not a file of what was learned"):
        page.post("accept-changed", file="cpu.md")
    page.post("accept-changed", file=changed["file"])
    assert page.get("learning")["changed"] == []
