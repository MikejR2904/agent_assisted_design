"""Plants one fault at a time in a copy of the Verilog and sees whether a test notices it.

There are two kinds: those of tb/faults.yaml, which someone thought of, and those that mutants.py
makes from the Verilog, which nobody chose. The first show what each test can notice. The second
show how much the tests let through.

First the tests run on the unchanged design, and have to pass: a test that fails anyway notices
nothing. Then each fault gets a copy of its own. A fault that cannot be planted, changes nothing or
does not compile shows nothing about a test, so it counts as not noticed until it is corrected.
At the end the unchanged design runs once more, because a tool that stopped working looks like a
fault that was found.

Like runner.py this also runs on another computer, with Python 3.9 or later and nothing else.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

try:
    from . import mutants
except ImportError:
    import mutants  # type: ignore[import-not-found,no-redef]

TOGETHER = max(2, min(8, (os.cpu_count() or 2) // 3))
AUTOMATIC = 20
SLOWER = 10
LEAST_SECONDS = 30
_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)


def check(folder: Path, job: dict, log: list, runner) -> str:
    """The report. ``runner`` is runner.py, which compiles and runs a test."""

    tests = {test["id"]: test for test in job["tests"]}
    limits, took = {}, {}
    for name in tests:
        began = time.monotonic()
        _has_to_pass(runner, folder, job, tests[name], log, build=True)
        took[name] = time.monotonic() - began
        most = LEAST_SECONDS + SLOWER * took[name]
        limits[name] = min(tests[name]["seconds"], int(most))
    fastest = sorted(tests, key=lambda name: took[name])

    def one(fault: dict):
        own: list = []
        return _plant(folder, job, fault, tests, limits, own, runner), own

    def made(fault: dict):
        own: list = [f"=== {fault['id']}: {fault['file']}:{fault['line']} {fault['now']}"]
        return _run(folder, job, fault, fastest, tests, limits, own, runner, first=True), own

    with ThreadPoolExecutor(TOGETHER) as pool:
        found = list(pool.map(one, job["faults"]))
        waiting = mutants.faults_of(folder, job["sources"])[: 2 * AUTOMATIC]
        automatic: list = []
        while waiting and (need := AUTOMATIC - len(automatic)) > 0:
            tried, waiting = waiting[:need], waiting[need:]
            for fault, (result, own) in zip(tried, pool.map(made, tried)):  # noqa: B905
                log.extend(own)
                if "why" not in result:
                    automatic.append((fault, result))
    for name in tests:
        _has_to_pass(runner, folder, job, tests[name], log, build=False)
    for _, own in found:
        log.extend(own)
    return _report(job, list(tests), [result for result, _ in found], automatic)


def _has_to_pass(runner, folder: Path, job: dict, test: dict, log: list, build: bool) -> None:
    log.append(f"=== {test['id']} without a fault")
    code, text = 0, ""
    if build:
        code, text = runner.compile_test(folder, test, [*job["sources"], *test["files"]], log)
    if not code:
        code, text = runner.start_test(folder, test, log)
    found = runner.read_test(text)
    if code or not _content(found):
        last = text.strip().splitlines()[-1:] or ["nothing"]
        raise runner.ToolFailed(
            f"{test['id']} does not pass on the design without a fault, so it cannot show that it "
            f"notices one. It ended with: {last[0][:300]}"
        )


def _content(found: dict) -> bool:
    return bool(found["passed"] and found.get("compared") and not found.get("differences"))


def _plant(
    folder: Path, job: dict, fault: dict, tests: dict, limits: dict, log: list, runner
) -> dict:
    log.append(f"=== {fault['id']}: {fault['what']}")
    path = folder / fault["file"]
    text = path.read_text("utf-8") if path.is_file() else ""
    changed = text.replace(fault["find"], fault["put"])
    if (times := text.count(fault["find"])) != 1:
        where = f"{times} times" if text else "no file"
        only = f"its text has to be in {fault['file']} once, not {where}"
        return {"why": f"cannot be planted: {only}"}
    if _meant(text) == _meant(changed):
        return {"why": "changes nothing but spaces or comments"}
    fault = {**fault, "text": changed}
    return _run(folder, job, fault, fault["tests"], tests, limits, log, runner)


def _run(
    folder: Path,
    job: dict,
    fault: dict,
    names: list,
    tests: dict,
    limits: dict,
    log: list,
    runner,
    first: bool = False,
) -> dict:
    """The tests that notice the fault, or only the ``first`` one."""

    noticed: list = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as made:
        place = Path(made)
        for name in job["files"]:
            (place / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(str(folder / name), str(place / name))
        (place / fault["file"]).write_text(fault["text"], "utf-8")
        for name in names:
            test = {**tests[name], "seconds": limits[name]}
            sources = [*job["sources"], *test["files"]]
            code, said = runner.compile_test(place, test, sources, log)
            if code:
                last = said.strip().splitlines()[-1:] or ["nothing"]
                return {"why": f"does not compile, so no test ran: {last[0][:200]}"}
            code, said = runner.start_test(place, test, log)
            if code or not _content(runner.read_test(said)):
                noticed.append(name)
                if first:
                    break
    return {"noticed": noticed}


def _meant(text: str) -> str:
    return "".join(_COMMENT.sub(" ", text).split())


def _report(job: dict, tests: list, results: list, automatic: list) -> str:
    lines, missed, excused = [], 0, 0
    for fault, result in zip(job["faults"], results):  # noqa: B905
        about, said = f"{fault['id']} ({fault['what']})", fault.get("harmless", "")
        if result.get("noticed"):
            lines.append(f"  {about} was noticed by {', '.join(result['noticed'])}")
            if said:
                lines.append("    although it is said to be harmless")
        elif "why" not in result and said:
            excused += 1
            lines.append(f"  {about} was not noticed and is said to be harmless: {said}")
        else:
            missed += 1
            why = result.get("why") or f"WAS NOT NOTICED by {', '.join(fault['tests'])}"
            lines.append(f"  {about} {why}")
    let_through, called = 0, dict(job.get("automatic", {}))
    for fault, result in automatic:
        said = called.pop(fault["id"], "")
        if result["noticed"]:
            continue
        about = f"{fault['id']} ({fault['what']}, {fault['file']}:{fault['line']})"
        if said:
            excused += 1
            lines.append(f"  {about} was not noticed and is said to be harmless: {said}")
        else:
            let_through += 1
            lines.append(f"  {about} WAS NOT NOTICED by any test")
        lines += [f"    was: {fault['was']}", f"    now: {fault['now']}"]
    lines += [f"  {name} is said to be harmless, and was noticed or not planted" for name in called]
    seen = {name for result in results for name in result.get("noticed", [])}
    blind = [name for name in tests if name not in seen]
    lines += [f"  {name} has not noticed any fault" for name in blind]
    return "\n".join(
        [
            *lines,
            f"planted faults: {len(job['faults'])}",
            f"not noticed: {missed}",
            f"automatic faults: {len(automatic)}",
            f"automatic faults noticed: {sum(bool(it['noticed']) for _, it in automatic)}",
            f"automatic faults let through: {let_through}",
            f"said to be harmless: {excused}",
            f"tests that noticed no fault: {len(blind)}",
            "faults finished",
            "",
        ]
    )
