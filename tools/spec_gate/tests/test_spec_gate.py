"""The checker against the real specification with one mistake planted at a time.

python -m pytest tools/spec_gate/tests -p no:cacheprovider
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from tools.spec_gate.__main__ import main
from tools.spec_gate.build import catalog, changed_since_lock, context
from tools.spec_gate.gaps import find_gaps
from tools.spec_gate.model import read, work_out

REAL = Path(__file__).parents[3] / "specifications"


@pytest.fixture
def root(tmp_path):
    shutil.copytree(REAL, tmp_path / "specifications", ignore=shutil.ignore_patterns("generated"))
    return tmp_path / "specifications"


def swap(root, name, old, new):
    text = (root / name).read_text(encoding="utf-8")
    assert text.count(old) >= 1, f"{old!r} is not in {name}"
    (root / name).write_text(text.replace(old, new, 1), encoding="utf-8")


def new_gaps(root):
    before = {(gap.type, gap.locations[0], gap.source) for gap in find_gaps(read(REAL))}
    return {
        (gap.type, gap.locations[0])
        for gap in find_gaps(read(root))
        if (gap.type, gap.locations[0], gap.source) not in before
    }


VALUES, ARCH = "values.yaml", "architectural/requirements.yaml"
PLANTED = {
    "proposal: 128 MACs per cycle": (
        VALUES,
        "array.peak: {value: 64",
        "array.peak: {value: 128",
        "inconsistency",
        "RULE-001",
    ),
    "proposal: 16 tile names": (
        VALUES,
        "slots: {value: 208",
        "slots: {value: 16",
        "inconsistency",
        "RULE-004",
    ),
    "proposal: 100 runs": (
        VALUES,
        "runs: {value: 1000",
        "runs: {value: 100",
        "inconsistency",
        "RULE-013",
    ),
    "a deeper block than fits": (
        VALUES,
        "block.k: {value: 64",
        "block.k: {value: 256",
        "inconsistency",
        "RULE-010",
    ),
    "a slot field too narrow": (
        VALUES,
        "input_slot_bits: {value: 7",
        "input_slot_bits: {value: 6",
        "inconsistency",
        "RULE-005",
    ),
    "a requirement without a test": (
        ARCH,
        "tests: [TEST-002, TEST-007]",
        "tests: []",
        "verifiability",
        "REQ-ARCH-001",
    ),
    "a test that is nowhere": (
        ARCH,
        "tests: [TEST-002, TEST-007]",
        "tests: [TEST-099]",
        "traceability",
        "REQ-ARCH-001",
    ),
    "a requirement that is nowhere": (
        ARCH,
        "depends_on: [REQ-ARCH-001]",
        "depends_on: [REQ-ARCH-091]",
        "traceability",
        "REQ-ARCH-002",
    ),
    "a value that is nowhere": (
        ARCH,
        "{array.peak}",
        "{array.top}",
        "traceability",
        "REQ-ARCH-001",
    ),
    "a circle": (
        ARCH,
        "do {array.peak} multiply-accumulates per cycle when full.\n",
        "do {array.peak} multiply-accumulates per cycle when full.\n  depends_on: [REQ-ARCH-003]\n",
        "traceability",
        "REQ-ARCH-001",
    ),
    "a wish instead of a measure": (
        ARCH,
        "A switch must turn",
        "A fast switch must turn",
        "ambiguity",
        "REQ-ARCH-013",
    ),
    "a number by hand": (
        ARCH,
        "for {array.compute_cycles} cycles",
        "for 8 cycles",
        "ambiguity",
        "REQ-ARCH-002",
    ),
    "a question left out": (
        "coverage.yaml",
        "by: [REQ-FUNC-001, REQ-FUNC-002]",
        "by: []",
        "absence",
        "functional.b",
    ),
    "a file no agent is shown": (
        "specification-manifest.yaml",
        "  - {id: errors, ",
        "  # - {id: errors, ",
        "absence",
        "interface/errors.csv",
    ),
}


def test_the_specification_itself_has_only_open_decisions_and_known_absences():
    kinds = {gap.type for gap in find_gaps(read(REAL))}
    assert kinds <= {"unstated_assumption", "absence"}


@pytest.mark.parametrize("name", PLANTED)
def test_a_planted_mistake_is_found(root, name):
    file, old, new, kind, where = PLANTED[name]
    swap(root, file, old, new)
    assert (kind, where) in new_gaps(root)


def test_a_change_names_what_rests_on_it():
    spec = read(REAL)
    resting = spec.resting_on("bus.bits")
    assert {"bus.tile_cycles", "block.bus_cycles", "REQ-IFACE-008", "REQ-PPA-014"} <= set(resting)
    assert "REQ-FUNC-013" not in resting


def test_a_stage_is_shown_its_categories_only():
    text = context(read(REAL), "rtl-verification")
    assert "REQ-IFACE-001" in text and "REQ-ARCH-001**" not in text
    with pytest.raises(ValueError, match="lunch is no stage"):
        context(read(REAL), "lunch")


def test_an_open_decision_becomes_a_question_the_agent_must_ask():
    made = catalog(read(REAL), "rtl-development")
    assert made.requirement("REQ-ARCH-001").text.count("64 multiply-accumulates") == 1
    assert {item.policy.value for item in made.questions} == {"must-ask"}
    assert made.question("DEC-001") is not None


def test_only_a_named_person_locks_and_a_later_change_is_noticed(root, capsys):
    there = ["--root", str(root)]
    assert main([*there, "lock", "--by", "A Person"]) == 2
    assert "gaps are open" in capsys.readouterr().err
    assert main([*there, "lock", "--by", "A Person", "--with-gaps"]) == 0
    held = yaml.safe_load((root / "generated/version-metadata.yaml").read_text(encoding="utf-8"))
    assert held["locked_by"] == "A Person" and held["open_gaps"]
    assert changed_since_lock(root) == []
    assert main([*there, "lock", "--by", "A Person", "--with-gaps"]) == 2
    swap(root, VALUES, "runs: {value: 1000", "runs: {value: 2000")
    assert changed_since_lock(root) == ["values.yaml"]
    assert main([*there, "check"]) == 1


def test_a_formula_can_only_do_arithmetic():
    assert work_out("2 ** 3 <= a.b", {"a.b": 8}) is True
    with pytest.raises(ValueError, match="not allowed"):
        work_out("open('x')", {})
