"""Lint, elaboration and simulation with Vivado, where verilator, yosys and iverilog are missing.

Like runner.py this also runs on another computer, with Python 3.9 or later and nothing else.
Vivado writes no list of lint rules like verilator, so its lint is what it says while it reads and
elaborates the design: errors, wrong widths, latches, signals nobody drives.
"""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

PLACES = (
    "C:/Xilinx/Vivado",
    "D:/Xilinx/Vivado",
    "C:/AMDDesignTools",
    "/opt/Xilinx/Vivado",
    "/tools/Xilinx/Vivado",
)
WHERE = "NAILONG_VIVADO"
PROGRAMS = {
    "run_lint": ["vivado"],
    "run_elaboration": ["vivado"],
    "run_simulation": ["xvlog", "xelab", "xsim"],
    "run_fault_check": ["xvlog", "xelab", "xsim"],
}
_SAFE = re.compile(r"[A-Za-z0-9_./\\:+=$ ~()-]*")
_NO_NEWS = ("[Vivado_Tcl 4-5]", "[Common 17-69]", "[Synth 8-6156]")


def home() -> Path | None:
    """The folder of the newest Vivado. NAILONG_VIVADO names another one, or "off"."""

    if given := os.environ.get(WHERE):
        return None if given == "off" else Path(given)
    if found := shutil.which("xvlog"):
        return Path(found).parents[1]
    held = [p for place in PLACES for p in Path(place).glob("*") if _program(p, "xvlog").is_file()]
    return max(held, key=lambda p: [int(n) for n in re.findall(r"\d+", p.name)], default=None)


def _program(folder: Path, name: str) -> Path:
    return folder / "bin" / (f"{name}.bat" if os.name == "nt" else name)


def command(name: str, *options: str) -> list[str]:
    """Windows starts Vivado through a script, which would take some letters for commands."""

    if odd := [item for item in options if not _SAFE.fullmatch(item)]:
        raise ValueError(f"Vivado cannot be given {odd[0]!r}")
    folder = home()
    if folder is None:
        raise ValueError("Vivado is not installed here")
    return [str(_program(folder, name)), *options]


def quoted(command: list[str]) -> str:
    """The line that starts a script of Windows, which would take a word apart at its ``=``."""

    inner = " ".join(f'"{item}"' for item in command)
    return f'cmd /d /s /c "{inner}"'


def versions(tool: str) -> dict:
    folder = home()
    return {name: f"Vivado {folder.name if folder else 'unknown'}" for name in PROGRAMS[tool]}


def tops(folder: Path, sources: list[str]) -> list[str]:
    """The modules that no other module contains."""

    text = "\n".join((folder / name).read_text("utf-8", "replace") for name in sources)
    text = re.sub(r"//[^\n]*|/\*.*?\*/", " ", text, flags=re.S)
    names = re.findall(r"\bmodule\s+(?:automatic\s+|static\s+)?([A-Za-z_]\w*)", text)
    inside = {
        name for name in names if re.search(rf"(?<!module )\b{name}\s*(#\s*\(|\w+\s*\()", text)
    }
    return [name for name in dict.fromkeys(names) if name not in inside] or names[:1]


def elaborate(folder: Path, sources: list[str], start, seconds: int, log: list[str]):
    """The code and what Vivado said. One line ``latch: NAME`` is added for each latch."""

    lines = [f"read_verilog -sv {{{' '.join(sources)}}}"]
    lines += ["set part [lindex [get_parts -quiet xc7a35t*] 0]"]
    lines += ['if {$part eq ""} {set part [lindex [get_parts] 0]}']
    for top in tops(folder, sources):
        lines += [f"synth_design -rtl -top {top} -part $part -include_dirs rtl"]
        lines += ["foreach cell [get_cells -quiet -hierarchical -filter {REF_NAME =~ *LATCH*}] {"]
        lines += [f'  puts "latch: {top}/$cell"', "}", "close_design"]
    (folder / "nailong.tcl").write_text("\n".join([*lines, ""]), "utf-8")
    options = ["-mode", "batch", "-nojournal", "-nolog", "-notrace", "-source", "nailong.tcl"]
    code, text = start(command("vivado", *options), folder, seconds, log)
    return code, text.replace(folder.resolve().as_posix() + "/", "").replace("\r", "")


def read_lint(text: str) -> tuple[list[str], list[str]]:
    lines = [line for line in text.splitlines() if not any(mark in line for mark in _NO_NEWS)]
    errors = [x for x in lines if x.startswith("ERROR: ")]
    return errors, [x for x in lines if x.startswith(("WARNING: ", "CRITICAL WARNING: "))]


def about_the_design(errors: list[str]) -> bool:
    """Whether an error is one of the Verilog, and not, for example, of the licence."""

    return any("[Synth " in line or "[HDL" in line or "[VRFC " in line for line in errors)


def read_elaboration(text: str) -> tuple[list[str], list[str]]:
    absent = re.findall(r"^ERROR: .*module '([^']+)' not found", text, re.M)
    return sorted(set(absent)), re.findall(r"^latch: .*$", text, re.M)


def build(folder: Path, name: str, top: str, sources: list[str], start, seconds: int, log):
    """Compile one test. ``name`` keeps it apart from the others."""

    library = "t_" + re.sub(r"\W", "_", name)
    options = ["-sv", "-nolog", "-work", library]
    for item in ("rtl", "tb"):
        options += ["-i", item] if (folder / item).is_dir() else []
    code, text = start(command("xvlog", *options, *sources), folder, seconds, log)
    if code:
        return code, _errors(text)
    options = ["-nolog", "-L", library, f"{library}.{top}", "-s", library]
    options += ["--timescale", "1ns/1ps", "--debug", "wave"]
    code, text = start(command("xelab", *options), folder, seconds, log)
    return code, _errors(text) if code else text


def simulate(folder: Path, name: str, plusargs: list[str], start, seconds: int, log):
    """Run what was built. xsim ends with 0 also after $fatal, so that is read from its words."""

    library = "t_" + re.sub(r"\W", "_", name)
    options = [library, "-R", "-nolog", "-onerror", "quit"]
    for item in plusargs:
        options += ["-testplusarg", item]
    code, text = start(command("xsim", *options), folder, seconds, log)
    printed = said(text)
    bad = re.search(r"^(Fatal|FATAL_ERROR|ERROR): ?.*$", printed, re.M)
    return (code or 1, f"{printed}\n{bad[0]}") if bad else (code, printed)


def said(text: str) -> str:
    """What the test printed, without what xsim says about itself."""

    text = text.replace("\r", "").partition("\nrun -all\n")[2] or text
    return "\n".join(
        x for x in text.splitlines() if x != "exit" and not x.startswith("INFO: [Common 17-206]")
    )


def _errors(text: str) -> str:
    return "\n".join(x for x in text.splitlines() if x.startswith("ERROR: ")) or text
