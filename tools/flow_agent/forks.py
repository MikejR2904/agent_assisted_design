"""The forks of a folder side by side: which came from which, what each reached and what it cost.

A number is shown only when a report gives it that fits the files of its fork as they are now. One
that nobody measured is None.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

from .board import board
from .copies import (
    CHATS,
    COPIES,
    FILES,
    chat_files,
    choices,
    digests,
    keep,
    last_kept,
    listed,
    plan,
    root_of,
)
from .events import read_events
from .usage import usage


def forks(project: Path) -> dict[str, Any]:
    root, here = root_of(project)
    chats = [_chat(path) for path in chat_files(root)]
    known = {chat["id"] for chat in chats}
    has_forks = {chat["parent"] for chat in chats}
    shown = [c for c in chats if c["parent"] or c["id"] in has_forks]
    for chat in shown:
        chat["parent"] = chat["parent"] if chat["parent"] in known else None
    copies = listed(root)
    folders = []
    if copies:
        base = digests(root)
        folders = [_folder(root, None, base)]
        folders += [_folder(root, told, base) for told in copies if told["state"] == "open"]
    last = last_kept(root)
    return {
        "here": here,
        "chats": sorted(shown, key=lambda chat: chat["at"]),
        "folders": folders,
        "removed": [
            {"id": c["id"], "at": c["removed_at"], "files": len(c["differed"])}
            for c in copies
            if c["state"] == "removed"
        ],
        "choices": [_choice(record) for record in reversed(choices(root))],
        "can_take_back": last is not None,
    }


def keep_fork(project: Path, name: str, digest: str, reason: str) -> None:
    """Keep one, and put the numbers of every fork that was there into the record of the choice."""

    root, _ = root_of(project)
    seen = [
        {
            "copy": folder["copy"],
            "gates": folder["gates"],
            "reports": folder["reports"],
            "numbers": {n["name"]: n["value"] for n in folder["numbers"] if n["value"] is not None},
            "usd": folder["usd"],
        }
        for folder in forks(root)["folders"]
    ]
    keep(root, name, digest, reason, seen)


def look_at(project: Path, name: str) -> dict[str, Any]:
    return plan(root_of(project)[0], name)


def _folder(root: Path, told: dict[str, Any] | None, base: dict[str, str]) -> dict[str, Any]:
    folder = root if told is None else root / COPIES / told["id"] / FILES
    state = board(folder)
    reports = [
        {**report, "gate": gate["id"]} for gate in state["gates"] for report in gate["reports"]
    ]
    spent = usage(folder, [p for p in (folder / CHATS).glob("*.jsonl") if not _moved(p)])["total"]
    found: dict[str, Any] = {
        "copy": told and told["id"],
        "chat": told and told["chat"],
        "at": told and told["at"],
        "branch": told and told["branch"],
        "changed": None,
        "in_force": state["in_force"],
        "gates": [sum(gate["open"] for gate in state["gates"]), len(state["gates"])],
        "reports": [sum(report["state"] == "good" for report in reports), len(reports)],
        "numbers": [
            {**number, "report": report["name"], "gate": report["gate"], "state": report["state"]}
            for report in reports
            for number in report["numbers"]
        ],
        "usd": spent["usd"],
        "unpriced": spent["unpriced"],
        "turns": spent["turns"],
        "seconds": spent["seconds"],
    }
    if told is not None:
        there = digests(folder)
        names = {*base, *there}
        names = {n for n in names if base.get(n) != there.get(n) and not n.startswith(".gates/")}
        found["changed"] = sorted(names)
    return found


def _chat(path: Path) -> dict[str, Any]:
    events = read_events(path)
    said = [event for event in events if event["type"] == "user"]
    own = [event for event in said if "copied" not in event] or said
    forked = next((e for e in reversed(events) if e["type"] == "forked" and "copied" not in e), {})
    kinds: dict[str, int] = defaultdict(int)
    for event in events:
        kinds[event["type"]] += "copied" not in event
    return {
        "id": path.stem,
        "title": " ".join(own[0]["text"].split())[:80] if own else "",
        "at": forked.get("at") or (events[0]["at"] if events else ""),
        "last": events[-1]["at"] if events else "",
        "parent": forked.get("chat"),
        "whole": forked.get("turn") is None,
        "copy": root_of(path.parents[2])[1],
        "had_files": forked.get("copy"),
        "messages": kinds["user"],
    }


def _moved(path: Path) -> bool:
    """The files of this chat were removed. What it cost was not spent on this folder."""

    return any("elsewhere" in event for event in read_events(path))


def _choice(record: dict[str, Any]) -> dict[str, Any]:
    return {key: record.get(key) for key in ("kind", "copy", "reason", "at", "instead_of")} | {
        "files": len(record.get("files") or record.get("differed") or [])
    }
