"""Vivado in place of verilator, yosys and iverilog, with stand-ins that print what 2018.2 printed.

With NAILONG_TRY_VIVADO=1 the last test starts the Vivado of this computer. It takes a minute.
"""

from __future__ import annotations

import os
import sys
import time

import pytest

from tools.flow_tools import runner, vivado

LINT = """\
INFO: [Synth 8-6157] synthesizing module 'top' [rtl/x.sv:2]
WARNING: [Synth 8-689] width (8) of port connection 'i' does not match port width (4) [rtl/x.sv:4]
latch: top/q_reg[0]
"""
ABSENT = """\
ERROR: [Synth 8-439] module 'nothere' not found [rtl/x.sv:1]
ERROR: [Synth 8-6156] failed synthesizing module 'top' [rtl/x.sv:1]
ERROR: [Vivado_Tcl 4-5] Elaboration failed - please see the console for details
"""
RAN = """\
****** xsim v2018.2 (64-bit)
source xsim.dir/s/xsim_script.tcl
run -all
compared: 4
differences: 0
result: pass
{end}exit
INFO: [Common 17-206] Exiting xsim at Thu Dec 31 19:41:34 2026...
"""
SOURCES = ["rtl/x.sv"]
TEST = {"id": "TEST-001", "top": "tb", "files": ["tb/tb.sv"], "plusargs": ["seed=1"], "seconds": 9}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    for name in ("xvlog.bat", "xvlog"):
        path = tmp_path / "Vivado/2018.2/bin" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")
    (tmp_path / "Vivado/2017.4/bin").mkdir(parents=True)
    monkeypatch.delenv("NAILONG_VIVADO")
    monkeypatch.setattr(vivado, "PLACES", (str(tmp_path / "Vivado"),))
    monkeypatch.setattr(vivado.shutil, "which", lambda name: None)
    work = tmp_path / "work"
    (work / "rtl").mkdir(parents=True)
    (work / "rtl/x.sv").write_text(
        "// module old;\nmodule sub(input a); endmodule\nmodule top(input a); sub s(a); endmodule\n"
    )
    return work


@pytest.fixture
def says(monkeypatch):
    answers, started = {}, []

    def start(command, folder, seconds, log):
        started.append(command)
        name = command[0].replace("\\", "/").rpartition("/")[2].removesuffix(".bat")
        return answers.get(name, (0, ""))

    monkeypatch.setattr(runner, "_start", start)
    answers["started"] = started
    return answers


def job(tool):
    about = {"tests": [TEST], "not_listed": [], "left_out": {}}
    return {"tool": tool, "sources": SOURCES, **about}


def test_vivado_is_found_and_can_be_switched_off(folder, monkeypatch):
    assert vivado.home().name == "2018.2"
    assert runner.missing("run_lint") == []
    assert runner.versions("run_simulation")["xsim"] == "Vivado 2018.2"
    monkeypatch.setenv("NAILONG_VIVADO", "off")
    assert runner.missing("run_simulation") == ["iverilog", "vvp"]


def test_only_a_module_nobody_contains_is_elaborated(folder):
    assert vivado.tops(folder, SOURCES) == ["top"]


def test_lint_and_elaboration_read_what_vivado_says(folder, says):
    says["vivado"] = (0, LINT)
    report = runner.run(folder, job("run_lint"))["report"]
    assert "warnings: 1\nerrors: 0\n" in report
    assert (
        "latches: 1\nmissing modules: 0\n" in runner.run(folder, job("run_elaboration"))["report"]
    )
    says["vivado"] = (1, ABSENT)
    assert "errors: 1\n" in runner.run(folder, job("run_lint"))["report"]
    report = runner.run(folder, job("run_elaboration"))["report"]
    assert "not found: nothere" in report and "latches:" not in report


def test_a_failure_that_is_not_one_of_the_design_gives_no_report(folder, says):
    says["vivado"] = (1, "ERROR: [Common 17-345] A valid license was not found")
    for tool in ("run_lint", "run_elaboration"):
        with pytest.raises(runner.ToolFailed, match="valid license"):
            runner.run(folder, job(tool))


@pytest.mark.parametrize(
    ("end", "failed", "why"),
    [
        ("", 0, "4 compared, 0 different"),
        ("Fatal: bad thing\nTime: 5 ns\n", 1, "Fatal: bad thing"),
        ("ERROR: Index 9 out of bound\n", 1, "Index 9 out of bound"),
    ],
)
def test_a_test_that_ends_badly_fails_although_xsim_ends_with_0(folder, says, end, failed, why):
    says["xsim"] = (0, RAN.format(end=end))
    report = runner.run(folder, job("run_simulation"))["report"]
    assert f"\nfailed: {failed}\n" in report and why in report
    assert ["-testplusarg", "seed=1"] == says["started"][2][-2:]


def test_what_does_not_compile_is_told_with_its_line(folder, says):
    says["xvlog"] = (1, "INFO: x\nERROR: [VRFC 10-1412] syntax error near endmodule [rtl/x.sv:1]\n")
    report = runner.run(folder, job("run_simulation"))["report"]
    assert "it does not compile: ERROR: [VRFC 10-1412] syntax error" in report


def test_no_option_can_become_a_command(folder):
    with pytest.raises(ValueError, match="cannot be given"):
        vivado.command("xsim", "-testplusarg", "a&calc")


def test_a_tool_that_does_not_end_is_stopped_with_what_it_started(tmp_path):
    inner = "import time, pathlib; time.sleep(3); pathlib.Path('late').write_text('x')"
    outer = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {inner!r}])"
    began = time.monotonic()
    code, text = runner._start([sys.executable, "-c", outer], tmp_path, 1, [])
    assert (code, text) == (1, "no end after 1 seconds") and time.monotonic() - began < 3
    time.sleep(3)
    assert not (tmp_path / "late").exists()


@pytest.mark.skipif("NAILONG_TRY_VIVADO" not in os.environ, reason="starts the real Vivado")
@pytest.mark.parametrize("tool", ["run_lint", "run_elaboration", "run_simulation"])
def test_the_real_vivado(tmp_path, monkeypatch, tool):
    monkeypatch.delenv("NAILONG_VIVADO")
    (tmp_path / "rtl").mkdir()
    (tmp_path / "tb").mkdir()
    (tmp_path / "rtl/x.sv").write_text(
        "module sub(input logic [3:0] i, output logic [7:0] o); assign o = i; endmodule\n"
        "module top(input logic en, input logic [7:0] d, output logic [7:0] q, o);\n"
        "always_comb if (en) q = d;\nsub s(.i(d), .o(o));\nendmodule\n"
    )
    (tmp_path / "tb/tb.sv").write_text(
        'module tb; int n; initial begin $dumpfile("a.vcd"); $dumpvars;\n'
        'if (!$value$plusargs("seed=%d", n)) $fatal(1, "no seed");\n'
        '#5 $display("compared: %0d", n); $display("result: pass"); $finish; end endmodule\n'
    )
    done = runner.run(tmp_path, job(tool))
    wanted = {
        "run_lint": "errors: 0",
        "run_elaboration": "latches: 1\nmissing modules: 0",
        "run_simulation": "TEST-001 passed: 1 compared",
    }
    assert wanted[tool] in done["report"], done["log"]
    if tool == "run_lint":
        assert "[Synth 8-689]" in done["report"]
    if tool == "run_simulation":
        assert done["waves"] == ["TEST-001.vcd"]
