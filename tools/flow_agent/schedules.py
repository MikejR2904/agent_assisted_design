"""Messages that Nailong sends to itself at set times, each in a new chat.

They are kept apart from the schedules of the nailong command: that one knows nothing of the gates.
Nobody is there to ask, so whatever needs a person is declined, and each run ends at its limit of
money or time. They run only while this program does.
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from nailong_cli.places import user_directory
from nailong_cli.schedule import UNATTENDED_MODES, Scheduled, check_when, is_due

from .copies import CHATS
from .events import read_events

if TYPE_CHECKING:
    from .server import Chats

FILE = "nailong-app-schedules.json"
CONDITION = "agent-assisted"
LONGEST_SECONDS = 30 * 60
EVERY_SECONDS = 30
MOST = 50
MOST_RUNS = 20


@dataclass
class Planned:
    id: str
    when: str
    prompt: str
    project: str
    mode: str
    usd: float
    created: str
    last_run: str | None = None
    enabled: bool = True
    runs: list[dict[str, str]] = field(default_factory=list)

    def due(self, now: datetime) -> bool:
        about = (self.id, self.when, self.prompt, self.project, self.mode, self.created)
        return self.enabled and is_due(Scheduled(*about, last_run=self.last_run), now)


class Schedules:
    def __init__(self, home: Path) -> None:
        self._path = user_directory(home) / FILE
        self._lock = threading.Lock()

    def shown(self, project: Path) -> dict[str, Any]:
        """The schedules of a folder with how each run ended."""

        folder = str(project.resolve())
        mine = [item for item in self._load() if item.project == folder]
        for item in mine:
            item.runs = [{**run, "state": _state(project, run["chat"])} for run in item.runs]
        return {
            "schedules": [asdict(item) for item in mine],
            "modes": list(UNATTENDED_MODES),
            "minutes": LONGEST_SECONDS // 60,
        }

    def add(self, project: Path, given: dict[str, Any]) -> None:
        prompt, mode = str(given.get("prompt") or "").strip(), given.get("mode")
        if not prompt or prompt.startswith("/"):
            raise ValueError("say in words what to do; a command cannot be scheduled")
        if mode not in UNATTENDED_MODES:
            raise ValueError(f"nobody is there to ask, so the mode is one of {UNATTENDED_MODES}")
        usd = float(given.get("usd") or 0)
        if not 0 < usd <= 100:
            raise ValueError("give a limit for each run, above $0 and up to $100")
        when = check_when(str(given.get("when") or ""))
        with self._lock:
            items = self._load()
            if len(items) >= MOST:
                raise ValueError(f"there are {MOST} schedules already; remove one first")
            name = f"sch-{uuid.uuid4().hex[:6]}"
            now = datetime.now().astimezone().isoformat(timespec="seconds")
            self._save(
                [*items, Planned(name, when, prompt, str(project.resolve()), mode, usd, now)]
            )

    def change(self, name: str, enabled: bool | None) -> None:
        """Turn one on or off. None removes it; the chats of its runs stay."""

        with self._lock:
            items = self._load()
            item = _one(items, name)
            if enabled is None:
                items.remove(item)
            else:
                # What was missed while it was off is not made up for.
                item.enabled = enabled
                item.last_run = datetime.now().astimezone().isoformat(timespec="seconds")
            self._save(items)

    def take_due(self, now: datetime) -> list[tuple[Planned, str]]:
        """What has to run now, each with the name of its new chat. A run is on record before it
        begins, so that one that breaks the program is not tried again at once."""

        with self._lock:
            items = self._load()
            found = []
            for item in items:
                if item.due(now):
                    chat = str(uuid.uuid4())
                    at = now.isoformat(timespec="seconds")
                    item.last_run = at
                    item.runs = [{"at": at, "chat": chat}, *item.runs][:MOST_RUNS]
                    found.append((item, chat))
            if found:
                self._save(items)
            return found

    def _load(self) -> list[Planned]:
        if not self._path.is_file():
            return []
        try:
            return [Planned(**item) for item in json.loads(self._path.read_text("utf-8"))]
        except (ValueError, TypeError) as error:
            raise ValueError(f"the schedules in {self._path} cannot be read: {error}") from error

    def _save(self, items: list[Planned]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fresh = self._path.with_suffix(".tmp")
        fresh.write_text(json.dumps([asdict(item) for item in items], indent=1), encoding="utf-8")
        os.replace(fresh, self._path)


def run_due(chats: Chats, schedules: Schedules, now: datetime | None = None) -> list[str]:
    """Start what is due, each in a chat of its own. Gives the names of those chats."""

    started = []
    for item, chat in schedules.take_due(now or datetime.now().astimezone()):
        try:
            opened = chats.open(chat, item.project, CONDITION)
            opened.settings(mode=item.mode)
            opened.send_alone(item.prompt, item.usd, LONGEST_SECONDS)
            started.append(chat)
        except (ValueError, OSError) as error:
            print(f"flow_agent: schedule {item.id} did not run: {error}", flush=True)
    return started


def keep_time(chats: Chats, schedules: Schedules, stopped: threading.Event) -> None:
    while not stopped.wait(EVERY_SECONDS):
        try:
            run_due(chats, schedules)
        except (ValueError, OSError) as error:
            print(f"flow_agent: the schedules did not run: {error}", flush=True)


def _one(items: list[Planned], name: str) -> Planned:
    for item in items:
        if item.id == name:
            return item
    raise ValueError(f"there is no schedule {name}")


def _state(project: Path, chat: str) -> str:
    path = project / CHATS / f"{chat}.jsonl"
    if not path.is_file():
        return "did not start"
    events = read_events(path)
    ends = [event for event in events if event["type"] == "turn_end"]
    if ends:
        return ends[0]["status"]
    return "working" if any(event["type"] == "user" for event in events) else "did not start"
