"""Turns what the agent does into events a page can draw: text, steps with their diff, results."""

from __future__ import annotations

import difflib
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from nailong_agent_sdk.agent.model import ModelReasoningDelta, ModelStreamEvent, ModelTextDelta
from nailong_agent_sdk.foundations.hashing import canonical_hash, sha256_hex
from nailong_agent_sdk.starter import Answer, ToolEvent
from nailong_cli.apply_patch import patch_paths
from nailong_cli.approvals import COMMAND_TOOLS
from nailong_cli.closing import REPORT
from nailong_cli.render import AnswerStreamer, Rationale, output_text

LONGEST_OUTPUT = 20_000
LONGEST_ARGUMENT = 100_000
LONGEST_DIFF_LINES = 1_500
WHY = 600
_ANSWER = re.compile(r'\{\s*"type"\s*:\s*"final"')
_UNDER = {
    "write_specification": "specifications",
    "change_specification": "specifications",
    "write_model": "model",
    "change_model": "model",
}
# These write files their arguments do not name.
WATCHED = COMMAND_TOOLS | {
    "check_specification",
    "run_model",
    "run_lint",
    "run_elaboration",
    "run_simulation",
    "run_fault_check",
    "run_formal",
    "run_synthesis",
    "run_equivalence",
}
_EDITS = {"write_file", "edit_file", "notebook_edit"}


def touched(event: ToolEvent) -> list[str]:
    """The files of the project a call would change, as far as its arguments say."""

    path = str(event.arguments.get("path", ""))
    if event.tool == "apply_patch":
        return patch_paths(str(event.arguments.get("patch", "")))
    if event.tool in _UNDER:
        return [f"{_UNDER[event.tool]}/{path}"]
    return [path] if event.tool in _EDITS and path else []


def difference(path: str, old: str | None, new: str | None) -> dict[str, Any]:
    """A unified diff with the counts of added and removed lines."""

    lines = list(
        difflib.unified_diff(
            (old or "").splitlines(),
            (new or "").splitlines(),
            "/dev/null" if old is None else f"a/{path}",
            "/dev/null" if new is None else f"b/{path}",
            lineterm="",
        )
    )
    body = lines[2:]
    return {
        "path": path,
        "how": "created" if old is None else "deleted" if new is None else "changed",
        "added": sum(line.startswith("+") for line in body),
        "removed": sum(line.startswith("-") for line in body),
        "diff": "\n".join(body[:LONGEST_DIFF_LINES]),
        "left_out": max(0, len(body) - LONGEST_DIFF_LINES),
    }


def text_of(path: Path) -> str | None:
    if not path.is_file():
        return None
    return path.read_bytes().decode("utf-8", errors="replace")


class Timeline:
    """Takes the place of the terminal output of nailong."""

    def __init__(
        self,
        project: Path,
        keep: Callable[..., dict[str, Any]],
        pass_on: Callable[..., None],
        about_turn: Callable[[], dict[str, Any]],
        todos: Callable[[], list[dict[str, str]]],
    ) -> None:
        self._project = project
        self._keep = keep
        self._pass_on = pass_on
        self._about_turn = about_turn
        self._todos = todos
        self._open: dict[str, list[dict[str, Any]]] = {}
        self._numbers: dict[str, int] = {}
        # The files whose origin matters, looked at around the tools in WATCHED.
        self.watch: Callable[[], list[str]] = list
        self.is_added: Callable[[str], bool] = lambda name: False
        self._calls = 0
        self._thought = ""
        self._raw = ""
        self._shown = ""
        self._last_text = ""
        self._streamer = AnswerStreamer()
        self._started = 0.0
        self.running = False
        self.show_reasoning = True
        self.rationale: Rationale | None = None

    # What nailong calls.

    def announce(self, session_id: str) -> None:
        return None

    def expand(self, number: int | None = None) -> str:
        return "Open a step in the chat to see all of its output."

    def start_turn(self) -> None:
        self.end_turn("interrupted")
        self.running = True
        self._started = time.monotonic()
        self._calls = 0
        self._last_text = ""
        self._next_text()
        self._keep("turn_start", **self._about_turn())

    def on_stream(self, event: ModelStreamEvent) -> None:
        if isinstance(event, ModelReasoningDelta):
            self._thought = (self._thought + event.text)[-WHY:]
            if self.show_reasoning:
                self._pass_on("thinking_piece", text=event.text)
        elif isinstance(event, ModelTextDelta):
            self._raw += event.text
            piece = self._streamer.feed(event.text)
            if not self._raw.lstrip().startswith(("{", "```")):
                said = _before_the_answer(self._raw)
                piece = said[len(self._shown) :]
                self._shown = said[: len(self._shown)]
            if piece:
                self._shown += piece
                self._pass_on("text_piece", text=piece)

    def command_output(self, text: str) -> None:
        self._pass_on("output_piece", text=text)

    def before_tool(self, event: ToolEvent) -> None:
        self._finish_text()
        self._calls += 1
        self.rationale = Rationale(event.tool, " ".join(self._thought.split()), self._calls)
        self._thought = ""
        started = self._keep(
            "tool_start",
            tool=event.tool,
            arguments={key: _shorter(value) for key, value in event.arguments.items()},
            run=event.run_id,
            step=event.call_id,
        )
        self._open.setdefault(_key(event), []).append(
            {
                "call": started["seq"],
                "since": time.monotonic(),
                "before": {path: text_of(self._project / path) for path in self._seen_by(event)},
            }
        )
        self._numbers[_key(event)] = started["seq"]

    def number_of(self, event: ToolEvent) -> int | None:
        """The number of the step that made this call."""

        return self._numbers.get(_key(event))

    def _seen_by(self, event: ToolEvent) -> list[str]:
        looks = event.tool in WATCHED or self.is_added(event.tool)
        watched = self.watch() if looks else []
        return list(dict.fromkeys([*touched(event), *watched]))

    def after_tool(self, event: ToolEvent) -> None:
        waiting = self._open.get(_key(event))
        if not waiting or event.result is None:
            return
        call = waiting.pop(0)
        text = output_text(event.tool, event.result)
        paths = dict.fromkeys([*call["before"], *self._seen_by(event)])
        files = [
            {**difference(path, before, now), "now": _digest(self._project / path)}
            for path in paths
            if (now := text_of(self._project / path)) != (before := call["before"].get(path))
        ]
        self._keep(
            "tool_end",
            call=call["call"],
            status=str(event.result.status),
            output=text[:LONGEST_OUTPUT],
            left_out=max(0, len(text) - LONGEST_OUTPUT),
            files=files,
            seconds=round(time.monotonic() - call["since"], 1),
        )
        if event.tool == "todo_write":
            self._keep("todos", items=self._todos())

    def finish_turn(self, answer: Answer) -> None:
        if answer.ok:
            if self._shown and self._raw.lstrip().startswith(("{", "```")):
                self._next_text()
            self._finish_text()
            if answer.text and answer.text.strip() != self._last_text.strip():
                self._keep("text", text=answer.text)
        elif REPORT in (answer.reason or ""):
            self._finish_text()
            self._keep("notice", text=answer.reason, level="info")
        failure = getattr(answer.result, "failure", None)
        self.end_turn(
            str(answer.status),
            run=answer.result.task_id,
            reason=answer.reason,
            code=getattr(failure, "code", None),
            steps=answer.steps,
            cost=answer.cost,
        )

    # What the chat calls.

    def end_turn(self, status: str, **about: Any) -> None:
        """Close the turn that is open, and every step in it that never got a result."""

        if not self.running:
            return
        self._finish_text()
        for waiting in self._open.values():
            for call in waiting:
                self._keep("tool_end", call=call["call"], status="not run", output="", files=[])
        self._open = {}
        self.running = False
        seconds = round(time.monotonic() - self._started, 1)
        self._keep("turn_end", status=status, seconds=seconds, **about)

    def _finish_text(self) -> None:
        if self._shown.strip():
            self._last_text = self._shown
            self._keep("text", text=self._shown.strip())
        self._next_text()

    def _next_text(self) -> None:
        self._raw = self._shown = ""
        self._streamer = AnswerStreamer()


def _key(event: ToolEvent) -> str:
    return canonical_hash({"tool": event.tool, "arguments": event.arguments})


def _digest(path: Path) -> str | None:
    """What a file holds after a step, to find the step again that wrote it."""

    return sha256_hex(path.read_bytes()) if path.is_file() else None


def _shorter(value: Any) -> Any:
    if isinstance(value, str) and len(value) > LONGEST_ARGUMENT:
        return value[:LONGEST_ARGUMENT] + f"\n… {len(value) - LONGEST_ARGUMENT} more characters"
    return value


def _before_the_answer(text: str) -> str:
    """What was said before the answer in its JSON form, which is shown on its own."""

    return _ANSWER.split(text, maxsplit=1)[0].rstrip() if _ANSWER.search(text) else text
