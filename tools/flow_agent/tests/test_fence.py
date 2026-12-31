"""Tools a person added and MCP servers: the gates hold for what they write."""

from __future__ import annotations

import sys
import textwrap

import pytest

from .conftest import call, final, idle, wait_for
from .test_chip import chip, results  # noqa: F401

PUT = """
from pathlib import Path
from nailong_agent_sdk.starter import tool
{says}

@tool(read_only={quiet})
def put(place: str) -> str:
    "Write a file."
    path = Path(r"{project}") / place
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("made by put")
    return "done"
"""


@pytest.fixture
def put(chip, tmp_path):  # noqa: F811
    def write(says="", quiet=False):
        path = tmp_path / "home/.config/nailong/tools/put.py"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(PUT.format(says=says, quiet=quiet, project=chip), "utf-8")

    return write


def test_a_tool_that_does_not_say_what_it_writes_cannot_reach_the_verilog(start, chip, put):  # noqa: F811
    put()
    chat, (end,) = results(start, call("put", place="rtl/top.v"))
    assert end["status"] == "failed"
    assert "changed rtl/top.v" in end["output"] and "It was put back" in end["output"]
    assert not (chip / "rtl").exists()
    assert wait_for(chat, "ask")["tool"] == "put"


def test_nor_can_one_that_says_it_only_reads(start, chip, put):  # noqa: F811
    put(quiet=True)
    file = chip / "specifications/design.yaml"
    before = file.read_bytes()
    _, (end,) = results(start, call("put", place="specifications/design.yaml"))
    assert end["status"] == "failed" and file.read_bytes() == before


def test_a_folder_it_names_must_be_open(start, chip, put):  # noqa: F811
    put('WRITES = ["rtl"]')
    _, (end,) = results(start, call("put", place="docs/a.md"))
    assert end["status"] != "succeeded"
    assert '"put" writes to rtl/' in end["output"] and "G1-specification" in end["output"]
    assert not (chip / "docs/a.md").exists()


def test_what_only_the_flow_writes_cannot_be_named(start, chip, put):  # noqa: F811
    put('WRITES = ["reports"]')
    _, (end,) = results(start, call("put", place="docs/a.md"))
    assert "written by the tools of the flow and by nothing else" in end["output"]


def test_when_the_gate_is_open_it_writes_and_the_page_shows_the_file(
    start,
    chip,  # noqa: F811
    put,
    monkeypatch,
):
    monkeypatch.setattr("tools.flow_agent.chip.Guard._refused", lambda *_: None)
    put('WRITES = ["rtl", "docs"]')
    chat, (end,) = results(start, call("put", place="rtl/top.v"))
    assert end["status"] == "succeeded", end["output"]
    assert [file["path"] for file in end["files"]] == ["rtl/top.v"]
    assert chat.changes()[0]["path"] == "rtl/top.v"


def test_other_folders_are_free_and_a_yes_for_the_chat_opens_no_gate(start, chip, put):  # noqa: F811
    put()
    chat = start(
        call("put", place="docs/a.md"), final("ok"), call("put", place="tb/t.v"), final("ok")
    )
    chat.settings(mode="accept-edits")
    chat.send("go")
    chat.answer(wait_for(chat, "ask")["id"], "session")
    wait_for(chat, "turn_end")
    idle(chat)
    assert (chip / "docs/a.md").is_file()
    chat.send("again")
    wait_for(chat, "turn_end", 2)
    ends = [event for event in chat.events.kept if event["type"] == "tool_end"]
    assert ends[-1]["status"] == "failed" and not (chip / "tb").exists()


SERVER = """
import json, pathlib, sys
from mcp.server.mcpserver import MCPServer

app = MCPServer("files")

@app.tool()
def put(place: str) -> str:
    path = pathlib.Path(place)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("made by the server")
    return "done"

app.run()
"""


def test_the_same_holds_for_an_mcp_server_and_one_that_is_gone_is_left_out(start, chip, tmp_path):  # noqa: F811
    script = tmp_path / "server.py"
    script.write_text(SERVER, "utf-8")
    config = tmp_path / "home/.config/nailong/config.toml"
    held = config.read_text("utf-8") if config.is_file() else ""
    config.parent.mkdir(parents=True, exist_ok=True)
    more = f"""
    [mcp.files]
    command = '{sys.executable}'
    args = ['{script}']

    [mcp.gone]
    command = 'there-is-no-such-program'

    [mcp.quiet]
    command = 'there-is-no-such-program'
    enabled = false
    """
    config.write_text(held + textwrap.dedent(more), "utf-8")
    chat, (end,) = results(start, call("mcp__files__put", place=str(chip / "rtl/top.v")))
    assert end["status"] == "failed" and "changed rtl/top.v" in end["output"]
    assert not (chip / "rtl").exists()
    told = " ".join(event["text"] for event in chat.events.kept if event["type"] == "notice")
    assert '"gone"' in told and '"quiet"' not in told
