"""The same over HTTP, as the backend uses it."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from urllib.parse import quote

import pytest
from nailong_agent_sdk.starter import ModelSetup

from tools.flow_agent.events import Events
from tools.flow_agent.server import Chats, find_files, make_server

from .conftest import Model, call, final

TOKEN = "t" * 32


@pytest.fixture
def site(project, tmp_path, monkeypatch):
    monkeypatch.setenv("NAILONG_ANCHOR_HOME", str(tmp_path / "anchor"))
    (tmp_path / "home").mkdir()
    model = Model(call("write_file", path="x.txt", content="hi"), final("done"))
    chats = Chats(
        environ={"TEST_KEY": "k"},
        home=tmp_path / "home",
        model_factory=lambda config, environ: ModelSetup(model, "scripted", config.model),
    )
    server = make_server(chats, TOKEN)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    chats.close()
    server.shutdown()
    server.server_close()


def ask(site, method, path, body=None, token=TOKEN):
    request = urllib.request.Request(
        site + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {token}"},
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, json.load(error)


def test_a_chat_from_the_first_message_to_the_file(site, project):
    about = {"id": "one", "project": str(project), "condition": "agent-assisted"}
    status, chat = ask(site, "POST", "/chats", about)
    assert status == 200 and chat["mode"] == "default"
    request = urllib.request.Request(
        f"{site}/chats/one/events", headers={"Authorization": f"Bearer {TOKEN}"}
    )
    seen = []
    with urllib.request.urlopen(request, timeout=60) as stream:
        assert ask(site, "POST", "/chats/one/send", {"text": "write it"})[0] == 200
        for raw in stream:
            if not raw.startswith(b"data: "):
                continue
            event = json.loads(raw[6:])
            seen.append(event["type"])
            if event["type"] == "ask":
                yes = {"id": event["id"], "choice": "once"}
                assert ask(site, "POST", "/chats/one/answer", yes)[0] == 200
            if event["type"] == "turn_end":
                break
    assert (project / "x.txt").read_text() == "hi"
    assert "tool_start" in seen and "tool_end" in seen
    saved = ask(site, "GET", f"/saved?project={urllib.request.quote(str(project))}")[1]
    assert [item["title"] for item in saved["chats"]] == ["write it"]
    assert ask(site, "DELETE", "/chats/one")[0] == 200
    assert ask(site, "GET", "/chats/one")[0] == 404


def test_it_wants_its_token_and_names_what_is_wrong(site, project):
    assert ask(site, "GET", "/health", token="x" * 32)[0] == 401
    status, found = ask(site, "POST", "/chats", {"id": "a", "project": str(project / "no")})
    assert status == 400 and "condition" in found["error"]
    status, found = ask(site, "POST", "/chats/a/send", {"text": "hi"})
    assert status == 404 and "not open" in found["error"]
    with pytest.raises(ValueError, match="32 characters"):
        make_server(Chats(), "short")


def test_a_page_that_comes_back_gets_what_it_missed(tmp_path):
    events = Events(tmp_path / "chat.jsonl")
    events.keep("user", text="a")
    events.keep("user", text="b")
    events.pass_on("text_piece", text="half an ")
    following = events.follow(1)
    assert next(following)["text"] == "b"
    assert next(following) == {"type": "text_so_far", "text": "half an "}
    events.pass_on("text_piece", text="answer")
    assert next(following)["text"] == "answer"
    with (tmp_path / "chat.jsonl").open("a") as file:
        file.write('{"seq": 3, "ty')
    assert len(Events(tmp_path / "chat.jsonl").kept) == 2


def test_files_are_found_by_a_few_letters(tmp_path):
    for name in ("rtl/tensor_pe.v", "rtl/top.v", "node_modules/top.js", "docs/tops.md"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text("")
    assert find_files(tmp_path, "top")[:2] == ["rtl/top.v", "docs/tops.md"]
    assert find_files(tmp_path, "tpe") == ["rtl/tensor_pe.v"]


def test_the_page_sees_which_chats_wait_and_where_the_gates_stand(site, project):
    assert ask(site, "GET", "/chats") == (200, {"chats": []})
    (project / "specifications").mkdir()
    about = {"id": "a", "project": str(project), "condition": "agent-assisted"}
    assert ask(site, "POST", "/chats", about)[0] == 200
    now = {"id": "a", "busy": False, "waiting": 0, "problem": ""}
    assert ask(site, "GET", "/chats") == (200, {"chats": [now]})
    asked = f"/gates?project={quote(str(project))}"
    shown = ask(site, "GET", asked)[1]
    assert shown["in_force"] and len(shown["gates"]) == 6 and not shown["gates"][0]["open"]
    given = {"project": str(project), "gate": "G1-specification", "role": "architect"}
    status, answer = ask(site, "POST", "/gates/decide", given)
    assert status == 400 and "passphrase" in answer["error"]


def test_a_chat_can_move_to_another_folder_until_something_was_said(site, project, tmp_path):
    other = tmp_path / "other"
    (other / ".nailong").mkdir(parents=True)
    config = (project / ".nailong/config.toml").read_text("utf-8")
    (other / ".nailong/config.toml").write_text(config, "utf-8")
    about = {"id": "a", "project": str(project), "condition": "agent-assisted"}
    ask(site, "POST", "/chats", about)
    status, moved = ask(site, "POST", "/chats", about | {"project": str(other)})
    assert (status, moved["project"]) == (200, str(other.resolve()))
    assert not (project / ".nailong/chats/a.jsonl").exists()
    ask(site, "POST", "/chats/a/send", {"text": "hello"})
    status, refused = ask(site, "POST", "/chats", about)
    assert status == 400 and "belongs to" in refused["error"]
