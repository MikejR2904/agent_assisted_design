"""Proves the assertions of a design with SymbiYosys, and shows that each one is really reached.

Each proof runs twice. First sby proves the assertions by induction, which holds for a run of any
length. Then it looks for a run in which the condition around each assertion is true: an assertion
that is never reached is proven as well, and says nothing. The same search finds assumptions that
contradict each other, because then nothing at all can be reached.

What is counted comes from the list of properties that sby writes, and not from its text. Like
runner.py this also runs on another computer, with Python 3.9 or later and nothing else.
"""

from __future__ import annotations

import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

GRACE = 120
FILE = """\
[options]
mode {mode}
depth {depth}
timeout {seconds}

[engines]
smtbmc{solver}

[script]
read_verilog -formal -sv -Irtl -Iformal {sources}
prep -top {top}
{more}
[files]
{files}
"""
REACH = "chformal -assert -coverenable\n"
STATES = ("PASS", "FAIL", "UNKNOWN", "TIMEOUT", "ERROR", "CANCELLED")
_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/|\"(?:\\.|[^\"\\\n])*\"", re.S)
_ASSERT = re.compile(r"\bassert\s*(?:property\s*)?\(")
_ASSUME = re.compile(r"\b(?:assume|restrict)\s*(?:property\s*)?\(")


def prove(folder: Path, job: dict, log: list, runner) -> str:
    """The report. ``runner`` is runner.py, which starts sby."""

    lines: list = []
    total, unproven, unreached = 0, 0, 0
    for proof in job["proofs"]:
        log.append(f"=== {proof['id']}")
        state, held = _start(folder, job, proof, "prove", log, runner)
        asserts = [item for item in held if item["kind"] == "ASSERT"]
        open_ones = [item for item in asserts if not item["good"]]
        bad = 0 if state == "PASS" else max(1, len(open_ones))
        reached, covers = _start(folder, job, proof, "cover", log, runner)
        covers = [item for item in covers if item["kind"] == "COVER"]
        if asserts and not covers:
            raise runner.ToolFailed(f"{proof['id']}: sby did not say which assertions are reached")
        missed = [item["at"] for item in covers if not item["good"]]
        lost = _left_out(folder, proof["files"], asserts)
        never = max(len(missed), int(reached != "PASS" and bool(asserts))) + len(lost)
        lines.append(f"  {proof['id']} ({proof['what']}): {_meaning(state, proof, len(asserts))}")
        if state != "PASS":
            lines += [f"    not proven: {item['at']}" for item in open_ones]
        lines += [f"    never reached: {at}" for at in missed]
        if reached == "TIMEOUT":
            lines.append(f"    the search for what is reached had no end in {proof['seconds']} s")
        lines += [f"    not part of what was proven: {at}" for at in lost]
        total, unproven, unreached = total + len(asserts), unproven + bad, unreached + never
    assumed = _assumed(folder, job)
    lines += [f"  taken for granted in {item}" for item in assumed]
    return "\n".join(
        [
            *lines,
            f"proofs: {len(job['proofs'])}",
            f"assertions: {total}",
            f"assumptions: {len(assumed)}",
            f"not proven: {unproven}",
            f"not reached: {unreached}",
            "formal finished",
            "",
        ]
    )


def _meaning(state: str, proof: dict, count: int) -> str:
    if count == 0:
        return "HAS NO ASSERTION, so nothing was proven"
    if state == "PASS":
        return f"{count} assertions proven for a run of any length"
    if state == "FAIL":
        return "NOT PROVEN, there is a run in which an assertion is wrong"
    if state == "TIMEOUT":
        return f"NOT PROVEN, no end after {proof['seconds']} seconds"
    return (
        f"NOT PROVEN. No wrong run of up to {proof['depth']} cycles was found, but a longer one is "
        "not ruled out"
    )


def _start(folder: Path, job: dict, proof: dict, mode: str, log: list, runner):
    """How sby ended, and every property with whether it is good."""

    name = f"{proof['id']}_{mode}"
    solver = f" {proof['solver']}" if proof.get("solver") else ""
    text = FILE.format(
        mode=mode,
        depth=proof["depth"],
        seconds=proof["seconds"],
        solver=solver,
        sources=" ".join([*job["sources"], *proof["files"]]),
        top=proof["top"],
        more=REACH if mode == "cover" else "",
        files="\n".join(f"{item} {item}" for item in job["files"]),
    )
    (folder / f"{name}.sby").write_text(text, "utf-8")
    command = ["sby", "-f", "-d", name, f"{name}.sby"]
    _, said = runner._start(command, folder, proof["seconds"] + GRACE, log)
    place = folder / name
    state = next((item for item in STATES if (place / item).is_file()), "ERROR")
    if state in ("ERROR", "CANCELLED"):
        errors = [line for line in said.splitlines() if "ERROR" in line]
        why = errors[0].strip() if errors else (said.strip().splitlines()[-1:] or ["nothing"])[0]
        raise runner.ToolFailed(f"{proof['id']}: sby stopped with: {why[:400]}")
    if state == "FAIL" and mode == "prove":
        _keep_waves(folder, place, proof["id"])
    return state, _properties(place, proof["id"], runner)


def _properties(place: Path, name: str, runner) -> list:
    """From the JUnit file of sby, in which each property is a test."""

    found = []
    for path in sorted(place.glob("*.xml")):
        for item in ET.parse(str(path)).getroot().iter("testcase"):
            kind = (item.get("type") or "").upper()
            if kind:
                at = item.get("location") or item.get("name") or item.get("id") or "?"
                found.append({"kind": kind, "at": at, "good": len(item) == 0})
    if not list(place.glob("*.xml")):
        raise runner.ToolFailed(f"{name}: this sby writes no list of properties; use a newer one")
    return found


def _keep_waves(folder: Path, place: Path, name: str) -> None:
    (folder / "waves").mkdir(exist_ok=True)
    for path in sorted(place.glob("engine_*/trace*.vcd"))[:1]:
        shutil.copyfile(str(path), str(folder / "waves" / f"{name}.vcd"))


def _bare(path: Path) -> str:
    """The text without comments and strings, with each line where it was."""

    def blank(found) -> str:
        return re.sub(r"[^\n]", " ", found[0])

    return _COMMENT.sub(blank, path.read_text("utf-8", "replace"))


def _left_out(folder: Path, names: list, asserts: list) -> list:
    """The assertions of these files that sby never saw, such as those of a module nobody uses."""

    seen = set()
    for item in asserts:
        if found := re.search(r"([^\s:]+):(\d+)(?:\.\d+-(\d+))?", item["at"]):
            first, last = int(found[2]), int(found[3] or found[2])
            seen |= {(found[1], line) for line in range(first, last + 1)}
    return [
        f"{name}:{number}"
        for name in names
        for number, line in enumerate(_bare(folder / name).splitlines(), 1)
        if _ASSERT.search(line) and (name, number) not in seen
    ]


def _assumed(folder: Path, job: dict) -> list:
    """Every assumption in the files of the proofs. A proof holds only where these hold."""

    names = [*job["sources"], *(name for proof in job["proofs"] for name in proof["files"])]
    found = []
    for name in dict.fromkeys(names):
        lines = (folder / name).read_text("utf-8", "replace").splitlines()
        for number, bare in enumerate(_bare(folder / name).splitlines(), 1):
            if _ASSUME.search(bare):
                found.append(f"{name}:{number}: {lines[number - 1].strip()[:160]}")
    return found
