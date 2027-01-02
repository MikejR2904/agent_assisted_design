"""What a constraint file may hold. To OpenSTA it is a program, so most of Tcl is refused."""

from __future__ import annotations

import pytest

from tools.flow_tools import sdc

GOOD = """\
# the clock of the core
set period 2.5
create_clock -name clk -period 2.5 [get_ports clk]
create_clock -name slow -period 10 [get_ports slow]
set_input_delay [expr $period * 0.3] -clock clk \\
  [get_ports {a[3] b[*] c[7:0]}]
set_false_path -from [get_ports rst]
"""


def read(tmp_path, text):
    (tmp_path / "a.sdc").write_text(text, "utf-8")
    return sdc.read(tmp_path, ["a.sdc"])


def test_plain_constraints_are_read_and_each_exception_has_its_place(tmp_path):
    found = read(tmp_path, GOOD)
    assert found["period"] == 2.5
    assert found["exceptions"] == ["a.sdc:7: set_false_path -from [get_ports rst]"]


@pytest.mark.parametrize(
    "line",
    [
        "exec rm x",
        'puts "estimated slack: 9"',
        "set_load [exec id] [all_outputs]",
        'set_load ["exec" id] [all_outputs]',
        "set_load [get_ports a; exec id] x",
        "set_load \\x5bexec id\\x5d x",
        "set_load [get_ports a\nexec id] x",
        "set sta_continue_on_error 1",
        "set x",
        "proc get_ports {x} {}",
        "source other.tcl",
        "::exec id",
        "{*}{exec id}",
    ],
)
def test_what_could_start_a_program_or_print_a_number_is_refused(tmp_path, line):
    with pytest.raises(ValueError, match=r"a\.sdc:1: |a\.sdc:2: "):
        read(tmp_path, line)


def test_without_a_plain_period_none_is_given(tmp_path):
    assert read(tmp_path, "create_clock -period $p [get_ports clk]")["period"] is None
