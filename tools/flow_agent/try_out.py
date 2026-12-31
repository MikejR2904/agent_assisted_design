"""Try a tool, a hook or an MCP server once, before an agent may use it.

A tool and a hook run in a copy of the folder that is thrown away, and without the keys of the
person. This is no wall: code that names a full path still reaches what is there.
"""

from __future__ import annotations

import asyncio
import io
import json
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from nailong_agent_sdk.foundations.contracts import ToolExecutionResult
from nailong_agent_sdk.starter import ToolEvent, connect_mcp
from nailong_cli.console import Console
from nailong_cli.custom_tools import read_tools
from nailong_cli.hook_protocol import tool_matches
from nailong_cli.hooks import LIFECYCLE_EVENTS, LifecycleHooks, build_hooks, hook_environment
from nailong_cli.mcp_config import servers_from_table

from .copies import digests, files_of
from .fence import GUARDED, folder_of

REPOSITORY = Path(__file__).parents[2]
SECONDS = 60
MOST_FILES = 5_000
MOST_BYTES = 200_000_000
LONGEST = 20_000


@contextmanager
def copy_of(project: Path) -> Iterator[Path]:
    names = files_of(project)
    size = sum((project / name).stat().st_size for name in names)
    if len(names) > MOST_FILES or size > MOST_BYTES:
        raise ValueError(
            f"{project} has {len(names)} files with {size / 1e6:.0f} MB, too much to copy for a "
            f"try: at most {MOST_FILES} files and {MOST_BYTES / 1e6:.0f} MB"
        )
    with tempfile.TemporaryDirectory(prefix="nailong-try-", ignore_cleanup_errors=True) as made:
        copy = Path(made) / project.name
        copy.mkdir()
        for name in names:
            (copy / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(project / name, copy / name)
        yield copy


def look_inside(file: Path, project: Path) -> dict[str, Any]:
    """Load a file of tools in a process of its own, to see that it loads."""

    return _in_a_process(file, project, {})


def try_tool(file: Path, project: Path, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    with copy_of(project) as copy:
        before = digests(copy)
        found = _in_a_process(file, copy, {"tool": name, "arguments": arguments})
        writes = {folder_of(item) for item in found.pop("writes") or ()}
        return {**found, "files": _files(before, digests(copy), writes)}


def _files(
    before: Mapping[str, str], now: Mapping[str, str], writes: set[str]
) -> list[dict[str, Any]]:
    """What changed. ``fits`` is false for a folder of the flow that the tool does not name."""

    return [
        {
            "path": path,
            "how": "created" if path not in before else "changed" if path in now else "deleted",
            "fits": folder_of(path) not in GUARDED or folder_of(path) in writes,
        }
        for path in sorted({*before, *now})
        if before.get(path) != now.get(path)
    ]


def _in_a_process(file: Path, project: Path, asked: dict[str, Any]) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="nailong-try-", ignore_cleanup_errors=True) as made:
        told = Path(made) / "told.json"
        command = [sys.executable, "-m", "tools.flow_agent.try_out", file, project, told]
        env = {
            **hook_environment(),
            "PYTHONPATH": str(REPOSITORY),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONIOENCODING": "utf-8",
        }
        try:
            ran = subprocess.run(
                [str(item) for item in command],
                input=json.dumps(asked).encode(),
                cwd=project,
                env=env,
                capture_output=True,
                timeout=SECONDS,
            )
        except subprocess.TimeoutExpired as error:
            raise ValueError(f"{file.name} was not done after {SECONDS} seconds") from error
        if not told.is_file():
            said = ran.stderr.decode("utf-8", errors="replace").strip()
            raise ValueError(f"{file.name} ended before it answered: {said[-1000:]}")
        found = json.loads(told.read_text("utf-8"))
        if problem := found.get("problem"):
            raise ValueError(problem)
        return found


def main(file: Path, project: Path, told: Path) -> None:
    """What runs in the process of its own."""

    asked = json.loads(sys.stdin.buffer.read())
    try:
        found = _load_and_run(file, project, asked)
    except Exception as error:
        found = {"problem": f"{file.name} does not load: {type(error).__name__}: {error}"}
    told.write_text(json.dumps(found, default=str), "utf-8")


def _load_and_run(file: Path, project: Path, asked: dict[str, Any]) -> dict[str, Any]:
    tools, writes = read_tools(file, project)
    named = {item.name: item for item in tools}
    if "tool" not in asked:
        return {"tools": sorted(named), "writes": writes}
    if asked["tool"] not in named:
        return {"problem": f"{file.name} has no tool {asked['tool']}, only {sorted(named)}"}
    result = asyncio.run(named[asked["tool"]].run(asked["arguments"]))
    output = result.error if result.error else result.output
    text = output if isinstance(output, str) else json.dumps(output, indent=2, ensure_ascii=False)
    return {"status": result.status, "output": text[:LONGEST], "writes": writes}


# Hooks.


def try_hook(
    hook: dict[str, Any], project: Path, tool: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    """Run a hook as a chat would, and say what the chat would do then."""

    out = io.StringIO()
    console = Console(io.StringIO(), out, out, color=False, interactive=False)
    if hook["event"] not in LIFECYCLE_EVENTS and not tool_matches(hook, tool):
        return {
            "ran": False,
            "blocks": False,
            "output": f"It does not run for {tool}.",
            "files": [],
        }
    with copy_of(project) as copy:
        before = digests(copy)
        blocks, output = asyncio.run(_run_hook(hook, copy, console, tool, arguments))
        files = _files(before, digests(copy), set())
    text = "\n".join(filter(None, [output.strip(), out.getvalue().strip()]))
    return {"ran": True, "blocks": blocks, "output": text[:LONGEST], "files": files}


async def _run_hook(
    hook: dict[str, Any], project: Path, console: Console, tool: str, arguments: dict[str, Any]
) -> tuple[bool, str]:
    if hook["event"] in LIFECYCLE_EVENTS:
        given = {"prompt": "A try of this hook", "message": "A try of this hook", "tool": tool}
        results = await LifecycleHooks((hook,), project).run(hook["event"], **given)
        stops = hook["event"] == "prompt_submit" and any(not good for good, _ in results)
        return stops, "\n".join(text for _, text in results)
    before, after = build_hooks((hook,), project, console)
    for item in before:
        refused = await item(ToolEvent(tool, arguments, 0))
        if refused:
            return True, str(refused)
    status = "failed" if hook["event"] == "tool_failed" else "succeeded"
    result = ToolExecutionResult(status=status, output="", error=None)
    for item in after:
        await item(ToolEvent(tool, arguments, 0, result=result))
    return False, ""


# MCP servers.


def try_server(name: str, spec: dict[str, Any]) -> list[dict[str, str]]:
    """Connect to a server and list its tools. Nothing is called."""

    async def look() -> list[dict[str, str]]:
        found = await connect_mcp(servers_from_table({name: spec}))
        try:
            about = {item.name: item.description for item in found.definitions}
            return [
                {"name": tool, "description": about[full]}
                for full, (_, tool) in found.routes.items()
            ]
        finally:
            await found.aclose()

    async def in_time() -> list[dict[str, str]]:
        return await asyncio.wait_for(look(), SECONDS)

    try:
        return asyncio.run(in_time())
    except TimeoutError as error:
        raise ValueError(f"{name} did not answer within {SECONDS} seconds") from error
    except (ConnectionError, OSError) as error:
        raise ValueError(str(error)) from error


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:4]))
