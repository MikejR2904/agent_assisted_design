"""Why a number failed: the likely places, the experiment, what rests on the change, the lesson.

Stand-ins take the place of the chip tools: an error of lint is a line that holds BAD.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
import zipfile

import pytest
from nailong_agent_sdk.foundations.contracts import ToolExecutionResult
from nailong_agent_sdk.starter import ToolEvent

from tools.flow_agent.board import board
from tools.flow_agent.evidence import evidence
from tools.flow_agent.server import Chats, answer
from tools.flow_agent.why import Why, take_back
from tools.flow_gates.__main__ import open_gates
from tools.flow_gates.model import Flow
from tools.flow_gates.signed import signing
from tools.flow_lessons.lessons import Lessons
from tools.flow_tools import runner, work

LINT = {"report": "lint", "number": "lint errors"}


@pytest.fixture
def lint(project, monkeypatch):
    """Runs lint in a project, and says that the tool is there."""

    def start(command, folder, seconds, log):
        if command[1] != "--lint-only":
            return 0, f"{command[0]} 1.0"
        found = [
            f"%Error: {path.relative_to(folder).as_posix()}:1:1: bad"
            for path in sorted((folder / "rtl").glob("*.sv"))
            if "BAD" in path.read_text()
        ]
        return int(bool(found)), "\n".join(found)

    monkeypatch.setattr(runner, "_start", start)
    for place in (runner, work):
        monkeypatch.setattr(place, "missing", lambda tool: [])
    monkeypatch.setattr("tools.flow_agent.why.missing", lambda tool: [])
    monkeypatch.setattr(Flow, "gate_for", lambda self, tool: None)
    (project / "specifications").mkdir()
    (project / "rtl").mkdir()

    def run(tool="run_lint", **files):
        for name, text in files.items():
            (project / f"rtl/{name}.sv").write_text(text)
        gates = open_gates(project, sign=signing(project))
        gates.before_tool(ToolEvent(tool, {}, 0))
        told = work.run_here(gates, tool)
        gates.after_tool(
            ToolEvent(tool, {}, 0, ToolExecutionResult(status="succeeded", output=told))
        )
        return told

    return run


def tried(project, number=None):
    chats = Chats()
    given = {"project": str(project), **(number or LINT)}
    answer(chats, "POST", ["why", "try"], given)
    until = time.monotonic() + 30
    while (found := answer(chats, "GET", ["why"], given))["running"]:
        assert time.monotonic() < until
        time.sleep(0.02)
    assert found["failed"] is None
    return found


def test_the_likely_place_is_a_guess_and_the_experiment_proves_the_cause(project, lint):
    lint(a="ok", b="ok", c="ok")
    lint(a="ok\nmore\nlines\nhere", b="BAD", c="fine")
    before = Why(project, **LINT).about()
    assert before["can"] and before["found"] is None
    assert [item["path"] for item in before["guesses"]] == ["rtl/b.sv", "rtl/a.sv", "rtl/c.sv"]
    assert [item["why"] for item in before["guesses"]] == ["the report names it", "", ""]
    found = tried(project)["found"]
    assert (found["verdict"], found["sets"], found["enough"]) == ("proven", [["rtl/b.sv"]], True)
    assert found["tools"] == {"verilator": "verilator 1.0"}
    assert "+BAD" in found["files"][0]["diff"] and not found["files"][0]["checks"]
    assert (project / "rtl/b.sv").read_text() == "BAD"


def test_a_number_that_does_not_fail_or_was_never_good_has_no_experiment(project, lint):
    lint(a="BAD")
    assert "never good" in Why(project, **LINT).about()["text"]
    lint(a="ok")
    assert Why(project, **LINT).about()["text"] == "This number does not fail."
    with pytest.raises(ValueError, match="does not fail"):
        Why(project, **LINT).job()


def test_what_was_built_on_the_change_is_marked_until_it_is_repaired(project, lint):
    lint(a="ok")
    lint(a="BAD")
    lint("run_elaboration")
    tried(project)

    def doubt():
        gates = board(project)["gates"]
        return {r["name"]: r["doubt"] for gate in gates for r in gate["reports"] if r["doubt"]}

    assert "rtl/a.sv" in doubt()["elaboration"]
    held = Why(project, **LINT).about()["found"]["reached"]
    assert [item["report"] for item in held["reports"]] == ["elaboration"]
    assert held["still"] and held["repaired"] is None
    lint(a="ok again")
    assert doubt() == {}


def test_a_lesson_is_drafted_from_the_proof_and_kept_only_by_a_person(project, lint):
    lint(a="ok")
    lint(a="BAD")
    found = tried(project)["found"]
    assert found["lesson"] is None and "rtl/a.sv" in found["draft"]["cause"]
    assert "%Error: rtl/a.sv:1:1: bad" in found["draft"]["signs"]
    given = {"project": str(project), **LINT, "proven": found["id"], **found["draft"]}
    with pytest.raises(ValueError, match="name of a person"):
        answer(Chats(), "POST", ["why", "learn"], given)
    told = answer(Chats(), "POST", ["why", "learn"], {**given, "by": "Kim", "do": "Look first."})
    assert told["found"]["lesson"] == {"id": "L-001", "status": "accepted"}
    [lesson] = Lessons(open_gates(project, sign=signing(project))).give("G2-rtl")
    assert found["id"] in lesson.content and "Look first." in lesson.content
    with pytest.raises(ValueError, match="already"):
        answer(Chats(), "POST", ["why", "learn"], {**given, "by": "Kim"})
    logs = evidence(project, "none")["folder"]["logs"]
    assert [log["problems"] for log in logs] == [[], [], []]


def test_the_search_goes_to_a_computer_that_has_the_tool(project, lint, tmp_path, monkeypatch):
    lint(a="ok", b="ok")
    lint(a="more", b="BAD")
    given = {"project": str(project), **LINT}
    told = answer(Chats(), "POST", ["why", "job"], given)
    assert board(project)["jobs"] == []
    there = tmp_path / "there"
    with zipfile.ZipFile(work.where_is(project, told["job"])) as packed:
        packed.extractall(there)
    script = there / "stand_in.py"
    script.write_text(
        "import runner_real as r, sys\n"
        "from pathlib import Path\n"
        "def start(command, folder, seconds, log):\n"
        "    if command[1] != '--lint-only': return 0, 'verilator 5'\n"
        "    bad = [p.name for p in (folder / 'rtl').glob('*.sv') if 'BAD' in p.read_text()]\n"
        "    return len(bad), ''.join(f'%Error: rtl/{n}:1:1: bad\\n' for n in bad)\n"
        "r._start, r.missing = start, lambda tool: []\n"
        "sys.exit(r.main())\n"
    )
    (there / "runner_real.py").write_bytes((there / "run.py").read_bytes())
    done = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    result = there / f"result-{told['job']}.zip"
    assert take_back(open_gates(project, sign=signing(project)), result)
    found = Why(project, **LINT).about()["found"]
    assert (found["where"], found["sets"]) == ("another computer", [["rtl/b.sv"]])
    with pytest.raises(ValueError, match="taken already"):
        take_back(open_gates(project), result)


def test_a_tool_run_is_recorded_with_what_went_in_and_came_out(project, lint):
    lint(a="ok")
    record = open_gates(project).log.read()[-1]
    assert list(record["made_from"]) == ["rtl/a.sv"]
    assert record["tools"] == {"verilator": "verilator 1.0"}
    assert record["waves"] == {} and len(record["log"]) == len(record["report"]) == 64
    held = {path.name for path in (project / ".nailong/kept").iterdir()}
    assert held == {record["report"], record["made_from"]["rtl/a.sv"]}
    assert json.dumps(record["made_from"])


def test_a_test_that_became_too_weak_to_notice_a_fault_is_found(project, lint, monkeypatch):
    def start(command, folder, seconds, log):
        if not (folder / "rtl").is_dir() or command[0] != "vvp":
            return 0, "version 12"
        planted = "x - y" in (folder / "rtl/a.sv").read_text()
        bad = planted and "looks" in (folder / "tb/t.sv").read_text()
        return 0, "compared: 1\n" + ("" if bad else "result: pass\n")

    monkeypatch.setattr(runner, "_start", start)
    (project / "tb").mkdir()
    (project / "tb/tests.yaml").write_text("tests: [{id: TEST-001, top: t, files: [t.sv]}]\n")
    (project / "tb/faults.yaml").write_text(
        "faults: [{id: FAULT-001, what: minus, file: a.sv, find: x + y, put: x - y, "
        "tests: [TEST-001]}]\n"
    )
    (project / "tb/t.sv").write_text("looks\n")
    lint("run_fault_check", a="x + y;\n")
    (project / "tb/t.sv").write_text("sleeps\n")
    lint("run_fault_check", a="x + y ;\n")
    asked = {"report": "planted faults", "number": "planted faults nobody noticed"}
    found = tried(project, asked)["found"]
    assert found["verdict"] == "proven" and found["sets"] == [["tb/t.sv"]]
