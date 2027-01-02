"""The proofs, with a stand-in for SymbiYosys that writes the files the real one writes."""

from __future__ import annotations

import os
import subprocess
import sys
import zipfile

import pytest
import yaml

from tools.flow_tools import runner, work

from .test_flow_tools import chip, gates, installed  # noqa: F401

CHECKS = """\
module a_checks (input logic clk, busy, done);
  // assert(nothing) in a comment does not count
  always @(posedge clk) begin
    assume (!(busy && done));
    if (busy) assert (!done);
    if (done) assert (!busy);
  end
endmodule
"""
WHERE = "formal/a_checks.sv"
FIRST, SECOND = "formal/a_checks.sv:5.15-5.29", "formal/a_checks.sv:6.15-6.29"
BARE = {name: os.environ[name] for name in ("SYSTEMROOT",) if name in os.environ}
ONE = {"id": "PROOF-001", "what": "busy and done", "top": "a_checks", "files": ["a_checks.sv"]}


def xml(kind, places, bad=()):
    """Like the file of sby: what is not settled is skipped, what is wrong is a failure."""

    cases = "".join(
        f'<testcase name="Property {kind}" type="{kind}" location="{at}" id="p">'
        + ("<skipped />" if at in bad else "")
        + "</testcase>"
        for at in places
    )
    return (
        f'<testsuites><testsuite><testcase name="build execution"/>{cases}</testsuite></testsuites>'
    )


@pytest.fixture
def sby(gates, monkeypatch):  # noqa: F811
    """Ends as ``state`` says for each mode, and keeps the files it was given."""

    state = {
        "prove": ("PASS", xml("ASSERT", [FIRST, SECOND])),
        "cover": ("PASS", xml("COVER", [FIRST, SECOND])),
        "asked": {},
    }

    def start(command, folder, seconds, log):
        if len(command) == 2:
            return 0, "SBY yosys-0.60"
        name = command[3]
        text = (folder / command[4]).read_text("utf-8")
        state["asked"][name] = text
        ended, properties = state[name.split("_")[1]]
        place = folder / name
        (place / "engine_0").mkdir(parents=True)
        (place / ended).write_text("", "utf-8")
        if properties:
            (place / f"{name}.xml").write_text(properties, "utf-8")
        if ended == "FAIL":
            (place / "engine_0/trace.vcd").write_text("$enddefinitions $end\n", "utf-8")
        return 0, "SBY [x] ERROR: a_checks.sv:3: syntax error" if ended == "ERROR" else ""

    monkeypatch.setattr(runner, "_start", start)
    monkeypatch.setattr(runner, "_absent", lambda tool: [])
    listed(gates, ONE)
    (gates.root / "formal/a_checks.sv").write_text(CHECKS, "utf-8")
    return state


def listed(gates, *proofs):  # noqa: F811
    (gates.root / "formal").mkdir(exist_ok=True)
    (gates.root / "formal/proofs.yaml").write_text(yaml.safe_dump({"proofs": list(proofs)}))


def numbers(gates, report):  # noqa: F811
    item = gates.flow.gate("G3-verification").evidence["proofs"]
    return [measure.read(report) for measure in item.measures.values()]


def test_a_proof_counts_when_each_assertion_is_proven_and_reached(gates, sby):  # noqa: F811
    report = work.run_here(gates, "run_formal")
    assert numbers(gates, report) == [2, 0, 0]
    assert "2 assertions proven for a run of any length" in report
    assert "taken for granted in formal/a_checks.sv:4: assume (!(busy && done));" in report
    assert "\nassumptions: 1\n" in report
    assert (gates.root / "reports/formal.rpt").read_text("utf-8") == report
    asked = sby["asked"]
    assert "mode prove\ndepth 20\n" in asked["PROOF-001_prove"]
    assert "chformal" not in asked["PROOF-001_prove"]
    assert "prep -top a_checks\nchformal -assert -coverenable\n" in asked["PROOF-001_cover"]
    assert "rtl/a.sv formal/a_checks.sv\n" in asked["PROOF-001_prove"]


@pytest.mark.parametrize(
    ("mode", "ended", "properties", "found", "says"),
    [
        ("prove", "FAIL", xml("ASSERT", [FIRST, SECOND], [SECOND]), [2, 1, 0], "is a run in which"),
        ("prove", "UNKNOWN", xml("ASSERT", [FIRST, SECOND], [FIRST]), [2, 1, 0], "not ruled out"),
        ("prove", "TIMEOUT", xml("ASSERT", [FIRST, SECOND]), [2, 1, 0], "no end after 1800"),
        ("prove", "PASS", xml("ASSERT", [FIRST]), [1, 0, 1], f"proven: {WHERE}:6"),
        ("prove", "PASS", xml("ASSERT", []), [0, 0, 2], "HAS NO ASSERTION"),
        (
            "cover",
            "FAIL",
            xml("COVER", [FIRST, SECOND], [FIRST]),
            [2, 0, 1],
            "never reached: formal",
        ),
        ("cover", "TIMEOUT", xml("COVER", [FIRST, SECOND]), [2, 0, 1], "had no end in 1800 s"),
    ],
)
def test_what_is_open_keeps_the_gate_shut(gates, sby, mode, ended, properties, found, says):  # noqa: F811
    sby[mode] = (ended, properties)
    report = work.run_here(gates, "run_formal")
    assert numbers(gates, report) == found and says in report


def test_a_wrong_run_can_be_looked_at(gates, sby):  # noqa: F811
    sby["prove"] = ("FAIL", xml("ASSERT", [FIRST, SECOND], [SECOND]))
    work.run_here(gates, "run_formal")
    assert (gates.root / "reports/waves/PROOF-001.vcd").is_file()


@pytest.mark.parametrize(
    ("mode", "ended", "properties", "says"),
    [
        ("prove", "ERROR", None, "syntax error"),
        ("prove", "PASS", None, "no list of properties"),
        ("cover", "PASS", xml("COVER", []), "did not say which assertions are reached"),
    ],
)
def test_without_an_answer_there_is_no_report(gates, sby, mode, ended, properties, says):  # noqa: F811
    sby[mode] = (ended, properties)
    with pytest.raises(ValueError, match=says):
        work.run_here(gates, "run_formal")
    assert not (gates.root / "reports/formal.rpt").exists()


def test_the_list_of_proofs_is_checked(gates, sby):  # noqa: F811
    listed(gates, ONE, ONE)
    with pytest.raises(ValueError, match="two proofs have the id PROOF-001"):
        work.job_of(gates, "run_formal")
    listed(gates, {**ONE, "files": ["../rtl/a.sv"]})
    with pytest.raises(ValueError, match="no file ../rtl/a.sv in formal/"):
        work.job_of(gates, "run_formal")
    listed(gates, {**ONE, "top": "a; shell"})
    with pytest.raises(ValueError, match="top"):
        work.job_of(gates, "run_formal")
    (gates.root / "formal/proofs.yaml").unlink()
    with pytest.raises(ValueError, match="formal/proofs.yaml does not exist"):
        work.job_of(gates, "run_formal")


def test_vivado_does_not_stand_in_for_proofs_and_the_job_holds_all_it_needs(
    gates,  # noqa: F811
    sby,
    monkeypatch,
    tmp_path,
):
    monkeypatch.setattr(runner, "_absent", lambda tool: ["sby"])
    monkeypatch.setattr(runner.vivado, "home", lambda: tmp_path)
    assert runner.missing("run_formal") == ["sby"]
    job = work.pack(gates, "run_formal", {"chat": "c", "call": 7})
    with zipfile.ZipFile(work.where_is(gates.root, job["id"])) as packed:
        names = set(packed.namelist())
        packed.extractall(tmp_path / "there")
    assert {"run.py", "proofs.py", "formal/proofs.yaml", "formal/a_checks.sv"} <= names
    command = [sys.executable, "-B", str(tmp_path / "there/run.py")]
    said = subprocess.run(command, capture_output=True, text=True, env={"PATH": "", **BARE})
    assert said.returncode == 1 and said.stderr.strip() == "sby, yosys is not installed here"
