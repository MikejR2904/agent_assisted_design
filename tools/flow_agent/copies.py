"""Copies of a folder, so that chats can try different designs at the same time.

A copy lies in ``.nailong/copies/ID/files`` of the folder it was made from. In a folder with a Git
repository it is a worktree on a branch of its own. The bytes of every file are copied, with what is
not committed yet, because the gates compare bytes and Git may change line ends.

Keeping a copy makes the folder like the copy, file by file. Nothing is merged: a merged design is
one that no tool has measured, so the numbers that led to the choice would not be its numbers. What
is replaced is saved first and can be put back.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import uuid
import zipfile
from collections.abc import Iterable
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from nailong_agent_sdk.foundations.hashing import canonical_hash, sha256_hex
from nailong_agent_sdk.starter.chain_log import ChainedLog
from nailong_cli.checkpoints import SKIPPED_DIRECTORIES
from nailong_cli.journal import Journal, project_journals

from tools.flow_gates.signed import signing

KEPT = Path(".nailong")
COPIES = KEPT / "copies"
CHOICES = COPIES / "choices.jsonl"
CHATS = KEPT / "chats"
SESSIONS = KEPT / "workspace/.agent-sessions"
FILES, ABOUT, BEFORE, LAST, RECORD = "files", "about.json", "before.zip", "last.zip", "record"
# Git may be told to ignore these, but the gates read them.
OF_THE_FLOW = (".gates", "reports", "netlist", "layout", "activity")
GATE_LOGS = (
    ".gates/log.jsonl", ".gates/lessons.jsonl", ".gates/causes.jsonl", ".gates/runs.jsonl",
)  # fmt: skip
PEOPLE = ".gates/people.yaml"
# Records of work that was done elsewhere. A copy begins its own.
LEFT_BEHIND = {
    "backups", "chats", "checkpoints", "claims", "clipboard", "copies", "events", "exports",
    "forge", "jobs", "kept", "schedules", "small-tasks.jsonl", "tasks", "workspace",
}  # fmt: skip
MOST_FILES = 20_000
MOST_BYTES = 1_000_000_000
ME = ["-c", "user.name=Nailong", "-c", "user.email=agent@nailong.local"]


def root_of(project: Path) -> tuple[Path, str | None]:
    """The folder a copy was made from, with the name of the copy. None for a folder itself."""

    folder = project.resolve()
    if folder.name == FILES and folder.parents[1].parts[-2:] == COPIES.parts:
        return folder.parents[3], folder.parent.name
    return folder, None


def place(root: Path, name: str) -> Path:
    if not name.isalnum() or not (root / COPIES / name / ABOUT).is_file():
        raise ValueError(f"there is no fork {name} with files of its own")
    return root / COPIES / name


def about(root: Path, name: str) -> dict[str, Any]:
    return json.loads((place(root, name) / ABOUT).read_text("utf-8"))


def listed(root: Path) -> list[dict[str, Any]]:
    """Every copy that was made here, the oldest first, also those whose files are gone."""

    found = [about(root, path.parent.name) for path in (root / COPIES).glob(f"*/{ABOUT}")]
    return sorted(found, key=lambda item: item["at"])


def chat_files(root: Path) -> list[Path]:
    """The record of every chat that was held in a folder or in a copy of it."""

    places = [root / CHATS, *(root / COPIES).glob(f"*/{FILES}/{CHATS.as_posix()}")]
    return sorted(path for folder in places for path in folder.glob("*.jsonl"))


def files_of(project: Path) -> list[str]:
    """The files that make up a folder: what Git knows or would add, and what the gates read."""

    found: set[str] = set()
    if (project / ".git").exists():
        out = _git(project, "ls-files", "-coz", "--exclude-standard")
        found = {name for name in out.split("\0") if name and not name.startswith(".nailong/")}
        for name in OF_THE_FLOW:
            found |= set(_walk(project, project / name))
    else:
        found = set(_walk(project, project))
    return sorted(name for name in found if (project / name).is_file())


def _walk(project: Path, start: Path) -> Iterable[str]:
    for folder, folders, names in os.walk(start):
        folders[:] = [name for name in folders if name not in SKIPPED_DIRECTORIES]
        for name in names:
            yield (Path(folder) / name).relative_to(project).as_posix()


def digests(project: Path) -> dict[str, str]:
    return {name: sha256_hex((project / name).read_bytes()) for name in files_of(project)}


def make(
    project: Path, chat: str, sessions: Iterable[str], earlier: dict[str, bytes | None]
) -> dict[str, Any]:
    """Copy a folder for ``chat``. ``earlier`` holds files as they were before some message, None
    for one that was not there yet."""

    root, parent = root_of(project)
    names = files_of(project)
    size = sum((project / name).stat().st_size for name in names)
    if len(names) > MOST_FILES or size > MOST_BYTES:
        raise ValueError(
            f"{project} has {len(names)} files with {size / 1e6:.0f} MB, too much to copy for a "
            f"fork: at most {MOST_FILES} files and {MOST_BYTES / 1e6:.0f} MB. Let .gitignore name "
            "what a chat does not need."
        )
    name = uuid.uuid4().hex[:8]
    folder = root / COPIES / name
    target = folder / FILES
    folder.mkdir(parents=True)
    try:
        branch = _begin_git(root, project, target, name)
        for item in names:
            _put(target / item, (project / item).read_bytes())
        for item, content in earlier.items():
            if content is None:
                (target / item).unlink(missing_ok=True)
            else:
                _put(target / item, content)
        _end_git(target, branch)
        _take_along(project, target, sessions)
        told = {
            "id": name,
            "chat": chat,
            "from": parent,
            "at": _now(),
            "branch": branch,
            "state": "open",
            "start": digests(root),
        }
        _write(folder, told)
    except BaseException:
        with suppress(ValueError, OSError):
            _drop(root, target)
        shutil.rmtree(folder, onexc=_force)
        raise
    return told


def _take_along(project: Path, target: Path, sessions: Iterable[str]) -> None:
    held = project / KEPT
    (target / KEPT).mkdir(exist_ok=True)
    if held.is_dir():
        for item in held.iterdir():
            if item.name not in LEFT_BEHIND:
                copy = shutil.copytree if item.is_dir() else shutil.copy2
                copy(item, target / KEPT / item.name)
    _settle_journals(project, target)
    for name in sessions:
        _put(
            target / SESSIONS / f"{name}.jsonl", (project / SESSIONS / f"{name}.jsonl").read_bytes()
        )
    if (project / KEPT / "workspace/notes").is_dir():
        shutil.copytree(project / KEPT / "workspace/notes", target / KEPT / "workspace/notes")


# Keeping one.


def plan(root: Path, name: str) -> dict[str, Any]:
    """What keeping a copy would do to the folder. ``lost`` are files that somebody changed in the
    folder since the copy was made, so their present state is replaced too."""

    told = about(root, name)
    if told["state"] != "open":
        raise ValueError(f"the files of fork {name} are gone")
    here, there = digests(root), digests(root / COPIES / name / FILES)
    apart = {*GATE_LOGS, PEOPLE}
    write = sorted(n for n, digest in there.items() if here.get(n) != digest and n not in apart)
    delete = sorted(n for n in here if n not in there and n not in apart)
    start = told["start"]
    return {
        "write": write,
        "delete": delete,
        "lost": [n for n in sorted([*write, *delete]) if here.get(n) != start.get(n)],
        "digest": canonical_hash({"here": here, "there": there}),
    }


def keep(root: Path, name: str, digest: str, reason: str, numbers: Any) -> dict[str, Any]:
    """Make the folder like the copy. ``digest`` is that of the plan the person looked at."""

    if not reason.strip():
        raise ValueError("say why you keep this one")
    planned = plan(root, name)
    if planned["digest"] != digest:
        raise ValueError("a file changed since you looked at it; look again")
    _learned_can_be_added(root)
    folder = root / COPIES / name
    source = folder / FILES
    touched = [*planned["write"], *planned["delete"]]
    _save(folder / BEFORE, root, touched)
    for item in planned["write"]:
        _put(root / item, (source / item).read_bytes())
    for item in planned["delete"]:
        (root / item).unlink()
    before = len(ChainedLog(root / GATE_LOGS[0], "The gate log").read())
    _add_gate_records(root, source, name)
    unread = _add_what_was_learned(root, source)
    now = digests(root)
    return _note(
        root,
        {
            "kind": "kept",
            "copy": name,
            "not_learned": unread,
            "reason": reason.strip(),
            "instead_of": [
                c["id"] for c in listed(root) if c["id"] != name and c["state"] == "open"
            ],
            "files": {item: now.get(item) for item in touched},
            "lost": planned["lost"],
            "gate_records": before,
            "numbers": numbers,
        },
    )


def last_kept(root: Path) -> dict[str, Any] | None:
    """The last choice, as long as it was not taken back."""

    records = [r for r in _choices(root).read() if r["kind"] in {"kept", "taken back"}]
    return records[-1] if records and records[-1]["kind"] == "kept" else None


def take_back(root: Path) -> list[str]:
    """Put back what the last choice replaced, unless those files changed again since."""

    last = last_kept(root)
    if last is None:
        raise ValueError("there is no choice to take back")
    now = digests(root)
    if changed := [n for n, digest in last["files"].items() if now.get(n) != digest]:
        raise ValueError(f"these files changed since you kept the fork: {', '.join(changed[:5])}")
    with zipfile.ZipFile(root / COPIES / last["copy"] / BEFORE) as saved:
        held = set(saved.namelist())
        for item in last["files"]:
            if item in held:
                _put(root / item, saved.read(item))
            else:
                (root / item).unlink(missing_ok=True)
    _reports_from_before(root, last["gate_records"])
    _note(root, {"kind": "taken back", "copy": last["copy"], "files": sorted(last["files"])})
    return sorted(last["files"])


# Removing one.


def remove(root: Path, name: str) -> dict[str, Any]:
    """Remove the files of a copy. Its chats go on in the folder, and what they did stays on
    record, with the files in which the copy differed."""

    told = about(root, name)
    if told["state"] != "open":
        raise ValueError(f"the files of fork {name} are gone already")
    _learned_can_be_added(root)
    folder = root / COPIES / name
    source = folder / FILES
    planned = plan(root, name)
    _save(folder / LAST, source, planned["write"])
    unread = _add_what_was_learned(root, source)
    for path in (source / CHATS).glob("*.jsonl"):
        lines = [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]
        text = "".join(_line({**line, "elsewhere": name}) for line in lines)
        _put(root / CHATS / path.name, text.encode())
    for path in (source / SESSIONS).glob("*.jsonl"):
        here, content = root / SESSIONS / path.name, path.read_bytes()
        if not here.exists() or content.startswith(here.read_bytes()):
            _put(here, content)
    shutil.move(source / KEPT, folder / RECORD)
    if (source / ".gates").is_dir():
        shutil.move(source / ".gates", folder / RECORD / "gates")
    branch = _drop(root, source)
    if source.exists():
        shutil.rmtree(source, onexc=_force)
    told |= {"state": "removed", "removed_at": _now(), "differed": planned["write"]}
    told |= {"branch": branch, "not_learned": unread}
    _write(folder, told)
    _note(root, {"kind": "removed", "copy": name, "differed": planned["write"]})
    return told


def _add_gate_records(root: Path, source: Path, name: str) -> None:
    """What the gates of the copy recorded, after what both have in common. Only for a copy that is
    kept: the last record of a report counts, and it has to be about the report that is there."""

    sign = signing(root)
    for item in GATE_LOGS[:3]:
        log = ChainedLog(root / item, f"The log {item}")
        known = {_plain(record) for record in log.read()}
        for record in ChainedLog(source / item, f"The log {item} of fork {name}").read():
            if _plain(record) not in known:
                added = log.append({**_bare(record), "from_fork": record.get("from_fork", name)})
                sign(Path(item).stem, added)
    _add_lines(root / GATE_LOGS[3], source / GATE_LOGS[3])
    if (source / PEOPLE).is_file() and not (root / PEOPLE).is_file():
        _put(root / PEOPLE, (source / PEOPLE).read_bytes())


def _reports_from_before(root: Path, count: int) -> None:
    """Let the records of the first ``count`` be the last ones again. ``again`` marks a record that
    stands for no new run."""

    log = ChainedLog(root / GATE_LOGS[0], "The gate log")
    records = log.read()
    if len(records) == count:
        return
    last = {r["evidence"]: r for r in records[:count] if r["kind"] == "report"}
    for record in last.values():
        log.append({**_bare(record), "again": True})


def _settle_journals(project: Path, target: Path) -> None:
    """Let the copy go on with what was learned. A file that something else changed is not used in
    the folder either, so the copy begins without it."""

    for held, copy in zip(_journals(project), _journals(target), strict=True):
        if held.problem() is not None:
            copy.path.unlink(missing_ok=True)
        copy.moved_here()


def _learned_can_be_added(root: Path) -> None:
    for journal in _journals(root):
        journal.require()


def _add_what_was_learned(root: Path, source: Path) -> list[str]:
    """Add what the copy learned, and say which of its files something else had changed: those are
    left out."""

    left_out, names, fit = [], {}, []
    for held, copy in zip(_journals(root), _journals(source), strict=True):
        if copy.problem() is not None:
            left_out.append(copy.what)
        else:
            names |= held.new_names(copy)
            fit.append((held, copy))
    for held, copy in fit:
        held.take_over(copy, names)
    return left_out


def _journals(folder: Path) -> list[Journal]:
    """What was learned. The steps of plans belong to the chats of one folder."""

    return [item for item in project_journals(folder / KEPT) if item.path.parent.name != "tasks"]


def _add_lines(here: Path, there: Path) -> None:
    if not there.is_file():
        return
    known = set(here.read_text("utf-8").splitlines()) if here.is_file() else set()
    if new := [line for line in there.read_text("utf-8").splitlines() if line not in known]:
        here.parent.mkdir(parents=True, exist_ok=True)
        with here.open("a", encoding="utf-8", newline="\n") as file:
            file.write("".join(f"{line}\n" for line in new))


def _bare(record: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in record.items() if key not in {"hash", "previous_hash"}}


def _plain(record: dict[str, Any]) -> str:
    return canonical_hash(
        {k: v for k, v in _bare(record).items() if k not in {"from_fork", "again"}}
    )


# Git.


def _begin_git(root: Path, project: Path, target: Path, name: str) -> str | None:
    """A worktree without files yet. None when the folder has no repository with a commit."""

    if not (root / ".git").exists() or _try_git(project, "rev-parse", "--verify", "HEAD") is None:
        target.mkdir(parents=True)
        return None
    _leave_out(root)
    branch = f"nailong/fork-{name}"
    start = _git(project, "rev-parse", "HEAD").strip()
    _git(root, "worktree", "add", "--no-checkout", "-b", branch, str(target), start)
    return branch


def _end_git(target: Path, branch: str | None) -> None:
    """Let Git see the files. Without a repository before, the copy gets one of its own, so that
    the changes in it can be seen."""

    if branch is not None:
        _git(target, "reset", "-q")
    elif shutil.which("git"):
        _git(target, "init", "-q")
        _leave_out(target)
        _git(target, "add", "-A")
        _git(target, *ME, "commit", "-q", "--allow-empty", "-m", "Start of the fork")


def _leave_out(folder: Path) -> None:
    """Keep the records of chats and copies out of the history, in this clone only."""

    where = _git(folder, "rev-parse", "--git-common-dir").strip()
    path = (folder / where / "info/exclude").resolve()
    lines = path.read_text("utf-8").splitlines() if path.is_file() else []
    if new := [line for line in ("/.nailong/*", "!/.nailong/agents/") if line not in lines]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join([*lines, *new]) + "\n", encoding="utf-8")


def _drop(root: Path, target: Path) -> str | None:
    """Remove the worktree, and its branch unless somebody committed to it. Gives the branch that
    stays."""

    if not (root / ".git").exists() or not (target / ".git").is_file():
        return None
    branch = (_try_git(target, "branch", "--show-current") or "").strip()
    _git(root, "worktree", "remove", "--force", str(target))
    if not branch.startswith("nailong/fork-"):
        return branch or None
    only_there = _git(
        root, "log", "--format=%h", branch, "--not", f"--exclude={branch}", "--branches", "HEAD"
    )
    if only_there.strip():
        return branch
    _git(root, "branch", "-D", branch)
    return None


def _git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments],
        cwd=folder,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        stdin=subprocess.DEVNULL,
    )
    if done.returncode:
        raise ValueError(f"git {arguments[0]} failed in {folder}: {done.stderr.strip()}")
    return done.stdout


def _try_git(folder: Path, *arguments: str) -> str | None:
    try:
        return _git(folder, *arguments)
    except (ValueError, OSError):
        return None


# Small things.


def _choices(root: Path) -> ChainedLog:
    return ChainedLog(root / CHOICES, "The log of choices between forks")


def choices(root: Path) -> list[dict[str, Any]]:
    return _choices(root).read()


def _note(root: Path, record: dict[str, Any]) -> dict[str, Any]:
    return _choices(root).append({**record, "by": "the person at the page", "at": _now()})


def _save(path: Path, project: Path, names: Iterable[str]) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as saved:
        for name in names:
            if (project / name).is_file():
                saved.writestr(name, (project / name).read_bytes())


def _put(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _write(folder: Path, told: dict[str, Any]) -> None:
    _put(folder / ABOUT, json.dumps(told, indent=1).encode())


def _line(event: dict[str, Any]) -> str:
    return json.dumps(event, ensure_ascii=False) + "\n"


def _force(work: Any, path: str, error: BaseException) -> None:
    """Git marks some of its files as read-only, which stops their removal on Windows."""

    os.chmod(path, stat.S_IWRITE)
    work(path)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
