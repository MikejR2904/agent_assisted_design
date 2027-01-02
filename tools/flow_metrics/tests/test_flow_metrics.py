"""The metrics on a simulated flow, whose right numbers are known.

python -m pytest tools/flow_metrics/tests -p no:cacheprovider
"""

from __future__ import annotations

import json
from decimal import Decimal
from types import SimpleNamespace

import pytest

from tools.flow_gates.tests.test_flow_gates import Bench
from tools.flow_metrics.compare import compare
from tools.flow_metrics.measure import measure, note_run, shown


@pytest.fixture
def bench(tmp_path):
    return Bench(tmp_path)


def test_nothing_is_zero_before_anything_ran(bench):
    found = measure(bench.gates)
    assert found["flow__gates_open__count"] == 0
    assert found["g4_synthesis__synthesis__estimated_slack"] is None
    assert found["flow__first_pass__rate"] is None
    assert found["human__correction__rate"] is None
    assert found["agent__cost__usd"] is None
    assert "not measured" in shown(found, everything=True)


def test_repairs_drift_and_people_are_counted(bench):
    bench.up_to(1)
    good = bench.reports["run_lint"]
    for text in ("errors: 7\nlint finished", "errors: 2\nlint finished", good):
        bench.reports["run_lint"] = text
        bench.call("run_lint")
    bench.call("run_elaboration", "run_synthesis")
    found = measure(bench.gates)
    assert found["flow__gates_open__count"] == 1
    assert found["g2_rtl__lint__runs__count"] == 3
    assert found["g2_rtl__lint__runs_to_pass__count"] == 3
    assert found["g2_rtl__lint__lint_errors"] == 0
    assert found["g2_rtl__lint__lint_errors__drift"] == -7
    assert found["flow__first_pass__rate"] == 0.75
    assert found["agent__refused__count"] == 1
    assert found["human__approvals__count"] == 1
    bench.sign("G1-specification", "architect", approved=False, reason="one more question")
    found = measure(bench.gates)
    assert found["human__correction__rate"] == 0.5
    assert found["flow__gates_open__count"] == 0


def test_a_number_the_report_does_not_give_stays_unknown(bench):
    bench.up_to(3)
    bench.reports["run_synthesis"] = "unconstrained paths: 0\ncell area: 0.40\nsynthesis finished"
    bench.call("run_synthesis")
    found = measure(bench.gates)
    assert found["g4_synthesis__synthesis__estimated_slack"] is None
    assert found["g4_synthesis__synthesis__cell_area"] == 0.4
    assert found["g4_synthesis__synthesis__runs_to_pass__count"] is None


def test_a_result_that_broke_again_is_counted(bench):
    bench.up_to(1)
    for errors in (0, 3, 0):
        bench.reports["run_lint"] = f"errors: {errors}\nlint finished"
        bench.call("run_lint")
    assert measure(bench.gates)["g2_rtl__lint__broken_again__count"] == 1


def answer(usd: str | None, ok: bool = True) -> SimpleNamespace:
    cost = {"input_tokens": 100, "output_tokens": 10, "total": usd} if usd else None
    return SimpleNamespace(ok=ok, steps=4, cost=cost)


def test_cost_is_a_sum_only_when_every_run_has_one(bench):
    bench.up_to(1)
    note_run(bench.root, answer("0.02"), "write the array", gate="G2-rtl")
    note_run(bench.root, answer("0.01", ok=False), "write the array", gate="G2-rtl")
    found = measure(bench.gates)
    assert found["agent__cost__usd"] == pytest.approx(0.03)
    assert found["agent__cost_per_open_gate__usd"] == pytest.approx(0.03)
    assert found["agent__finished__rate"] == 0.5
    note_run(bench.root, answer(None), "write the array")
    found = measure(bench.gates)
    assert found["agent__cost__usd"] is None
    assert found["agent__steps__count"] == 12
    json.dumps(found)


def trials(gains: dict[str, tuple[int, int]], of: int = 3) -> list[dict]:
    return [
        {"task": task, "with_skill": side, "passed": n < passed, "usd": "0.001"}
        for task, two in gains.items()
        for side, passed in zip((False, True), two, strict=True)
        for n in range(of)
    ]


@pytest.mark.parametrize(
    ("each", "says"),
    [((0, 3), "helps"), ((3, 0), "hurts"), ((2, 2), "no difference"), ((3, 3), "too easy")],
)
def test_a_clear_result_is_called_by_its_name(each, says):
    result = compare(trials({f"t{n}": each for n in range(8)}))
    assert says in result.verdict
    assert result.usd_with == Decimal("0.024")


def test_a_mixed_result_is_no_result_and_names_what_got_worse():
    result = compare(trials({f"t{n}": (0, 3) if n % 2 else (3, 0) for n in range(8)}))
    assert result.verdict == "no difference shown"
    assert result.worse == ["t0", "t2", "t4", "t6"]


def test_few_tasks_and_uneven_trials_are_not_judged():
    assert "too few" in compare(trials({"t": (0, 3)})).verdict
    with pytest.raises(ValueError, match="not as many trials"):
        compare(trials({"t": (0, 3)})[1:])
