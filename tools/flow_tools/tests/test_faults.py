"""Planted faults, with a stand-in for the simulator that reads the Verilog it is given.

With NAILONG_TRY_VIVADO=1 the last test plants faults with the Vivado of this computer.
"""

from __future__ import annotations

import asyncio
import os

import pytest
import yaml

from tools.flow_tools import runner, work

from .test_flow_tools import chip, gates, installed  # noqa: F401

SUM = """\
// adds
module a(input logic signed [7:0] x, y, output logic signed [8:0] s);
  assign s = x + y;
endmodule
"""
BENCH = """\
module tb_a; logic signed [7:0] x, y; logic signed [8:0] s; int bad; a d(.*);
initial begin
  for (int i = {start}; i < {end}; i += 5) begin
    x = i[7:0]; y = 8'sd3; #1 if (s != x + 9'sd3) bad++;
  end
  $display("compared: 8"); $display("differences: %0d", bad);
  if (bad == 0) $display("result: pass"); $finish;
end endmodule
"""


def fault(number, find, put, **more):
    about = {"id": f"FAULT-00{number}", "what": f"fault {number}", "file": "a.sv"}
    return {**about, "find": find, "put": put, "tests": ["TEST-001"], **more}


MINUS = fault(1, "x + y", "x - y")


@pytest.fixture
def design(gates):  # noqa: F811
    (gates.root / "rtl/a.sv").write_text(SUM, "utf-8")

    def plant(*faults):
        text = yaml.safe_dump({"faults": list(faults)}, sort_keys=False)
        (gates.root / "tb/faults.yaml").write_text(text, "utf-8")
        return gates

    return plant


@pytest.fixture
def simulator(installed, monkeypatch):  # noqa: F811
    """Notices x - y and nothing else. ``broken`` makes the n-th run fail."""

    state = {"runs": 0, "broken": None}

    def start(command, folder, seconds, log):
        if not (folder / "rtl").is_dir():
            return 0, "version 12"
        text = (folder / "rtl/a.sv").read_text("utf-8")
        if command[0] != "vvp":
            return (1, "a.sv:3: syntax error") if "x ++" in text else (0, "")
        state["runs"] += 1
        bad = "x - y" in text or state["runs"] == state["broken"]
        return 0, f"compared: 8\ndifferences: {int(bad)}\n" + ("" if bad else "result: pass\n")

    monkeypatch.setattr(runner, "_start", start)
    return state


def numbers(gates, report):  # noqa: F811
    item = gates.flow.gate("G3-verification").evidence["planted faults"]
    return [measure.read(report) for measure in item.measures.values()]


def test_a_noticed_fault_leaves_the_design_as_it_was(design, simulator):
    found = design(MINUS)
    report = work.run_here(found, "run_fault_check")
    assert "FAULT-001 (fault 1) was noticed by TEST-001" in report
    assert numbers(found, report) == [1, 0, 1, 0, 0]
    assert (found.root / "rtl/a.sv").read_text("utf-8") == SUM
    assert (found.root / "reports/faults.rpt").read_text("utf-8") == report


@pytest.mark.parametrize(
    ("planted", "says"),
    [
        (fault(2, "[8:0]", "[7:0]"), "WAS NOT NOTICED by TEST-001"),
        (fault(2, "x + y", "x ++ y"), "does not compile, so no test ran: a.sv:3: syntax error"),
        (fault(2, "// adds", "// takes away"), "changes nothing but spaces or comments"),
        (fault(2, "x * y", "x"), "has to be in rtl/a.sv once, not 0 times"),
        (fault(2, "signed", "unsigned"), "once, not 2 times"),
        (fault(2, "x", "y", file="b.sv"), "once, not no file"),
    ],
)
def test_a_fault_that_shows_nothing_does_not_count_as_noticed(design, simulator, planted, says):
    found = design(MINUS, planted)
    report = work.run_here(found, "run_fault_check")
    assert says in report and numbers(found, report) == [2, 1, 1, 0, 0]


def test_a_harmless_fault_is_still_planted_and_named(design, simulator):
    found = design(MINUS, fault(2, "[8:0]", "[7:0]", harmless="the sum never needs the bit"))
    report = work.run_here(found, "run_fault_check")
    assert "said to be harmless: the sum never needs the bit" in report
    assert numbers(found, report) == [2, 0, 1, 0, 0] and "\nsaid to be harmless: 1\n" in report
    found = design({**MINUS, "harmless": "no"})
    report = work.run_here(found, "run_fault_check")
    assert "although it is said to be harmless" in report and "\nsaid to be harmless: 0\n" in report


def test_a_test_that_never_noticed_anything_is_named(design, simulator):
    found = design(MINUS)
    path = found.root / "tb/tests.yaml"
    more = "  - {id: TEST-002, top: tb_a, files: [tb_a.sv]}\nnot_sim"
    path.write_text(path.read_text("utf-8").replace("not_sim", more), "utf-8")
    report = work.run_here(found, "run_fault_check")
    assert "TEST-002 has not noticed any fault" in report
    assert numbers(found, report) == [1, 0, 1, 0, 1]


@pytest.mark.parametrize("broken", [1, 4])
def test_a_simulator_that_fails_anyway_makes_no_report(design, simulator, broken):
    simulator["broken"] = broken
    found = design(MINUS)
    with pytest.raises(ValueError, match="does not pass on the design without a fault"):
        work.run_here(found, "run_fault_check")
    assert not (found.root / "reports/faults.rpt").exists()


@pytest.mark.parametrize(
    ("planted", "why"),
    [
        ([{**MINUS, "tests": ["TEST-009"]}], "does not list TEST-009"),
        ([{**MINUS, "file": "../tb/tb_a.sv"}], "is not below rtl/"),
        ([MINUS, {**MINUS, "id": "FAULT-002"}], "the same change"),
        ([MINUS, {**MINUS, "put": "x"}], "the same id"),
        ([], "at least 1 item"),
    ],
)
def test_a_list_of_faults_that_cannot_be_right_is_refused(design, planted, why):
    with pytest.raises(ValueError, match=why):
        work.job_of(design(*planted), "run_fault_check")


def test_the_person_is_asked_before_the_tests_run(design, simulator):
    asked = []
    check = work.chip_tools(design(MINUS), lambda *about: asked.append(about))[3]
    assert check.name == "run_fault_check"
    asyncio.run(check.run({}))
    assert asked == [("run_fault_check", ["TEST-001: tb/tb_a.sv"])]
    assert simulator["runs"] == 0


@pytest.mark.skipif("NAILONG_TRY_VIVADO" not in os.environ, reason="starts the real Vivado")
def test_the_real_vivado_tells_a_weak_test_from_a_good_one(design, monkeypatch):
    monkeypatch.delenv("NAILONG_VIVADO")
    narrow = fault(2, "assign s = x + y", "logic signed [7:0] t; assign t = x + y; assign s = t")
    found = design(MINUS, narrow)
    for end, expected in ((40, [2, 1, 1, 0, 0]), (126, [2, 0, 1, 0, 0])):
        text = BENCH.replace("{start}", "0").replace("{end}", str(end))
        (found.root / "tb/tb_a.sv").write_text(text, "utf-8")
        report = work.run_here(found, "run_fault_check")
        assert numbers(found, report) == expected, report
