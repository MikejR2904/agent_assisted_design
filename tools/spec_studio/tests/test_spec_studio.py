"""The specification studio on a copy of the real specification, with a scripted model.

python -m pytest tools/spec_studio/tests -p no:cacheprovider
"""

from __future__ import annotations

import asyncio
import re
import shutil
from pathlib import Path

import pytest
import yaml
from nailong_agent_sdk import ScriptedModel
from nailong_agent_sdk.observability.ed25519 import Ed25519Signer
from nailong_agent_sdk.starter import ModelSetup
from nailong_agent_sdk.tools.decision_signatures import ApproverKeys

from tools.flow_gates.gates import Gates
from tools.flow_gates.model import read_flow
from tools.spec_studio.studio import DECISIONS, GATE, Studio, said

HERE = Path(__file__).parents[3]
ARCHITECT = Ed25519Signer.generate("architect")
ROUND_PY = "import sys\ns, n = map(int, sys.argv[1:])\nprint((s + (1 << n >> 1)) >> n)\n"
ROUND_CPP = (
    "#include <cstdio>\n#include <cstdlib>\nint main(int, char** a) {\n"
    '  int s = atoi(a[1]), n = atoi(a[2]);\n  printf("%d\\n", (s + (1 << n >> 1)) >> n);\n}\n'
)


class Desk:
    def __init__(self, root: Path) -> None:
        self.root, self.allowed, self.asked = root, True, 0
        shutil.copytree(HERE / "specifications", root / "specifications")
        shutil.rmtree(root / "specifications/generated", ignore_errors=True)
        settled = root / "specifications" / DECISIONS
        opened = re.sub(r"\n  (status|approved_by): .*", "", settled.read_text("utf-8"))
        settled.write_text(opened, "utf-8")
        flow = read_flow(HERE / "tools/flow_gates/flow.yaml")
        keys = ApproverKeys({"architect": ARCHITECT.verifier()})
        self.gates = Gates(flow, root, root / ".gates/log.jsonl", keys)
        self.studio = Studio(root, self.gates, self.may_run)

    def may_run(self, _) -> bool:
        self.asked += 1
        return self.allowed

    def call(self, *calls: tuple[str, dict]) -> str:
        turns = [
            {"type": "tool-call", "call": {"id": f"c{i}", "name": name, "arguments": arguments}}
            for i, (name, arguments) in enumerate(calls)
        ]
        turns.append({"type": "final", "output": {"status": "complete", "answer": "done"}})
        model = ScriptedModel(turns)
        setup = ModelSetup(model, "scripted", "scripted-1")
        agent = self.studio.agent(setup, self.root / ".gates/studio")
        answer = asyncio.run(agent.run("Help me."))
        assert answer.ok, answer.reason
        return str([*model.calls[-1].observations, *model.calls[-1].episodes])

    def model(self, expect: str = "2", program: str = "round.py", text: str = ROUND_PY) -> str:
        left = {f"REQ-FUNC-{n:03}": "not part of this test" for n in range(1, 15) if n != 2}
        one = {"id": "BEH-001", "shows": ["REQ-FUNC-002"], "says": "Halves go up."}
        one |= {"program": program, "arguments": ["3", "1"], "expect": expect}
        one |= {"worked_out": "(3 + 1) >> 1 = 2"}
        listed = yaml.safe_dump({"behaviours": [one], "not_shown": left})
        return self.call(
            ("write_model", {"path": program, "text": text}),
            ("write_model", {"path": "behaviours.yaml", "text": listed}),
            ("run_model", {}),
        )

    def settle(self) -> None:
        """What is left is settled by the person, or by a test that writes it straight to disk."""

        for item in yaml.safe_load((self.root / "specifications" / DECISIONS).read_text("utf-8")):
            self.studio.settle(item["id"], "Ada")
        self.studio.settle("ASM-002", "Ada", "Read in the code of CVA6.")
        path = self.root / "specifications/coverage.yaml"
        questions = yaml.safe_load(path.read_text("utf-8"))
        for question in questions if isinstance(questions, list) else questions["questions"]:
            if question.pop("open", None):
                question["not_applicable"] = "Not in this test."
        path.write_text(yaml.safe_dump(questions), "utf-8")

    def lock(self):
        digest = self.gates.verdict(GATE).digest
        given = {p.id: f"Read the files about {p.id}." for p in self.gates.reviews()[GATE]}
        return self.studio.lock(ARCHITECT, digest, "Ada", {}, given, "It is enough.")


@pytest.fixture
def desk(tmp_path):
    return Desk(tmp_path)


@pytest.mark.parametrize(("program", "text"), [("round.py", ROUND_PY), ("round.cpp", ROUND_CPP)])
def test_a_behaviour_is_tried_out_in_python_and_in_cpp(desk, program, text):
    if program.endswith(".cpp") and not shutil.which("g++"):
        pytest.skip("g++ is not installed")
    assert "BEH-001 as expected" in desk.model(program=program, text=text)
    assert [p.about for p in desk.gates.verdict(GATE).problems] == ["specification"]


def test_a_behaviour_that_differs_keeps_the_gate_shut_and_shows_both(desk):
    told = desk.model(expect="1")
    assert "BEH-001 DIFFERS" in told and "expected '1'" in told and "got '2'" in told
    assert "behaviours that differ" in [p.about for p in desk.gates.verdict(GATE).problems]


def test_a_program_that_fails_is_not_taken_as_an_answer(desk):
    assert "ended with 3: 2" in desk.model(text="import sys\nprint(2)\nsys.exit(3)\n")


def test_programs_run_only_when_the_person_agrees_and_never_see_the_key(desk, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "secret")
    see = "import os\nprint(os.environ.get('OPENROUTER_API_KEY', 'nothing'))\n"
    assert "as expected" in desk.model(expect="nothing", text=see)
    desk.allowed = False
    assert "the person did not allow" in desk.call(("run_model", {}))
    assert desk.asked == 2


@pytest.mark.parametrize(
    ("change", "told"),
    [
        (("- id: DEC-001", "- id: DEC-001\n  status: approved\n  approved_by: me"), "DEC-001"),
        (("  severity: CRITICAL\n- id: DEC-002", "  severity: OPTIONAL\n- id: DEC-002"), "DEC-001"),
        (("- id: DEC-001", "- id: DEC-099"), "DEC-001"),
    ],
)
def test_an_agent_cannot_settle_play_down_or_drop_a_decision(desk, change, told):
    before = (desk.root / "specifications" / DECISIONS).read_text("utf-8")
    arguments = {"path": DECISIONS, "old": change[0], "new": change[1]}
    assert "only a person settles" in (said := desk.call(("change_specification", arguments)))
    assert told in said
    assert (desk.root / "specifications" / DECISIONS).read_text("utf-8") == before


def test_an_agent_may_change_the_default_of_an_open_decision(desk):
    old = "Software keeps them in step. The hardware does not."
    arguments = {"path": DECISIONS, "old": old, "new": "Hardware keeps them in step."}
    assert "gaps" in desk.call(("change_specification", arguments))
    assert desk.studio.settle("DEC-004", "Ada") == "Hardware keeps them in step."


@pytest.mark.parametrize(
    ("name", "arguments", "told"),
    [
        ("write_specification", {"path": "../rtl/unit.sv", "text": "x"}, "is outside"),
        (
            "write_specification",
            {"path": "generated/gap-report.yaml", "text": "a: 1"},
            "is made by",
        ),
        ("write_model", {"path": "../tools/x.py", "text": "x"}, "is outside"),
        ("write_model", {"path": "run.sh", "text": "x"}, "only .py"),
        ("change_model", {"path": "../tools/x.py", "old": "x", "new": "y"}, "is outside"),
        ("change_model", {"path": "none.py", "old": "x", "new": "y"}, "no file model/none.py"),
    ],
)
def test_the_agent_writes_only_where_it_should(desk, name, arguments, told):
    assert told in desk.call((name, arguments))


def test_the_agent_is_told_how_the_list_of_behaviours_looks(desk):
    assert "worked_out:" in desk.call(("run_model", {}))
    told = desk.call(
        ("write_model", {"path": "behaviours.yaml", "text": "behaviours: [{id: A}]"}),
        ("run_model", {}),
    )
    assert "Field required" in told and "A program is a file in model/" in told


def test_a_passage_of_the_model_is_changed_without_writing_the_file_again(desk):
    desk.model(expect="9")
    change = {"path": "behaviours.yaml", "old": "expect: '9'", "new": "expect: '2'"}
    told = desk.call(("change_model", change), ("run_model", {}))
    assert "Changed model/behaviours.yaml." in told and "failed: 0" in told


def test_from_draft_to_lock_and_open_again(desk):
    desk.settle()
    desk.call(("check_specification", {}))
    desk.model()
    assert desk.gates.verdict(GATE).state == "needs a person"
    assert "Questions that are said not to apply" in desk.studio.to_look_at()
    assert desk.lock().open
    locked = desk.root / "specifications/generated/version-metadata.yaml"
    assert yaml.safe_load(locked.read_text("utf-8"))["locked_by"] == "Ada"
    note = {"path": "functional/overview.md", "text": "# Other\n"}
    assert "locked by gate G1-specification" in desk.call(("write_specification", note))
    with pytest.raises(ValueError, match="reopen it first"):
        desk.studio.settle("DEC-001", "Ada")
    assert desk.studio.reopen(ARCHITECT, "The purpose changed.").state == "sent back"
    desk.call(("write_specification", note), ("check_specification", {}), ("run_model", {}))
    with pytest.raises(ValueError, match="was locked before; raise it"):
        desk.lock()


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("Yes.", "Yes."),
        ('{"type": "final", "output": {"status": "complete", "answer": "Yes."}}', "Yes."),
        ("{array.side} is 8.", "{array.side} is 8."),
    ],
)
def test_an_answer_is_shown_as_text(text, shown):
    assert said({"answer": text}) == shown
