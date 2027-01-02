"""Holds the tools a person added, and those of MCP servers, to the gates of the chip.

Such a tool is code of its own, so nothing in its arguments says what it writes. It says so once,
with ``WRITES = ["rtl"]`` in its file or in the settings of its server. A folder it names must be
open before it runs. What it changed in the folders of the flow without saying so, or in one that
only the flow writes, is put back afterwards and the call fails.
"""

from __future__ import annotations

import dataclasses
import functools
import inspect
import os
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from nailong_agent_sdk.foundations.contracts import ToolExecutionResult
from nailong_agent_sdk.starter import McpTools

OPENED_BY = {
    "rtl": "write_rtl",
    "tb": "write_testbench",
    "formal": "write_testbench",
    "constraints": "write_constraints",
    "model": "write_model",
}
MADE_BY_THE_FLOW = ("reports", "netlist", "layout", ".gates")
ONLY_THE_FLOW = ("specifications", *MADE_BY_THE_FLOW)
GUARDED = (*OPENED_BY, *ONLY_THE_FLOW)
LARGEST_KEPT = 32 * 1024 * 1024


def folder_of(path: str) -> str:
    parts = [part for part in Path(path).parts if part not in {".", "/", "\\"}]
    return parts[0].lower() if parts else ""


def cannot_write(writes: Iterable[str]) -> str:
    """Why no added tool may write to these folders, or nothing."""

    for item in writes:
        if Path(item).is_absolute() or ".." in Path(item).parts or not folder_of(item):
            return f"{item}: name a folder inside the project"
        if folder_of(item) in ONLY_THE_FLOW:
            return f"{item}/ is written by the tools of the flow and by nothing else"
    return ""


@dataclass(frozen=True)
class Held:
    size: int
    at: int
    content: bytes | None


@dataclass(eq=False)
class Running:
    name: str
    folders: set[str]
    held: dict[str, Held]
    # Folders that other tools were free to write to while this one ran.
    others: set[str] = field(default_factory=set)


class Fence:
    """``writes_of`` says which folders a tool names, None when it does not say. ``refused`` asks
    the gates about one of the tools in OPENED_BY."""

    def __init__(
        self,
        project: Path,
        writes_of: Callable[[str], tuple[str, ...] | None],
        refused: Callable[[str, str], str | None],
    ) -> None:
        self._project = project
        self._writes_of = writes_of
        self._refused = refused
        self._running: list[Running] = []
        self._lock = threading.Lock()

    def shut(self, name: str) -> str | None:
        """Why the tool may not run now: a folder it writes to is not open."""

        writes = self._writes_of(name) or ()
        if problem := cannot_write(writes):
            return f'"{name}" cannot be used here: {problem}'
        for folder in {folder_of(item) for item in writes} & set(OPENED_BY):
            if refused := self._refused(OPENED_BY[folder], folder):
                return f'"{name}" writes to {folder}/. {refused}'
        return None

    def others_write(self, folders: Iterable[str]) -> None:
        """Tell the tools that run now that something else may write to these folders."""

        with self._lock:
            for item in self._running:
                item.others.update(folders)

    def start(self, name: str) -> Running:
        named = {folder_of(item) for item in self._writes_of(name) or ()}
        mine = Running(name, named & set(OPENED_BY), self._look())
        with self._lock:
            for item in self._running:
                item.others |= mine.folders
                mine.others |= item.folders
            self._running.append(mine)
        return mine

    def end(self, mine: Running) -> str:
        """Put back what the tool was not free to change, and say what that was."""

        with self._lock:
            self._running.remove(mine)
        free = mine.folders | mine.others
        now = self._look()
        changed = sorted(
            path
            for path in {*mine.held, *now}
            if folder_of(path) not in free and mine.held.get(path) != now.get(path)
        )
        if not changed:
            return ""
        stayed = [path for path in changed if not self._put_back(path, mine.held.get(path))]
        told = (
            f'"{mine.name}" changed {_some(changed)}, which it does not say it writes to or which '
            "only the tools of the flow write. "
        )
        if stayed:
            return told + f"This could not be put back: {_some(stayed)}. Tell the person."
        return told + "It was put back."

    def around(self, item: Any) -> Any:
        """The same tool, or the same group of an MCP server, inside the fence."""

        if isinstance(item, McpTools):
            values = {part.name: getattr(item, part.name) for part in dataclasses.fields(item)}
            return FencedMcp(**values, fence=self)
        return dataclasses.replace(item, function=self._fenced(item.name, item.function))

    def _fenced(self, name: str, function: Callable[..., Any]) -> Callable[..., Any]:
        if inspect.iscoroutinefunction(function):

            @functools.wraps(function)
            async def later(**values: Any) -> Any:
                mine = self.start(name)
                try:
                    result = await function(**values)
                finally:
                    problem = self.end(mine)
                    if problem:
                        raise PermissionError(problem)
                return result

            return later

        @functools.wraps(function)
        def now(**values: Any) -> Any:
            mine = self.start(name)
            try:
                result = function(**values)
            finally:
                problem = self.end(mine)
                if problem:
                    raise PermissionError(problem)
            return result

        return now

    def _look(self) -> dict[str, Held]:
        found = {}
        for top in self._project.iterdir():
            if top.name.lower() not in GUARDED or not top.is_dir():
                continue
            for folder, _, names in os.walk(top):
                for name in names:
                    path = Path(folder) / name
                    about = path.stat()
                    small = about.st_size <= LARGEST_KEPT
                    found[path.relative_to(self._project).as_posix()] = Held(
                        about.st_size,
                        0 if small else about.st_mtime_ns,
                        path.read_bytes() if small else None,
                    )
        return found

    def _put_back(self, path: str, held: Held | None) -> bool:
        target = self._project / path
        if held is None:
            target.unlink(missing_ok=True)
            self._drop_empty(target.parent)
            return True
        if held.content is None:
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(held.content)
        return True

    def _drop_empty(self, folder: Path) -> None:
        while folder != self._project and not any(folder.iterdir()):
            folder.rmdir()
            folder = folder.parent


@dataclass(frozen=True)
class FencedMcp(McpTools):
    fence: Fence

    async def run(self, name: str, call_arguments: dict[str, Any]) -> ToolExecutionResult:
        mine = self.fence.start(name)
        try:
            result = await super().run(name, call_arguments)
        finally:
            problem = self.fence.end(mine)
        return ToolExecutionResult(status="failed", error=problem) if problem else result


def _some(paths: list[str]) -> str:
    more = f" and {len(paths) - 5} more" if len(paths) > 5 else ""
    return ", ".join(paths[:5]) + more
