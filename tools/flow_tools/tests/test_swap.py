"""The search for the change that made a number fail, on rules that stand for a tool."""

from __future__ import annotations

import pytest

from tools.flow_tools.swap import MOST_RUNS, search


def searched(names, fails, versions=None, good=None):
    """``fails`` gets the files whose bad version is there."""

    good = {name: f"{name}-good" for name in names} if good is None else good
    about = {
        "good": good,
        "bad": {name: f"{name}-bad" for name in names},
        "changed": list(names),
        "versions": versions or {},
        "must": "==",
        "limit": 0,
    }

    def measure(files):
        return fails({name for name, held in files.items() if held != good.get(name)}), ""

    return search(about, measure)


def test_one_change_is_found_and_the_others_are_cleared():
    found = searched("abcd", lambda bad: 3.0 if "c" in bad else 0.0)
    assert (found["verdict"], found["sets"], found["enough"]) == ("proven", [["c"]], True)


def test_two_faults_are_both_named():
    found = searched("abcd", lambda bad: float(len(bad & {"a", "d"})))
    assert (found["verdict"], found["sets"], found["enough"]) == ("proven", [["a", "d"]], True)


def test_changes_that_fail_only_together_are_told_apart_from_two_faults():
    found = searched("abc", lambda bad: 1.0 if {"a", "b"} <= bad else 0.0)
    assert (found["sets"], found["enough"]) == ([["a"], ["b"]], False)


def test_one_change_among_many_takes_few_runs():
    names = [f"f{n}" for n in range(64)]
    found = searched(names, lambda bad: 1.0 if "f41" in bad else 0.0)
    assert found["sets"] == [["f41"]] and len(found["runs"]) < 25


def test_a_change_that_breaks_the_tool_when_put_back_alone_is_not_blamed():
    def fails(bad):
        return None if len(bad & {"a", "b"}) == 1 else float("a" in bad)

    found = searched("abc", fails)
    assert found["verdict"] == "proven" and found["sets"] == [["a", "b"]]


@pytest.mark.parametrize(
    ("values", "verdict"),
    [
        ([0.0], "not repeated"),
        ([1.0, 1.0], "not in these files"),
        ([1.0, 0.0, 0.0], "not repeated"),
    ],
)
def test_what_does_not_repeat_proves_nothing(values, verdict):
    left = list(values)
    found = searched("a", lambda bad: left.pop(0))
    assert (found["verdict"], found["sets"]) == (verdict, [])


def test_the_version_that_went_wrong_is_found():
    versions = {"a": ["a-1", "a-2", "a-3"]}
    names = "ab"
    good = {name: f"{name}-good" for name in names}
    about = {"good": good, "bad": {n: f"{n}-bad" for n in names}, "changed": ["b", "a"]}
    about |= {"versions": versions, "must": "<=", "limit": 5}
    found = search(about, lambda files: (9.0 if files["a"] in {"a-2", "a-3", "a-bad"} else 5.0, ""))
    assert found["turned"] == {"path": "a", "digest": "a-2"}


def test_a_new_file_is_taken_away_again():
    found = searched("ab", lambda bad: float("b" in bad), good={"a": "a-good"})
    assert found["sets"] == [["b"]]


def test_the_search_stops():
    names = [f"f{n}" for n in range(200)]
    found = searched(names, lambda bad: 1.0 if bad else 0.0)
    assert found["verdict"] == "stopped" and len(found["runs"]) == MOST_RUNS
