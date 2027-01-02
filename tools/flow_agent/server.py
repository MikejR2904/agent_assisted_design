"""The chats over HTTP, for the backend of the platform and nobody else.

It listens on this computer only and wants the token on every request. Requests and answers are
JSON. ``GET /chats/ID/events`` stays open and sends each event as it happens.
"""

from __future__ import annotations

import hmac
import json
import os
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from nailong_cli.checkpoints import SKIPPED_DIRECTORIES

from tools.flow_gates.__main__ import open_gates
from tools.flow_gates.signed import signing
from tools.flow_tools import work

from . import why
from .agents import helpers, save
from .agents import remove as remove_agent
from .board import board, decide, let_sign
from .chat import CHATS, NAME, Chat
from .copies import chat_files, place, remove, root_of, take_back
from .design_map import design_map
from .events import read_events
from .evidence import evidence
from .extensions import Extensions
from .forks import forks, keep_fork, look_at
from .learned import Learned
from .log import folder_log, log, pack_log, request
from .schedules import Schedules, keep_time
from .search import search
from .settings import Settings
from .small_task import do_small_task
from .trace import trace
from .usage import usage

LARGEST_REQUEST = 12 * 1024 * 1024
MOST_FILES = 30
EXTEND = {
    "save-tool",
    "switch-tool",
    "remove-tool",
    "save-hook",
    "remove-hook",
    "add-server",
    "change-server",
    "remove-server",
    "switch-skill",
    "add-skill",
    "add-pack",
}
MOST_LOOKED_AT = 50_000


class Chats:
    def __init__(self, **options: Any) -> None:
        self._options = options
        self.settings = Settings(options.get("home"), options.get("environ"))
        self.schedules = Schedules(self.settings.home)
        self.searches = why.Searches()
        self._lock = threading.Lock()
        self._chats: dict[str, Chat] = {}
        self._busy: dict[Path, threading.Lock] = {}

    def open(self, name: str, project: str, condition: str) -> Chat:
        """The chat with this name, started or continued."""

        folder = Path(project).resolve()
        with self._lock:
            chat = self._chats.get(name)
            if chat is not None and chat.project != folder:
                if chat.begun:
                    raise ValueError(f"chat {name} belongs to {chat.project}")
                self._leave(chat)
                chat = None
            same = chat is not None and not chat.problem and chat.condition == condition
            if chat is not None and same and (chat.busy or not chat.stale):
                return chat
            if chat is not None:
                chat.close()
            busy = self._busy.setdefault(folder, threading.Lock())
            chat = self._chats[name] = Chat(name, folder, condition, busy=busy, **self._options)
        chat.wait_until_ready()
        return chat

    def settings_changed(self) -> None:
        """Every chat starts again with the new settings before its next message."""

        with self._lock:
            for chat in self._chats.values():
                chat.stale = True

    def small_task(self, project: Path, given: dict[str, Any]) -> str:
        return do_small_task(
            project,
            self.settings.config(project),
            self.settings.environ,
            given,
            self._options.get("model_factory"),
        )

    @contextmanager
    def at_rest(self, *folders: Path) -> Iterator[None]:
        """Hold the folders still. A person decides on files that no agent changes meanwhile."""

        with self._lock:
            locks = [self._busy.setdefault(f.resolve(), threading.Lock()) for f in folders]
        held = []
        try:
            for folder, busy in zip(folders, locks, strict=True):
                if not busy.acquire(blocking=False):
                    raise ValueError(f"the agent works in {folder}; decide when it is done")
                held.append(busy)
            yield
        finally:
            for busy in held:
                busy.release()

    def remove_fork(self, project: Path, name: str) -> dict[str, Any]:
        """Close the chats that work on the files of a fork, and remove the files."""

        root, _ = root_of(project)
        folder = (place(root, name) / "files").resolve()
        with self.at_rest(root, folder):
            with self._lock:
                there = [chat for chat in self._chats.values() if chat.project == folder]
                for chat in there:
                    if chat.busy:
                        raise ValueError(f"chat {chat.name} works in this fork; stop it first")
                    chat.close()
                    del self._chats[chat.name]
            return remove(root, name)

    def get(self, name: str) -> Chat:
        with self._lock:
            chat = self._chats.get(name)
        if chat is None:
            raise LookupError(f"chat {name} is not open")
        return chat

    def now(self) -> list[dict[str, Any]]:
        """What the chats that are open do now, for the list of them in the page."""

        with self._lock:
            chats = list(self._chats.values())
        return [
            {"id": chat.name, "busy": chat.busy, "waiting": chat.waiting, "problem": chat.problem}
            for chat in chats
        ]

    def forget(self, name: str) -> None:
        """Close a chat and remove what the page shows of it. The records of its runs stay."""

        self._leave(self.get(name))
        with self._lock:
            self._chats.pop(name, None)

    @staticmethod
    def _leave(chat: Chat) -> None:
        chat.close()
        (chat.project / CHATS / f"{chat.name}.jsonl").unlink(missing_ok=True)

    def close(self) -> None:
        with self._lock:
            chats, self._chats = list(self._chats.values()), {}
        for chat in chats:
            chat.close()


def saved_chats(project: Path) -> list[dict[str, Any]]:
    """The chats that were held in a project, the last one first."""

    found = []
    for path in (project / CHATS).glob("*.jsonl"):
        events = read_events(path)
        said = [event for event in events if event["type"] == "user"]
        if said:
            said = [event for event in said if "copied" not in event] or said
            first = " ".join(said[0]["text"].split())
            found.append({"id": path.stem, "title": first[:80], "at": events[-1]["at"]})
    return sorted(found, key=lambda item: item["at"], reverse=True)


def find_files(project: Path, asked: str) -> list[str]:
    """Files whose path contains the letters of ``asked`` in order, the closest ones first."""

    wanted = asked.lower()
    found, seen = [], 0
    for folder, folders, names in os.walk(project):
        folders[:] = sorted(name for name in folders if name not in SKIPPED_DIRECTORIES)
        for name in names:
            path = (Path(folder) / name).relative_to(project).as_posix()
            if (rank := _rank(path.lower(), wanted)) is not None:
                found.append((rank, len(path), path))
            seen += 1
        if seen > MOST_LOOKED_AT:
            break
    return [path for _, _, path in sorted(found)[:MOST_FILES]]


def _rank(path: str, wanted: str) -> int | None:
    name = path.rpartition("/")[2]
    if name.startswith(wanted):
        return 0
    if wanted in path:
        return 1
    letters = iter(path)
    return 2 if all(letter in letters for letter in wanted) else None


def answer(chats: Chats, method: str, path: list[str], given: dict[str, Any]) -> Any:
    """Do what one request asks for and return what goes back."""

    match method, path:
        case "GET", ["health"]:
            return {"ok": True}
        case "GET", ["saved"]:
            return {"chats": saved_chats(Path(_text(given, "project")))}
        case "GET", ["chats"]:
            return {"chats": chats.now()}
        case "POST", ["chats"]:
            asked = [_text(given, key) for key in ("id", "project", "condition")]
            return chats.open(*asked).about()
        case "GET", ["gates"]:
            return board(Path(_text(given, "project")))
        case "GET", ["map"]:
            return design_map(Path(_text(given, "project")))
        case "POST", ["gates", "decide"]:
            with chats.at_rest(folder := Path(_text(given, "project"))):
                return decide(folder, given)
        case "POST", ["gates", "key"]:
            folder = Path(_text(given, "project"))
            let_sign(folder, _text(given, "role"), _text(given, "passphrase"))
            return board(folder)
        case "GET", ["trace"]:
            asked = [_text(given, key) for key in ("report", "number")]
            return trace(Path(_text(given, "project")), *asked)
        case _, ["why", *rest]:
            return _of_why(chats, method, rest, given)
        case "GET", ["evidence"]:
            return evidence(Path(_text(given, "project")), _chat(given))
        case "GET", ["log"]:
            return log(Path(_text(given, "project")), _chat(given), _text(given, "run"))
        case "GET", ["log", "folder"]:
            return folder_log(Path(_text(given, "project")), _text(given, "name"))
        case "GET", ["log", "request"]:
            asked = (_chat(given), _text(given, "run"), int(_text(given, "turn")))
            return request(Path(_text(given, "project")), *asked)
        case "POST", ["log", "pack"]:
            pack_log(Path(_text(given, "project")), _chat(given), Path(_text(given, "file")))
            return {"ok": True}
        case "GET", ["forks"]:
            return forks(Path(_text(given, "project")))
        case "GET", ["forks", name]:
            return look_at(Path(_text(given, "project")), name)
        case "POST", ["forks", what]:
            return _of_forks(chats, what, Path(_text(given, "project")), given)
        case "POST", ["search"]:
            folders = {str(name): Path(str(at)) for name, at in dict(given["folders"]).items()}
            return {"chats": search(folders, _text(given, "find"))}
        case "POST", ["jobs", what]:
            return _of_jobs(chats, what, Path(_text(given, "project")), given)
        case "POST", ["small"]:
            return {"text": chats.small_task(Path(_text(given, "project")), given)}
        case _, ["settings", *rest]:
            return _of_settings(chats, method, rest, given)
        case _, ["chats", name, *rest] if NAME.fullmatch(name):
            return _of_chat(chats, chats.get(name), method, rest, given)
    raise LookupError(f"there is no {method} /{'/'.join(path)}")


def _chat(given: dict[str, Any]) -> str:
    asked = _text(given, "chat")
    if not NAME.fullmatch(asked):
        raise ValueError(f"{asked!r} cannot name a chat")
    return asked


def _of_forks(chats: Chats, what: str, project: Path, given: dict[str, Any]) -> Any:
    root, _ = root_of(project)
    match what:
        case "keep":
            name = _text(given, "id")
            with chats.at_rest(root, place(root, name) / "files"):
                keep_fork(root, name, _text(given, "digest"), _text(given, "reason"))
        case "back":
            with chats.at_rest(root):
                take_back(root)
        case "remove":
            chats.remove_fork(root, _text(given, "id"))
        case _:
            raise LookupError(f"there is no forks/{what}")
    return forks(project)


def _of_jobs(chats: Chats, what: str, project: Path, given: dict[str, Any]) -> Any:
    """Make a job for another computer, or take its result."""

    gates = open_gates(project, sign=signing(project))
    with chats.at_rest(project):
        match what:
            case "make":
                work.pack(gates, _text(given, "tool"))
            case "back":
                file = Path(_text(given, "file"))
                if not why.take_back(gates, file):
                    work.take_back(gates, file)
            case _:
                raise LookupError(f"there is no jobs/{what}")
    return board(project)


def _of_why(chats: Chats, method: str, rest: list[str], given: dict[str, Any]) -> Any:
    """Why a number failed: what is known, the experiment, and the lesson from it."""

    project = Path(_text(given, "project"))
    asked = (project, _text(given, "report"), _text(given, "number"))
    match method, rest:
        case "GET", []:
            pass
        case "POST", ["try"]:
            chats.searches.start(*asked)
        case "POST", ["job"]:
            why.pack(*asked)
        case "POST", ["learn"]:
            why.learn(project, given)
            chats.settings_changed()
        case _:
            raise LookupError(f"there is no {method} for why/{'/'.join(rest)}")
    return chats.searches.about(*asked)


def _of_settings(chats: Chats, method: str, rest: list[str], given: dict[str, Any]) -> Any:
    """Look at one part of the settings page, or change something and look again."""

    settings, project = chats.settings, Path(_text(given, "project"))
    if not project.is_dir():
        raise ValueError(f"there is no folder {project}")

    def learned() -> Learned:
        return Learned(project, settings.home, project / ".nailong" / "workspace")

    match method, rest:
        case "GET", ["models" | "work" | "git"]:
            return settings.shown(project)
        case "GET", ["offers"]:
            return {"models": settings.offers(_text(given, "name"))}
        case "GET", ["agents"]:
            return _helpers(settings, project)
        case "GET", ["extensions"]:
            return Extensions(project, settings).shown()
        case "POST", ["try-tool" | "try-hook" | "try-server" as what]:
            return getattr(Extensions(project, settings), what.replace("-", "_"))(given)
        case "POST", [what] if what in EXTEND:
            getattr(Extensions(project, settings), what.replace("-", "_"))(given)
        case "GET", ["memory"]:
            return learned().memory(settings.instruction_files(project))
        case "GET", ["learning"]:
            return learned().learning()
        case "GET", ["schedules"]:
            return chats.schedules.shown(project)
        case "POST", ["schedule"]:
            chats.schedules.add(project, given)
            return {"ok": True}
        case "POST", ["change-schedule"]:
            on = given.get("enabled")
            chats.schedules.change(_text(given, "id"), on if isinstance(on, bool) else None)
            return {"ok": True}
        case "GET", ["usage"]:
            return usage(project, chat_files(root_of(project)[0]))
        case "POST", ["pin"]:
            learned().pins.add(_text(given, "text"), _text(given, "scope"))
        case "POST", ["unpin"]:
            learned().pins.remove(_text(given, "id"))
        case "POST", ["finding"]:
            accept = given.get("accept") is True
            learned().decide_finding(_text(given, "id"), accept, str(given.get("why") or ""))
        case "POST", ["lesson"]:
            learned().decide_lesson(given)
        case "POST", ["assumption"]:
            learned().decide_assumption(given)
        case "POST", ["accept-changed"]:
            learned().accept_changed(_text(given, "file"))
        case "POST", ["agent"]:
            save(project, settings.home, given)
        case "POST", ["remove-agent"]:
            remove_agent(project, settings.home, _text(given, "place"), _text(given, "name"))
        case "POST", ["service"]:
            settings.save_service(project, _text(given, "name"), given)
        case "POST", ["remove-service"]:
            settings.remove_service(project, _text(given, "name"))
        case "POST", ["key"]:
            settings.save_key(project, _text(given, "name"), _text(given, "key"))
        case "POST", ["forget-key"]:
            settings.forget_key(_text(given, "name"))
        case "POST", ["use"]:
            settings.use(project, given)
        case "POST", ["work"]:
            settings.work(project, dict(given.get("values") or {}))
        case "POST", ["git"]:
            settings.let_git(project, _text(given, "name"), _text(given, "allowed"))
        case "POST", ["withdraw"]:
            settings.withdraw(project, _text(given, "tool"), _text(given, "match"))
        case _:
            raise LookupError(f"there is no {method} for settings/{'/'.join(rest)}")
    chats.settings_changed()
    return {"ok": True}


def _helpers(settings: Settings, project: Path) -> dict[str, Any]:
    return {"helpers": helpers(project, settings.home, settings.written_agents())}


def _of_chat(chats: Chats, chat: Chat, method: str, rest: list[str], given: dict[str, Any]) -> Any:
    match method, rest:
        case "GET", []:
            return chat.about()
        case "DELETE", []:
            chats.forget(chat.name)
        case "POST", ["send"]:
            how = given.get("how", "steer")
            if how not in {"steer", "queue"}:
                raise ValueError('"how" is steer or queue')
            return {"how": chat.send(_text(given, "text"), how)}
        case "POST", ["stop"]:
            return {"unsent": chat.stop()}
        case "POST", ["answer"]:
            note = str(given.get("note") or "")
            chat.answer(_text(given, "id"), _text(given, "choice"), note)
        case "POST", ["reply"]:
            chat.reply(_text(given, "id"), _text(given, "text"))
        case "POST", ["settings"]:
            chat.settings(given.get("mode"), given.get("model"))
            return chat.about()
        case "GET", ["rewind"]:
            return chat.plan_rewind(int(_text(given, "turn")))
        case "POST", ["rewind"]:
            turn = given.get("turn")
            if not isinstance(turn, int):
                raise ValueError('"turn" must be a number')
            files, conversation = given.get("files") is True, given.get("conversation") is True
            return chat.rewind(turn, files=files, conversation=conversation)
        case "POST", ["fork"]:
            turn = given.get("turn")
            if turn is not None and not isinstance(turn, int):
                raise ValueError('"turn" must be a number')
            return chat.fork(turn, given.get("own_files") is True)
        case "POST", ["redo"]:
            return {"files": chat.redo()}
        case "GET", ["changes"]:
            return {"files": chat.changes()}
        case "POST", ["revert"]:
            chat.revert(_text(given, "path"))
        case "GET", ["commands"]:
            return {"commands": chat.commands()}
        case "GET", ["files"]:
            return {"files": find_files(chat.project, str(given.get("find", "")))}
        case _:
            raise LookupError(f"there is no {method} for {'/'.join(rest) or 'a chat'}")
    return {"ok": True}


def _text(given: dict[str, Any], key: str) -> str:
    value = given.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f'"{key}" is missing')
    return value


def make_server(chats: Chats, token: str, port: int = 0) -> ThreadingHTTPServer:
    if len(token) < 32:
        raise ValueError("the token must have at least 32 characters")

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self) -> None:
            self._do("GET")

        def do_POST(self) -> None:
            self._do("POST")

        def do_DELETE(self) -> None:
            self._do("DELETE")

        def log_message(self, format: str, *args: Any) -> None:
            return None

        def _do(self, method: str) -> None:
            sent = self.headers.get("Authorization", "").encode()
            if not hmac.compare_digest(sent, f"Bearer {token}".encode()):
                self.close_connection = True
                self._reply(401, {"error": "the token is missing or wrong"})
                return
            address = urlsplit(self.path)
            path = [unquote(part) for part in address.path.split("/") if part]
            given: dict[str, Any] = {k: v[-1] for k, v in parse_qs(address.query).items()}
            try:
                given |= self._body()
                if method == "GET" and len(path) == 3 and path[2] == "events":
                    self._stream(chats.get(path[1]), int(given.get("after", 0)))
                    return
                self._reply(200, answer(chats, method, path, given))
            except LookupError as error:
                self._reply(404, {"error": str(error.args[0])})
            except (ValueError, OSError) as error:
                self._reply(400, {"error": str(error)})

        def _body(self) -> dict[str, Any]:
            size = int(self.headers.get("Content-Length") or 0)
            if size > LARGEST_REQUEST:
                self.close_connection = True
                raise ValueError("the request is too large")
            found = json.loads(self.rfile.read(size)) if size else {}
            if not isinstance(found, dict):
                raise ValueError("the request must be a JSON object")
            return found

        def _reply(self, status: int, found: Any) -> None:
            content = json.dumps(found, default=str).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def _stream(self, chat: Chat, after: int) -> None:
            self.close_connection = True
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            try:
                self._event({"type": "state", **chat.about()})
                for event in chat.events.follow(after):
                    self._event(event)
            except (ConnectionError, TimeoutError):
                return

        def _event(self, event: dict[str, Any] | None) -> None:
            if event is None:
                self.wfile.write(b": still here\n\n")
            else:
                number = f"id: {event['seq']}\n" if "seq" in event else ""
                body = json.dumps(event, default=str)
                self.wfile.write(f"{number}data: {body}\n\n".encode())
            self.wfile.flush()

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    return server


def serve(chats: Chats, token: str, port: int, say: Callable[[str], None] = print) -> None:
    server = make_server(chats, token, port)
    say(f"flow_agent listens on http://127.0.0.1:{server.server_address[1]}")
    stopped = threading.Event()
    clock = threading.Thread(target=keep_time, args=[chats, chats.schedules, stopped], daemon=True)
    clock.start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stopped.set()
        chats.close()
        server.server_close()
