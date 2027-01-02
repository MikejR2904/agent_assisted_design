import random

import pytest

from tools.assumption_study.__main__ import by_flow, chance_of, read_cases, report, seen_elsewhere


def test_every_case_is_labelled_and_says_where_it_was_recorded():
    cases = read_cases()
    assert len({case["id"] for case in cases}) == len(cases)
    assert all(case["where"] and case["failed"] for case in cases)


@pytest.mark.parametrize("kind", ["luck", "none"])
def test_a_wrong_label_is_refused(tmp_path, kind):
    path = tmp_path / "cases.yaml"
    path.write_text(f"- {{id: F-01, flow: a, kind: {kind}, assumed: x}}\n", "utf-8")
    with pytest.raises(ValueError, match="F-01"):
        read_cases(path)


def test_slips_do_not_count_and_a_kind_must_fail_in_another_flow():
    rows = [("a", "tool"), ("a", "none"), ("b", "tool"), ("b", "check")]
    flows = by_flow([{"flow": flow, "kind": kind} for flow, kind in rows])
    assert flows == {"a": ["tool"], "b": ["tool", "check"]} and seen_elsewhere(flows) == (2, 3)


def test_flows_that_differ_are_noticed_and_equal_ones_are_not():
    rng = random.Random(1)
    assert chance_of({"a": ["tool"] * 12, "b": ["check"] * 12}, rng) < 0.01
    assert chance_of({"a": ["tool", "check"] * 6, "b": ["tool", "check"] * 6}, rng) > 0.5


def test_the_report_says_how_little_so_few_cases_can_show():
    assert "failures in each flow" in report(read_cases())
