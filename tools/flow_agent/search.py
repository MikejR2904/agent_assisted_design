"""Find words in what was said in every chat of some folders."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .copies import chat_files, root_of
from .events import read_events

MOST_CHATS = 40
MOST_PLACES = 3
AROUND = 60
SHORTEST = 2


def search(folders: dict[str, Path], asked: str) -> list[dict[str, Any]]:
    """Chats in which every word of ``asked`` occurs, the last one first. ``folders`` maps the name
    the page has for a folder to where it is."""

    words = asked.lower().split()
    if len("".join(words)) < SHORTEST:
        raise ValueError(f"give at least {SHORTEST} letters to look for")
    found, seen = [], set()
    for name, folder in folders.items():
        for path in chat_files(folder) if folder.is_dir() else []:
            if path in seen:
                continue
            seen.add(path)
            if hit := _in(path, words):
                copy = root_of(path.parents[2])[1]
                found.append({**hit, "workspace": name if copy is None else f"{name}#{copy}"})
    return sorted(found, key=lambda hit: hit["at"], reverse=True)[:MOST_CHATS]


def _in(path: Path, words: list[str]) -> dict[str, Any] | None:
    events = read_events(path)
    # A fork repeats what was said before it. That is found in the first chat.
    said = [e for e in events if e["type"] in {"user", "text"} and "copied" not in e]
    texts = [(event, " ".join(event["text"].split())) for event in said]
    whole = "\n".join(text for _, text in texts).lower()
    if not all(word in whole for word in words):
        return None
    places = []
    for event, text in texts:
        at = min((i for word in words if (i := text.lower().find(word)) >= 0), default=-1)
        if at >= 0 and len(places) < MOST_PLACES:
            start, end = max(0, at - AROUND), at + AROUND * 2
            cut = f"{'…' if start else ''}{text[start:end]}{'…' if end < len(text) else ''}"
            who = "you" if event["type"] == "user" else "agent"
            places.append({"seq": event["seq"], "who": who, "text": cut})
    first = next((text for event, text in texts if event["type"] == "user"), "")
    return {"id": path.stem, "title": first[:80], "at": events[-1]["at"], "places": places}
