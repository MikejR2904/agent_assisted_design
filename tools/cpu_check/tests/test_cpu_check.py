"""The model against instructions whose numbers are known, and the checker against planted faults.

With NAILONG_TRY_VIVADO=1 the checker is tried on the real Vivado, which takes some minutes.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from tools.cpu_check.__main__ import allowed, check, judge, passed, told, with_speed
from tools.cpu_check.programs import all_programs
from tools.cpu_check.rv32i import TABLE, WORDS, Op, encode, run

GOOD = Path(__file__).with_name("good_cpu.sv")
PIPELINE = Path(__file__).with_name("good_pipeline.sv")
HAZARDS = {
    "no result of the instruction before": ("if (mem_v && mem_rd == r) return mem_value;", ""),
    "no result of two before": ("return wb_v && wb_rd == r ? wb_value : old;", "return old;"),
    "no result of three before": ("return wb_v && wb_rd == r ? wb_value : x[r];", "return x[r];"),
    "the older result wins": (
        "if (mem_v && mem_rd == r) return mem_value;",
        "if (wb_v && wb_rd == r) return wb_value; if (mem_v && mem_rd == r) return mem_value;",
    ),
    "no wait after a load": ("assign stall = ex_v &&", "assign stall = 0 && ex_v &&"),
    "a jump keeps the next one": ("id_v && !go && !stall", "id_v && !stall"),
    "runs on after ecall": ("&& !(ex_v && ex_op == 7'h73);", ";"),
    "waits after every load": ("&& ((use1 &&", "&& (1 || (use1 &&"),
}
FAULTS = {
    "sra": ("$signed(a) >>> y", "a >>> y"),
    "slt": ("$signed(a) < $signed(y)", "a < y"),
    "bge": ("$signed(a) >= $signed(b)", "$signed(a) > $signed(b)"),
    "bltu": ("6: taken = a < b", "6: taken = $signed(a) < $signed(b)"),
    "jalr": ("& ~32'd1", ""),
    "lb": ("{{24{word[7]}}", "{24'b0"),
    "lhu": ("5: value = {16'b0", "5: value = {{16{word[15]}}"),
    "sb": ("f3 == 0 ? 4'h1", "f3 == 0 ? 4'h3"),
    "addi": ("(i[5] || f3 == 5)", "1'b1"),
    "auipc": ("7'h17: value = pc + imm_u", "7'h17: value = pc + 4 + imm_u"),
    "x0": ("i[19:15] == 0 ? 0 : x[i[19:15]]", "x[i[19:15]]"),
    "ecall": ("if (i[6:0] == 7'h73)", "if (i[6:0] == 7'h73 && i[20])"),
}


@pytest.mark.parametrize(
    ("op", "number"),
    [
        (Op("addi", 10, 10, imm=10), 0x00A50513),
        (Op("bne", 0, 14, 0, -16), 0xFE0718E3),
        (Op("sub", 10, 10, 11), 0x40B50533),
        (Op("sw", 0, 11, 12), 0x00C5A023),
        (Op("jal"), 0x0000006F),
        (Op("jalr", 0, 1), 0x00008067),
        (Op("lui", 5, imm=0x12345), 0x123452B7),
        (Op("srai", 1, 1, imm=1), 0x4010D093),
        (Op("ecall"), 0x00000073),
        (Op("ebreak"), 0x00100073),
    ],
)
def test_an_instruction_has_the_number_every_assembler_gives_it(op, number):
    assert encode(op) == number


@pytest.mark.parametrize(
    ("name", "a", "b", "value"),
    [
        ("sra", 0x80000000, 4, 0xF8000000),
        ("srl", 0x80000000, 36, 0x08000000),
        ("slt", 0xFFFFFFFF, 1, 1),
        ("sltu", 0xFFFFFFFF, 1, 0),
        ("sub", 0, 1, 0xFFFFFFFF),
        ("add", 0xFFFFFFFF, 2, 1),
    ],
)
def test_the_model_knows_signs_and_the_end_of_32_bits(name, a, b, value):
    from tools.cpu_check.programs import put

    trace = run([*put(1, a), *put(2, b), Op(name, 3, 1, 2), Op("ecall")], [0] * WORDS)
    assert trace.steps[4] == (16, 3, value)


def test_the_programs_end_and_use_every_instruction():
    seen = set()
    for _, ops, data in all_programs(1, 200):
        seen |= {op.name for op in run(ops, [*data, *[0] * (WORDS - len(data))]).ran}
    assert seen == set(TABLE)


def test_a_simulation_that_stops_early_is_not_right():
    programs = all_programs(1, 0)[:2]
    traces = [run(ops, [0] * WORDS) for _, ops, _ in programs]
    found = judge("good 0 steps 81 cycles 81\nFatal: gone\n", programs, traces)
    assert not passed(found) and found["not reached"] == 1
    assert "programs not reached: 1" in told(found)


def test_the_cycles_a_program_may_take_are_counted_from_what_it_ran():
    ops = [
        Op("lw", 1, 0),
        Op("addi", 2, 1),
        Op("lw", 3, 0),
        Op("lui", 3, imm=3 << 3),
        Op("lw", 0, 0),
        Op("add", 4, 0, 0),
        Op("jal", 0, imm=8),
        Op("addi", 9),
        Op("bne", 0, 0, 0, 8),
        Op("beq", 0, 0, 0, 4),
        Op("ecall"),
    ]
    trace = run(ops, [0] * WORDS)
    assert allowed(trace) == 10 + 2 * 2 + 1 + 8
    programs = [("small", ops, [])]
    for cycles, right in ((23, True), (24, False)):
        text = f"good 0 steps 10 cycles {cycles}\nchecked 1\n"
        found = with_speed(judge(text, programs, [trace]), text, programs, [trace])
        assert passed(found) is right and ("too slow" in told(found)) is not right


def cpu(tmp_path, text):
    (tmp_path / "rtl").mkdir()
    (tmp_path / "rtl/cpu.sv").write_text(text)
    return tmp_path


real = pytest.mark.skipif("NAILONG_TRY_VIVADO" not in os.environ, reason="starts the real Vivado")


@real
def test_a_right_cpu_is_found_right(tmp_path, monkeypatch):
    monkeypatch.delenv("NAILONG_VIVADO")
    found = check(cpu(tmp_path, GOOD.read_text()))
    assert passed(found), told(found)
    assert found["never seen right"] == []


@real
@pytest.mark.parametrize("name", FAULTS)
def test_a_planted_fault_is_found(tmp_path, monkeypatch, name):
    monkeypatch.delenv("NAILONG_VIVADO")
    old, new = FAULTS[name]
    text = GOOD.read_text()
    assert text.count(old) == 1
    found = check(cpu(tmp_path, text.replace(old, new)), how_many=20)
    assert found["compiles"] and not passed(found), told(found)
    assert found["good"] > (0 if name == "ecall" else 10) and found["not reached"] == 0
    assert name == "x0" or name in {item["name"] for item in found["wrong"]}


@real
def test_a_right_pipeline_is_found_right(tmp_path, monkeypatch):
    monkeypatch.delenv("NAILONG_VIVADO")
    found = check(cpu(tmp_path, PIPELINE.read_text()), pipeline=True)
    assert passed(found), told(found)
    assert found["never seen right"] == [] and found["slow"] == []


@real
@pytest.mark.parametrize("name", HAZARDS)
def test_a_planted_hazard_is_found(tmp_path, monkeypatch, name):
    monkeypatch.delenv("NAILONG_VIVADO")
    old, new = HAZARDS[name]
    text = PIPELINE.read_text()
    assert text.count(old) == 1
    found = check(cpu(tmp_path, text.replace(old, new)), how_many=20, pipeline=True)
    assert found["compiles"] and not passed(found), told(found)
    assert bool(found["slow"]) is name.startswith("waits"), told(found)
