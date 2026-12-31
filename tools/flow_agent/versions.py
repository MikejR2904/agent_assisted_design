"""Which version of a tool, a hook or a server was in use, and who switched it on.

Each switch and each start of a chat gets a line in ``.nailong/extensions/log.jsonl``, chained and
signed like the logs of the gates. The source of a tool is kept under its digest, so that what ran
then can still be read when the file has changed or is gone.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from nailong_agent_sdk.foundations.hashing import canonical_hash
from nailong_agent_sdk.starter.chain_log import ChainedLog
from nailong_cli.custom_tools import CustomTools, file_hash

from tools.flow_gates.signed import signing

LOG = Path(".nailong/extensions/log.jsonl")
HELD = Path(".nailong/extensions/held")


def log_of(project: Path) -> ChainedLog:
    return ChainedLog(project / LOG, "The log of extensions")


def about_tool(name: str, path: Path) -> dict[str, Any]:
    return {"what": "tool", "name": name, "digest": file_hash(path), "file": str(path)}


def about_hook(hook: dict[str, Any]) -> dict[str, Any]:
    told = {key: value for key, value in hook.items() if key != "enabled"}
    return {"what": "hook", "name": hook["event"], "digest": canonical_hash(told), **{"is": told}}


def about_server(name: str, spec: dict[str, Any]) -> dict[str, Any]:
    """What a server is, without the values of its variables and headers, which can be keys."""

    told = {
        key: spec[key]
        for key in ("command", "args", "cwd", "writes", "allow_tools", "deny_tools")
        if spec.get(key)
    }
    if spec.get("url"):
        place = urlsplit(str(spec["url"]))
        told["url"] = f"{place.scheme}://{place.hostname}{place.path}"
    told |= {key: sorted(spec[key]) for key in ("env", "headers") if spec.get(key)}
    return {"what": "server", "name": name, "digest": canonical_hash(told), **{"is": told}}


class Versions:
    def __init__(self, project: Path) -> None:
        self._project = project
        self._log = log_of(project)

    def switched(self, on: bool, about: dict[str, Any]) -> None:
        self._note({"kind": "on" if on else "off", **about})

    def in_use(self, chat: str, custom: CustomTools | None, config: Any) -> None:
        """Note what a chat starts with, when that is not what its last start noted."""

        found = []
        for name, source in (custom.sources if custom else {}).items():
            where, _, path = source.partition(": ")
            if where in {"user", "project"}:
                found.append(about_tool(name, Path(path)))
        found += [about_hook(hook) for hook in config.hooks]
        found += [about_server(name, spec) for name, spec in config.mcp_servers.items()]
        last = next(
            (
                line["with"]
                for line in reversed(self._log.read())
                if line["kind"] == "in use" and line["chat"] == chat
            ),
            [],
        )
        if found != last:
            self._note({"kind": "in use", "chat": chat, "with": found})

    def _note(self, record: dict[str, Any]) -> None:
        for item in record.get("with", [record]):
            if item.get("what") == "tool":
                self._hold(Path(item["file"]), item["digest"])
        at = datetime.now(UTC).isoformat(timespec="seconds")
        line = self._log.append({**record, "at": at})
        signing(self._project)("extensions", line)

    def _hold(self, path: Path, digest: str) -> None:
        kept = self._project / HELD / f"{digest}.py"
        if not kept.is_file() and path.is_file():
            kept.parent.mkdir(parents=True, exist_ok=True)
            kept.write_bytes(path.read_bytes())
