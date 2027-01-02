"""The faults that the program makes from the Verilog, and what it does with those let through."""

from __future__ import annotations

import pytest

from tools.flow_tools import faults, mutants, work

from .test_faults import MINUS, SUM, design, numbers, simulator  # noqa: F401
from .test_flow_tools import chip, gates, installed  # noqa: F401

UNIT = """\
// a + b stays a comment
`define SUM a + b
module u #(parameter W = 4 + 4) (input logic signed [W-1:0] a, b, input logic go, output reg q);
  localparam N = 1'b1;
  initial begin q = 1'b0; if (go) begin q = !go; end end
  always @(posedge go) begin
    if (a == b && !go) q <= 1'b1;
    $display("a && b");
  end
  wire signed [W:0] s = a+b;
  wire lower = $signed(a) < b, far = (a >>> 2) != 0;
endmodule
"""


def made(tmp_path, text=UNIT):
    (tmp_path / "u.sv").write_text(text, "utf-8")
    return mutants.faults_of(tmp_path, ["u.sv"])


def test_each_rule_changes_one_place_of_the_hardware_and_nothing_else(tmp_path):
    found = made(tmp_path)
    assert sorted({fault["line"] for fault in found}) == [7, 10, 11]
    assert {fault["now"] for fault in found} == {
        "if (a != b && !go) q <= 1'b1;",
        "if (a == b || !go) q <= 1'b1;",
        "if (a == b && go) q <= 1'b1;",
        "if (a == b && !go) q <= 1'b0;",
        "if (!(a == b && !go)) q <= 1'b1;",
        "wire signed [W:0] s = a-b;",
        "wire lower = $unsigned(a) < b, far = (a >>> 2) != 0;",
        "wire lower = $signed(a) <= b, far = (a >>> 2) != 0;",
        "wire lower = $signed(a) < b, far = (a >> 2) != 0;",
        "wire lower = $signed(a) < b, far = (a >>> 2) == 0;",
    }
    for fault in found:
        differ = [a != b for a, b in zip(UNIT.split("\n"), fault["text"].split("\n"), strict=True)]
        assert sum(differ) == 1


def test_the_same_verilog_gives_the_same_faults_and_the_rules_take_turns(tmp_path):
    first = made(tmp_path)
    assert first == made(tmp_path) and len({fault["id"] for fault in first}) == len(first)
    rules = len({fault["what"] for fault in first})
    assert len({fault["what"] for fault in first[:rules]}) == rules
    moved = made(tmp_path, "\n" + UNIT)
    assert {fault["id"] for fault in moved} == {fault["id"] for fault in first}


def test_a_line_that_stands_twice_gives_two_faults(tmp_path):
    line = "assign y = a && b;\n"
    found = made(tmp_path, line + line)
    assert [fault["line"] for fault in sorted(found, key=lambda it: it["line"])] == [1, 2]
    assert len({fault["id"] for fault in found}) == 2


@pytest.fixture
def two(design, simulator):  # noqa: F811
    """A design with a second place to go wrong, which the stand-in never notices."""

    def plant(reasons):
        found = design(MINUS)
        text = SUM.replace("endmodule\n", "")
        (found.root / "rtl/a.sv").write_text(f"{text}  assign z = x && y;\nendmodule\n", "utf-8")
        listed = found.root / "tb/faults.yaml"
        listed.write_text(listed.read_text("utf-8") + reasons, "utf-8")
        return found, work.run_here(found, "run_fault_check")

    return plant


def test_a_fault_let_through_is_shown_and_can_be_called_harmless_with_a_reason(two):
    found, report = two("")
    assert numbers(found, report) == [1, 0, 1, 1, 0]
    assert "rtl/a.sv:4) WAS NOT NOTICED by any test\n    was: assign z = x && y;\n" in report
    mark = next(word for word in report.split() if word.startswith("AUTO-"))
    found, report = two(f"automatic:\n  {mark}: nothing reads z\n  AUTO-000000: not there at all\n")
    assert numbers(found, report) == [1, 0, 1, 0, 0]
    assert "said to be harmless: nothing reads z" in report
    assert "\nsaid to be harmless: 1\n" in report
    assert "AUTO-000000 is said to be harmless, and was noticed or not planted" in report


def test_one_that_does_not_compile_is_replaced_by_the_next(two, monkeypatch):
    real = faults.mutants.faults_of

    def with_a_bad_one(folder, sources):
        held = real(folder, sources)
        return [{**held[0], "id": "AUTO-ffffff", "text": "x ++ y"}, *held]

    monkeypatch.setattr(faults.mutants, "faults_of", with_a_bad_one)
    monkeypatch.setattr(faults, "AUTOMATIC", 2)
    _, report = two("")
    assert "\nautomatic faults: 2\n" in report and "AUTO-ffffff" not in report


def test_a_reason_has_to_say_something(two):
    with pytest.raises(ValueError, match="automatic"):
        two("automatic:\n  AUTO-000000: ok\n")
