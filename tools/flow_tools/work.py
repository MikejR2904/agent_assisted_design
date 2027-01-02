"""The tools of the flow from lint to synthesis, for a chip project: run here when the
tool is installed, or packed as a job for a computer that has it.

A job is a zip file with the files, their digests and the program that runs the tool. Its result is
taken only once, and only while the files here are still the ones the job was made from. Who brings
a result back answers for it: nothing proves that the tool ran.
"""

from __future__ import annotations

import json
import re
import tempfile
import uuid
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from nailong_agent_sdk.foundations.contracts import StrictModel
from nailong_agent_sdk.foundations.hashing import sha256_hex
from nailong_agent_sdk.starter import note_files_used, tool
from pydantic import Field, model_validator

from tools.flow_gates.gates import Gates, Verdict, explain
from tools.spec_gate.model import Test as SpecTest

from . import faults, mutants, proofs, runner, sdc, swap, synthesis, vivado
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


class PlantedFault(StrictModel):
    """One change of the Verilog that a test has to notice. ``find`` stands in the file once."""

    id: str = Field(pattern=r"^FAULT-\d{3}$")
    what: str = Field(min_length=3, max_length=200, pattern=r"^[^\r\n]+$")
    file: str = Field(pattern=r"^[A-Za-z0-9_./-]+$")
    find: str = Field(min_length=1)
    put: str
    tests: list[str] = Field(min_length=1)
    harmless: str = Field(default="", pattern=r"^[^\r\n]*$")


Mark = Annotated[str, Field(pattern=r"^AUTO-[0-9a-f]{6}$")]
Reason = Annotated[str, Field(min_length=10, pattern=r"^[^\r\n]+$")]


class FaultList(StrictModel):
    """``tb/faults.yaml``."""

    faults: list[PlantedFault] = Field(min_length=1)
    automatic: dict[Mark, Reason] = Field(default_factory=dict)
    """Why a fault that the program made changes nothing, by its id."""

    @model_validator(mode="after")
    def _each_once(self) -> FaultList:
        for kind, held in {
            "id": [item.id for item in self.faults],
            "change": [(item.file, item.find, item.put) for item in self.faults],
        }.items():
            if twice := next((item for item in held if held.count(item) > 1), None):
                raise ValueError(f"two faults have the same {kind}: {twice}")
        return self


class Proof(StrictModel):
    """One module with assertions, mostly a wrapper around a block. ``depth`` is how many cycles the
    induction looks back."""

    id: str = Field(pattern=r"^PROOF-\d{3}$")
    what: str = Field(min_length=3, max_length=200, pattern=r"^[^\r\n]+$")
    top: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_$]*$")
    files: list[str] = Field(min_length=1)
    depth: int = Field(default=20, ge=1, le=1000)
    seconds: int = Field(default=1800, ge=1, le=36_000)
    solver: Literal["", "yices", "z3", "boolector", "bitwuzla", "cvc5"] = ""


class ProofList(StrictModel):
    """``formal/proofs.yaml``."""

    proofs: list[Proof] = Field(min_length=1)


class Synthesis(StrictModel):
    """``constraints/synthesis.yaml``. The libraries are files below PDK_ROOT: that of the cells in
    the slow corner first, then those of memories."""

    top: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_$]*$")
    libraries: list[Annotated[str, Field(pattern=r"^[A-Za-z0-9_][A-Za-z0-9_./-]*\.lib$")]] = Field(
        min_length=1
    )
    seconds: int = Field(default=7200, ge=1, le=36_000)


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
    job |= PLANS[name](root) if name in PLANS else {}
    if name == "run_equivalence":
        _netlist_of(gates, job["top"])
    return job


def _netlist_of(gates: Gates, top: str) -> None:
    """The netlist has to be the one the report on synthesis is about."""

    netlist = gates.root / f"netlist/{top}.v"
    report = gates.root / report_of(gates, "synthesis")
    if not netlist.is_file() or not report.is_file():
        raise ValueError(f"there is no netlist/{top}.v yet; run_synthesis writes it")
    line = f"  netlist: netlist/{top}.v sha256 {sha256_hex(netlist.read_bytes())}\n"
    if line not in report.read_text("utf-8"):
        raise ValueError(f"netlist/{top}.v is not the one of the synthesis report; run it again")


def tests_of(root: Path) -> dict[str, Any]:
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
    specified = root / "specifications/verification/tests.yaml"
    held = yaml.safe_load(specified.read_text("utf-8")) if specified.is_file() else []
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


def faults_of(root: Path) -> dict[str, Any]:
    plan, path = tests_of(root), root / "tb/faults.yaml"
    if not path.is_file():
        raise ValueError(
            "tb/faults.yaml does not exist. List each fault with id (FAULT-001), what, file (below "
            "rtl/), find (text that stands there once), put (what to write instead) and tests."
        )
    listed = FaultList.model_validate(yaml.safe_load(path.read_text("utf-8")))
    have = {test["id"] for test in plan["tests"]}
    planted = []
    for fault in listed.faults:
        if unknown := sorted(set(fault.tests) - have):
            raise ValueError(f"{fault.id}: tb/tests.yaml does not list {', '.join(unknown)}")
        if ".." in Path(fault.file).parts or Path(fault.file).is_absolute():
            raise ValueError(f"{fault.id}: {fault.file} is not below rtl/")
        planted.append({**fault.model_dump(), "file": f"rtl/{fault.file.removeprefix('rtl/')}"})
    return {**plan, "faults": planted, "automatic": listed.automatic}


def proofs_of(root: Path) -> dict[str, Any]:
    path = root / "formal/proofs.yaml"
    if not path.is_file():
        raise ValueError(
            "formal/proofs.yaml does not exist. List each proof with id (PROOF-001), what, top and "
            "files (below formal/), and depth when 20 cycles are not enough."
        )
    listed = ProofList.model_validate(yaml.safe_load(path.read_text("utf-8")))
    names = [item.id for item in listed.proofs]
    if twice := next((name for name in names if names.count(name) > 1), None):
        raise ValueError(f"two proofs have the id {twice}")
    for proof in listed.proofs:
        for name in proof.files:
            held = (root / "formal" / name).resolve()
            if not held.is_relative_to((root / "formal").resolve()) or not held.is_file():
                raise ValueError(f"{proof.id}: there is no file {name} in formal/")
    return {
        "proofs": [
            {**proof.model_dump(), "files": [f"formal/{name}" for name in proof.files]}
            for proof in listed.proofs
        ]
    }


def cells_of(root: Path) -> dict[str, Any]:
    path = root / "constraints/synthesis.yaml"
    if not path.is_file():
        raise ValueError(
            "constraints/synthesis.yaml does not exist. Give top, and under libraries the .lib "
            "files below PDK_ROOT, such as sky130A/libs.ref/sky130_fd_sc_hd/lib/"
            "sky130_fd_sc_hd__ss_100C_1v60.lib."
        )
    return Synthesis.model_validate(yaml.safe_load(path.read_text("utf-8"))).model_dump()


def synthesis_of(root: Path) -> dict[str, Any]:
    plan = cells_of(root)
    names = sorted(f"constraints/{path.name}" for path in root.glob("constraints/*.sdc"))
    if not names:
        raise ValueError("constraints/ has no .sdc file, so no timing can be estimated")
    sdc.read(root, names)
    return plan


PLANS: dict[str, Callable[[Path], dict[str, Any]]] = {
    "run_simulation": tests_of,
    "run_fault_check": faults_of,
    "run_formal": proofs_of,
    "run_synthesis": synthesis_of,
    "run_equivalence": cells_of,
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
        note_files_used(folder, job["files"])
        try:
            done = runner.run(folder, job)
        except ToolFailed as error:
            raise ValueError(str(error)) from error
        if changed := [n for n, held in job["files"].items() if _digest(folder / n) != held]:
            raise ValueError(f"{name} changed the files it was given: {', '.join(changed[:5])}")
        waves = {wave: (folder / "waves" / wave).read_bytes() for wave in done["waves"]}
        made_files = {item: (folder / item).read_bytes() for item in done["made"]}
    for wave, content in waves.items():
        _put(gates.root / WAVES / wave, content)
    for item, content in made_files.items():
        _put(gates.root / item, content)
    gates.tell(name, tools=done["tools"], **_wrote(waves, done["log"].encode(), made_files))
    report = done["report"]
    _put(gates.root / report_of(gates, job["evidence"]), report.encode())
    shown = "".join(f"\nWaves: {(WAVES / wave).as_posix()}" for wave in done["waves"])
    log_file = Path(report_of(gates, job["evidence"])).with_suffix(".log")
    _put(gates.root / log_file, done["log"].encode())
    if name == "run_simulation" and (printed := runner.told_by_tests(done["log"])):
        shown += f"\n{printed}\nEverything the tools said: {log_file.as_posix()}"
    return report + shown


def _lay_out(root: Path, folder: Path, job: dict[str, Any]) -> None:
    for item in job["files"]:
        _put(folder / item, (root / item).read_bytes())


def _wrote(waves: dict[str, bytes], log: bytes, made: dict[str, bytes]) -> dict[str, Any]:
    """What a tool left beside its report, for the record."""

    held = {(WAVES / wave).as_posix(): sha256_hex(content) for wave, content in waves.items()}
    about: dict[str, Any] = {"waves": held, "log": sha256_hex(log)}
    if made:
        about["made"] = {name: sha256_hex(content) for name, content in made.items()}
    return about


def _digest(path: Path) -> str | None:
    return sha256_hex(path.read_bytes()) if path.is_file() else None


def report_of(gates: Gates, evidence: str) -> str:
    return next(g.evidence[evidence].report for g in gates.flow.gates if evidence in g.evidence)


# On another computer.


def pack(gates: Gates, name: str, about: dict[str, Any] | None = None) -> dict[str, Any]:
    """Make the job, or give the one that waits already for the same files. ``about`` says which
    step of which chat asked for it."""

    needed = gates.flow.gate_for(name)
    if needed is not None and not (verdict := gates.verdict(needed)).lets_run:
        raise ValueError(f'"{name}" waits for gate {needed}: {explain(verdict)}')
    job = job_of(gates, name)
    for made in jobs(gates.root):
        if (
            made["state"] == "waits"
            and "why" not in made
            and (made["tool"], made["files"]) == (name, job["files"])
        ):
            return made
    job["id"] = uuid.uuid4().hex[:8]
    folder = gates.root / JOBS / job["id"]
    folder.mkdir(parents=True)
    with zipfile.ZipFile(folder / "job.zip", "w", zipfile.ZIP_DEFLATED) as packed:
        packed.writestr("job.json", json.dumps(job, indent=1))
        _pack_programs(packed)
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


def _pack_programs(packed: zipfile.ZipFile) -> None:
    packed.writestr("run.py", Path(runner.__file__).read_bytes())
    packed.writestr("vivado.py", Path(vivado.__file__).read_bytes())
    packed.writestr("faults.py", Path(faults.__file__).read_bytes())
    packed.writestr("mutants.py", Path(mutants.__file__).read_bytes())
    packed.writestr("proofs.py", Path(proofs.__file__).read_bytes())
    packed.writestr("sdc.py", Path(sdc.__file__).read_bytes())
    packed.writestr("synthesis.py", Path(synthesis.__file__).read_bytes())


def pack_search(gates: Gates, job: dict[str, Any], about: dict[str, Any], held: Any) -> Any:
    """A job that finds which change made a number fail. ``held`` gives the bytes of a digest."""

    name = uuid.uuid4().hex[:8]
    folder = gates.root / JOBS / name
    folder.mkdir(parents=True)
    with zipfile.ZipFile(folder / "job.zip", "w", zipfile.ZIP_DEFLATED) as packed:
        packed.writestr("job.json", json.dumps({**job, "id": name}, indent=1))
        _pack_programs(packed)
        packed.writestr("swap.py", Path(swap.__file__).read_bytes())
        for item, digest in job["files"].items():
            packed.writestr(item, held(digest))
    told = {key: job[key] for key in ("tool", "evidence", "files")}
    told |= {"id": name, "at": _now(), "state": "waits", "why": about}
    _tell(folder, told)
    return told


def take_search_back(gates: Gates, result: Path) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """The job and what its search found. None when the result is one of a report."""

    try:
        with zipfile.ZipFile(result) as packed:
            told = json.loads(packed.read("result.json"))
            if "found" not in told:
                return None
            found = read_found(told["found"])
            name, files, tools = str(told["job"]), dict(told["files"]), dict(told["tools"])
    except (zipfile.BadZipFile, KeyError, TypeError, ValueError) as error:
        raise ValueError(f"this is no result of a job: {error}") from error
    job = _waits(gates, name)
    if "why" not in job or files != job["files"]:
        raise ValueError(f"the result is about other files than those of job {name}")
    _tell(gates.root / JOBS / name, {**job, "state": "back", "tools": tools, "back_at": _now()})
    return job, {**found, "tools": tools}


class _Run(StrictModel):
    back: list[str]
    value: float | None
    good: bool | None
    text: str
    version: str | None = None


class _Found(StrictModel):
    verdict: Literal["proven", "not repeated", "not in these files", "stopped"]
    runs: list[_Run]
    sets: list[list[str]]
    enough: bool | None
    turned: dict[str, str] | None


def read_found(found: Any) -> dict[str, Any]:
    return _Found.model_validate(found).model_dump()


def _waits(gates: Gates, name: str) -> dict[str, Any]:
    job = next((item for item in jobs(gates.root) if item["id"] == name), None)
    if job is None:
        raise ValueError(f"job {name} was not made in this folder")
    if job["state"] != "waits":
        raise ValueError(f"the result of job {name} was taken already")
    return job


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
            made = {item: packed.read(item) for item in dict(told.get("made", {}))}
            name, claimed = str(told["job"]), str(told["report"])
            files, tools, at = dict(told["files"]), dict(told["tools"]), str(told["at"])
    except (zipfile.BadZipFile, KeyError, TypeError, json.JSONDecodeError) as error:
        raise ValueError(f"this is no result of a job: {error}") from error
    job = _waits(gates, name)
    if "why" in job or files != job["files"]:
        raise ValueError(f"the result is about other files than those of job {name}")
    if sha256_hex(report) != claimed:
        raise ValueError(f"the report of job {name} was changed after the tool wrote it")
    if odd := [wave for wave in waves if not wave.endswith(".vcd")]:
        raise ValueError(f"{odd[0]} is no wave file")
    may_make = job["tool"] == "run_synthesis"
    for item, content in made.items():
        if not may_make or not re.fullmatch(r"netlist/[A-Za-z_][A-Za-z0-9_$]*\.v", item):
            raise ValueError(f"{job['tool']} does not write {item}")
        if sha256_hex(content) != told["made"][item]:
            raise ValueError(f"{item} was changed after the tool wrote it")
    about = {**job["about"], "where": "another computer", "job": name, "tools": tools, "ran_at": at}
    about |= _wrote(waves, log, made)
    verdict = gates.bring_in(job["evidence"], report, job["files"], about)
    folder = gates.root / JOBS / name
    _put(folder / "log.txt", log)
    for wave, content in waves.items():
        _put(gates.root / WAVES / wave, content)
    for item, content in made.items():
        _put(gates.root / item, content)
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
        if name in {"run_simulation", "run_fault_check"}:
            tests = job_of(gates, name)["tests"]
            if not may_run(name, [f"{test['id']}: {', '.join(test['files'])}" for test in tests]):
                raise ValueError("the person did not allow the tests to run")
        return run_here(gates, name)

    def run_lint() -> str:
        """Check rtl/ with verilator, or Vivado, and write reports/lint.rpt."""
        return here_or_job("run_lint")

    def run_elaboration() -> str:
        """Put the modules of rtl/ together with yosys or Vivado, look for missing modules and
        latches, and write reports/elaboration.rpt."""
        return here_or_job("run_elaboration")

    def run_simulation() -> str:
        """Run the tests of tb/tests.yaml with iverilog or Vivado and write
        reports/simulation.rpt. A test prints "compared: N", "differences: N", "random programs: N"
        if it has any, and "result: pass". One that compared nothing has not passed. Waves of
        $dumpfile are kept."""
        return here_or_job("run_simulation")

    def run_fault_check() -> str:
        """Plant each fault of tb/faults.yaml alone in a copy of rtl/, run the tests it names, and
        write reports/faults.rpt. Every fault has to be noticed by a test, and every test has to
        notice a fault. Each entry has id (FAULT-001), what, file (below rtl/), find (text that
        stands there once), put (the wrong text) and tests, and "harmless" with a reason when the
        behaviour stays the same. The tests have to pass without a fault first.

        The program also makes up to 20 faults of its own from rtl/. For each one let through,
        write a test that notices it. Only when no input can show a difference, give the reason
        under "automatic" in tb/faults.yaml, such as AUTO-1a2b3c: why. The person judges it."""
        return here_or_job("run_fault_check")

    def run_formal() -> str:
        """Prove the assertions of formal/proofs.yaml with SymbiYosys and write reports/formal.rpt.
        Each proof has id (PROOF-001), what, top and files (below formal/), and may have depth,
        seconds and solver. Write "if (condition) assert(what follows);" in a clocked always block:
        |-> and ##1 are not understood. The tool also looks for a run that reaches each condition,
        and lists every assumption, because a proof holds only where they do."""
        return here_or_job("run_formal")

    def run_synthesis() -> str:
        """Turn rtl/ into a netlist of cells with yosys, estimate its timing without wires with
        OpenSTA, and write netlist/ and reports/synthesis.rpt. constraints/synthesis.yaml gives top
        and libraries, the .lib files below PDK_ROOT: the cells in the slow corner first, then
        memories. constraints/*.sdc holds plain constraints, one on a line, without if or foreach.
        The report lists each path without a constraint and every exception. The worst path is in
        reports/synthesis.log."""
        return here_or_job("run_synthesis")

    def run_equivalence() -> str:
        """Prove with EQY that the netlist of run_synthesis does what rtl/ does, and write
        reports/equivalence.rpt. A point that could not be decided counts as different."""
        return here_or_job("run_equivalence")

    made = (
        run_lint,
        run_elaboration,
        run_simulation,
        run_fault_check,
        run_formal,
        run_synthesis,
        run_equivalence,
    )
    return [tool(item) for item in made]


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
