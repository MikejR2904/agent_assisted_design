"""Reads timing constraints before a tool runs them, because to OpenSTA they are a program."""

from __future__ import annotations

import re
from pathlib import Path

COMMANDS = {
    "create_clock",
    "create_generated_clock",
    "current_design",
    "group_path",
    "set",
    "set_case_analysis",
    "set_clock_groups",
    "set_clock_latency",
    "set_clock_transition",
    "set_clock_uncertainty",
    "set_disable_timing",
    "set_driving_cell",
    "set_false_path",
    "set_input_delay",
    "set_input_transition",
    "set_load",
    "set_max_capacitance",
    "set_max_delay",
    "set_max_fanout",
    "set_max_transition",
    "set_min_delay",
    "set_multicycle_path",
    "set_output_delay",
    "set_propagated_clock",
    "set_timing_derate",
    "set_units",
}
EXCEPTIONS = {
    "set_case_analysis",
    "set_clock_groups",
    "set_disable_timing",
    "set_false_path",
    "set_max_delay",
    "set_min_delay",
    "set_multicycle_path",
}
_ASKS = (
    "all_clocks|all_inputs|all_outputs|all_registers|current_design|expr|get_cells|get_clocks|"
    "get_lib_cells|get_lib_pins|get_libs|get_nets|get_pins|get_ports"
)
_BRACKET = re.compile(rf"\[(?!(?:{_ASKS})\b|\d+(?::\d+)?\]|\*\])")
_NAME = re.compile(r"(?!sta)[A-Za-z]\w*")
_PERIOD = re.compile(r"\bcreate_clock\b.*?-period\s+\{?(\d+(?:\.\d+)?|\.\d+)\}?(?=\s|$)")


def read(root: Path, names: list[str]) -> dict:
    """The exceptions, each with its place, and the shortest clock period. Raises at anything that
    is no plain constraint: a constraint file must not start programs or print numbers."""

    exceptions, periods = [], []
    for name in names:
        for number, line in _lines((root / name).read_text("utf-8")):
            at = f"{name}:{number}"
            words = line.split()
            if words[0] not in COMMANDS:
                raise ValueError(f"{at}: {words[0][:60]} is no timing constraint this flow accepts")
            if words[0] == "set" and (len(words) < 3 or not _NAME.fullmatch(words[1])):
                raise ValueError(f"{at}: set needs a name that does not begin with sta and a value")
            if found := _BRACKET.search(line):
                raise ValueError(f"{at}: {line[found.start() :][:60]} is not accepted in brackets")
            if ";" in line or "\\" in line:
                raise ValueError(f"{at}: write one command on a line, without ; or \\ inside it")
            if words[0] in EXCEPTIONS:
                exceptions.append(f"{at}: {' '.join(words)[:200]}")
            if found := _PERIOD.search(line):
                periods.append(float(found[1]))
    return {"exceptions": exceptions, "period": min(periods, default=None)}


def _lines(text: str) -> list[tuple[int, str]]:
    """Each command with the number of its first line. A backslash at the end joins two lines."""

    found: list[tuple[int, str]] = []
    joined = False
    for number, line in enumerate(text.splitlines(), 1):
        more = line.endswith("\\")
        part = line[:-1] if more else line
        if joined:
            found[-1] = (found[-1][0], f"{found[-1][1]} {part.strip()}")
        elif part.strip() and not part.lstrip().startswith("#"):
            found.append((number, part.strip()))
        else:
            continue
        joined = more
    return found
