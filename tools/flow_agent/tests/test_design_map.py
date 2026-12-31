"""The design as the page draws it, which has to say exactly what the specification says."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from tools.flow_agent.design_map import design_map
from tools.spec_gate.gaps import find_gaps
from tools.spec_gate.model import read

SPECIFICATION = Path(__file__).parents[3] / "specifications"
COMPONENTS = "specifications/architectural/components.yaml"
ORDER = "specifications/verification/order-of-work.csv"


@pytest.fixture
def chip(tmp_path):
    shutil.copytree(SPECIFICATION, tmp_path / "specifications")
    return tmp_path


def test_a_folder_without_a_specification_has_no_map(tmp_path):
    assert design_map(tmp_path) == {"here": False}


def test_blocks_name_requirements_that_are_there_and_the_files_that_exist(chip):
    (chip / "rtl/unit").mkdir(parents=True)
    (chip / "rtl/unit/scoreboard_top.sv").write_text("", "utf-8")
    shown = design_map(chip)
    blocks = {block["id"]: block for block in shown["blocks"]}
    assert blocks["Scoreboard"]["found"] == ["rtl/unit/scoreboard_top.sv"]
    assert blocks["DMA"]["found"] == []
    for block in blocks.values():
        assert {shown["items"][name]["kind"] for name in block["requirements"]} == {"requirement"}
        assert block["id"] in shown["diagrams"][0]["text"]


def test_a_pattern_does_not_lead_out_of_the_project(chip):
    (chip.parent / "secret.txt").write_text("", "utf-8")
    text = (chip / COMPONENTS).read_text("utf-8")
    text = text.replace('"rtl/**/*scoreboard*"', '"../*.txt", "C:/*", "/*"')
    (chip / COMPONENTS).write_text(text, "utf-8")
    assert [b["found"] for b in design_map(chip)["blocks"] if b["id"] == "Scoreboard"] == [[]]


def test_items_carry_their_numbers_state_and_file(chip):
    items = design_map(chip)["items"]
    assert "8 x 8 cells" in items["REQ-ARCH-001"]["text"]
    assert items["array.side"]["text"] == "8 cells"
    assert items["DEC-001"]["state"] == "open"
    assert all((chip / item["path"]).is_file() for item in items.values())


def test_a_stage_waits_for_the_one_it_names_or_for_all_open_ends(chip):
    stages = {stage["id"]: stage for stage in design_map(chip)["stages"]}
    assert [stages[name]["after"] for name in ("M0", "M2", "M5")] == [[], ["M1"], ["M1"]]
    assert stages["M6"]["after"] == ["M4", "M5"]
    assert stages["M0"]["decisions"] == ["DEC-005"]
    assert "TEST-012" not in {test for stage in stages.values() for test in stage["tests"]}
    (chip / ORDER).write_text("stage,result,go on only when\n", "utf-8")
    assert design_map(chip)["stages"] == []


def test_a_block_that_names_an_unknown_requirement_is_a_gap(chip):
    text = (chip / COMPONENTS).read_text("utf-8").replace("REQ-ARCH-013", "REQ-ARCH-999")
    (chip / COMPONENTS).write_text(text, "utf-8")
    found = [gap.locations for gap in find_gaps(read(chip / "specifications"))]
    assert ["block Scoreboard", "REQ-ARCH-999"] in found
