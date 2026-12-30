"""Lint, elaboration and simulation of a chip project: run here when the tool is installed, or
packed as a job for a computer that has it.

A job is a zip file with the files, their digests and the program that runs the tool. Its result is
taken only once, and only while the files here are still the ones the job was made from. Who brings
a result back answers for it: nothing proves that the tool ran.
"""

from __future__ import annotations

import json
import tempfile
import uuid
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from nailong_agent_sdk.foundations.contracts import StrictModel
from nailong_agent_sdk.foundations.hashing import sha256_hex
from nailong_agent_sdk.starter import tool
from pydantic import Field

from tools.flow_gates.gates import Gates, Verdict, explain
from tools.spec_gate.model import Test as SpecTest

from . import runner
from .runner import NEEDS, ToolFailed, missing

TOOLS = tuple(NEEDS)
JOBS = Path(".nailong/jobs")
WAVES = Path("reports/waves")
VERILOG = {".v", ".sv"}
LARGEST_RESULT = 500_000_000


class SimulatedTest(StrictModel):
    id: str = Field(pattern=r"^TEST-\d{3}[a-z]?$")
    top: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_$]*$")
    files: list[str] = Field(min_length=1)
    plusargs: list[str] = Field(default_factory=list)
    seconds: int = Field(default=runner.SECONDS, ge=1, le=36_000)


class TestList(StrictModel):
    """``tb/tests.yaml``. A test of the specification that needs no simulation gets a reason."""

    tests: list[SimulatedTest] = Field(min_length=1)
    not_simulated: dict[str, str] = Field(default_factory=dict)


def job_of(gates: Gates, name: str) -> dict[str, Any]:
    """What a tool has to do, in words that need nothing but the files."""

    root, evidence = gates.root, evidence_of(gates, name)
    files = gates.inputs(evidence)
    sources = [n for n in files if n.startswith("rtl/") and Path(n).suffix in VERILOG]
    if not sources:
        raise ValueError("rtl/ has no .v or .sv file")
    if odd := [n for n in files if any(letter in n for letter in " ;\"'")]:
        raise ValueError(f"the tools cannot read a file with such a name: {odd[0]}")
    job: dict[str, Any] = {"tool": name, "evidence": evidence, "sources": sources, "files": files}
    return job | _tests(root) if name == "run_simulation" else job


def _tests(root: Path) -> dict[str, Any]:
    path = root / "tb/tests.yaml"
    if not path.is_file():
        raise ValueError(
            "tb/tests.yaml does not exist. List each test with id, top and files (below tb/), and "
            "under not_simulated why a test of the specification needs no simulation."
        )
    listed = TestList.model_validate(yaml.safe_load(path.read_text("utf-8")))
    for test in listed.tests:
        for name in test.files:
            held = (root / "tb" / name).resolve()
            if not held.is_relative_to((root / "tb").resolve()) or not held.is_file():
                raise ValueError(f"{test.id}: there is no file {name} in tb/")
    if empty := [name for name, why in listed.not_simulated.items() if not why.strip()]:
        raise ValueError(f"not_simulated needs a reason for {empty}")
    held = yaml.safe_load((root / "specifications/verification/tests.yaml").read_text("utf-8"))
    wanted = [SpecTest.model_validate(item).id for item in held or []]
    have = {test.id[:8] for test in listed.tests} | set(listed.not_simulated)
    return {
        "tests": [
            {**test.model_dump(), "files": [f"tb/{name}" for name in test.files]}
            for test in listed.tests
        ],
        "not_listed": [name for name in wanted if name not in have],
        "left_out": listed.not_simulated,
    }


def evidence_of(gates: Gates, name: str) -> str:
    for gate in gates.flow.gates:
        for evidence, item in gate.evidence.items():
            if item.tool == name and name in TOOLS:
                return evidence
    raise ValueError(f"{name} is no tool that can run here or as a job")


# Here.


def run_here(gates: Gates, name: str) -> str:
    """Run the tool on a copy of the files, so that a test cannot write into the project."""

    job = job_of(gates, name)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as made:
        folder = Path(made)
        _lay_out(gates.root, folder, job)
        try:
            done = runner.run(folder, job)
        except ToolFailed as error:
            raise ValueError(str(error)) from error
        for wave in done["waves"]:
            _put(gates.root / WAVES / wave, (folder / "waves" / wave).read_bytes())
    report = done["report"]
    _put(gates.root / _report_of(gates, job["evidence"]), report.encode())
    shown = "".join(f"\nWaves: {(WAVES / wave).as_posix()}" for wave in done["waves"])
    return report + shown


def _lay_out(root: Path, folder: Path, job: dict[str, Any]) -> None:
    for item in job["files"]:
        _put(folder / item, (root / item).read_bytes())


def _report_of(gates: Gates, evidence: str) -> str:
    return next(g.evidence[evidence].report for g in gates.flow.gates if evidence in g.evidence)


# On another computer.


def pack(gates: Gates, name: str, about: dict[str, Any] | None = None) -> dict[str, Any]:
    """Make the job, or give the one that waits already for the same files. ``about`` says which
    step of which chat asked for it."""

    needed = gates.flow.gate_for(name)
    if needed is not None and not (verdict := gates.verdict(needed)).open:
        raise ValueError(f'"{name}" waits for gate {needed}: {explain(verdict)}')
    job = job_of(gates, name)
    for made in jobs(gates.root):
        if made["state"] == "waits" and (made["tool"], made["files"]) == (name, job["files"]):
            return made
    job["id"] = uuid.uuid4().hex[:8]
    folder = gates.root / JOBS / job["id"]
    folder.mkdir(parents=True)
    with zipfile.ZipFile(folder / "job.zip", "w", zipfile.ZIP_DEFLATED) as packed:
        packed.writestr("job.json", json.dumps(job, indent=1))
        packed.writestr("run.py", Path(runner.__file__).read_bytes())
        for item in job["files"]:
            packed.writestr(item, (gates.root / item).read_bytes())
    told = {
        "id": job["id"],
        "tool": name,
        "evidence": job["evidence"],
        "files": job["files"],
        "at": _now(),
        "state": "waits",
        "about": about or {},
    }
    _tell(folder, told)
    return told


def jobs(root: Path) -> list[dict[str, Any]]:
    """Every job that was made here, the last one first."""

    found = [json.loads(p.read_text("utf-8")) for p in (root / JOBS).glob("*/about.json")]
    return sorted(found, key=lambda item: item["at"], reverse=True)


def take_back(gates: Gates, result: Path) -> Verdict:
    """Check what came back and let the gates have its report."""

    try:
        with zipfile.ZipFile(result) as packed:
            if sum(item.file_size for item in packed.infolist()) > LARGEST_RESULT:
                raise ValueError(f"the result is larger than {LARGEST_RESULT / 1e6:.0f} MB")
            told = json.loads(packed.read("result.json"))
            report = packed.read("report.rpt")
            log = packed.read("log.txt")
            waves = {Path(name).name: packed.read(f"waves/{name}") for name in told["waves"]}
            name, claimed = str(told["job"]), str(told["report"])
            files, tools, at = dict(told["files"]), dict(told["tools"]), str(told["at"])
    except (zipfile.BadZipFile, KeyError, TypeError, json.JSONDecodeError) as error:
        raise ValueError(f"this is no result of a job: {error}") from error
    job = next((item for item in jobs(gates.root) if item["id"] == name), None)
    if job is None:
        raise ValueError(f"job {name} was not made in this folder")
    if job["state"] != "waits":
        raise ValueError(f"the result of job {name} was taken already")
    if files != job["files"]:
        raise ValueError(f"the result is about other files than those of job {name}")
    if sha256_hex(report) != claimed:
        raise ValueError(f"the report of job {name} was changed after the tool wrote it")
    if odd := [wave for wave in waves if not wave.endswith(".vcd")]:
        raise ValueError(f"{odd[0]} is no wave file")
    about = {**job["about"], "where": "another computer", "job": name, "tools": tools, "ran_at": at}
    verdict = gates.bring_in(job["evidence"], report, job["files"], about)
    folder = gates.root / JOBS / name
    _put(folder / "log.txt", log)
    for wave, content in waves.items():
        _put(gates.root / WAVES / wave, content)
    _tell(folder, {**job, "state": "back", "tools": tools, "back_at": _now()})
    return verdict


# For the agent.


def chip_tools(
    gates: Gates,
    may_run: Callable[[str, list[str]], bool],
    step: Callable[[str], dict[str, Any]] = lambda name: {},
) -> list[Any]:
    """``may_run`` asks the person whose computer it is before a test runs."""

    def here_or_job(name: str) -> str:
        if gone := missing(name):
            job = pack(gates, name, step(name))
            return (
                f"{', '.join(gone)} is not installed on this computer, so {name} did not run and "
                f"there is no report. Job {job['id']} is ready for a computer that has it. The "
                "person finds it under Gates, takes it there and brings the result back. Say so, "
                "and do not guess what the result will be."
            )
        if name == "run_simulation":
            tests = job_of(gates, name)["tests"]
            if not may_run(name, [f"{test['id']}: {', '.join(test['files'])}" for test in tests]):
                raise ValueError("the person did not allow the tests to run")
        return run_here(gates, name)

    def run_lint() -> str:
        """Check rtl/ with verilator and write reports/lint.rpt."""
        return here_or_job("run_lint")

    def run_elaboration() -> str:
        """Put the modules of rtl/ together with yosys, look for missing modules and latches, and
        write reports/elaboration.rpt."""
        return here_or_job("run_elaboration")

    def run_simulation() -> str:
        """Run the tests of tb/tests.yaml with iverilog and write reports/simulation.rpt. A test
        prints "compared: N", "differences: N", "random programs: N" if it has any, and "result:
        pass". One that compared nothing has not passed. Waves of $dumpfile are kept."""
        return here_or_job("run_simulation")

    return [tool(item) for item in (run_lint, run_elaboration, run_simulation)]


def _tell(folder: Path, told: dict[str, Any]) -> None:
    _put(folder / "about.json", json.dumps(told, indent=1).encode())


def _put(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def where_is(root: Path, name: str) -> Path:
    path = root / JOBS / name / "job.zip"
    if not name.isalnum() or not path.is_file():
        raise ValueError(f"there is no job {name}")
    return path
