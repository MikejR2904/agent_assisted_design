"""The helpers the agent of a chat can hand work to, and where each one is kept.

A helper is a Markdown file. In ``~/.config/nailong/agents`` it is there in every folder, in
``.nailong/agents`` only in that folder, and it can be copied from one to the other. Files in the
``.claude/agents`` folders are used too and are left as they are.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from nailong_agent_sdk.starter.skill_files import parse_frontmatter
from nailong_cli.agent_files import agent_roots, read_agent_file, tool_level
from nailong_cli.config import SUBAGENT_TOOLS
from nailong_cli.storage import atomic_write

PLACES = {
    "user": "everywhere",
    "project": "here",
    "user (~/.claude)": "claude everywhere",
    "project (.claude)": "claude here",
}
NAME = re.compile(r"[a-z][a-z0-9_-]{0,40}")
MOST_STEPS = 200


def helpers(project: Path, home: Path, written: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Every helper, with the one that counts when a name is used twice. ``written`` are those of
    the settings file, which count before all files."""

    found: list[dict[str, Any]] = []
    for source, root in agent_roots(project, home):
        for path in sorted(root.glob("*.md")) if root.is_dir() else []:
            item: dict[str, Any] = {"place": PLACES[source], "file": str(path), "problem": ""}
            try:
                name, spec = read_agent_file(path, source)
            except (OSError, ValueError) as error:
                found.append({**item, "name": path.stem, "problem": str(error)})
                continue
            found.append({**item, **_shown(name, spec)})
    for name, spec in written.items():
        found.append({"place": "settings", "file": "", "problem": "", **_shown(name, spec)})
    last = {item["name"]: index for index, item in enumerate(found) if not item["problem"]}
    return [{**item, "counts": last.get(item["name"]) == index} for index, item in enumerate(found)]


def save(project: Path, home: Path, given: dict[str, Any]) -> None:
    """Write a helper. ``new`` says that no helper of this name is expected to be there."""

    name = str(given.get("name") or "").strip()
    if not NAME.fullmatch(name):
        raise ValueError("a name has small letters, digits, - and _, and starts with a letter")
    description = " ".join(str(given.get("description") or "").split())
    instructions = str(given.get("instructions") or "").strip()
    if not description or not instructions:
        raise ValueError("say when to use the helper and what it should do")
    level = given.get("tools")
    if level not in SUBAGENT_TOOLS:
        raise ValueError(f"tools must be one of {', '.join(SUBAGENT_TOOLS)}")
    steps = given.get("steps")
    if steps is not None and (
        isinstance(steps, bool) or not isinstance(steps, int) or not 1 <= steps <= MOST_STEPS
    ):
        raise ValueError(f"steps must be a whole number from 1 to {MOST_STEPS}")
    path = _held(project, home, given.get("place"), name)
    if path is not None and given.get("new") is not False:
        raise ValueError(f"there is a helper {name} in this place already")
    about: dict[str, Any] = {}
    if path is None:
        path = _folder(project, home, given.get("place")) / f"{name}.md"
    else:
        about = parse_frontmatter(path.read_text("utf-8"), str(path))[0]
    before = about.get("tools")
    about |= {
        "name": about.get("name", name),
        "description": description,
        "tools": before if before and tool_level(before, "") == level else level,
        "model": str(given.get("model") or "").strip() or None,
        "steps": steps,
    }
    header = yaml.safe_dump(
        {key: value for key, value in about.items() if value is not None},
        sort_keys=False,
        allow_unicode=True,
        width=1000,
    )
    atomic_write(path, f"---\n{header}---\n\n{instructions}\n")


def remove(project: Path, home: Path, place: str, name: str) -> None:
    path = _held(project, home, place, name)
    if path is None:
        raise ValueError(f"there is no helper {name} in this place")
    path.unlink()


def _folder(project: Path, home: Path, place: Any) -> Path:
    if place not in {"everywhere", "here"}:
        raise ValueError('a helper is kept "everywhere" or "here"')
    return next(r for source, r in agent_roots(project, home) if PLACES[source] == place)


def _held(project: Path, home: Path, place: Any, name: str) -> Path | None:
    """The file of a helper. A broken file goes by its own name, so that it can be removed."""

    folder = _folder(project, home, place)
    for path in sorted(folder.glob("*.md")) if folder.is_dir() else []:
        try:
            held = read_agent_file(path, "user")[0]
        except (OSError, ValueError):
            held = path.stem
        if held == name.replace("-", "_") or path.stem == name:
            return path
    return None


def _shown(name: str, spec: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": name,
        "description": spec["description"],
        "instructions": spec["instructions"],
        "tools": spec.get("tools", "read-only"),
        "model": spec.get("model", ""),
        "steps": spec.get("steps"),
    }
