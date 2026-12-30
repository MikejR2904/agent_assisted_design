"""The skills of the flow against the real flow and specification, and the test of a skill.

python -m pytest tools/flow_skills/tests -p no:cacheprovider
"""

from __future__ import annotations

import asyncio
import re
import shutil
from pathlib import Path

import pytest
from nailong_agent_sdk.starter import ModelSetup

from tools.flow_gates.model import read_flow
from tools.flow_metrics.compare import compare
from tools.flow_skills.__main__ import main
from tools.flow_skills.skills import problems, read_skills, skills_for
from tools.flow_skills.trial import read_tasks, run_trials
from tools.spec_gate.model import read

HERE = Path(__file__).parents[3]
FLOW = read_flow(HERE / "tools/flow_gates/flow.yaml")
SPEC = read(HERE / "specifications")


@pytest.fixture
def folder(tmp_path):
    shutil.copytree(HERE / "skills", tmp_path / "skills")
    return tmp_path / "skills"


def found(folder: Path) -> list[str]:
    return problems(read_skills(folder), FLOW, SPEC)


def test_the_skills_of_the_repository_have_no_problem():
    assert found(HERE / "skills") == []
    assert main(["--root", str(HERE), "check"]) == 0


def test_only_the_skill_of_the_gate_and_the_one_for_failures_are_given():
    given = skills_for(read_skills(HERE / "skills"), "G2-rtl")
    assert [item.id for item in given] == ["diagnose-failure", "write-rtl"]
    assert "Pitfalls of the tile unit" in given[1].content
    with pytest.raises(ValueError, match="no skill names the gate G9"):
        skills_for(read_skills(HERE / "skills"), "G9")


@pytest.mark.parametrize(
    ("old", "new", "says"),
    [
        ("REQ-FUNC-001", "REQ-FUNC-999", "there is no REQ-FUNC-999"),
        ("{array.max_k}", "{array.depth}", "values.yaml has no array.depth"),
        ("# Pitfalls", "Use `run_magic`.\n# Pitfalls", "there is no tool or skill run_magic"),
        ("# Pitfalls", "See `write-poems`.\n# Pitfalls", "there is no tool or skill write-poems"),
    ],
)
def test_names_that_do_not_exist_are_found(folder, old, new, says):
    path = folder / "write-rtl/references/tile-unit-pitfalls.md"
    path.write_text(path.read_text("utf-8").replace(old, new), "utf-8")
    assert any(says in text for text in found(folder))


@pytest.mark.parametrize(
    ("old", "new", "says"),
    [
        ("run_lint run_elab", "run_simulation run_elab", "only opens after G2-rtl"),
        ("references/tile-unit-pitfalls.md", "references/none.md", "leads nowhere"),
        ("status: draft", "status: perfect", "status must be"),
        ("Use when", "For when", "does not say when to use it"),
        ("gate: G2-rtl", "gate: G1-specification", "G2-rtl has 0 skills"),
        ("Rules\n", "Rules\n" + "- one more\n" * 60, "more than 80"),
    ],
)
def test_faults_of_a_skill_are_found(folder, old, new, says):
    path = folder / "write-rtl/SKILL.md"
    path.write_text(path.read_text("utf-8").replace(old, new), "utf-8")
    assert any(says in text for text in found(folder))


def test_no_task_stands_in_a_skill():
    texts = " ".join(t for s in read_skills(HERE / "skills") for t in s.texts().values())
    held = re.sub(r"\s+", " ", texts)
    for task in read_tasks():
        for line in task.shows.splitlines():
            if len(line.strip()) > 40:
                assert re.sub(r"\s+", " ", line.strip()) not in held, task.id


def test_every_skill_with_a_task_exists_and_letters_are_spread():
    tasks = read_tasks()
    assert {task.skill for task in tasks} <= {s.name for s in read_skills(HERE / "skills")}
    letters = [task.answer for task in tasks]
    assert max(letters.count(letter) for letter in letters) <= len(tasks) / 3


def rounded(total: int, shift: int, bits: int) -> int:
    """What the Verilog of the two rounding tasks computes, with an addition of ``bits`` bits."""

    if shift:
        total = (total + (1 << (shift - 1))) & ((1 << bits) - 1)
        total = (total - (1 << bits) if total >> (bits - 1) else total) >> shift
    return max(-128, min(127, total))


@pytest.mark.parametrize(("name", "bits"), [("rounding-narrow", 32), ("rounding-wide", 33)])
def test_the_key_of_the_rounding_tasks_is_right(name, bits):
    task = next(task for task in read_tasks() if task.id == name)
    wrong = []
    for letter, text in task.choices.items():
        if numbers := [int(number) for number in re.findall(r"-?\d+", text)]:
            if rounded(*numbers, bits) != rounded(*numbers, 80):
                wrong.append(letter)
    assert (wrong or ["E"]) == [task.answer]


class Student:
    """Knows the answers only when it was given a skill."""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def next_turn(self, context):
        text = context.model_dump_json() if hasattr(context, "model_dump_json") else str(context)
        text = text.encode().decode("unicode_escape")
        self.prompts.append(text)
        task = next(t for t in read_tasks() if t.asks in text and t.choices["A"] in text)
        knows = "Rules" in text or task.id == "stall-last"
        letter = task.answer if knows else "Z"
        output = {"status": "complete", "answer": f"Because.\nANSWER: {letter}"}
        return {"type": "final", "output": output}


def test_a_trial_differs_only_by_the_skill(tmp_path):
    student = Student()
    chosen = {"stall-last", "empty-pass", "no-clock", "missed-slack", "missing-corner"}
    tasks = [task for task in read_tasks() if task.id in {*chosen, "first-error"}]
    skills = read_skills(HERE / "skills")
    setup = ModelSetup(student, "scripted", "scripted-1")
    trials = asyncio.run(run_trials(setup, skills, tasks, tmp_path, trials=1))
    assert len(trials) == 12 and {trial["problem"] for trial in trials} == {None}
    result = compare(trials)
    assert (result.without, result.with_skill) == (1 / 6, 1.0)
    assert result.verdict == "the skill helps on these tasks"
    assert not any(task.why in text for task in tasks for text in student.prompts)


def test_a_task_for_an_unknown_skill_is_refused(tmp_path):
    setup = ModelSetup(Student(), "scripted", "scripted-1")
    task = read_tasks()[0].model_copy(update={"skill": "none"})
    with pytest.raises(ValueError, match="do not exist"):
        asyncio.run(run_trials(setup, [], [task], tmp_path))
