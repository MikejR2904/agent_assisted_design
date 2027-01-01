"""Lint, elaboration and simulation with stand-ins for the tools, which are not on this computer.

The stand-ins print what the real ones print, taken from their documentation. No real tool was run.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from tools.flow_gates.__main__ import open_gates
from tools.flow_tools import runner, work

LINT = """\
%Warning-WIDTHTRUNC: rtl/a.sv:4:12: Operator ASSIGNW expects 8 bits
                   : ... note: In instance 'a'
%Error: rtl/a.sv:7:3: syntax error, unexpected endmodule
%Error: Exiting due to 1 error(s), 1 warning(s)
"""
LATCH = """\
Latch inferred for signal `\\a.\\q' from process `\\a.$proc$rtl/a.sv:3$1': $auto$proc_dlatch.cc:427
No latch inferred for signal `\\a.\\d' from process `\\a.$proc$rtl/a.sv:9$2'.
"""
ABSENT = "ERROR: Module `\\fifo' referenced in module `\\a' in cell `\\u' is not part of"
PASS = "compared: 64\ndifferences: 0\nrandom programs: 5\nresult: pass\n"
TESTS = """\
tests:
  - {id: TEST-001, top: tb_a, files: [tb_a.sv], plusargs: [seed=1]}
not_simulated: {TEST-003: it is a proof}
"""
SPEC = [{"id": f"TEST-00{n}", "stage": "M1", "text": "t", "passes_when": "p"} for n in (1, 2, 3)]


@pytest.fixture
def chip(tmp_path):
    root = tmp_path / "chip"
    for name, text in {
        "rtl/a.sv": "module a; endmodule\n",
        "tb/tb_a.sv": "module tb_a; endmodule\n",
        "tb/tests.yaml": TESTS,
        "specifications/values.yaml": "values: {}\nrules: []\n",
        "specifications/verification/tests.yaml": json.dumps(SPEC),
    }.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, "utf-8")
    return root


@pytest.fixture
def gates(chip, monkeypatch):
    """The gates of the project, with every one before the tools held open."""

    found = open_gates(chip)
    monkeypatch.setattr(type(found.flow), "gate_for", lambda self, tool: None)
    return found


@pytest.fixture
def installed(monkeypatch):
    """Answers in place of the tools: the name of the program gives its code and its text."""

    answers = {}

    def start(command, folder, seconds, log):
        code, text = answers.get(command[0], (0, f"{command[0]} 1.0"))
        log.extend(["$ " + " ".join(command), text])
        if command[0] == "vvp" and command[1] == "-n":
            (folder / "dump.vcd").write_text("$enddefinitions $end\n")
        return code, text

    monkeypatch.setattr(runner, "_start", start)
    monkeypatch.setattr(runner, "missing", lambda tool: [])
    monkeypatch.setattr(work, "missing", lambda tool: [])
    return answers


def test_lint_counts_errors_and_not_the_line_that_counts_them(gates, installed):
    installed["verilator"] = (1, LINT)
    text = work.run_here(gates, "run_lint")
    assert text.splitlines()[-3:] == ["warnings: 1", "errors: 1", "lint finished"]
    assert (gates.root / "reports/lint.rpt").read_text() == text
    installed["verilator"] = (0, "")
    assert "errors: 0" in work.run_here(gates, "run_lint")
    installed["verilator"] = (127, "cannot load library")
    with pytest.raises(ValueError, match="cannot load library"):
        work.run_here(gates, "run_lint")


def test_a_missing_module_and_a_latch_are_found(gates, installed):
    installed["yosys"] = (0, LATCH)
    text = work.run_here(gates, "run_elaboration")
    assert "latches: 1" in text and "missing modules: 0" in text
    installed["yosys"] = (1, ABSENT)
    text = work.run_here(gates, "run_elaboration")
    assert "not found: fifo" in text and "missing modules: 1" in text
    assert "latches:" not in text
    installed["yosys"] = (1, "ERROR: syntax error")
    with pytest.raises(ValueError, match="syntax error"):
        work.run_here(gates, "run_elaboration")


@pytest.mark.parametrize(
    ("code", "says", "failed", "why"),
    [
        (0, PASS, 0, "64 compared, 0 different"),
        (0, "result: pass\n", 1, "did not print how many"),
        (0, PASS.replace("compared: 64", "compared: 0"), 1, "none were"),
        (0, PASS.replace("differences: 0", "differences: 2"), 1, "but it says that it passed"),
        (0, PASS.replace("result: pass", ""), 1, "64 compared"),
        (1, "FATAL: overflow", 1, "ended with 1: FATAL: overflow"),
    ],
)
def test_a_test_passes_only_when_it_compared_something(gates, installed, code, says, failed, why):
    installed["vvp"] = (code, says)
    text = work.run_here(gates, "run_simulation")
    assert f"\nfailed: {failed}\n" in text and why in text
    assert "\nnot run: 1\n" in text and "TEST-002 did not run" in text
    assert "TEST-003 is not simulated: it is a proof" in text
    assert (gates.root / "reports/waves/TEST-001.vcd").is_file()
    assert "Waves: reports/waves/TEST-001.vcd" in text


def test_the_agent_sees_what_a_failed_test_printed_and_the_report_does_not(gates, installed):
    wrong = "FAIL at 4: failed: 0\n" + PASS.replace("differences: 0", "differences: 1")
    installed["vvp"] = (0, wrong)
    text = work.run_here(gates, "run_simulation")
    assert "TEST-001 printed:\nFAIL at 4" in text
    assert "FAIL at 4" not in (gates.root / "reports/simulation.rpt").read_text()
    assert "FAIL at 4" in (gates.root / "reports/simulation.log").read_text()
    installed["vvp"] = (0, PASS)
    assert "printed:" not in work.run_here(gates, "run_simulation")


def test_the_limits_of_the_gate_read_these_reports(gates, installed):
    installed["vvp"] = (0, PASS)
    item = gates.flow.gate("G3-verification").evidence["simulation"]
    report = work.run_here(gates, "run_simulation")
    found = {name: measure.read(report) for name, measure in item.measures.items()}
    assert list(found.values()) == [0, 1, 0, 5]


def carried(gates, tmp_path, job, change=None):
    """What a person does: unpack the job elsewhere, run it, and come back with the result."""

    there = tmp_path / f"server-{job['id']}"
    with zipfile.ZipFile(work.where_is(gates.root, job["id"])) as packed:
        packed.extractall(there)
    fake = (
        "import pathlib, runpy, sys, shutil, subprocess\n"
        "sys.path.insert(0, str(pathlib.Path(sys.argv[1]).parent))\n"
        "shutil.which = lambda name: name\n"
        "class Popen:\n"
        "    returncode = 0\n"
        "    def __init__(self, command, **about): pass\n"
        "    def communicate(self, timeout=None): return 'Verilator 5.0', None\n"
        "subprocess.Popen = Popen\n"
        "runpy.run_path(sys.argv[1], run_name='__main__')\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", fake, str(there / "run.py")],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    assert done.returncode == 0, done.stderr
    result = there / f"result-{job['id']}.zip"
    if change:
        with zipfile.ZipFile(result) as packed:
            held = {name: packed.read(name) for name in packed.namelist()}
        change(held)
        with zipfile.ZipFile(result, "w") as packed:
            for name, content in held.items():
                packed.writestr(name, content)
    return result


def test_a_job_goes_to_another_computer_and_its_report_counts_here(gates, tmp_path):
    job = work.pack(gates, "run_lint", {"chat": "c", "call": 7})
    assert work.pack(gates, "run_lint")["id"] == job["id"]
    result = carried(gates, tmp_path, job)
    work.take_back(gates, result)
    record = gates.log.read()[-1]
    assert (record["kind"], record["where"], record["job"]) == (
        "report",
        "another computer",
        job["id"],
    )
    assert record["values"] == {"lint errors": 0} and record["missed"] == []
    assert (record["chat"], record["call"]) == ("c", 7)
    assert record["tools"] == {"verilator": "Verilator 5.0"}
    with pytest.raises(ValueError, match="taken already"):
        work.take_back(gates, result)


def test_a_result_about_another_design_or_a_changed_one_is_refused(gates, tmp_path):
    job = work.pack(gates, "run_lint")

    def better(held):
        held["report.rpt"] = b"errors: 0\nlint finished\n# better"

    with pytest.raises(ValueError, match="was changed after the tool wrote it"):
        work.take_back(gates, carried(gates, tmp_path, job, better))
    result = carried_again(gates, tmp_path, job)
    (gates.root / "rtl/a.sv").write_text("module a2; endmodule\n")
    with pytest.raises(ValueError, match=r"rtl/a\.sv changed since"):
        work.take_back(gates, result)
    assert not (gates.root / "reports/lint.rpt").exists()
    (tmp_path / "x.zip").write_bytes(b"no zip")
    with pytest.raises(ValueError, match="no result of a job"):
        work.take_back(gates, tmp_path / "x.zip")


def carried_again(gates, tmp_path, job):
    (tmp_path / "second").mkdir()
    return carried(gates, tmp_path / "second", job)


def test_without_the_tool_the_agent_gets_a_job_and_no_number(gates, monkeypatch):
    monkeypatch.setattr(work, "missing", lambda tool: ["verilator"])
    lint = next(t for t in work.chip_tools(gates, lambda *_: True) if t.name == "run_lint")
    said = lint.function() if hasattr(lint, "function") else ""
    assert not said or "verilator is not installed" in said
    assert not (gates.root / "reports").exists()


@pytest.mark.parametrize(
    ("text", "why"),
    [
        (TESTS.replace("tb_a.sv", "../rtl/a.sv"), "no file"),
        (TESTS.replace("it is a proof", '""'), "needs a reason"),
    ],
)
def test_a_list_of_tests_that_cannot_be_right_is_refused(gates, text, why):
    (gates.root / "tb/tests.yaml").write_text(text)
    with pytest.raises(ValueError, match=why):
        work.job_of(gates, "run_simulation")


def test_a_job_waits_for_its_gate(chip):
    with pytest.raises(ValueError, match="waits for gate G1-specification"):
        work.pack(open_gates(chip), "run_lint")
    assert not (chip / Path(".nailong")).exists()


def test_a_report_says_which_files_it_was_made_from(gates, installed):
    [lint, *_] = work.chip_tools(gates, lambda name, tests: True)
    used = {item.path: item.sha256 for item in asyncio.run(lint.run({})).files_used}
    assert used and used == gates.inputs("lint")
