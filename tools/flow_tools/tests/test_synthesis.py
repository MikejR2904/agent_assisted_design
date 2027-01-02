"""Synthesis and comparison, with stand-ins that write and print what the real tools do."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import zipfile

import pytest

from tools.flow_tools import runner, work

from .test_flow_tools import chip, gates, installed  # noqa: F401

LIBRARY = "sky130A/lib/slow.lib"
STAT = {"modules": {"\\a": {"num_cells": 40, "area": 250000}}}
TIMED = """\
OpenSTA 2.6
=== units
 time 1ns
 capacitance 1pF
=== clocks
1
=== setup
=== slack
worst slack max 0.21
tns max 0.00
=== paths
Startpoint: q
=== end
"""
OPEN = """\
=== setup
Warning: There are 2 input ports missing set_input_delay.
  go
  stop
Warning: There is 1 unconstrained endpoint.
  q/D
Warning: There is 1 combinational loop in the design.
  u1/A
"""


@pytest.fixture
def tools(gates, monkeypatch, tmp_path):  # noqa: F811
    state = {"sta": (0, TIMED), "stat": STAT, "unknown": "", "parts": {}, "eqy": 0, "asked": {}}
    library = tmp_path / "pdk" / LIBRARY
    library.parent.mkdir(parents=True)
    library.write_text("library (slow) {}", "utf-8")
    monkeypatch.setenv("PDK_ROOT", str(tmp_path / "pdk"))

    def start(command, folder, seconds, log):
        if len(command) == 2:
            return 0, f"{command[0]} 1.0"
        state["asked"][command[0]] = (folder / command[-1]).read_text("utf-8")
        if command[0] == "sta":
            return state["sta"]
        if command[0] == "yosys":
            (folder / "netlist/a.v").write_text("module a; endmodule\n", "utf-8")
            (folder / "stat.json").write_text("\n" + json.dumps(state["stat"]), "utf-8")
            (folder / "stat.txt").write_text(state["unknown"], "utf-8")
            (folder / "registers.txt").write_text("12 objects.\n", "utf-8")
            (folder / "latches.txt").write_text("0 objects.\n", "utf-8")
            return 0, ""
        for name, said in state["parts"].items():
            (folder / "compared/partitions").mkdir(parents=True, exist_ok=True)
            (folder / f"compared/partitions/{name}.il").write_text("", "utf-8")
            for strategy, status in said.items():
                place = folder / f"compared/strategies/{name}/{strategy}"
                place.mkdir(parents=True)
                (place / "status").write_text(status + "\n", "utf-8")
        return state["eqy"], "ERROR: Can't match gold port `q' to a gate port."

    monkeypatch.setattr(runner, "_start", start)
    monkeypatch.setattr(runner.shutil, "which", lambda name: name)
    (gates.root / "constraints").mkdir()
    (gates.root / "constraints/synthesis.yaml").write_text(f"top: a\nlibraries: [{LIBRARY}]\n")
    (gates.root / "constraints/a.sdc").write_text(
        "create_clock -period 2.5 [get_ports clk]\nset_false_path -from [get_ports rst]\n"
    )
    return state


def numbers(gates, name, report):  # noqa: F811
    item = gates.flow.gate("G4-synthesis").evidence[name]
    return {key: measure.read(report) for key, measure in item.measures.items()}


def test_the_report_on_synthesis_gives_what_the_gate_asks(gates, tools):  # noqa: F811
    report = work.run_here(gates, "run_synthesis")
    assert numbers(gates, "synthesis", report) == {
        "paths without a constraint": 0,
        "clocks": 1,
        "other timing warnings": 0,
        "latches": 0,
        "estimated slack": 0.21,
        "cell area": 0.25,
    }
    assert "exception in constraints/a.sdc:2: set_false_path" in report
    assert "library: slow.lib sha256 " in report and "\nregisters: 12\n" in report
    assert (gates.root / "netlist/a.v").is_file()
    assert " -D 2500\n" in tools["asked"]["yosys"]
    assert "read_sdc constraints/a.sdc\n" in tools["asked"]["sta"]


def test_what_has_no_constraint_is_counted_and_named(gates, tools):  # noqa: F811
    tools["sta"] = (0, TIMED.replace("=== setup\n", OPEN).replace("max 0.21", "max -210.5"))
    tools["sta"] = (0, tools["sta"][1].replace("1ns", "1ps"))
    report = work.run_here(gates, "run_synthesis")
    found = numbers(gates, "synthesis", report)
    assert (found["paths without a constraint"], found["other timing warnings"]) == (3, 1)
    assert found["estimated slack"] == pytest.approx(-0.21, abs=0.001)
    assert "\n  stop\n" in report and "\n  q/D\n" in report


def test_a_number_that_is_not_known_is_left_out(gates, tools):  # noqa: F811
    tools["sta"] = (0, TIMED.replace("max 0.21", "max INF"))
    tools["unknown"] = "   Area for cell type \\ram is unknown!\n"
    report = work.run_here(gates, "run_synthesis")
    assert "cell area:" not in report and "estimated slack:" not in report
    assert "the library has no \\ram" in report and "no clock reaches a path" in report


@pytest.mark.parametrize(
    ("said", "why"),
    [
        ((1, "Error: a.sdc, 1 port not found"), "port not found"),
        ((0, TIMED.partition("=== paths")[0]), "OpenSTA ended with 0"),
        ((0, TIMED.replace("1ns", "3ns")), "unit of time"),
    ],
)
def test_half_an_answer_gives_no_report_and_no_netlist(gates, tools, said, why):  # noqa: F811
    tools["sta"] = said
    with pytest.raises(ValueError, match=why):
        work.run_here(gates, "run_synthesis")
    assert not (gates.root / "netlist").exists() and not (gates.root / "reports").exists()


def test_what_is_asked_for_is_checked_first(gates, tools, monkeypatch):  # noqa: F811
    (gates.root / "constraints/a.sdc").write_text("exec id\n")
    with pytest.raises(ValueError, match="exec is no timing constraint"):
        work.job_of(gates, "run_synthesis")
    (gates.root / "constraints/a.sdc").unlink()
    with pytest.raises(ValueError, match="no .sdc file"):
        work.job_of(gates, "run_synthesis")
    about = gates.root / "constraints/synthesis.yaml"
    about.write_text("top: a\nlibraries: [../../x.lib]\n")
    with pytest.raises(ValueError, match="libraries"):
        work.job_of(gates, "run_synthesis")
    monkeypatch.delenv("PDK_ROOT")
    assert runner.missing("run_synthesis") == ["PDK_ROOT"]


def test_each_part_is_proven_equal_or_counts_as_different(gates, tools):  # noqa: F811
    with pytest.raises(ValueError, match="run_synthesis writes it"):
        work.run_here(gates, "run_equivalence")
    work.run_here(gates, "run_synthesis")
    tools["parts"] = {"a.q": {"sat": "UNKNOWN", "sby": "PASS"}, "a.r": {"sat": "PASS (cached)"}}
    report = work.run_here(gates, "run_equivalence")
    found = {"points compared": 2, "points that differ": 0}
    assert numbers(gates, "netlist against Verilog", report) == found
    tools["parts"] |= {"a.s": {"sat": "FAIL"}, "a.t": {"sby": "TIMEOUT"}, "a.u": {}}
    tools["eqy"] = 2
    report = work.run_here(gates, "run_equivalence")
    assert numbers(gates, "netlist against Verilog", report)["points that differ"] == 3
    assert "a.s is different" in report and "a.u could not be proven" in report
    assert "\nshown to differ: 1\nundecided: 2\n" in report


def test_without_a_comparison_there_is_no_report(gates, tools):  # noqa: F811
    work.run_here(gates, "run_synthesis")
    tools["eqy"] = 1
    with pytest.raises(ValueError, match="Can't match gold port"):
        work.run_here(gates, "run_equivalence")
    (gates.root / "netlist/a.v").write_text("module a; wire x; endmodule\n")
    with pytest.raises(ValueError, match="not the one of the synthesis report"):
        work.run_here(gates, "run_equivalence")


def made_elsewhere(gates, job, folder):  # noqa: F811
    """What run.py writes there, put together from the same functions."""

    with zipfile.ZipFile(work.where_is(gates.root, job["id"])) as packed:
        packed.extractall(folder)
    held = json.loads((folder / "job.json").read_text("utf-8"))
    done = runner.run(folder, held)
    told = {
        "job": job["id"],
        "at": "2027-01-02T00:00:00+00:00",
        "files": held["files"],
        "tools": done["tools"],
        "report": work.sha256_hex(done["report"].encode()),
        "waves": [],
        "made": done["made"],
    }
    return told, done["report"], (folder / "netlist/a.v").read_bytes()


def zipped(path, told, report, **files):
    with zipfile.ZipFile(path, "w") as packed:
        packed.writestr("result.json", json.dumps(told))
        packed.writestr("report.rpt", report)
        packed.writestr("log.txt", "")
        for name, content in files.items():
            packed.writestr(f"netlist/{name}.v", content)
    return path


def test_the_netlist_comes_back_with_the_report(gates, tools, tmp_path):  # noqa: F811
    job = work.pack(gates, "run_synthesis")
    told, report, netlist = made_elsewhere(gates, job, tmp_path / "there")
    with pytest.raises(ValueError, match="was changed after the tool wrote it"):
        work.take_back(gates, zipped(tmp_path / "1.zip", told, report, a=b"other"))
    odd = {**told, "made": {"netlist/../rtl/a.v": "0"}}
    with zipfile.ZipFile(tmp_path / "2.zip", "w") as packed:
        for name, text in (("result.json", json.dumps(odd)), ("report.rpt", report)):
            packed.writestr(name, text)
        packed.writestr("log.txt", "")
        packed.writestr("netlist/../rtl/a.v", "x")
    with pytest.raises(ValueError, match="does not write netlist/../rtl/a.v"):
        work.take_back(gates, tmp_path / "2.zip")
    work.take_back(gates, zipped(tmp_path / "3.zip", told, report, a=netlist))
    assert (gates.root / "netlist/a.v").read_bytes() == netlist
    assert work.job_of(gates, "run_equivalence")["top"] == "a"


def test_the_job_starts_on_a_computer_without_this_program(gates, tools, tmp_path):  # noqa: F811
    job = work.pack(gates, "run_synthesis")
    with zipfile.ZipFile(work.where_is(gates.root, job["id"])) as packed:
        packed.extractall(tmp_path / "there")
    bare = {"PATH": "", **{k: os.environ[k] for k in ("SYSTEMROOT",) if k in os.environ}}
    command = [sys.executable, "-B", str(tmp_path / "there/run.py")]
    said = subprocess.run(command, capture_output=True, text=True, env=bare)
    assert said.stderr.strip() == "yosys, sta, PDK_ROOT is not installed here"
    shutil.rmtree(tmp_path / "there")
