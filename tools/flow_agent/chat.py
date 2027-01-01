"""One chat with the coding agent of nailong, held open for a page instead of a terminal.

The agent, its tools, permissions, undo, commands and memory are those of the nailong command. This
gives it a thread of its own, takes what the page sends, and tells it what happens as events.
"""

from __future__ import annotations

import io
import os
import queue
import re
import threading
import uuid
from collections.abc import Callable, Mapping
from concurrent.futures import Future
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from nailong_agent_sdk.foundations.contracts import AgentFailure
from nailong_agent_sdk.foundations.errors import AgentSdkError
from nailong_agent_sdk.observability.telemetry_models import DecisionSource, TelemetryAuthority
from nailong_agent_sdk.starter import Decision, ToolEvent
from nailong_agent_sdk.starter.tools import writer_manifest
from nailong_cli.approvals import COMMAND_TOOLS, NOT_SANDBOXED
from nailong_cli.attempts import stay_in_copy
from nailong_cli.build import build_model
from nailong_cli.cli import main
from nailong_cli.commands import handle
from nailong_cli.config import MODES, split_model
from nailong_cli.console import Console
from nailong_cli.cost import BudgetReached
from nailong_cli.factory import Parts
from nailong_cli.handing_over import history_room
from nailong_cli.live import BY_PERSON
from nailong_cli.repl import command_descriptions
from nailong_cli.state import ReplState
from nailong_cli.turns import PromptRefused, run_turn, switch_agent

from tools.flow_gates.signed import signing

from .chip import add_skills, follow_the_flow, is_added, put_on_the_bench
from .copies import FILES, make, place, root_of
from .events import Events, copy_events
from .extensions import proposing
from .settings import Settings
from .timeline import Timeline, difference
from .versions import Versions

CHATS = Path(".nailong/chats")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,63}")
CONDITIONS = {"nhil": "auto", "hitl": "default", "agent-assisted": "default"}
# The page does these itself, or they would leave this chat.
NOT_HERE = {
    "clear", "exit", "expand", "fork", "new", "quit", "redo", "resume", "rewind", "sessions",
}  # fmt: skip
_PERSON = DecisionSource(authority=TelemetryAuthority.HUMAN, identifier="the person at the page")
_NOBODY = DecisionSource(
    authority=TelemetryAuthority.DETERMINISTIC, identifier="workbench", rule="nobody is asked"
)
_ANSWERS = {"once", "session", "always", "no"}
IN_A_COPY = """\
This folder is a copy that was made for this chat, so that another design can be tried beside the
first one. Work only inside it. Its records of earlier runs are in the folder it was copied from."""


class Chat:
    def __init__(
        self,
        name: str,
        project: Path,
        condition: str,
        *,
        busy: threading.Lock,
        environ: Mapping[str, str] | None = None,
        home: Path | None = None,
        model_factory: Callable[..., Any] = build_model,
    ) -> None:
        if not NAME.fullmatch(name):
            raise ValueError(f"{name!r} cannot name a chat: letters, digits and dashes only")
        if condition not in CONDITIONS:
            raise ValueError(f'the condition "{condition}" has no agent')
        if not project.is_dir():
            raise ValueError(f"there is no folder {project}")
        self.name = name
        self.project = project.resolve()
        self.condition = condition
        self.events = Events(self.project / CHATS / f"{name}.jsonl")
        self.problem = ""
        self.stale = False
        self._busy = busy
        self._jobs: queue.Queue[tuple[Callable[[], Any], Future[Any]] | None] = queue.Queue()
        self._waiting: dict[str, Future[Any]] = {}
        self._lock = threading.Lock()
        self._stopped = threading.Event()
        self._ready = threading.Event()
        self._state: ReplState | None = None
        self._line: Timeline | None = None
        self._out, self._err = io.StringIO(), io.StringIO()
        self._prompt: int | None = None
        self._pending = 0
        self._queued: list[str] = []
        self._alone = False
        self._close_what_was_left_open()
        self._run_with = {"environ": environ, "home": home, "model_factory": model_factory}
        self._thread = threading.Thread(target=self._work, name=f"chat-{name}", daemon=True)
        self._thread.start()

    # What the page asks for. Each of these returns at once, except those that give an answer.

    def wait_until_ready(self, seconds: float = 60) -> None:
        if not self._ready.wait(seconds):
            raise ValueError(f"the agent did not start within {seconds:g} seconds")
        if self.problem:
            raise ValueError(self.problem)

    def send(self, text: str, how: str = "steer") -> str:
        """Give the agent a message or a command. While it works, ``steer`` tells it at its next
        step and ``queue`` waits until it is done."""

        text = text.strip()
        if not text:
            raise ValueError("the message is empty")
        state = self._running_state()
        if text.startswith("/"):
            self._may_run_command(text, state)
        elif how == "steer" and self.busy:
            delivered, _ = state.live.tell(text)
            if delivered:
                self.events.keep("user", text=text, how="steer")
                return "steer"
        self._queued.append(text)
        self._add(lambda: self._take(text))
        return "queue" if self._pending > 1 else "now"

    def send_alone(self, text: str, usd: float, seconds: float) -> None:
        """Give the agent a message while nobody is there. What needs a person is declined, and
        the turn ends at its limit of money or time."""

        def take() -> None:
            spending = self._get().parts.spending
            before = spending.budget
            most = spending.total + Decimal(str(usd))
            spending.budget = most if before is None else min(before, most)
            self._alone = True
            clock = threading.Timer(seconds, self._out_of_time, [seconds])
            clock.daemon = True
            clock.start()
            try:
                self._take(text)
            finally:
                clock.cancel()
                self._alone = False
                spending.budget = before

        self._running_state()
        self._add(take)

    def _out_of_time(self, seconds: float) -> None:
        self.events.keep("notice", text=f"Stopped after {seconds / 60:g} minutes.", level="error")
        said = f"The time of {seconds / 60:g} minutes was used up."
        self.stop(AgentFailure(code="TIME_USED_UP", message=said))

    @property
    def _nobody_there(self) -> bool:
        return self._alone or self.condition == "nhil"

    def stop(self, because: AgentFailure = BY_PERSON) -> list[str]:
        """Interrupt what runs. Messages that wait in the queue are not sent and come back."""

        self._stopped.set()
        unsent, self._queued = self._queued, []
        while True:
            try:
                job = self._jobs.get_nowait()
            except queue.Empty:
                break
            if job is None:
                self._jobs.put(None)
                break
            self._finished()
            job[1].cancel()
        if self._state is not None:
            self._state.live.clear_queue()
            self._state.live.cancel_all(because)
        self._release("stopped")
        self._tell_state()
        return unsent

    def answer(self, ask: str, choice: str, note: str = "") -> None:
        if choice not in _ANSWERS:
            raise ValueError(f"{choice!r} is no answer; they are {sorted(_ANSWERS)}")
        self._waiting_for(ask).set_result((choice, note.strip()))

    def reply(self, question: str, text: str) -> None:
        self._waiting_for(question).set_result(("reply", text.strip()))

    def settings(self, mode: str | None = None, model: str | None = None) -> None:
        if mode is not None and mode not in MODES:
            raise ValueError(f'there is no mode "{mode}"; the modes are {", ".join(MODES)}')
        state = self._running_state()
        if mode is not None and self.busy:
            state.parts.mode.set(mode)
            state.mode_dirty = True
            self.events.keep("settings", **self._settings(state))
            return
        self._ask(lambda: self._set(mode, model))

    def plan_rewind(self, turn: int) -> dict[str, Any]:
        start = self._own_turn(turn)
        return self._ask(lambda: self._get().parts.checkpoints.plan(start["checkpoint"]))

    def rewind(self, turn: int, *, files: bool, conversation: bool) -> dict[str, Any]:
        if not files and not conversation:
            raise ValueError("say what to take back: the files, the conversation or both")
        start = self._own_turn(turn)
        return self._ask(lambda: self._rewind(start, files, conversation))

    def fork(self, turn: int | None = None, own_files: bool = False) -> dict[str, Any]:
        """Copy this conversation, or what came before ``turn``, into a new chat. This one stays
        as it is. With ``own_files`` the new chat works in a copy of the folder, with the files as
        they were at that point. Otherwise both work in the same folder."""

        start = None if turn is None else self._turn(turn)
        return self._ask(lambda: self._fork(start, own_files))

    def redo(self) -> list[str]:
        """Put back the files that the last rewind took away."""

        def put_back() -> list[str]:
            files = self._get().parts.checkpoints.redo()
            self.events.keep("notice", text=f"Put back {len(files)} file(s).", level="info")
            return files

        return self._ask(put_back)

    def changes(self) -> list[dict[str, Any]]:
        """What is different from before the first turn of this chat, file by file."""

        return self._ask(self._changes)

    def revert(self, path: str) -> None:
        """Put one file back to what it was before this chat."""

        def put_back() -> None:
            originals = self._originals()
            if path not in originals:
                raise ValueError(f"{path} is not among the changes of this chat")
            held = self.project / path
            old = originals[path]
            if old is None:
                held.unlink(missing_ok=True)
            else:
                held.parent.mkdir(parents=True, exist_ok=True)
                held.write_bytes(old)
            self.events.keep("notice", text=f"{path} is as it was before this chat.", level="info")

        self._ask(put_back)

    def commands(self) -> dict[str, str]:
        found = command_descriptions(self._running_state())
        return {name: text for name, text in found.items() if name[1:] not in NOT_HERE}

    def close(self) -> None:
        self.stop(AgentFailure(code="PROGRAM_CLOSED", message="The chat was closed."))
        self._jobs.put(None)
        self._thread.join(timeout=30)
        self.events.close()

    @property
    def busy(self) -> bool:
        return self._pending > 0

    @property
    def begun(self) -> bool:
        return self.busy or any(event["type"] == "user" for event in self.events.kept)

    @property
    def waiting(self) -> int:
        """How many questions wait for the person."""

        return len(self._waiting)

    def about(self) -> dict[str, Any]:
        """What the page shows around the conversation."""

        state = self._state
        found: dict[str, Any] = {
            "id": self.name,
            "project": str(self.project),
            "condition": self.condition,
            "busy": self.busy,
            "waiting": self.waiting,
            "queued": list(self._queued),
            "problem": self.problem,
        }
        if state is not None:
            parts = state.parts
            found |= self._settings(state) | {
                "modes": list(MODES),
                "models": _models(state),
                "sandbox": state.sandbox_label,
                "spent": str(parts.spending.total),
                "turns_without_price": parts.spending.turns_without_price,
                "budget": None if parts.spending.budget is None else str(parts.spending.budget),
                "can_redo": parts.checkpoints.can_redo(),
            }
        return found

    # The thread of the agent.

    def _work(self) -> None:
        console = Console(io.StringIO(), self._out, self._err, color=False, interactive=False)
        console.remote_approval = self._approve
        console.remote_question = self._question
        arguments = ["--allow-unsandboxed", "--permission-mode", self._mode_to_start_with()]
        given = {**self._run_with, "environ": self._run_with["environ"] or dict(os.environ)}
        try:
            main(
                arguments,
                console=console,
                cwd=self.project,
                extend=self._extend,
                drive=self._drive,
                **given,
            )
        except Exception as error:
            self._err.write(f"{type(error).__name__}: {error}\n")
        if not self._ready.is_set():
            self.problem = self._err.getvalue().strip() or "the agent did not start"
            self._ready.set()
        self._state = None
        self._tell_state()

    def _extend(self, parts: Parts) -> None:
        self._line = Timeline(
            self.project,
            self.events.keep,
            self.events.pass_on,
            self._about_turn,
            lambda: list(parts.todos.items),
        )
        root, copied = root_of(self.project)
        if copied is not None:
            parts.hooks_before.append(stay_in_copy(root, self.project))
            told = [parts.system_append, IN_A_COPY]
            parts.system_append = "\n\n".join(filter(None, told))
        parts.renderer = self._line
        for event in self.events.kept:
            if event["type"] == "paid" and "copied" not in event:
                parts.spending.add_cost(Decimal(event["usd"]))
            if event["type"] == "todos":
                parts.todos.items = list(event["items"])
        add_skills(parts)
        Versions(self.project).in_use(self.name, parts.custom_tools, parts.config)
        if parts.custom_tools is not None:
            settings = Settings(self._run_with["home"], self._run_with["environ"])
            parts.custom_tools.tools.append(proposing(self.project, settings))
        if (self.project / "specifications").is_dir():
            gates = follow_the_flow(
                parts, self.project, self._may_run, self._may_simulate, self._step
            )
            self._line.watch = gates.files
            self._line.is_added = lambda name: is_added(parts, name)
        else:
            put_on_the_bench(parts, self.project, self._may_simulate)

    def _drive(self, state: ReplState) -> None:
        room = history_room(state.config)
        names = [event["id"] for event in self.events.kept if event["type"] == "session"]
        if names and names[-1] in state.agent.sessions():
            state.session = state.agent.resume(names[-1], **room)
        else:
            state.session = state.agent.session(f"{self.name}-{uuid.uuid4().hex[:6]}", **room)
            self.events.keep("session", id=state.session.id)
        self._state = state
        self._choose_again(state)
        self._show_output()
        self._ready.set()
        self._tell_state()
        while (job := self._jobs.get()) is not None:
            work, done = job
            self._stopped.clear()
            if not done.set_running_or_notify_cancel():
                continue
            try:
                result = work()
            except Exception as error:
                done.set_exception(error)
            else:
                done.set_result(result)
            finally:
                self._finished()
                self._tell_state()

    def _take(self, text: str) -> None:
        """Run one message or command, and then what was said too late for the turn to read it."""

        state = self._get()
        queued = self._queued
        if text in queued:
            queued.remove(text)
        self._prompt = self.events.keep("user", text=text, how="prompt")["seq"]
        self._run(text)
        while (late := state.live.pop()) is not None and not self._stopped.is_set():
            self._run(late)
        self._prompt = None

    def _run(self, text: str) -> None:
        state, line = self._get(), self._line
        assert line is not None
        before = self._settings(state)
        spending = state.parts.spending
        spent, unpriced = spending.total, spending.turns_without_price
        while not self._busy.acquire(timeout=0.2):
            if self._stopped.is_set():
                self.events.keep("notice", text="Stopped before it began.", level="info")
                return
            self.events.pass_on("held", text="Another chat is working in this project.")
        status, why = "failed", ""
        try:
            if text.startswith("/"):
                handle(state, text)
                status = "completed"
            elif run_turn(state, text) is None:
                status = "cancelled"
        except (AgentSdkError, BudgetReached, PromptRefused, OSError, ValueError) as error:
            why = str(error)
        except Exception as error:
            why = f"{type(error).__name__}: {error}"
        finally:
            self._busy.release()
            line.end_turn(status, reason=why or None)
            more = spending.turns_without_price - unpriced
            if spending.total != spent or more:
                self.events.keep("paid", usd=str(spending.total - spent), unpriced=more)
            self._show_output()
        if why:
            self.events.keep("notice", text=why, level="error")
        if self._settings(state) != before:
            self.events.keep("settings", **self._settings(state))

    def _set(self, mode: str | None, model: str | None) -> None:
        state = self._get()
        before = self._settings(state)
        if model is not None and model != state.config.model_ref:
            handle(state, f"/model {model}")
            self._show_output()
        if mode is not None and mode != state.parts.mode.value:
            switch_agent(state, mode=mode)
        if self._settings(state) != before:
            chosen = {"chosen": True} if model is not None else {}
            self.events.keep("settings", **self._settings(state), **chosen)

    def _choose_again(self, state: ReplState) -> None:
        """Go on with the model a person chose in this chat, if its service is still there."""

        chosen = [e["model"] for e in self.events.kept if e["type"] == "settings" and "chosen" in e]
        if not chosen or chosen[-1] == state.config.model_ref:
            return
        services = state.config.services
        if bool(split_model(chosen[-1], services)[0]) != bool(services):
            return
        config = state.config.with_model(chosen[-1])
        try:
            setup = state.model_factory(config, state.environ)
        except (RuntimeError, ValueError) as error:
            self._err.write(f"This chat goes on with {state.config.model_ref}: {error}\n")
            return
        state.config = state.parts.config = config
        switch_agent(state, setup=setup)

    def _rewind(self, start: dict[str, Any], files: bool, conversation: bool) -> dict[str, Any]:
        state = self._get()
        touched = state.parts.checkpoints.rewind(start["checkpoint"]) if files else []
        if conversation:
            old = state.session
            if start["before"]:
                state.session = old.fork(at_turn=start["before"])
            else:
                fresh = f"{self.name}-{uuid.uuid4().hex[:6]}"
                state.session = state.agent.session(fresh, **history_room(state.config))
            self.events.keep("session", id=state.session.id)
        self.events.keep(
            "rewound",
            to=start["prompt"] or start["seq"],
            checkpoint=start["checkpoint"],
            files=touched if files else None,
            conversation=conversation,
        )
        return {"files": touched}

    def _step(self, event: ToolEvent) -> dict[str, Any]:
        """Which step of which chat a record of the gates comes from."""

        call = self._line.number_of(event) if self._line else None
        now = writer_manifest(event.tool)
        run = event.run_id or now.get("agent_run_id")
        return {
            "chat": self.name,
            "call": call,
            "run": run,
            "step": event.call_id or now.get("tool_call_id"),
        }

    def _fork(self, start: dict[str, Any] | None, own_files: bool) -> dict[str, Any]:
        state, name = self._get(), str(uuid.uuid4())
        room = history_room(state.config)
        said, session = self.events.kept, state.session
        if start is not None:
            end = start["prompt"] or start["seq"]
            said = [event for event in said if event["seq"] < end]
            held = [event["id"] for event in said if event["type"] == "session"]
            session = state.agent.resume(held[-1], **room)
        at = len(session.turns) if start is None else start["before"]
        fresh = f"{name}-{uuid.uuid4().hex[:6]}"
        copy = session.fork(fresh, at_turn=at) if at else state.agent.session(fresh, **room)
        folder, copied = self.project, None
        if own_files:
            copied = self._copy_files(name, copy.id, start)
            folder = place(root_of(self.project)[0], copied) / FILES
        path = folder / CHATS / f"{name}.jsonl"
        copy_events(said, path)
        events = Events(path)
        events.keep("session", id=copy.id)
        chosen = any("chosen" in event for event in self.events.kept)
        events.keep("settings", **self._settings(state), **({"chosen": True} if chosen else {}))
        about = {} if copied is None else {"copy": copied}
        events.keep("forked", chat=self.name, turn=start and start["seq"], **about)
        return {"id": name, "copy": copied}

    def _copy_files(self, name: str, session: str, start: dict[str, Any] | None) -> str:
        earlier: dict[str, bytes | None] = {}
        if start is not None:
            if "copied" in start or "elsewhere" in start:
                raise ValueError(
                    "this chat does not know the files from before that message; fork it where it "
                    "was said, or in the same folder"
                )
            earlier = self._get().parts.checkpoints.originals(start["checkpoint"])
        if not self._busy.acquire(blocking=False):
            raise ValueError("another chat changes files of this folder; fork when it is done")
        try:
            return make(self.project, name, [session], earlier)["id"]
        finally:
            self._busy.release()

    def _originals(self) -> dict[str, bytes | None]:
        turns = (
            e
            for e in self.events.kept
            if e["type"] == "turn_start" and "copied" not in e and "elsewhere" not in e
        )
        first = next((event["checkpoint"] for event in turns), None)
        return {} if first is None else self._get().parts.checkpoints.originals(first)

    def _changes(self) -> list[dict[str, Any]]:
        found = []
        for path, old in self._originals().items():
            held = self.project / path
            now = held.read_bytes() if held.is_file() else None
            if now == old:
                continue
            if any(content is not None and b"\0" in content for content in (old, now)):
                how = "created" if old is None else "deleted" if now is None else "changed"
                found.append({"path": path, "how": how, "added": 0, "removed": 0, "diff": ""})
                continue
            texts = [None if x is None else x.decode("utf-8", errors="replace") for x in (old, now)]
            found.append(difference(path, *texts))
        return found

    # Asking the person. These run in another thread than the agent and wait there.

    def _approve(self, asked: dict[str, str]) -> Any:
        state = self._get()
        tool, subject = asked["tool"], asked["subject"]
        if self._nobody_there:
            return Decision(False, _NOBODY, "Nobody is there to ask. Carry on without.")
        choices = ["once", "session", "always", "no"]
        if (tool in COMMAND_TOOLS and state.sandbox_label == NOT_SANDBOXED) or not subject:
            choices.remove("session")
        if not subject:
            choices = ["once", "session", "no"]
        about = {"tool": tool, "subject": subject, "description": asked["description"]}
        choice, note = self._wait_for("ask", choices=choices, **about)
        if choice not in choices:
            choice = "no"
        if choice == "session":
            state.parts.approver.session_tools.add(tool)
        elif choice == "always":
            state.store.add(self.project, tool, subject)
        if choice != "no":
            return Decision(True, _PERSON)
        told = f" They said: {note}" if note else ""
        return Decision(
            False,
            _PERSON,
            f"The person declined it.{told} Do not try another way to do the same thing.",
        )

    def _may_run(self, found: Any) -> bool:
        """Whether the programs of model/ may run here. The person sees which ones."""

        programs = sorted({f"model/{item.program}" for item in found.behaviours})
        return self._may_start("run_model", "Run these programs here:", programs)

    def _may_simulate(self, tool: str, tests: list[str]) -> bool:
        return self._may_start(tool, "Run these tests here:", tests)

    def _may_start(self, tool: str, text: str, what: list[str]) -> bool:
        if self._nobody_there:
            return False
        description = "\n".join([text, *what])
        about = {"tool": tool, "subject": ", ".join(what), "description": description}
        choice, note = self._wait_for("ask", choices=["once", "no"], **about)
        at = datetime.now(UTC).isoformat(timespec="seconds")
        where = self._step(ToolEvent(tool, {}, 0))
        told = {"kind": "answer", "tool": tool, "what": about["subject"], "choice": choice}
        signing(self.project)("answers", {**told, **where, "at": at})
        if choice == "no" and note:
            raise ValueError(f"the person did not allow this to run. They said: {note}")
        return choice == "once"

    def _question(self, question: str) -> str | None:
        if self._nobody_there:
            raise ValueError("Nobody is there to ask. Decide for yourself and say so.")
        choice, text = self._wait_for("question", text=question)
        return text or None if choice == "reply" else None

    def _wait_for(self, kind: str, **about: Any) -> tuple[str, str]:
        name = uuid.uuid4().hex[:12]
        future: Future[Any] = Future()
        with self._lock:
            self._waiting[name] = future
        self._show_output()
        self.events.keep(kind, id=name, **about)
        self._tell_state()
        if self._stopped.is_set():
            self._release("stopped")
        try:
            choice, text = future.result()
        finally:
            with self._lock:
                self._waiting.pop(name, None)
        self.events.keep("answered", id=name, choice=choice, text=text)
        self._tell_state()
        return choice, text

    def _waiting_for(self, name: str) -> Future[Any]:
        with self._lock:
            future = self._waiting.pop(name, None)
        if future is None:
            raise ValueError("this was answered already, or the agent no longer waits for it")
        return future

    def _release(self, choice: str) -> None:
        with self._lock:
            waiting, self._waiting = self._waiting, {}
        for future in waiting.values():
            future.set_result((choice, ""))

    # Small things.

    def _add(self, work: Callable[[], Any]) -> Future[Any]:
        done: Future[Any] = Future()
        with self._lock:
            self._pending += 1
        self._jobs.put((work, done))
        self._tell_state()
        return done

    def _finished(self) -> None:
        with self._lock:
            self._pending -= 1

    def _ask(self, work: Callable[[], Any]) -> Any:
        self._running_state()
        if self.busy:
            raise ValueError("the agent is working; stop it first or wait")
        return self._add(work).result(timeout=120)

    def _running_state(self) -> ReplState:
        self.wait_until_ready()
        return self._get()

    def _get(self) -> ReplState:
        if self._state is None:
            raise ValueError("this chat is closed")
        return self._state

    def _may_run_command(self, text: str, state: ReplState) -> None:
        name = text[1:].split(maxsplit=1)[0] if len(text) > 1 else ""
        if name in NOT_HERE:
            raise ValueError(f"/{name} belongs to the terminal; the page has a button for it")
        if f"/{name}" not in command_descriptions(state):
            raise ValueError(f"there is no command /{name}")

    def _turn(self, seq: int) -> dict[str, Any]:
        for event in self.events.kept:
            if event["seq"] == seq and event["type"] == "turn_start":
                return event
        raise ValueError(f"there is no turn {seq} in this chat")

    def _own_turn(self, seq: int) -> dict[str, Any]:
        start = self._turn(seq)
        if "copied" in start:
            raise ValueError("this was said in the chat that this one was forked from; fork again")
        if "elsewhere" in start:
            raise ValueError("the files this chat worked on then were removed with its fork")
        return start

    def _about_turn(self) -> dict[str, Any]:
        state = self._get()
        return {
            "prompt": self._prompt,
            "before": len(state.session.turns),
            "checkpoint": state.parts.checkpoints.turn,
            "model": state.config.model_ref,
            "counted_apart": True,
        }

    def _settings(self, state: ReplState) -> dict[str, Any]:
        return {"mode": state.parts.mode.value, "model": state.config.model_ref}

    def _tell_state(self) -> None:
        self.events.pass_on("state", **self.about())

    def _show_output(self) -> None:
        """What nailong would have printed, as one note for each of the two streams."""

        for stream, level in ((self._out, "info"), (self._err, "error")):
            # Created files are in the list of changes here; there is no /rewind to type.
            lines = stream.getvalue().splitlines()
            text = "\n".join(line for line in lines if "(/rewind removes them)" not in line)
            stream.seek(0)
            stream.truncate()
            if text.strip():
                self.events.keep("notice", text=text.strip("\n"), level=level)

    def _mode_to_start_with(self) -> str:
        used = [event["mode"] for event in self.events.kept if event["type"] == "settings"]
        return used[-1] if used else CONDITIONS[self.condition]

    def _close_what_was_left_open(self) -> None:
        """The program ended in the middle of a turn: say so instead of showing it as running."""

        turns = [e for e in self.events.kept if e["type"] in {"turn_start", "turn_end"}]
        if turns and turns[-1]["type"] == "turn_start":
            why = "The program that runs the agent was closed."
            self.events.keep("turn_end", status="interrupted", reason=why, seconds=0)


def _models(state: ReplState) -> list[str]:
    config = state.config
    offered = [
        f"{name}:{model}"
        for name, service in config.services.items()
        for model in service.get("models", [])
    ]
    named = [config.model_ref, config.small_model, *config.fallback_models, *offered]
    named += [] if config.services else config.prices
    return list(dict.fromkeys(name for name in named if name))
