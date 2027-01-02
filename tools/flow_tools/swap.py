"""Finds which change made a number fail, by putting changes back and running the tool again.

It starts from the files of the last good run and of the first bad one. First both are run again: a
result that does not repeat proves nothing. Then changes are put back until the fewest are left
that make the number good again. A run that gives no number counts as not good.

Like runner.py this also runs on another computer, with Python 3.9 or later and nothing else.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

MOST_RUNS = 60
FEW = 8
VERILOG = (".v", ".sv")
LISTS = (
    "tb/tests.yaml",
    "specifications/verification/tests.yaml",
    "tb/faults.yaml",
    "formal/proofs.yaml",
    "constraints/synthesis.yaml",
)
NO_LISTS = " ".join("-" for _ in LISTS)
OPERATORS = {"<=": lambda a, b: a <= b, ">=": lambda a, b: a >= b, "==": lambda a, b: a == b}


class TooMany(Exception):
    """The runs that one search may make are used up."""


def search(swap: dict, measure, tell=lambda done: None) -> dict:
    """``measure`` runs the tool on a state, a dict from path to digest, and gives the number with
    a text, or None with the reason. Gives the runs, what was found and what it means."""

    good, bad, changed = swap["good"], swap["bad"], swap["changed"]
    runs: list = []

    def state(back) -> dict:
        found = dict(bad)
        for name in back:
            if name in good:
                found[name] = good[name]
            else:
                found.pop(name, None)
        return found

    def attempt(files: dict, about: dict):
        if len(runs) >= MOST_RUNS:
            raise TooMany
        value, text = measure(files)
        passed = None if value is None else OPERATORS[swap["must"]](value, swap["limit"])
        runs.append({**about, "value": value, "good": passed, "text": text})
        tell(len(runs))
        return passed

    def back(names) -> bool:
        return attempt(state(names), {"back": sorted(names)}) is True

    def ended(verdict: str, **about) -> dict:
        found = {"sets": [], "enough": None, "turned": None}
        return {"verdict": verdict, "runs": runs, **found, **about}

    try:
        if attempt(bad, {"back": []}) is not False:
            return ended("not repeated")
        if not back(changed):
            return ended("not in these files")
        sets = _fewest(changed, back)
        if attempt(bad, {"back": []}) is not False or not back(sets[0]):
            return ended("not repeated")
        without = [name for name in changed if name not in sets[0]]
        enough = attempt(state(without), {"back": sorted(without)}) if without else False
        enough = None if enough is None else not enough
        turned = _turned(sets, swap, bad, attempt)
    except TooMany:
        return ended("stopped")
    return ended("proven", sets=[sorted(names) for names in sets], enough=enough, turned=turned)


def _fewest(changed: list, back) -> list:
    """The sets of changes that each repair the number alone. With many files, or when no single
    one does, one set from which nothing can be left out."""

    if len(changed) == 1:
        return [list(changed)]
    if len(changed) <= FEW:
        alone = [[name] for name in changed if back([name])]
        if alone:
            return alone
    left, size = list(changed), max(1, len(changed) // 2)
    while True:
        place = 0
        while place < len(left) and len(left) > 1:
            rest = left[:place] + left[place + size :]
            if rest and back(rest):
                left = rest
            else:
                place += size
        if size == 1:
            return [left]
        size = max(1, size // 2)


def _turned(sets: list, swap: dict, bad: dict, attempt):
    """For one file that was changed in several steps: the first version of it that fails."""

    if len(sets) != 1 or len(sets[0]) != 1:
        return None
    name = sets[0][0]
    for digest in swap["versions"].get(name, []):
        if attempt({**bad, name: digest}, {"back": [], "version": digest}) is False:
            return {"path": name, "digest": digest}
    return {"path": name, "digest": bad[name]} if name in bad else None


def read_number(measure: dict, finished: str, report: str):
    """The number of a report, or None when the tool did not finish or the report has none."""

    if not re.search(finished, report, re.MULTILINE):
        return None
    if measure.get("count") is not None:
        return float(len(re.findall(measure["count"], report, re.MULTILINE)))
    found = re.findall(measure["find"], report, re.MULTILINE)
    try:
        return float(found[-1]) if found else None
    except ValueError:
        return None


def with_runner(folder: Path, job: dict, held, runner):
    """``measure`` for the tools of runner.py. ``held`` gives the bytes of a digest."""

    swap = job["swap"]

    def measure(files: dict):
        place = folder / "try"
        shutil.rmtree(str(place), ignore_errors=True)
        for name, digest in files.items():
            (place / name).parent.mkdir(parents=True, exist_ok=True)
            (place / name).write_bytes(held(digest))
        sources = [n for n in files if n.startswith("rtl/") and n.endswith(VERILOG)]
        plan = swap["plans"].get(plan_of(files), {"cannot": "tb/tests.yaml is not there"})
        if not sources or "cannot" in plan:
            return None, plan.get("cannot", "rtl/ has no .v or .sv file")
        try:
            done = runner.run(place, {**job, **plan, "sources": sources, "files": files})
        except runner.ToolFailed as error:
            return None, str(error)[:300]
        return read_number(swap["measure"], swap["finished"], done["report"]), ""

    return measure


def plan_of(files: dict) -> str:
    """What runs depends on these files, which only the first computer can read."""

    return " ".join(files.get(name, "-") for name in LISTS)


def run_job(folder: Path, job: dict, runner) -> dict:
    measure = with_runner(
        folder, job, lambda digest: (folder / "kept" / digest).read_bytes(), runner
    )
    return search(job["swap"], measure, lambda done: print(f"run {done}", flush=True))
