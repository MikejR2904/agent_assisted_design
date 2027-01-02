"""Synthesis with yosys, timing without wires with OpenSTA, and the comparison of the netlist with
the Verilog by EQY.

The cells come from a library of the process, which is no part of the project: PDK_ROOT names its
folder on the computer that runs this. The report gives the digest of the library and the netlist.
Like runner.py this also runs on another computer, with Python 3.9 or later and nothing else.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

try:
    from . import sdc
except ImportError:
    import sdc  # type: ignore[import-not-found,no-redef]

MOST = 20
DEPTH = 10
YOSYS = """\
read_verilog -sv -Irtl {sources}
synth -top {top} -flatten -nofsm
tee -q -o registers.txt select -count t:$_*DFF*
tee -q -o latches.txt select -count t:$_*DLATCH*
dfflibmap {libraries}
abc {libraries}{period}
setundef -zero
clean
write_verilog -noattr netlist/{top}.v
tee -q -o stat.json stat {libraries} -json
tee -q -o stat.txt stat {libraries}
"""
STA = """\
{libraries}
read_verilog netlist/{top}.v
link_design {top}
{constraints}
puts "=== units"
report_units
puts "=== clocks"
puts [llength [all_clocks]]
puts "=== setup"
check_setup -verbose
puts "=== slack"
report_worst_slack -max
report_tns -max
puts "=== paths"
report_checks -path_delay max
puts "=== end"
"""
EQY = """\
[options]
splitnets on

[gold]
read_verilog -sv -Irtl {sources}

[gate]
{libraries}
read_verilog netlist/{top}.v

[script]
hierarchy -check -top {top}
prep -flatten -top {top}
memory_map
async2sync

[strategy sat]
use sat
depth {depth}

[strategy sby]
use sby
depth {depth}
timeout {seconds}
"""
_OPEN = ("input port", "output port", "unclocked", "unconstrained endpoint")


def synthesize(folder: Path, job: dict, log: list, runner) -> str:
    top, libraries = job["top"], _libraries(job, runner)
    constraints = sorted(f"constraints/{path.name}" for path in folder.glob("constraints/*.sdc"))
    if not constraints:
        raise runner.ToolFailed("constraints/ has no .sdc file, so no timing can be estimated")
    try:
        held = sdc.read(folder, constraints)
    except ValueError as error:
        raise runner.ToolFailed(str(error)) from error
    (folder / "netlist").mkdir(exist_ok=True)
    period = f" -D {round(held['period'] * 1000)}" if held["period"] else ""
    script = YOSYS.format(
        sources=" ".join(job["sources"]),
        top=top,
        libraries=" ".join(f"-liberty {path}" for path in libraries),
        period=period,
    )
    (folder / "synthesis.ys").write_text(script, "utf-8")
    code, text = runner._start(["yosys", "-s", "synthesis.ys"], folder, job["seconds"], log)
    netlist = folder / "netlist" / f"{top}.v"
    if code or not netlist.is_file():
        raise runner.ToolFailed(f"yosys ended with {code}: {_error(text)}")
    lines = [
        *[f"  library: {path.name} sha256 {_digest(path)}" for path in libraries],
        f"  netlist: netlist/{top}.v sha256 {_digest(netlist)}",
        *[f"  exception in {item}" for item in held["exceptions"]],
    ]
    numbers = [f"exceptions: {len(held['exceptions'])}"]
    unknown = re.findall(r"Area for cell type (\S+) is unknown", _text(folder / "stat.txt"))
    unknown = sorted(set(unknown))
    lines += [f"  the library has no {name}, so the area is not known" for name in unknown]
    cells, area = _size(folder / "stat.json", top, runner)
    numbers += [
        f"cells: {cells}",
        f"registers: {_count(folder / 'registers.txt')}",
        f"latches: {_count(folder / 'latches.txt')}",
        f"cells without a model: {len(unknown)}",
    ]
    if not unknown:
        numbers.append(f"cell area: {area / 1e6:.6f}")
    told, found = _timing(folder, job, libraries, constraints, log, runner)
    return "\n".join([*lines, *told, *numbers, *found, "synthesis finished", ""])


def _timing(
    folder: Path, job: dict, libraries: list, constraints: list, log: list, runner
) -> tuple:
    """What stays without a constraint, and the worst slack. There are no wires yet."""

    script = STA.format(
        top=job["top"],
        libraries="\n".join(f"read_liberty {path}" for path in libraries),
        constraints="\n".join(f"read_sdc {name}" for name in constraints),
    )
    (folder / "timing.tcl").write_text(script, "utf-8")
    command = ["sta", "-no_splash", "-exit", "timing.tcl"]
    code, text = runner._start(command, folder, job["seconds"], log)
    parts = dict(re.findall(r"^=== (\w+)\n(.*?)(?=^=== )", text, re.M | re.S))
    if code or "paths" not in parts:
        raise runner.ToolFailed(f"OpenSTA ended with {code}: {_error(text)}")
    unit = re.search(r"\btime\s+1(?:\.0+)?\s*(ns|ps)", parts["units"])
    if unit is None:
        raise runner.ToolFailed("OpenSTA did not say that its unit of time is 1 ns or 1 ps")
    lines, without, others, kind = [], 0, 0, False
    for line in parts["setup"].splitlines():
        if found := re.match(r"Warning.*?: There (?:is|are) (\d+) (.+)", line):
            kind = any(name in found[2] for name in _OPEN)
            without += int(found[1]) * kind
            others += int(found[1]) * (not kind)
            shown = 0
        elif not line.startswith("  ") or (shown := shown + 1) > MOST:
            continue
        lines.append(f"  {line.strip()}")
    numbers = [
        f"clocks: {int(parts['clocks'].strip() or 0)}",
        f"unconstrained paths: {without}",
        f"other timing warnings: {others}",
    ]
    for name, said in (("estimated slack", "worst slack"), ("estimated total", "tns")):
        value = re.search(rf"^{said}(?: max)? (-?\d+(?:\.\d+)?)\s*$", parts["slack"], re.M)
        if value is None:
            lines.append(f"  OpenSTA gives no {said}, so no clock reaches a path")
        else:
            numbers.append(f"{name}: {float(value[1]) / (1 if unit[1] == 'ns' else 1000):.3f}")
    return lines, numbers


def compare(folder: Path, job: dict, log: list, runner) -> str:
    """Each part of the design that EQY compares, and those it could not prove to be equal."""

    top, libraries = job["top"], _libraries(job, runner)
    text = EQY.format(
        sources=" ".join(job["sources"]),
        top=top,
        depth=DEPTH,
        seconds=max(60, job["seconds"] // 10),
        libraries="\n".join(f"read_liberty -ignore_miss_func {path}" for path in libraries),
    )
    (folder / "compare.eqy").write_text(text, "utf-8")
    command = ["eqy", "-f", "-k", "-d", "compared", "compare.eqy"]
    code, said = runner._start(command, folder, job["seconds"], log)
    place = folder / "compared"
    names = {path.stem for path in place.glob("partitions/*.il")}
    names |= {path.name for path in place.glob("strategies/*") if path.is_dir()}
    if not names:
        raise runner.ToolFailed(f"EQY ended with {code}: {_error(said)}")
    lines, different, undecided = [], 0, 0
    for name in sorted(names):
        states = {
            (_text(path).split() or ["ERROR"])[0]
            for path in place.glob(f"strategies/{name}/*/status")
        }
        if "FAIL" in states:
            different += 1
            lines.append(f"  {name} is different in the netlist")
        elif "PASS" not in states:
            undecided += 1
            lines.append(f"  {name} could not be proven to be equal")
    if code and not lines:
        raise runner.ToolFailed(f"EQY ended with {code}: {_error(said)}")
    netlist = folder / "netlist" / f"{top}.v"
    return "\n".join(
        [
            *[f"  library: {path.name} sha256 {_digest(path)}" for path in libraries],
            f"  netlist: netlist/{top}.v sha256 {_digest(netlist)}",
            *lines,
            f"points compared: {len(names)}",
            f"shown to differ: {different}",
            f"undecided: {undecided}",
            f"different points: {different + undecided}",
            "equivalence finished",
            "",
        ]
    )


def _libraries(job: dict, runner) -> list:
    """The files of cells, below PDK_ROOT of this computer."""

    root = Path(os.environ.get("PDK_ROOT", "")).expanduser().resolve()
    found = []
    for name in job["libraries"]:
        path = (root / name).resolve()
        if root not in path.parents or not path.is_file():
            raise runner.ToolFailed(f"PDK_ROOT of this computer has no file {name}")
        if re.search(r"[\s;\"'{}$\[\]]", path.as_posix()):
            raise runner.ToolFailed(f"the tools cannot read a path such as {path}")
        found.append(path)
    return found


def _size(path: Path, top: str, runner) -> tuple:
    text = _text(path)
    try:
        held = json.loads(text[text.index("{") :])["modules"]
        module = held.get(f"\\{top}") or held[top]
        return int(module["num_cells"]), float(module.get("area", 0))
    except (ValueError, KeyError, TypeError) as error:
        raise runner.ToolFailed(f"yosys did not give the size of {top}") from error


def _count(path: Path) -> str:
    found = re.search(r"(\d+) objects", _text(path))
    return found[1] if found else "unknown"


def _error(text: str) -> str:
    errors = [line.strip() for line in text.splitlines() if re.match(r"\W*error\b", line, re.I)]
    return (errors[0] if errors else text.strip()[-800:])[:800]


def _text(path: Path) -> str:
    return path.read_text("utf-8", "replace") if path.is_file() else ""


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
