from __future__ import annotations

import threading
import time

import pytest
from nailong_agent_sdk.agent.model import _AGENT_TURN_ADAPTER
from nailong_agent_sdk.starter import ModelSetup

from tools.flow_agent.chat import Chat

CONFIG = 'provider = "anthropic"\nmodel = "test-model"\napi_key_env = "TEST_KEY"\n'


def final(answer):
    return {"type": "final", "output": {"status": "complete", "answer": answer}}


def call(tool_name, **arguments):
    about = {"id": f"c-{tool_name}", "name": tool_name, "arguments": arguments}
    return {"type": "tool-call", "call": about}


class Model:
    """Says what the test wrote down, in order. An Event in the list is waited for first."""

    def __init__(self, *turns):
        self.turns = list(turns)
        self.seen = []

    async def next_turn(self, context):
        import asyncio

        self.seen.append(repr(context))
        while isinstance(self.turns[0], threading.Event):
            await asyncio.to_thread(self.turns.pop(0).wait, 20)
        return _AGENT_TURN_ADAPTER.validate_python(self.turns.pop(0))


@pytest.fixture
def project(tmp_path):
    path = tmp_path / "project"
    (path / ".nailong").mkdir(parents=True)
    (path / ".nailong/config.toml").write_text(CONFIG, encoding="utf-8")
    return path


@pytest.fixture
def start(project, tmp_path, monkeypatch):
    monkeypatch.setenv("NAILONG_ANCHOR_HOME", str(tmp_path / "anchor"))
    (tmp_path / "home").mkdir()
    chats = []

    def begin(*turns, name="chat", condition="agent-assisted", busy=None):
        model = Model(*turns)
        chat = Chat(
            name,
            project,
            condition,
            busy=busy or threading.Lock(),
            environ={"TEST_KEY": "k"},
            home=tmp_path / "home",
            model_factory=lambda config, environ: ModelSetup(model, "scripted", config.model),
        )
        chat.model = model
        chats.append(chat)
        chat.wait_until_ready()
        return chat

    yield begin
    for chat in chats:
        chat.close()


def wait_for(chat, kind, times=1, seconds=30):
    """The event of this kind that comes as number ``times``."""

    until = time.monotonic() + seconds
    while time.monotonic() < until:
        found = [event for event in chat.events.kept if event["type"] == kind]
        if len(found) >= times:
            return found[times - 1]
        time.sleep(0.02)
    raise AssertionError(f"no {kind} number {times}: {[e['type'] for e in chat.events.kept]}")


def idle(chat, seconds=30):
    until = time.monotonic() + seconds
    while chat.busy:
        assert time.monotonic() < until, "the chat is still busy"
        time.sleep(0.02)


def kinds(chat):
    return [event["type"] for event in chat.events.kept]
