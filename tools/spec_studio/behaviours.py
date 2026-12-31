"""The high-level model: small C++ or Python programs with the output a person expects of them.

``model/behaviours.yaml`` lists them. Each names the requirements it shows, and says how the
expected output was worked out without running the program, since otherwise it would only prove
that the program prints what it prints. The verification gate compares the Verilog with the same
files.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path

import yaml
from nailong_agent_sdk.foundations.contracts import StrictModel
from pydantic import Field, ValidationError

from tools.spec_gate.model import read

SECONDS = 30
NEEDED = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME", "LANG")
REPORT = "reports/model.rpt"
FORMAT = """\
model/behaviours.yaml looks like this. A program is a file in model/, and quotes keep a text whole:
behaviours:
  - id: BEH-001
    shows: [REQ-FUNC-002]
    says: Halves are rounded up.
    program: rounding.py
    arguments: ["3", "1"]
    expect: "2"
    worked_out: "(3 + 1) >> 1 = 2"
not_shown: {REQ-FUNC-013: a property of the compiler and not of the unit}"""


class Behaviour(StrictModel):
    id: str = Field(min_length=1)
    shows: list[str] = Field(min_length=1)
    says: str = Field(min_length=1)
    program: str
    arguments: list[str] = Field(default_factory=list)
    expect: str
    worked_out: str = Field(min_length=1)


class Behaviours(StrictModel):
    behaviours: list[Behaviour] = Field(min_length=1)
    not_shown: dict[str, str] = Field(default_factory=dict)


def read_behaviours(root: Path) -> Behaviours:
    path = root / "model/behaviours.yaml"
    if not path.is_file():
        raise ValueError(f"model/behaviours.yaml does not exist yet. {FORMAT}")
    try:
        found = Behaviours.model_validate(yaml.safe_load(path.read_text("utf-8")))
    except (yaml.YAMLError, ValidationError) as error:
        raise ValueError(f"model/behaviours.yaml cannot be read: {error}\n{FORMAT}") from error
    names = [item.id for item in found.behaviours]
    if len(set(names)) != len(names):
        raise ValueError(f"two behaviours have the same id: {names}")
    known = read(root / "specifications").requirements
    for item in found.behaviours:
        if unknown := [name for name in item.shows if name not in known]:
            raise ValueError(f"{item.id} shows {unknown}, which the specification does not have")
        program = (root / "model" / item.program).resolve()
        if not program.is_relative_to((root / "model").resolve()) or not program.is_file():
            raise ValueError(f"{item.id}: there is no program {item.program} in model/")
        if program.suffix not in {".py", ".cpp"}:
            raise ValueError(f"{item.id}: {item.program} is neither .py nor .cpp")
    if empty := [name for name, why in found.not_shown.items() if not why.strip()]:
        raise ValueError(f"not_shown needs a reason for {empty}")
    if unknown := [name for name in found.not_shown if name not in known]:
        raise ValueError(f"not_shown names {unknown}, which the specification does not have")
    return found


def run_behaviours(root: Path, may_run: Callable[[Behaviours], bool]) -> str:
    """Run every program and write the report. ``may_run`` is the person whose computer it is."""

    found = read_behaviours(root)
    if not may_run(found):
        raise ValueError("the person did not allow the programs of model/ to run")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as made:
        results = [(item, *_try(root, item, Path(made))) for item in found.behaviours]
    failed = sum(not good for _, good, _ in results)
    shown = {name for item in found.behaviours for name in item.shows}
    wanted = [
        name
        for name in read(root / "specifications").requirements
        if name.startswith("REQ-FUNC-") and name not in shown | set(found.not_shown)
    ]
    lines = [
        f"behaviours: {len(results)}",
        f"failed: {failed}",
        f"not shown: {len(wanted)}",
        *(f"  no behaviour and no reason: {name}" for name in wanted),
        *(line for result in results for line in _told(*result)),
        *(f"  left out: {name}, because {why}" for name, why in found.not_shown.items()),
        "model finished",
    ]
    text = "\n".join(lines) + "\n"
    (root / REPORT).parent.mkdir(exist_ok=True)
    (root / REPORT).write_text(text, encoding="utf-8", newline="\n")
    return text


def _told(item: Behaviour, good: bool, got: str) -> Iterator[str]:
    state = "as expected" if good else "DIFFERS"
    yield f"  {item.id} {state}: {item.says} ({', '.join(item.shows)})"
    if not good:
        yield from (f"    expected {item.expect.strip()!r}", f"    got {got[-1500:]!r}")


def _try(root: Path, item: Behaviour, made: Path) -> tuple[bool, str]:
    program = root / "model" / item.program
    if program.suffix == ".cpp":
        built = made / f"{program.stem}-{len(list(made.iterdir()))}.exe"
        build = ["g++", "-std=c++17", "-O1", "-Wall", str(program.resolve()), "-o", str(built)]
        code, text = _start(build, program.parent)
        if code:
            return False, f"g++ failed: {text}"
        command = [str(built)]
    else:
        command = [sys.executable, "-B", "-E", "-s", str(program.resolve())]
    code, text = _start([*command, *item.arguments], program.parent)
    if code:
        return False, f"ended with {code}: {text}"
    return text.split() == item.expect.split(), text.strip()


def _start(command: list[str], where: Path) -> tuple[int, str]:
    """Without the environment of this process, which holds the key of the model provider."""

    env = {name: os.environ[name] for name in NEEDED if name in os.environ}
    try:
        done = subprocess.run(
            command,
            cwd=where,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=SECONDS,
            stdin=subprocess.DEVNULL,
        )
    except FileNotFoundError:
        return 1, f"{command[0]} is not installed"
    except subprocess.TimeoutExpired:
        return 1, f"no end after {SECONDS} seconds"
    return done.returncode, done.stdout if done.returncode == 0 else done.stdout + done.stderr
