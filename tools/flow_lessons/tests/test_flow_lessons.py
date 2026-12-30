"""Lessons from a simulated flow with failed and repaired checks.

python -m pytest tools/flow_lessons/tests -p no:cacheprovider
"""

from __future__ import annotations

import pytest
from nailong_agent_sdk.foundations.errors import AgentSdkError

from tools.flow_gates.tests.test_flow_gates import Bench
from tools.flow_lessons.__main__ import shown
from tools.flow_lessons.lessons import Lessons

GATE = "G2-rtl"
TEXT = {
    "cause": "A width was left to the tool.",
    "signs": "Lint reports an implicit width.",
    "do": "Write every width.",
    "limits": "Seen in one unit only.",
}


@pytest.fixture
def bench(tmp_path):
    return Bench(tmp_path).up_to(1)


def fail(bench: Bench, text: str = "errors: 3\nlint finished") -> None:
    good = bench.reports["run_lint"]
    bench.reports["run_lint"] = text
    bench.call("run_lint")
    bench.reports["run_lint"] = good


def repair(bench: Bench, text: str) -> None:
    bench.call("write_rtl", text=text)
    bench.call("run_lint")


@pytest.fixture
def learned(bench):
    for number in range(2):
        fail(bench)
        repair(bench, f"repair {number}\n")
    lessons = Lessons(bench.gates)
    lessons.propose("designer", ["lint-1", "lint-2"], **TEXT)
    return bench, lessons


def accept(lessons: Lessons, why: str = "") -> dict:
    return lessons.decide("L-001", "Ada", lessons.get("L-001")["digest"], True, why)


def test_a_case_runs_from_the_first_failure_to_the_repair(bench):
    fail(bench)
    fail(bench, "errors: 1\nlint finished")
    lessons = Lessons(bench.gates)
    (case,) = lessons.cases()
    assert (case.id, case.gate, case.runs, case.repaired) == ("lint-1", GATE, 2, False)
    repair(bench, "second\n")
    (case,) = lessons.cases()
    assert (case.runs, case.changed, case.missed) == (3, ["rtl/unit.sv"], ["limit: lint errors"])
    assert "changed: rtl/unit.sv" in shown(lessons)


def test_a_clean_flow_has_nothing_to_learn_from(bench):
    bench.call("run_lint")
    assert Lessons(bench.gates).cases() == []


@pytest.mark.parametrize(
    ("cases", "why"),
    [
        (["lint-1"], "needs 2 different cases"),
        (["lint-1", "lint-1"], "needs 2 different cases"),
        (["lint-1", "lint-9"], "no case lint-9"),
        (["lint-1", "lint-3"], "lint-3: not repaired yet"),
        (["lint-1", "elaboration-1"], "elaboration-1: not repaired yet"),
    ],
)
def test_a_lesson_needs_two_repaired_cases(learned, cases, why):
    bench, lessons = learned
    fail(bench)
    bench.reports["run_elaboration"] = "missing modules: 1\nlatches: 0\nelaboration finished"
    bench.call("run_elaboration")
    with pytest.raises(ValueError, match=why):
        lessons.propose("designer", cases, **TEXT)


def test_a_lesson_is_given_only_after_a_person_accepts_it(learned):
    _, lessons = learned
    assert lessons.give(GATE) == []
    assert accept(lessons)["decided_by"] == "Ada"
    (given,) = lessons.give(GATE)
    assert "Write every width." in given.content and "lint-1, lint-2" in given.content
    assert lessons.give("G3-verification") == []
    assert lessons.get("L-001")["given"] == 1


def test_a_person_decides_on_what_they_saw_and_says_why_they_refuse(learned):
    _, lessons = learned
    with pytest.raises(ValueError, match="look again"):
        lessons.decide("L-001", "Ada", "0" * 64, True)
    digest = lessons.get("L-001")["digest"]
    with pytest.raises(ValueError, match="say why"):
        lessons.decide("L-001", "Ada", digest, False)
    lessons.decide("L-001", "Ada", digest, False, "Only one unit.")
    assert lessons.get("L-001")["status"] == "rejected" and lessons.give(GATE) == []


def test_a_failure_upsets_a_lesson_until_a_person_says_otherwise(learned):
    bench, lessons = learned
    accept(lessons)
    fail(bench)
    with pytest.raises(ValueError, match="has not held there"):
        lessons.outcome("L-001", "lint-3", True, "Wrote the widths.")
    repair(bench, "third\n")
    assert lessons.outcome("L-001", "lint-3", True, "Widths.")["status"] == "accepted"
    fail(bench)
    assert lessons.outcome("L-001", "lint-4", False, "A name was wrong.")["status"] == "disputed"
    assert lessons.give(GATE) == []
    with pytest.raises(ValueError, match="say why"):
        accept(lessons)
    assert accept(lessons, "Another cause.")["status"] == "accepted"


def test_the_cases_a_lesson_came_from_cannot_test_it(learned):
    _, lessons = learned
    accept(lessons)
    with pytest.raises(ValueError, match="cannot test it"):
        lessons.outcome("L-001", "lint-1", True, "It held.")


def test_a_changed_lesson_log_is_noticed(learned):
    _, lessons = learned
    path = lessons.log.path
    path.write_text(path.read_text("utf-8").replace("every width", "no width"), "utf-8")
    with pytest.raises(AgentSdkError, match="fails verification"):
        lessons.all()
