"""What happened in a chat, in order: kept in a file, and passed on to whoever is watching.

A kept event has a number, so a page that lost the connection asks for what came after the last one
it saw. Pieces of text, the model's thinking and the output of a running command are only passed
on. The whole text is kept when it is complete, and thinking is never kept.
"""

from __future__ import annotations

import json
import queue
import threading
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

HEARTBEAT_SECONDS = 15.0


class Events:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._watching: list[queue.Queue[dict[str, Any] | None]] = []
        self._text = ""
        self.kept: list[dict[str, Any]] = read_events(path)

    def keep(self, kind: str, **about: Any) -> dict[str, Any]:
        with self._lock:
            event = {
                "seq": self.kept[-1]["seq"] + 1 if self.kept else 1,
                "type": kind,
                "at": datetime.now(UTC).isoformat(timespec="milliseconds"),
                **about,
            }
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8", newline="\n") as file:
                file.write(json.dumps(event, default=str, ensure_ascii=False) + "\n")
            self.kept.append(event)
            if kind in {"text", "turn_end"}:
                self._text = ""
            self._pass_on(event)
        return event

    def pass_on(self, kind: str, **about: Any) -> None:
        with self._lock:
            if kind == "text_piece":
                self._text += about["text"]
            self._pass_on({"type": kind, **about})

    def _pass_on(self, event: dict[str, Any]) -> None:
        for watcher in self._watching:
            watcher.put(event)

    def follow(self, after: int = 0) -> Iterator[dict[str, Any] | None]:
        """Every kept event after ``after``, then what happens. None now and then, to keep the
        connection open. It ends when the chat is closed."""

        mine: queue.Queue[dict[str, Any] | None] = queue.Queue()
        with self._lock:
            earlier = [event for event in self.kept if event["seq"] > after]
            if self._text:
                earlier.append({"type": "text_so_far", "text": self._text})
            self._watching.append(mine)
        try:
            yield from earlier
            while True:
                try:
                    event = mine.get(timeout=HEARTBEAT_SECONDS)
                except queue.Empty:
                    yield None
                    continue
                if event is None:
                    return
                yield event
        finally:
            with self._lock:
                self._watching.remove(mine)

    def close(self) -> None:
        with self._lock:
            for watcher in self._watching:
                watcher.put(None)


def copy_events(events: Iterable[dict[str, Any]], path: Path) -> None:
    """Begin a new chat with what was said in another. ``copied`` keeps it from being counted
    twice, and from being undone where it did not happen."""

    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps({**e, "copied": True}, default=str, ensure_ascii=False) for e in events]
    with path.open("x", encoding="utf-8", newline="\n") as file:
        file.write("".join(f"{line}\n" for line in lines))


def read_events(path: Path) -> list[dict[str, Any]]:
    """The events of a file. A last line that was cut off when the computer stopped is left out."""

    if not path.is_file():
        return []
    found = []
    for line in path.read_text("utf-8").splitlines():
        try:
            found.append(json.loads(line))
        except ValueError:
            break
    return found
