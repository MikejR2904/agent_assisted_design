"""The page of extensions: what a person adds waits for them, can be tried, and is recorded."""

from __future__ import annotations

import json
import sys

import pytest

from tools.flow_agent.versions import HELD, log_of

from .conftest import call, final, idle, wait_for
from .test_settings import keys, page  # noqa: F401

COUNT = """
from nailong_agent_sdk.starter import tool

WRITES = ["docs"]

@tool
def count_lines(path: str) -> int:
    "Count the lines of a file of the project."
    (PROJECT / "docs").mkdir(exist_ok=True)
    (PROJECT / "docs/seen.txt").write_text(path)
    (PROJECT / "rtl").mkdir(exist_ok=True)
    (PROJECT / "rtl/x.v").write_text("module x; endmodule")
    return len((PROJECT / path).read_text().splitlines())
"""


@pytest.fixture
def tool(page):  # noqa: F811
    def there():
        return page.get("extensions")["tools"][0]

    page.post("save-tool", place="here", name="count", code=COUNT)
    return there


def about(item, **more):
    return {**{key: item[key] for key in ("place", "name", "digest")}, **more}


def test_a_tool_is_read_without_running_it_and_waits(page, tool):  # noqa: F811
    held = tool()
    assert (held["state"], held["writes"], held["problem"]) == ("new", ["docs"], "")
    assert held["tools"] == [
        {
            "name": "count_lines",
            "about": "Count the lines of a file of the project.",
            "arguments": [{"name": "path", "type": "str"}],
        }
    ]


def test_one_for_every_folder_waits_too(page):  # noqa: F811
    page.post("save-tool", place="everywhere", name="count", code=COUNT)
    assert page.get("extensions")["tools"][0]["state"] == "off"


def test_a_try_changes_nothing_here_and_says_what_it_would_change(page, tool):  # noqa: F811
    (page.folder / "a.txt").write_text("one\ntwo\n")
    asked = about(tool(), tool="count_lines", arguments={"path": "a.txt"})
    found = page.post("try-tool", **asked)
    assert (found["status"], found["output"]) == ("succeeded", "2")
    assert [(item["path"], item["fits"]) for item in found["files"]] == [
        ("docs/seen.txt", True),
        ("rtl/x.v", False),
    ]
    assert not (page.folder / "docs").exists()
    asked["arguments"] = {}
    assert page.post("try-tool", **asked)["status"] == "failed"


def test_what_was_read_is_what_is_switched_on_and_a_change_switches_it_off(page, tool):  # noqa: F811
    held = tool()
    with pytest.raises(ValueError, match="changed since you read it"):
        page.post("switch-tool", **about({**held, "digest": "0"}, on=True))
    page.post("switch-tool", **about(held, on=True))
    assert tool()["state"] == "on"
    file = page.folder / ".nailong/tools/count.py"
    file.write_text(COUNT + "\n", "utf-8")
    assert tool()["state"] == "changed"
    (line,) = log_of(page.folder).read()
    assert (line["kind"], line["what"], line["name"]) == ("on", "tool", "count")
    assert (page.folder / HELD / f"{line['digest']}.py").read_text("utf-8") == COUNT
    page.post("remove-tool", **about(tool()))
    assert page.get("extensions")["tools"] == [] and not file.exists()


def test_a_tool_that_does_not_load_or_names_a_folder_of_the_flow_stays_off(page, tool):  # noqa: F811
    broken = "import no_such_module\n" + COUNT
    page.post("save-tool", **about(tool(), code=broken))
    with pytest.raises(ValueError, match="No module named 'no_such_module'"):
        page.post("switch-tool", **about(tool(), on=True))
    (page.folder / "specifications").mkdir()
    page.post("save-tool", **about(tool(), code=COUNT.replace('"docs"', '"reports"')))
    with pytest.raises(ValueError, match="written by the tools of the flow"):
        page.post("switch-tool", **about(tool(), on=True))
    assert tool()["state"] == "new"


@pytest.mark.parametrize("name", ["../x", "a b", "_x", "", "C:x"])
def test_a_name_cannot_lead_elsewhere(page, name):  # noqa: F811
    with pytest.raises(ValueError, match="a tool is named"):
        page.post("save-tool", place="here", name=name, code=COUNT)


def test_a_hook_can_be_tried_switched_and_removed(page):  # noqa: F811
    command = f'"{sys.executable}" -c "print(5); raise SystemExit(3)"'
    hook = {"event": "pre_tool", "tool": "write_*", "command": command, "on_failure": "block"}
    found = page.post("try-hook", **hook, **{"for": "write_file"})
    assert found["blocks"] and "5" in found["output"]
    assert not page.post("try-hook", **{**hook, "on_failure": "warn"})["blocks"]
    assert not page.post("try-hook", **hook, **{"for": "read_file"})["ran"]
    page.post("save-hook", **hook)
    (held,) = page.get("extensions")["hooks"]
    assert held == {"number": 0, **hook, "enabled": True}
    page.post("save-hook", **{**held, "enabled": False})
    assert page.get("extensions")["hooks"][0]["enabled"] is False
    with pytest.raises(ValueError, match="changed since you opened"):
        page.post("remove-hook", number=0, command="other")
    page.post("remove-hook", number=0, command=command)
    assert page.get("extensions")["hooks"] == []
    assert [line["kind"] for line in log_of(page.folder).read()] == ["on", "off", "off"]


SERVER = """
from mcp.server.mcpserver import MCPServer

app = MCPServer("s")

@app.tool()
def one() -> str:
    "The first."
    return "1"

@app.tool()
def two() -> str:
    "The second."
    return "2"

app.run()
"""


def test_a_server_waits_is_asked_for_its_tools_and_limited(page, tmp_path):  # noqa: F811
    script = tmp_path / "server.py"
    script.write_text(SERVER, "utf-8")
    page.post("add-server", name="mine", line=f'"{sys.executable}" "{script}"')
    (held,) = page.get("extensions")["servers"]
    assert not held["on"] and held["writes"] is None
    assert [item["name"] for item in page.post("try-server", name="mine")["tools"]] == [
        "one",
        "two",
    ]
    page.post("change-server", name="mine", allow_tools=["one"], writes=["docs"], on=True)
    (held,) = page.get("extensions")["servers"]
    assert (held["on"], held["allow_tools"], held["writes"]) == (True, ["one"], ["docs"])
    page.post("add-server", name="gone", line="there-is-no-such-program")
    with pytest.raises(ValueError, match="did not connect"):
        page.post("try-server", name="gone")
    page.post("remove-server", name="mine")
    assert [item["name"] for item in page.get("extensions")["servers"]] == ["gone"]


def test_the_log_holds_no_key_of_a_server(page):  # noqa: F811
    file = page.home / ".config/nailong/mcp.json"
    spec = {"url": "https://u:pw@x.example/mcp?key=secret", "headers": {"Authorization": "secret"}}
    file.write_text(json.dumps({"mcpServers": {"far": spec}}), "utf-8")
    page.post("change-server", name="far", on=True)
    text = log_of(page.folder).path.read_text("utf-8")
    assert "https://x.example/mcp" in text and "Authorization" in text
    assert "secret" not in text and "pw" not in text


def test_a_skill_is_added_and_switched_off(page):  # noqa: F811
    page.post("add-skill", name="my-way", about='When "asked": do it', text="1. Look.")

    def held():
        return {item["name"]: item for item in page.get("extensions")["skills"]}

    assert held()["my-way"]["on"] and held()["my-way"]["about"] == "When 'asked': do it"
    page.post("switch-skill", name="my-way", on=False)
    assert not held()["my-way"]["on"] and held()["code-review"]["on"]
    page.post("switch-skill", name="my-way", on=True)
    assert "skills_off" not in page.file.read_text("utf-8")


def test_the_pages_that_come_with_it_are_added(page):  # noqa: F811
    (pack,) = page.get("extensions")["packs"]
    assert (pack["name"], pack["there"]) == ("ic-design", 0)
    page.post("add-pack", name="ic-design")
    (pack,) = page.get("extensions")["packs"]
    assert pack["there"] == pack["pages"] > 50


def test_a_chat_notes_the_versions_it_starts_with(start, project, tmp_path):
    from nailong_cli.custom_tools import trust

    from tools.flow_agent.evidence import evidence

    file = tmp_path / "home/.config/nailong/tools/count.py"
    file.parent.mkdir(parents=True)
    file.write_text(COUNT, "utf-8")
    trust(tmp_path / "home", file)
    (project / "a.txt").write_text("one")
    chat = start(call("count_lines", path="a.txt"), final("one"))
    chat.send("count")
    chat.answer(wait_for(chat, "ask")["id"], "once")
    wait_for(chat, "turn_end")
    idle(chat)
    (line,) = log_of(project).read()
    assert (line["kind"], line["chat"], line["with"][0]["name"]) == (
        "in use",
        "chat",
        "count_lines",
    )
    (shown,) = evidence(project, "chat")["folder"]["logs"]
    assert (shown["id"], shown["records"], shown["problems"]) == ("extensions", 1, [])


def test_the_agent_can_write_a_tool_but_not_switch_it_on(start, project, tmp_path):
    from tools.flow_agent.extensions import Extensions
    from tools.flow_agent.settings import Settings

    better = COUNT + "\n# better\n"
    asked = [call("propose_tool", name="count", code=code) for code in (COUNT, better, "x = 1")]
    chat = start(*asked, final("ok"), asked[0], final("ok"))
    chat.settings(mode="accept-edits")
    chat.send("write a tool")
    wait_for(chat, "turn_end")
    idle(chat)
    ends = [event for event in chat.events.kept if event["type"] == "tool_end"]
    assert [end["status"] for end in ends] == ["succeeded", "succeeded", "failed"]
    assert "there is no tool in it" in ends[2]["output"]
    added = Extensions(project, Settings(tmp_path / "home", {}))
    (held,) = added.tools()
    assert (held["state"], held["code"]) == ("new", better)
    added.switch_tool(about(held, on=True))
    chat.send("again")
    wait_for(chat, "turn_end", 2)
    ends = [event for event in chat.events.kept if event["type"] == "tool_end"]
    assert "the person decided on a tool count already" in ends[3]["output"]


def test_only_known_changes_reach_it(page):  # noqa: F811
    with pytest.raises(LookupError):
        page.post("shown")
