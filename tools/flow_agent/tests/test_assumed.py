"""What is taken for granted: in the chat, on the page, before a signature and after it breaks."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from tools.flow_agent.assumed import doubts, for_the_agent, in_the_specification, kept, untested
from tools.flow_agent.board import board
from tools.flow_gates.__main__ import open_gates

from .conftest import call
from .test_board import GAPS, RAN, chip, run  # noqa: F401
from .test_chip import results
from .test_settings import keys, page  # noqa: F401

HERE = Path(__file__).parents[3]
FILE = "specifications/assumptions/assumptions.yaml"


def assume(project, text="The unit rounds to even", **given):
    told = {"rework_minutes": 60, "test_minutes": 1, **given}
    return kept(project).state(text, "units", "the report rounds up", **told)["id"]


def with_specification(folder):
    shutil.copytree(HERE / "specifications", folder / "specifications")


def test_the_agent_is_told_what_the_specification_assumes_until_it_is_shown(tmp_path):
    assert for_the_agent(tmp_path) == []
    with_specification(tmp_path)
    (text,) = for_the_agent(tmp_path)
    assert "ASM-002, critical: A setting of CVA6" in text and "Read results through" in text
    path = tmp_path / FILE
    held = yaml.safe_load(path.read_text("utf-8"))
    for item in held:
        item |= {"status": "validated", "evidence": "seen"}
    path.write_text(yaml.safe_dump(held), "utf-8")
    assert for_the_agent(tmp_path) == [] and untested(tmp_path) == []


def test_an_assumption_of_a_chat_is_shown_before_the_signature(start, project):
    with_specification(project)
    given = {"rework_minutes": 60, "test_minutes": 1, "relied_on_by": ["ASM-002"]}
    about = {"text": "The fence clears the cache", "kind": "tool", "wrong_if": "old data is read"}
    chat, (end,) = results(start, call("assumption_state", **about, **given))
    assert end["status"] == "succeeded", end["output"]
    assert "nobody has shown" in chat.model.seen[0]
    shown = board(project)["assumed"]
    asked = open_gates(project).reviews()["G2-rtl"][-1]
    assert asked.id == "taken for granted" and "ASM-004, a-0001" in asked.asks
    assert [item["id"] for item in shown] == ["ASM-001", "ASM-002", "ASM-003", "ASM-004", "a-0001"]


def test_a_report_is_marked_until_the_file_that_rests_on_a_wrong_one_changes(chip):  # noqa: F811
    run(chip, "run_model", "reports/model.rpt", RAN.format(0))
    ident = assume(chip, relied_on_by=["model/unit.py"])
    gates = open_gates(chip)
    assert doubts(chip, gates) == {}
    kept(chip).decide(ident, "broken", "the report rounds up")
    assert ident in doubts(chip, gates)["model"]
    asked = {p.id: p for p in open_gates(chip).reviews()["G1-specification"]}
    assert "model/unit.py rests on" in asked["doubt about model"].asks
    report = next(r for r in board(chip)["gates"][0]["reports"] if r["name"] == "model")
    assert "model/unit.py rests on" in report["doubt"]
    run(chip, "run_model", "reports/model.rpt", RAN.format(0) + "\n")
    assert doubts(chip, gates)
    (chip / "model/unit.py").write_text("round up", "utf-8")
    run(chip, "run_model", "reports/model.rpt", RAN.format(0))
    assert doubts(chip, gates) == {}


def test_a_person_settles_one_on_the_page_and_can_take_it_back(page):  # noqa: F811
    ident = assume(page.folder)
    [item] = page.get("learning")["assumptions"]
    assert (item["id"], item["status"], item["lost"]) == (ident, "open", 60)
    with pytest.raises(ValueError, match="say what shows it"):
        page.post("assumption", id=ident, holds=False)
    page.post("assumption", id=ident, holds=False, why="The report says so.")
    shown = page.get("learning")
    assert shown["assumptions"][0]["status"] == "broken"
    assert shown["kinds"]["rows"][0]["here"] == [1, 1]
    assert (page.home / ".nailong/assumptions/journal.jsonl").is_file()
    page.post("assumption", id=ident, holds=None)
    shown = page.get("learning")
    assert shown["assumptions"][0]["status"] == "open" and shown["kinds"]["rows"] == []


def test_one_of_the_specification_needs_a_name_and_can_be_wrong(page):  # noqa: F811
    with_specification(page.folder)
    given = {"id": "ASM-002", "from": "specification", "holds": False, "why": "TEST-008 read 0."}
    with pytest.raises(ValueError, match="your name"):
        page.post("assumption", **given)
    page.post("assumption", **given, by="Ada")
    found = {item["id"]: item for item in in_the_specification(page.folder)}
    assert found["ASM-002"]["status"] == "broken"
    assert found["ASM-002"]["why"] == "TEST-008 read 0. (Ada)"
    assert "ASM-002, critical, WRONG" in for_the_agent(page.folder)[0]


def test_a_change_to_the_shared_counts_is_shown_and_can_be_accepted(page):  # noqa: F811
    path = page.home / ".nailong/assumptions/journal.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text('{"event":"settled","id":"a-0001"}\n', "utf-8")
    [changed] = page.get("learning")["changed"]
    assert changed["what"] == "kinds of assumptions"
