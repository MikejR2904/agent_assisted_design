"""Runs one of the tools of the flow, from lint to synthesis, in a folder that holds the files and
``job.json``.

On this computer tools/flow_tools calls it. On another one, unpack a job there and run

    python3 run.py

It needs Python 3.9 or later and nothing else, and the tool itself: verilator for lint, yosys for
elaboration, iverilog for simulation and faults, or Vivado for all of these, and SymbiYosys for
proofs. Synthesis needs yosys and OpenSTA, and its comparison with the Verilog needs EQY. Both need
PDK_ROOT, the folder with the files of the process. It writes result-ID.zip, which the page takes
back.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import zipfile
from pathlib import Path

try:
    from . import faults, proofs, synthesis, vivado
except ImportError:
    import faults  # type: ignore[import-not-found,no-redef]
    import proofs  # type: ignore[import-not-found,no-redef]
    import synthesis  # type: ignore[import-not-found,no-redef]
    import vivado  # type: ignore[import-not-found,no-redef]

NEEDS = {
    "run_lint": ["verilator"],
    "run_elaboration": ["yosys"],
    "run_simulation": ["iverilog", "vvp"],
    "run_fault_check": ["iverilog", "vvp"],
    "run_formal": ["sby", "yosys"],
    "run_synthesis": ["yosys", "sta"],
    "run_equivalence": ["eqy", "yosys"],
}
WITH_CELLS = ("run_synthesis", "run_equivalence")
VERSION = {
    "verilator": "--version",
    "yosys": "-V",
    "iverilog": "-V",
    "vvp": "-V",
    "sby": "--version",
    "sta": "-version",
    "eqy": "--version",
}
SECONDS = 600
LONGEST_LOG = 200_000
MOST_LINES = 25
LONGEST_TOLD = 8_000


class ToolFailed(Exception):
    """The tool gave nothing a report could be written from."""


def missing(tool: str) -> list[str]:
    """What has to be installed first. Vivado can stand in up to simulation."""

    return [] if with_vivado(tool) else _absent(tool)


def with_vivado(tool: str) -> bool:
    return tool in vivado.PROGRAMS and bool(_absent(tool)) and vivado.home() is not None


def _absent(tool: str) -> list[str]:
    gone = [name for name in NEEDS[tool] if shutil.which(name) is None]
    if tool in WITH_CELLS and not os.environ.get("PDK_ROOT"):
        gone.append("PDK_ROOT")
    return gone


def run(folder: Path, job: dict) -> dict:
    """The report as text, the waves that were written, the log and the versions of the tools."""

    if gone := missing(job["tool"]):
        raise ToolFailed(f"{', '.join(gone)} is not installed here")
    work = {
        "run_lint": _lint,
        "run_elaboration": _elaborate,
        "run_simulation": _simulate,
        "run_fault_check": _check_faults,
        "run_formal": _prove,
        "run_synthesis": _synthesize,
        "run_equivalence": _compare,
    }
    log: list[str] = []
    report = work[job["tool"]](folder, job, log)
    waves = folder / "waves"
    made = [f"netlist/{job['top']}.v"] if job["tool"] == "run_synthesis" else []
    return {
        "made": {name: digest(folder / name) for name in made},
        "report": report,
        "log": "\n".join(log)[-LONGEST_LOG:],
        "waves": sorted(path.name for path in waves.glob("*.vcd")) if waves.is_dir() else [],
        "tools": versions(job["tool"]),
    }


def versions(tool: str) -> dict:
    if with_vivado(tool):
        return vivado.versions(tool)
    return {name: _version(name) for name in NEEDS[tool]}


def _lint(folder: Path, job: dict, log: list[str]) -> str:
    if with_vivado("run_lint"):
        code, text = vivado.elaborate(folder, job["sources"], _start, SECONDS, log)
        errors, warnings = vivado.read_lint(text)
        if code and not vivado.about_the_design(errors):
            raise ToolFailed(f"Vivado ended with {code}: {text[-1500:]}")
    else:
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
    if by_vivado := with_vivado("run_elaboration"):
        code, text = vivado.elaborate(folder, job["sources"], _start, SECONDS, log)
        absent, latches = vivado.read_elaboration(text)
    else:
        sources = " ".join(job["sources"])
        script = f"read_verilog -sv -Irtl {sources}; hierarchy -check -auto-top; proc"
        code, text = _start(["yosys", "-p", script], folder, SECONDS, log)
        absent, latches = read_elaboration(text)
    name = "Vivado" if by_vivado else "yosys"
    if code and not absent:
        raise ToolFailed(f"{name} ended with {code}: {text[-1500:]}")
    lines = [f"  not found: {name}" for name in absent]
    lines += [f"  {line}" for line in latches]
    if absent:
        # Both stop at the first one, so they never came to the latches.
        lines += [f"  {name} stopped there, so it did not look for latches"]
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


def _check_faults(folder: Path, job: dict, log: list[str]) -> str:
    return faults.check(folder, job, log, sys.modules[__name__])


def _prove(folder: Path, job: dict, log: list[str]) -> str:
    return proofs.prove(folder, job, log, sys.modules[__name__])


def _synthesize(folder: Path, job: dict, log: list[str]) -> str:
    return synthesis.synthesize(folder, job, log, sys.modules[__name__])


def _compare(folder: Path, job: dict, log: list[str]) -> str:
    return synthesis.compare(folder, job, log, sys.modules[__name__])


def _one_test(folder: Path, job: dict, test: dict, log: list[str]) -> tuple[bool, str, dict]:
    log.append(f"=== {test['id']}")
    code, text = compile_test(folder, test, [*job["sources"], *test["files"]], log)
    if code:
        return False, f"it does not compile: {_last(text)}", {}
    before = {path: path.stat().st_mtime_ns for path in folder.glob("*.vcd")}
    code, text = start_test(folder, test, log)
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


def compile_test(folder: Path, test: dict, files: list[str], log: list[str]) -> tuple[int, str]:
    if with_vivado("run_simulation"):
        return vivado.build(folder, test["id"], test["top"], files, _start, SECONDS, log)
    built = str(folder / f"{test['id']}.vvp")
    build = ["iverilog", "-g2012", "-Wall", "-Irtl", "-Itb", "-s", test["top"], "-o", built]
    return _start([*build, *files], folder, SECONDS, log)


def start_test(folder: Path, test: dict, log: list[str]) -> tuple[int, str]:
    if with_vivado("run_simulation"):
        plusargs = test["plusargs"]
        return vivado.simulate(folder, test["id"], plusargs, _start, test["seconds"], log)
    options = [f"+{name}" for name in test["plusargs"]]
    command = ["vvp", "-n", str(folder / f"{test['id']}.vvp"), *options]
    return _start(command, folder, test["seconds"], log)


def told_by_tests(log: str) -> str:
    """What the tests printed that did not pass, for whoever has to correct them. It stays out of
    the report, whose numbers a test could imitate."""

    shown = []
    for part in log.split("=== ")[1:]:
        name, _, text = part.partition("\n")
        text = vivado.said(text.rpartition("\n$ ")[2].partition("\n")[2])
        found = read_test(text)
        if found["passed"] and found.get("compared") and not found.get("differences"):
            continue
        lines = [line for line in text.splitlines() if line.strip()]
        more = [f"... and {len(lines) - MOST_LINES} more lines"] if len(lines) > MOST_LINES else []
        shown.append("\n".join([f"{name} printed:", *lines[:MOST_LINES], *more]))
    return "\n".join(shown)[:LONGEST_TOLD]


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
    command = [shutil.which(command[0]) or command[0], *command[1:]]
    started = subprocess.Popen(
        vivado.quoted(command) if command[0].endswith(".bat") else command,
        cwd=folder,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
        start_new_session=os.name != "nt",
    )
    try:
        text = started.communicate(timeout=seconds)[0]
    except subprocess.TimeoutExpired:
        _end(started)
        log.append(f"no end after {seconds} seconds")
        return 1, f"no end after {seconds} seconds"
    log.append(text)
    return started.returncode, text


def _end(started: subprocess.Popen) -> None:
    """Stop a tool and what it started itself: Vivado is a script that starts the real program."""

    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(started.pid)], capture_output=True)
    else:
        os.killpg(started.pid, signal.SIGKILL)
    started.communicate()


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
        "made": done["made"],
    }
    result = folder / f"result-{job['id']}.zip"
    with zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as packed:
        packed.writestr("result.json", json.dumps(told, indent=1))
        packed.writestr("report.rpt", report)
        packed.writestr("log.txt", done["log"])
        for name in done["waves"]:
            packed.write(folder / "waves" / name, f"waves/{name}")
        for name in done["made"]:
            packed.write(folder / name, name)
    print(done["report"])
    print(f"Take {result.name} back to Nailong.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
