"""The gates with simulated chip tools, called through a real agent of the SDK.

python -m pytest tools/flow_gates/tests -p no:cacheprovider
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from nailong_agent_sdk import ScriptedModel
from nailong_agent_sdk.foundations.errors import AgentSdkError
from nailong_agent_sdk.observability.ed25519 import Ed25519Signer
from nailong_agent_sdk.starter import Agent, ModelSetup, tool
from nailong_agent_sdk.tools.decision_signatures import ApproverKeys

from tools.flow_gates.__main__ import ask_review
from tools.flow_gates.gates import Gates
from tools.flow_gates.model import Flow, read_flow
from tools.flow_gates.people import known, make_key, unlock

FLOW = Path(__file__).parents[1] / "flow.yaml"
ROLES = ("architect", "rtl-lead", "verification-lead", "physical-lead")
PEOPLE = {name: Ed25519Signer.generate(name) for name in ROLES}
GOOD = {
    "check_specification": ("specifications/generated/gap-report.yaml", "document_version: 0.1.0"),
    "run_model": ("reports/model.rpt", "behaviours: 3\nfailed: 0\nnot shown: 0\nmodel finished"),
    "run_lint": ("reports/lint.rpt", "errors: 0\nlint finished"),
    "run_elaboration": (
        "reports/elaboration.rpt",
        "missing modules: 0\nlatches: 0\nelaboration finished",
    ),
    "run_simulation": (
        "reports/simulation.rpt",
        "failed: 0\nnot run: 0\nmodel differences: 0\nrandom programs: 500\nsimulation finished",
    ),
    "run_formal": (
        "reports/formal.rpt",
        "assertions: 4\nnot proven: 0\nnot reached: 0\nformal finished",
    ),
    "run_fault_check": (
        "reports/faults.rpt",
        "planted faults: 3\nnot noticed: 0\nautomatic faults noticed: 20\n"
        "automatic faults let through: 0\ntests that noticed no fault: 0\nfaults finished",
    ),
    "run_synthesis": (
        "reports/synthesis.rpt",
        "clocks: 1\nunconstrained paths: 0\nother timing warnings: 0\nlatches: 0\n"
        "estimated slack: 0.21\ncell area: 0.40\nsynthesis finished",
    ),
    "run_equivalence": (
        "reports/equivalence.rpt",
        "points compared: 12\ndifferent points: 0\nequivalence finished",
    ),
    "run_openroad": (
        "reports/layout.rpt",
        "unrouted nets: 0\nrouting violations: 0\nblock area: 0.55\nlayout finished",
    ),
    "run_opensta": (
        "reports/timing.rpt",
        "ss_0p72v_125c setup slack: 0.05\nff hold slack: 0.02\ntiming finished",
    ),
    "run_power": ("reports/power.rpt", "active power: 52.0\nidle power: 0.8\npower finished"),
    "run_drc": ("reports/drc.rpt", "violations: 0\ndrc finished"),
    "run_lvs": ("reports/lvs.rpt", "differences: 0\nlvs finished"),
}
STEPS = [
    (["check_specification", "run_model"], "G1-specification", "architect"),
    (["run_lint", "run_elaboration"], "G2-rtl", "rtl-lead"),
    (["run_simulation", "run_formal", "run_fault_check"], "G3-verification", "verification-lead"),
    (["run_synthesis", "run_equivalence"], "G4-synthesis", "physical-lead"),
    (["run_openroad"], "G5-physical-design", "physical-lead"),
    (["run_opensta", "run_power", "run_drc", "run_lvs"], "G6-signoff", "physical-lead"),
]
VALUES = "values:\n  verification.programs: {value: 500, unit: programs, source: test}\nrules: []\n"


def answers(gates: Gates, gate: str) -> dict[str, str]:
    return {point.id: f"Read the files about {point.id}." for point in gates.reviews()[gate]}


class Bench:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.reports = {name: text for name, (_, text) in GOOD.items()}
        self.ran: list[str] = []
        keys = ApproverKeys({name: key.verifier() for name, key in PEOPLE.items()})
        self.gates = Gates(read_flow(FLOW), root, root / ".gates/log.jsonl", keys)
        self.write(
            "specifications/design.yaml", "name: T\nversion: 0.1.0\ncategories: []\nstages: {}\n"
        )
        self.write("specifications/values.yaml", VALUES)
        self.write("model/unit.py", "print(1)\n")
        for name in ("rtl/unit.sv", "tb/top.sv", "constraints/top.sdc", "netlist/top.v"):
            self.write(name, "first\n")
        for name in ("layout/top.def", "layout/top.spef", "layout/top.gds", "activity/top.saif"):
            self.write(name, "first\n")

    def write(self, name: str, text: str) -> None:
        (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        (self.root / name).write_text(text, encoding="utf-8")

    def tools(self) -> list:
        def made(name: str):
            def run() -> str:
                """Run the tool."""
                self.ran.append(name)
                if (text := self.reports[name]) is not None:
                    self.write(GOOD[name][0], text)
                return "done"

            run.__name__ = name
            return tool(run)

        def write_rtl(text: str) -> str:
            """Write the RTL."""
            self.write("rtl/unit.sv", text)
            return "written"

        def write_specification(text: str) -> str:
            """Write the specification."""
            self.write("specifications/notes.md", text)
            return "written"

        def forge() -> str:
            """Not in the flow."""
            self.ran.append("forge")
            return "done"

        return [*map(made, GOOD), tool(write_rtl), tool(write_specification), tool(forge)]

    def call(self, *names: str, **arguments: str) -> str:
        """Let an agent call the tools one after another; what the model was told comes back."""

        turns = [
            {
                "type": "tool-call",
                "call": {
                    "id": f"c{i}",
                    "name": name,
                    "arguments": arguments if name.startswith("write") else {},
                },
            }
            for i, name in enumerate(names)
        ]
        turns.append({"type": "final", "output": {"status": "complete", "answer": "done"}})
        model = ScriptedModel(turns)
        agent = Agent(
            model=ModelSetup(model, "scripted", "scripted-1"),
            instructions="Run the flow.",
            tools=self.tools(),
            workspace=self.root / "workspace",
            max_steps=len(turns) + 1,
            recoverable_refusals=True,
            before_tool=[self.gates.before_tool],
            after_tool=[self.gates.after_tool],
        )
        answer = asyncio.run(agent.run("Run the flow."))
        assert answer.ok, answer.reason
        return str([*model.calls[-1].observations, *model.calls[-1].episodes])

    def sign(self, gate: str, who: str, **options):
        digest = options.pop("digest", None) or self.gates.verdict(gate).digest
        if options.get("approved", True):
            options = {"reason": "It is enough.", "answers": answers(self.gates, gate), **options}
        return self.gates.decide(gate, PEOPLE[who], digest=digest, **options)

    def state(self) -> list[str]:
        return [verdict.state for verdict in self.gates.verdicts()]

    def up_to(self, gate: int) -> Bench:
        for tools, name, who in STEPS[:gate]:
            self.call(*tools)
            assert self.sign(name, who).open
        return self


@pytest.fixture
def bench(tmp_path):
    return Bench(tmp_path)


def test_the_whole_flow_opens_gate_by_gate(bench):
    assert bench.state() == ["not ready", *["waits"] * 5]
    bench.up_to(6)
    assert bench.state() == ["open"] * 6


@pytest.mark.parametrize(
    ("open_gates", "name", "gate"),
    [
        (0, "run_lint", "G1-specification"),
        (1, "run_simulation", "G2-rtl"),
        (2, "run_synthesis", "G3-verification"),
        (3, "run_openroad", "G4-synthesis"),
        (3, "run_opensta", "G4-synthesis"),
        (4, "run_drc", "G5-physical-design"),
    ],
)
def test_a_tool_waits_for_its_gate_and_the_agent_is_told_why(bench, open_gates, name, gate):
    told = bench.up_to(open_gates).call(name)
    assert name not in bench.ran
    assert f"waits for gate {gate}" in told and "has not made a report" in told


def test_a_tool_the_flow_does_not_name_never_runs(bench):
    assert "is in no gate of the flow" in bench.up_to(1).call("forge")
    assert "forge" not in bench.ran


def test_good_numbers_alone_do_not_open_a_gate_that_a_person_signs(bench):
    bench.call("check_specification", "run_model", "run_lint")
    assert bench.state()[0] == "needs a person" and "run_lint" not in bench.ran


def test_a_locked_specification_is_written_again_only_after_a_person_reopens_it(bench):
    told = bench.up_to(2).call("write_specification", text="more\n")
    assert "locked by gate G1-specification" in told and bench.state()[:2] == ["open", "open"]
    again = bench.sign(
        "G1-specification", "architect", approved=False, reason="The bus is 128 bits."
    )
    assert (again.state, again.why) == ("sent back", "The bus is 128 bits.")
    assert bench.state()[1] == "waits"
    bench.call("write_specification", text="more\n")
    assert (bench.root / "specifications/notes.md").read_text("utf-8") == "more\n"


def test_the_reason_of_a_decision_is_signed_too(bench):
    bench.call("check_specification", "run_model")
    bench.sign("G1-specification", "architect", approved=False, reason="No.")
    record = {k: v for k, v in bench.gates.log.read()[-1].items() if "hash" not in k}
    bench.gates.log.append({**record, "reason": "Yes."})
    assert bench.gates.verdict("G1-specification").why == "No."


def test_verilog_is_tested_and_repaired_without_a_signature_but_nothing_after_it_is_complete(bench):
    bench.up_to(1).call("run_lint", "run_elaboration", "run_simulation")
    assert "run_simulation" in bench.ran and bench.state()[1:3] == ["needs a person", "waits"]
    bench.call("write_rtl", text="second\n")
    assert "rtl/unit.sv changed; run run_lint again" in bench.call("run_simulation")
    bench.call("run_lint", "run_elaboration", "run_simulation", "run_formal", "run_fault_check")
    with pytest.raises(ValueError, match="gate G2-rtl is not open"):
        bench.sign("G3-verification", "verification-lead")
    assert "waits for gate G3-verification" in bench.call("run_synthesis")
    assert (
        bench.sign("G2-rtl", "rtl-lead").open
        and bench.sign("G3-verification", "verification-lead").open
    )


def test_signed_verilog_is_locked_and_shows_what_changed_since(bench):
    told = bench.up_to(3).call("write_rtl", text="second\n")
    assert "locked by gate G2-rtl. Only a person can reopen it" in told
    assert bench.gates.since_signed("G2-rtl")["files"] == []
    bench.sign("G2-rtl", "rtl-lead", approved=False, reason="The reset is wrong.")
    bench.call("write_rtl", text="second\n")
    bench.call("run_lint", "run_elaboration")
    assert bench.state()[:3] == ["open", "needs a person", "waits"]
    assert bench.gates.since_signed("G2-rtl")["files"] == ["rtl/unit.sv"]
    assert bench.gates.since_signed("G4-synthesis") is None


def test_a_person_answers_each_question_before_a_gate_is_complete(bench):
    bench.call("check_specification", "run_model")
    gate, given = "G1-specification", answers(bench.gates, "G1-specification")
    for wrong, told in [
        ({}, "about purpose, numbers"),
        ({**given, "numbers": "ok"}, "characters or more, about numbers"),
        ({**given, "numbers": given["purpose"]}, "two answers"),
        ({**given, "luck": "There was a lot of it today."}, "does not ask about luck"),
    ]:
        with pytest.raises(ValueError, match=told):
            bench.sign(gate, "architect", answers=wrong)
    with pytest.raises(ValueError, match="why this is enough"):
        bench.sign(gate, "architect", reason=" ")
    assert bench.state()[0] == "needs a person"
    assert bench.sign(gate, "architect").open
    record = bench.gates.log.read()[-1]
    assert record["review"]["numbers"]["asks"].startswith("Which values")
    assert record["review"]["numbers"]["answer"] == given["numbers"]


def test_the_terminal_asks_the_same_questions(bench, monkeypatch, capsys):
    bench.call("check_specification", "run_model")
    monkeypatch.setattr(
        "builtins.input", lambda asked: f"{len(capsys.readouterr().out)} signs read"
    )
    given, why = ask_review(bench.gates, "G1-specification")
    assert list(given) == ["purpose", "numbers", "behaviours", "left out"] and why


def test_an_answer_changed_after_the_signature_does_not_count(bench):
    bench.up_to(1)
    record = {k: v for k, v in bench.gates.log.read()[-1].items() if "hash" not in k}
    bench.sign("G1-specification", "architect", approved=False, reason="No.")
    record["review"]["numbers"]["answer"] = "I checked every one of them."
    bench.gates.log.append(record)
    assert bench.state()[0] == "sent back"


def test_a_flow_with_a_gate_that_nobody_signs_or_reviews_is_refused():
    given = read_flow(FLOW).model_dump(mode="json")
    for name, empty in (("signed_by", []), ("review", {})):
        first = {**given["gates"][0], name: empty}
        with pytest.raises(ValueError, match=name):
            Flow.model_validate({**given, "gates": [first, *given["gates"][1:]]})


def test_a_changed_model_shuts_the_specification(bench):
    bench.up_to(6).write("model/unit.py", "print(2)\n")
    assert bench.state() == ["not ready", *["waits"] * 5]


def test_a_limit_named_after_a_value_comes_from_the_specification(bench):
    bench.write("specifications/values.yaml", VALUES.replace("500", "501"))
    bench.up_to(2).call(*STEPS[2][0])
    assert "random programs is 500 and must be >= 501" in str(
        bench.gates.verdict("G3-verification")
    )
    bench.write("specifications/values.yaml", "values: {}\nrules: []\n")
    assert "gives no verification.programs" in str(bench.gates.verdict("G3-verification"))


def test_a_report_the_agent_wrote_itself_does_not_count(bench):
    bench.up_to(1).reports["run_lint"] = "errors: 7\nlint finished"
    bench.call("run_lint", "run_elaboration")
    bench.write("reports/lint.rpt", "errors: 0\nlint finished")
    assert [p.kind for p in bench.gates.verdict("G2-rtl").problems] == ["touched"]


def test_a_report_left_from_an_earlier_run_is_not_taken_as_new(bench):
    bench.up_to(1).call("run_lint", "run_elaboration", "write_rtl", text="second\n")
    bench.reports["run_lint"] = None
    bench.call("run_lint", "run_elaboration")
    assert [p.kind for p in bench.gates.verdict("G2-rtl").problems] == ["old"]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("ff hold slack: 0.02\ntiming finished", "unread"),
        ("ss_0p72v_125c setup slack: 0.05\nff hold slack: 0.02", "unfinished"),
        ("ss_0p72v_125c setup slack: -0.03\nff hold slack: 0.02\ntiming finished", "limit"),
    ],
)
def test_a_missing_number_is_never_a_pass(bench, text, kind):
    bench.up_to(5).reports["run_opensta"] = text
    bench.call("run_opensta", "run_power", "run_drc", "run_lvs")
    verdict = bench.gates.verdict("G6-signoff")
    assert verdict.state == "not ready" and [p.kind for p in verdict.problems] == [kind]


def test_a_waiver_needs_a_reason_and_covers_one_number_as_it_was(bench):
    bench.up_to(5).reports["run_power"] = "active power: 63\nidle power: 1.4\npower finished"
    bench.call("run_opensta", "run_power", "run_drc", "run_lvs")
    one = {"active power": "The battery budget has 5 mW left."}
    with pytest.raises(ValueError, match="idle power is 1.4 mW and must be <= 1"):
        bench.sign("G6-signoff", "architect", waive=one)
    with pytest.raises(ValueError, match="a waiver needs a reason"):
        bench.sign("G6-signoff", "architect", waive={**one, "idle power": " "})
    assert bench.sign("G6-signoff", "architect", waive={**one, "idle power": "Same."}).open
    bench.reports["run_power"] = "active power: 80\nidle power: 1.4\npower finished"
    bench.call("run_power")
    assert bench.state()[5] == "not ready"


def test_a_missing_report_cannot_be_waived(bench):
    bench.up_to(5).call("run_opensta", "run_power", "run_drc")
    with pytest.raises(ValueError, match="run_lvs has not made a report"):
        bench.sign("G6-signoff", "architect", waive={"layout against netlist": "Later."})


def test_only_the_right_person_can_sign_and_only_what_they_saw(bench):
    bench.call("check_specification", "run_model")
    with pytest.raises(ValueError, match="may not sign it"):
        bench.sign("G1-specification", "physical-lead")
    with pytest.raises(ValueError, match="does not match"):
        forged = Ed25519Signer.generate("architect")
        digest = bench.gates.verdict("G1-specification").digest
        given = answers(bench.gates, "G1-specification")
        bench.gates.decide(
            "G1-specification", forged, digest=digest, reason="Enough.", answers=given
        )
    seen = bench.gates.verdict("G1-specification").digest
    bench.write("specifications/design.yaml", "x: 3\n")
    with pytest.raises(ValueError, match="has changed since you looked"):
        bench.sign("G1-specification", "architect", digest=seen)


def test_a_no_is_kept_until_something_changes(bench):
    bench.call("check_specification", "run_model")
    assert bench.sign("G1-specification", "architect", approved=False).state == "sent back"
    assert "sent back" in bench.call("run_lint")


def test_an_edited_log_is_noticed(bench):
    bench.up_to(1)
    log = bench.root / ".gates/log.jsonl"
    log.write_text(log.read_text("utf-8").replace('"approved":true', '"approved":false'), "utf-8")
    with pytest.raises(AgentSdkError, match="does not match its hash"):
        bench.gates.verdicts()


def test_a_decision_added_to_the_log_without_the_key_does_not_count(bench):
    bench.up_to(2).call(*STEPS[2][0])
    record = next(r for r in bench.gates.log.read() if r["kind"] == "decision")
    digest = bench.gates.verdict("G3-verification").digest
    source = {**record["source"], "identifier": "verification-lead"}
    given = answers(bench.gates, "G3-verification")
    review = {name: {"asks": "?", "answer": text} for name, text in given.items()}
    bench.gates.log.append(
        {k: v for k, v in record.items() if "hash" not in k}
        | {"gate": "G3-verification", "state": digest, "source": source, "review": review}
    )
    verdict = bench.gates.verdict("G3-verification")
    assert verdict.state == "needs a person" and "does not match" in verdict.why


def test_a_flow_that_can_never_be_passed_is_refused():
    """Like G3 of the platform: it asks for the timing report of a tool that it shuts."""

    flow = read_flow(FLOW).model_dump()
    flow["gates"][3]["evidence"]["timing"] = flow["gates"][5]["evidence"]["timing"]
    with pytest.raises(ValueError, match=r"G4-synthesis can never pass.*run_opensta"):
        Flow.model_validate(flow)


def test_a_private_key_is_encrypted_and_outside_the_project(tmp_path):
    keys, root = tmp_path / "keys", tmp_path / "project"
    root.mkdir()
    held = make_key(root, "architect", "a long phrase", keys)
    assert b"ENCRYPTED" in held.read_bytes()
    signer = unlock("architect", "a long phrase", keys)
    assert known(root).keys["architect"].verify(b"x", signer.sign(b"x"))
    with pytest.raises(ValueError, match="does not open"):
        unlock("architect", "another phrase", keys)
    with pytest.raises(ValueError, match="has a key already"):
        make_key(root, "architect", "a long phrase", keys)
