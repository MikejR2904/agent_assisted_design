"""What the page shows of the gates, and what a person can do there."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from nailong_agent_sdk.starter import ToolEvent

from tools.flow_agent.board import board, decide, let_sign
from tools.flow_gates.__main__ import open_gates

PHRASE = "a long passphrase"
GAPS = "specifications/generated/gap-report.yaml"
CLEAN = "document_version: 1\ngaps: []\n"
RAN = "behaviours: 3\nfailed: {}\nnot shown: 0\nmodel finished\n"


@pytest.fixture
def chip(tmp_path):
    for name in ("specifications/values.yaml", "model/unit.py"):
        (tmp_path / name).parent.mkdir()
        (tmp_path / name).write_text("values: {}\nrules: []\n" if "yaml" in name else "", "utf-8")
    return tmp_path


def run(chip, tool, file, text):
    gates, call = open_gates(chip), ToolEvent(tool, {}, 0)
    assert gates.before_tool(call) is None
    (chip / file).parent.mkdir(parents=True, exist_ok=True)
    (chip / file).write_text(text, "utf-8")
    gates.after_tool(ToolEvent(tool, {}, 0, SimpleNamespace(status="succeeded")))


def ready(chip, failed=0):
    run(chip, "check_specification", GAPS, CLEAN)
    run(chip, "run_model", "reports/model.rpt", RAN.format(failed))
    let_sign(chip, "architect", PHRASE, keys=chip / "keys")
    return board(chip)["gates"][0]


def sign(chip, gate, **given):
    asked = {
        "gate": gate["id"],
        "role": "architect",
        "passphrase": PHRASE,
        "state": gate["digest"],
        "approved": True,
        "reason": "enough",
        "answers": {p["id"]: f"Read the files about {p['id']}." for p in gate["review"]},
    }
    return decide(chip, {**asked, **given}, keys=chip / "keys")


def test_a_folder_without_a_specification_shows_the_plan_and_holds_nobody_up(tmp_path):
    shown = board(tmp_path)
    assert not shown["in_force"] and len(shown["gates"]) == 6
    assert {gate["state"] for gate in shown["gates"]} == {"planned"}
    assert not (tmp_path / ".gates").exists()


def test_each_number_is_shown_with_its_limit_and_who_set_it(chip):
    first = ready(chip, failed=2)
    assert first["state"] == "not ready"
    model = first["reports"][1]
    assert model["state"] == "limit" and model["in_chat"]
    number = next(n for n in model["numbers"] if n["name"] == "behaviours that differ")
    assert (number["value"], number["must"], number["limit"], number["good"]) == (2, "==", 0, False)
    assert number["source"] == "REQ-VERIF-001"


def test_a_person_approves_what_they_saw_and_it_is_in_the_history(chip):
    first = ready(chip)
    assert first["state"] == "needs a person"
    shown = sign(chip, first, reason="the model covers it")
    gate = shown["gates"][0]
    assert gate["open"] and gate["decision"]["by"] == "architect"
    assert shown["history"][0]["text"] == (
        "architect completed G1-specification: the model covers it"
    )


def test_nothing_is_signed_after_a_change_with_a_wrong_phrase_or_without_a_reason(chip):
    first = ready(chip)
    with pytest.raises(ValueError, match="passphrase"):
        sign(chip, first, passphrase="a wrong passphrase")
    with pytest.raises(ValueError, match="say why"):
        sign(chip, first, approved=False, reason="")
    with pytest.raises(ValueError, match="about purpose, numbers"):
        sign(chip, first, answers={})
    with pytest.raises(ValueError, match="a text for each question"):
        sign(chip, first, answers={"purpose": 1})
    (chip / "model/unit.py").write_text("changed", "utf-8")
    with pytest.raises(ValueError, match="changed since you looked"):
        sign(chip, first)
    assert board(chip)["gates"][0]["reports"][1]["state"] == "old"


def test_a_gate_that_is_sent_back_says_why(chip):
    gate = sign(chip, ready(chip), approved=False, reason="the reset is missing")["gates"][0]
    assert gate["state"] == "sent back" and gate["why"] == "the reset is missing"
    assert gate["decision"]["approved"] is False
    assert sign(chip, gate)["gates"][0]["open"]


def test_a_missed_number_is_excused_only_with_a_reason(chip):
    first = ready(chip, failed=2)
    with pytest.raises(ValueError, match="cannot be approved"):
        sign(chip, first)
    gate = sign(chip, first, waived={"behaviours that differ": "both are typing errors"})
    model = gate["gates"][0]["reports"][1]
    assert gate["gates"][0]["open"] and model["state"] == "good"
    assert any(number["waived"] for number in model["numbers"])
    assert "exception for behaviours that differ" in gate["history"][0]["text"]


def test_one_key_of_a_role_serves_every_project(chip, tmp_path_factory):
    ready(chip)
    other = tmp_path_factory.mktemp("other")
    (other / "specifications").mkdir()
    with pytest.raises(ValueError, match="passphrase"):
        let_sign(other, "architect", "a wrong passphrase", keys=chip / "keys")
    let_sign(other, "architect", PHRASE, keys=chip / "keys")
    assert board(other)["gates"][0]["signers"] == [{"role": "architect", "has_key": True}]
    with pytest.raises(ValueError, match="no gate is signed by"):
        let_sign(other, "somebody", PHRASE, keys=chip / "keys")
