"""The checks on a reviewer's answer. No model is called.

python -m pytest tools/spec_review/tests -p no:cacheprovider
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml
from nailong_agent_sdk.foundations.contracts import ToolExecutionResult
from nailong_agent_sdk.starter import ToolEvent

from tools.spec_review.review import HERE, Reading, Review, copy_of

QUOTE = {"file": "pdk/notes.md", "quote": "There are two targets from the same Verilog"}


@pytest.fixture
def seen(tmp_path, monkeypatch):
    monkeypatch.chdir(Path(__file__).parents[3])
    reading = Reading(copy_of(tmp_path / "copy", []), ["N1"], ["pdk.a"])
    for name in reading.documents:
        read(reading, name)
    return reading


def read(reading, name, lines=None):
    count = len((reading.root / name).read_text("utf-8").splitlines())
    output = {"path": name, "lines": [{"line": n + 1} for n in range(lines or count)]}
    result = ToolExecutionResult(status="succeeded", output=output)
    reading.note(ToolEvent("read_file", {}, 1, result))


def answer(**changes):
    finding = {
        "title": "No process",
        "kind": "missing",
        "severity": "critical",
        "what": "No process is named.",
        "question": "Which process?",
        "looked_for": ["22 nm"],
        "where": [QUOTE],
    }
    needs = [{"need": changes.pop("need", "N1"), "verdict": "missing", "why": "None is named."}]
    question = {"question": "pdk.a", "verdict": "missing", "why": "None is named."}
    question |= changes.pop("question", {})
    return Review.model_validate(
        {
            "status": "complete",
            "needs": needs,
            "questions": [question],
            "findings": [finding | changes],
        }
    )


@pytest.mark.parametrize("label", ["N1", "N1 process: 22 nm low-power CMOS", "N1: process"])
def test_a_good_answer_is_accepted_however_the_need_is_labelled(seen, label):
    assert seen.problems(answer(need=label)) == []


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"where": [QUOTE | {"quote": "The process is 22 nm"}]}, "pdk/notes.md does not say"),
        ({"where": [QUOTE | {"file": "pdk/process.md"}]}, "there is no document"),
        ({"looked_for": []}, "which words were searched for"),
        ({"kind": "unclear", "where": []}, "quotes nothing"),
        ({"need": "N10"}, "need N1 is not judged"),
        ({"question": {"question": "pdk.b"}}, "question pdk.a is not judged"),
        ({"question": {"verdict": "answered"}}, "called answered without a quotation"),
    ],
)
def test_a_claim_the_documents_do_not_carry_is_named(seen, changes, problem):
    assert any(problem in text for text in seen.problems(answer(**changes)))


def test_a_document_read_in_part_is_not_read(seen):
    del seen.seen["values.yaml"]
    read(seen, "values.yaml", lines=5)
    assert any(text.startswith("values.yaml: ") for text in seen.problems(answer()))


def test_the_reviewer_is_not_given_the_answers(seen):
    hidden = ("coverage.yaml", "generated", "gap-report", "README")
    assert not [name for name in seen.documents if any(word in name for word in hidden)]


def test_a_planted_omission_leaves_no_trace_in_the_numbers(tmp_path, monkeypatch):
    monkeypatch.chdir(Path(__file__).parents[3])
    planted = yaml.safe_load((HERE / "expected.yaml").read_text("utf-8"))["planted"]
    whole = copy_of(tmp_path / "whole", [])
    cut = copy_of(tmp_path / "cut", [item["remove"] for item in planted])
    ids = {}
    for root in (whole, cut):
        text = "".join(p.read_text("utf-8") for p in sorted(root.rglob("requirements.yaml")))
        ids[root] = re.findall(r"(?m)^- id: (REQ-[A-Z]+)-(\d+)", text)
        for group in {name for name, _ in ids[root]}:
            numbers = [int(number) for name, number in ids[root] if name == group]
            assert numbers == list(range(1, len(numbers) + 1))
    assert len(ids[whole]) - len(ids[cut]) == len(planted)
    assert "After reset every slot must be free" not in "".join(
        p.read_text("utf-8") for p in cut.rglob("*.yaml")
    )
