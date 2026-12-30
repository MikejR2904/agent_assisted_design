"""The bytes that every report was made from, by their digest.

A digest alone says that a file was another one. To run the tool again on the files as they were,
their content is needed, and Git has only what was committed.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path

from nailong_agent_sdk.foundations.hashing import sha256_hex

KEPT = Path(".nailong/kept")
LARGEST = 20_000_000


def keep(root: Path, files: Mapping[str, str]) -> None:
    """Keep each file that still holds what its digest says."""

    for name, digest in files.items():
        held, path = root / KEPT / digest, root / name
        if held.is_file() or not path.is_file() or path.stat().st_size > LARGEST:
            continue
        content = path.read_bytes()
        if sha256_hex(content) == digest:
            held.parent.mkdir(parents=True, exist_ok=True)
            held.write_bytes(content)


def content_of(digest: str, places: Iterable[Path]) -> bytes | None:
    """The content with this digest from the first place that has it unchanged."""

    for place in places:
        path = place / digest
        if path.is_file() and sha256_hex(content := path.read_bytes()) == digest:
            return content
    return None
