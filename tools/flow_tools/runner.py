"""Runs lint, elaboration or simulation in a folder that holds the files and ``job.json``.

On this computer tools/flow_tools calls it. On another one, unpack a job there and run

    python3 run.py

It needs Python 3.9 or later and nothing else, and the tool itself: verilator for lint, yosys for
elaboration, iverilog for simulation. It writes result-ID.zip, which the page takes back.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

NEEDS = {
    "run_lint": ["verilator"],
    "run_elaboration": ["yosys"],
    "run_simulation": ["iverilog", "vvp"],
}
VERSION = {"verilator": "--version", "yosys": "-V", "iverilog": "-V", "vvp": "-V"}
SECONDS = 600
LONGEST_LOG = 200_000


class ToolFailed(Exception):
    """The tool gave nothing a report could be written from."""


def missing(tool: str) -> list[str]:
    return [name for name in NEEDS[tool] if shutil.which(name) is None]


def run(folder: Path, job: dict) -> dict:
    """The report as text, the waves that were written, the log and the versions of the tools."""

    if gone := missing(job["tool"]):
        raise ToolFailed(f"{', '.join(gone)} is not installed here")
    work = {"run_lint": _lint, "run_elaboration": _elaborate, "run_simulation": _simulate}
    log: list[str] = []
    report = work[job["tool"]](folder, job, log)
    waves = folder / "waves"
    return {
        "report": report,
        "log": "\n".join(log)[-LONGEST_LOG:],
        "waves": sorted(path.name for path in waves.glob("*.vcd")) if waves.is_dir() else [],
        "tools": versions(job["tool"]),
    }


def versions(tool: str) -> dict:
    return {name: _version(name) for name in NEEDS[tool]}


def _lint(folder: Path, job: dict, log: list[str]) -> str:
    code, text = _start(
        ["verilator", "--lint-only", "-Wall", "-Irtl", *job["sources"]], folder, SECONDS, log
    )
    errors, warnings = read_lint(text)
    if code and not errors and not warnings:
        raise ToolFailed(f"verilator ended with {code}: {text[-1500:]}")
    lines = [f"  {line}" for line in [*errors, *warnings]]
    return "\n".join(
        [*lines, f"warnings: {len(warnings)}", f"errors: {len(errors)}", "lint finished", ""]
    )


def read_lint(text: str) -> tuple[list[str], list[str]]:
    """The errors and warnings of verilator. The line that only counts them is not one."""

    lines = text.splitlines()
    errors = [x for x in lines if x.startswith("%Error") and "Exiting due to" not in x]
    return errors, [x for x in lines if x.startswith("%Warning")]


def _elaborate(folder: Path, job: dict, log: list[str]) -> str:
    script = f"read_verilog -sv -Irtl {' '.join(job['sources'])}; hierarchy -check -auto-top; proc"
    code, text = _start(["yosys", "-p", script], folder, SECONDS, log)
    absent, latches = read_elaboration(text)
    if code and not absent:
        raise ToolFailed(f"yosys ended with {code}: {text[-1500:]}")
    lines = [f"  not found: {name}" for name in absent]
    lines += [f"  {line}" for line in latches]
    if absent:
        # yosys stops at the first one, so it never came to the latches.
        lines += ["  yosys stopped there, so it did not look for latches"]
    else:
        lines += [f"latches: {len(latches)}"]
    return "\n".join([*lines, f"missing modules: {len(absent)}", "elaboration finished", ""])


def read_elaboration(text: str) -> tuple[list[str], list[str]]:
    absent = re.findall(
        r"^ERROR: Module `\\?([^']+)' referenced in module .* is not part", text, re.M
    )
    return sorted(set(absent)), re.findall(r"^Latch inferred for signal .*$", text, re.M)


def _simulate(folder: Path, job: dict, log: list[str]) -> str:
    lines, failed, differences, programs = [], 0, 0, 0
    (folder / "waves").mkdir(exist_ok=True)
    for test in job["tests"]:
        good, told, found = _one_test(folder, job, test, log)
        failed += not good
        differences += found.get("differences", 0)
        programs += found.get("random programs", 0)
        lines.append(f"  {test['id']} {'passed' if good else 'DID NOT PASS'}: {told}")
    lines += [f"  {name} did not run: tb/tests.yaml does not list it" for name in job["not_listed"]]
    lines += [f"  {name} is not simulated: {why}" for name, why in job["left_out"].items()]
    return "\n".join(
        [
            *lines,
            f"tests: {len(job['tests'])}",
            f"failed: {failed}",
            f"not run: {len(job['not_listed'])}",
            f"model differences: {differences}",
            f"random programs: {programs}",
            "simulation finished",
            "",
        ]
    )


def _one_test(folder: Path, job: dict, test: dict, log: list[str]) -> tuple[bool, str, dict]:
    log.append(f"=== {test['id']}")
    built = folder / f"{test['id']}.vvp"
    build = ["iverilog", "-g2012", "-Wall", "-Irtl", "-Itb", "-s", test["top"], "-o", str(built)]
    code, text = _start([*build, *job["sources"], *test["files"]], folder, SECONDS, log)
    if code:
        return False, f"it does not compile: {_last(text)}", {}
    before = {path: path.stat().st_mtime_ns for path in folder.glob("*.vcd")}
    options = [f"+{name}" for name in test["plusargs"]]
    code, text = _start(["vvp", "-n", str(built), *options], folder, test["seconds"], log)
    for number, path in enumerate(sorted(folder.glob("*.vcd"))):
        if before.get(path) != path.stat().st_mtime_ns:
            name = test["id"] if number == 0 else f"{test['id']}-{path.stem}"
            shutil.move(str(path), str(folder / "waves" / f"{name}.vcd"))
    found = read_test(text)
    if code:
        return False, f"it ended with {code}: {_last(text)}", found
    if not found.get("compared"):
        return False, "it did not print how many results it compared, or none were", found
    good = found["passed"] and found.get("differences", 0) == 0
    told = f"{found['compared']} compared, {found.get('differences', 0)} different"
    if found["passed"] and not good:
        told += ", but it says that it passed"
    return good, told, found


def read_test(text: str) -> dict:
    """What a test prints: ``compared: N``, ``differences: N``, ``random programs: N`` and, when it
    is content, ``result: pass``."""

    found: dict = {"passed": bool(re.search(r"^result: pass\s*$", text, re.M))}
    for name in ("compared", "differences", "random programs"):
        if numbers := re.findall(rf"^{name}: (\d+)\s*$", text, re.M):
            found[name] = int(numbers[-1])
    return found


def _start(command: list[str], folder: Path, seconds: int, log: list[str]) -> tuple[int, str]:
    log.append("$ " + " ".join(command))
    try:
        done = subprocess.run(
            [shutil.which(command[0]) or command[0], *command[1:]],
            cwd=folder,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=seconds,
        )
    except subprocess.TimeoutExpired:
        log.append(f"no end after {seconds} seconds")
        return 1, f"no end after {seconds} seconds"
    log.append(done.stdout)
    return done.returncode, done.stdout


def _last(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1][:300] if lines else "without a word"


def _version(name: str) -> str:
    text = _start([name, VERSION[name]], Path(), 30, [])[1]
    return next((line.strip() for line in text.splitlines() if line.strip()), "unknown")[:120]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _swap(folder: Path, job: dict) -> int:
    """Find which change made a number fail, with many runs of the tool."""

    import swap

    if gone := missing(job["tool"]):
        raise ToolFailed(f"{', '.join(gone)} is not installed here")
    told = {
        "job": job["id"],
        "at": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "files": job["files"],
        "tools": versions(job["tool"]),
        "found": swap.run_job(folder, job, sys.modules[__name__]),
    }
    result = folder / f"result-{job['id']}.zip"
    with zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as packed:
        packed.writestr("result.json", json.dumps(told, indent=1))
    print(f"{told['found']['verdict']}. Take {result.name} back to Nailong.")
    return 0


def main() -> int:
    folder = Path(__file__).resolve().parent
    job = json.loads((folder / "job.json").read_text("utf-8"))
    changed = [name for name, held in job["files"].items() if digest(folder / name) != held]
    if changed:
        print(f"These files are not those of the job: {', '.join(changed[:5])}", file=sys.stderr)
        return 1
    try:
        if "swap" in job:
            return _swap(folder, job)
        done = run(folder, job)
    except ToolFailed as error:
        print(error, file=sys.stderr)
        return 1
    report = done["report"].encode()
    told = {
        "job": job["id"],
        "at": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "files": job["files"],
        "tools": done["tools"],
        "report": hashlib.sha256(report).hexdigest(),
        "waves": done["waves"],
    }
    result = folder / f"result-{job['id']}.zip"
    with zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as packed:
        packed.writestr("result.json", json.dumps(told, indent=1))
        packed.writestr("report.rpt", report)
        packed.writestr("log.txt", done["log"])
        for name in done["waves"]:
            packed.write(folder / "waves" / name, f"waves/{name}")
    print(done["report"])
    print(f"Take {result.name} back to Nailong.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
