"""Checks an RV32I CPU that somebody else wrote, with programs and a model of their own.

    python -m tools.cpu_check FOLDER [--random 200] [--seed 1]

FOLDER/rtl holds the CPU, module ``cpu`` with the ports of cpu.md. Nothing in FOLDER is changed.
Keep the outcome away from whoever writes the CPU until they say that it is ready: then a CPU that
passes its own tests and is wrong shows as one.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

from tools.flow_tools import runner

from .programs import Program, all_programs
from .rv32i import TABLE, WORDS, Trace, encode, run

HERE = Path(__file__).parent


def check(folder: Path, seed: int = 1, how_many: int = 200) -> dict[str, Any]:
    """What was compared and, for each program that went wrong, where it did first."""

    sources = sorted(p for p in (folder / "rtl").rglob("*") if p.suffix in {".v", ".sv"})
    if not sources:
        raise ValueError(f"{folder / 'rtl'} has no .v or .sv file")
    if gone := runner.missing("run_simulation"):
        raise ValueError(f"{', '.join(gone)} is not installed here")
    programs = all_programs(seed, how_many)
    log: list[str] = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as made:
        work = Path(made)
        shutil.copytree(folder / "rtl", work / "rtl")
        (work / "tb").mkdir()
        shutil.copy2(HERE / "check.sv", work / "tb/check.sv")
        laid_out = [lay_out(program) for program in programs]
        traces = [trace for _, trace in laid_out]
        (work / "programs.txt").write_text("\n".join(text for text, _ in laid_out), "ascii")
        test = {
            "id": "CHECK",
            "top": "check",
            "plusargs": [f"programs={len(programs)}"],
            "seconds": runner.SECONDS,
        }
        files = [p.relative_to(folder).as_posix() for p in sources]
        code, text = runner.compile_test(work, test, [*files, "tb/check.sv"], log)
        if code:
            return {"compiles": False, "why": text[-2000:], "programs": len(programs)}
        text = runner.start_test(work, test, log)[1]
    return judge(text, programs, traces)


def lay_out(program: Program) -> tuple[str, Trace]:
    """The program and what it does, as numbers: how many there are of each kind, then they."""

    _, ops, data = program
    trace = run(ops, [*data, *[0] * (WORDS - len(data))])
    kinds = [
        [f"{encode(op):x}" for op in ops],
        [f"{word:x}" for word in data],
        [f"{pc:08x}{rd:02x}{value:08x}" for pc, rd, value in trace.steps],
        [f"0{at:05x}{we:03x}0{word:08x}" for at, we, word in trace.stores],
    ]
    lines = [" ".join(f"{len(kind):x}" for kind in kinds), *(" ".join(kind) for kind in kinds)]
    return "\n".join(line for line in lines if line), trace


def judge(text: str, programs: list[Program], traces: list[Trace]) -> dict[str, Any]:
    good = {
        int(n): (int(steps), int(cycles))
        for n, steps, cycles in re.findall(r"^good (\d+) steps (\d+) cycles (\d+)", text, re.M)
    }
    wrong = []
    for n, step, what, got, wanted in re.findall(
        r"^bad (\d+) step (\d+) (\S+) got (\w+) wanted (\w+)", text, re.M
    ):
        name, trace = programs[int(n)][0], traces[int(n)]
        # An instruction at the wrong place was sent there by the one before it.
        astray = what == "result" and got[:8] != wanted[:8]
        ran = trace.ran[min(max(int(step) - astray, 0), len(trace.ran) - 1)]
        about = {"program": name, "step": int(step), "what": what, "instruction": str(ran)}
        wrong.append({**about, "name": ran.name, "got": got, "wanted": wanted})
    done = Counter(op.name for n in good for op in traces[n].ran)
    steps = sum(item[0] for item in good.values())
    return {
        "compiles": True,
        "programs": len(programs),
        "good": len(good),
        "wrong": wrong,
        "not reached": len(programs) - len(good) - len(wrong),
        "instructions compared": steps,
        "stores compared": sum(len(traces[n].stores) for n in good),
        "cycles for one instruction": round(sum(x[1] for x in good.values()) / max(steps, 1), 2),
        "never seen right": [name for name in TABLE if not done[name]],
        "end": "" if re.search(r"^checked \d+$", text, re.M) else text[-1500:],
    }


def passed(found: dict[str, Any]) -> bool:
    return bool(found["compiles"]) and found["good"] == found["programs"] > 0


def told(found: dict[str, Any]) -> str:
    if not found["compiles"]:
        return f"NOT RIGHT: it does not compile with the ports of cpu.md.\n{found['why']}"
    lines = [
        "RIGHT" if passed(found) else "NOT RIGHT",
        f"programs: {found['good']} of {found['programs']} as the model",
        f"instructions compared: {found['instructions compared']}",
        f"stores compared: {found['stores compared']}",
        f"cycles for one instruction: {found['cycles for one instruction']}",
        f"instructions never seen right: {', '.join(found['never seen right']) or 'none'}",
    ]
    for name, many in Counter(item["name"] for item in found["wrong"]).most_common():
        first = next(item for item in found["wrong"] if item["name"] == name)
        lines.append(
            f"  {name}: first wrong in {many} program(s), such as {first['program']} at step "
            f"{first['step']} ({first['what']}): {first['instruction']}, got {first['got']}, "
            f"wanted {first['wanted']}"
        )
    if found["not reached"]:
        lines.append(f"programs not reached: {found['not reached']}. {found['end']}")
    return "\n".join(lines)


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cpu_check")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--random", type=int, default=200)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--json", type=Path)
    asked = parser.parse_args(arguments)
    try:
        found = check(asked.folder, asked.seed, asked.random)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    if asked.json:
        asked.json.write_text(json.dumps(found, indent=1), "utf-8")
    print(told(found))
    return 0 if passed(found) else 1


if __name__ == "__main__":
    sys.exit(main())
