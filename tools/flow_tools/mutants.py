"""Makes faults from the Verilog itself, by fixed rules, so that nobody can choose easy ones.

Each rule is a slip a designer makes: a wrong sign, a wrong comparison, an inverted condition. Which
of them are planted follows from the content of rtl/ alone. Comments, text, declared widths,
parameters and initial blocks are left alone: a change there is no fault of the hardware.

Like runner.py this also runs on another computer, with Python 3.9 or later and nothing else.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

RULES = (
    ("adds instead of subtracting", r"(?<=[\w)\]}])\s*(?P<op>-)(?![-=:>])", "+"),
    ("subtracts instead of adding", r"(?<=[\w)\]}])\s*(?P<op>\+)(?![+=:])", "-"),
    ("compares the wrong way", r"(?<![=!])==(?!=)", "!="),
    ("compares the wrong way", r"!=(?!=)", "=="),
    ("is wrong at the limit of a comparison", r"(?<![<=])<(?![<=])", "<="),
    ("is wrong at the limit of a comparison", r"(?<![>\-=])>(?![>=])", ">="),
    ("is wrong at the limit of a comparison", r"(?<![>])>=", ">"),
    ("takes either instead of both", r"&&", "||"),
    ("takes both instead of either", r"\|\|", "&&"),
    ("mixes up and, or, xor", r"(?<![&~])&(?!&)", "|"),
    ("mixes up and, or, xor", r"(?<![|~])\|(?!\|)", "&"),
    ("mixes up and, or, xor", r"(?<!~)\^(?!~)", "|"),
    ("shifts the wrong way", r"(?<!<)<<(?![<=])", ">>"),
    ("shifts the wrong way", r"(?<!>)>>(?![>=])", "<<"),
    ("shifts without the sign", r">>>(?!=)", ">>"),
    ("ignores the sign", r"\$signed\b", "$unsigned"),
    ("leaves out an inversion", r"!(?=[\w(])", ""),
    ("leaves out an inversion", r"~(?=[\w(])", ""),
    ("sets one bit wrong", r"\b1'b0\b", "1'b1"),
    ("sets one bit wrong", r"\b1'b1\b", "1'b0"),
)
TURNED = "turns a condition around"
_HIDDEN = re.compile(
    r"//[^\n]*|/\*.*?\*/|\"(?:\\.|[^\"\\\n])*\"|`[^\n]*"
    r"|\b(?:localparam|parameter|import)\b[^;]*?(?=[;)])|\[[^\[\]\n]*:[^\[\]\n]*\]",
    re.S,
)
_IF = re.compile(r"\bif\s*\(")
_WORD = re.compile(r"\b(?:begin|end|initial)\b")


def faults_of(folder: Path, sources: list) -> list:
    """Every fault the rules can make, in the order in which they are planted. The rules take turns,
    so that a design with many additions does not get only wrong additions."""

    texts = {name: (folder / name).read_text("utf-8", "replace") for name in sorted(sources)}
    seed = hashlib.sha256(repr(sorted(texts.items())).encode()).hexdigest()
    by_rule: dict = {}
    for name, text in texts.items():
        for fault in _in_one(name, text):
            by_rule.setdefault(fault["what"], []).append(fault)

    def drawn(text: str) -> str:
        return hashlib.sha256(f"{seed} {text}".encode()).hexdigest()

    for held in by_rule.values():
        held.sort(key=lambda fault: drawn(fault["id"]))
    rules = sorted(by_rule, key=drawn)
    longest = max(map(len, by_rule.values()), default=0)
    return [by_rule[rule][n] for n in range(longest) for rule in rules if n < len(by_rule[rule])]


def _in_one(name: str, text: str) -> list:
    bare = _bare(text)
    places = [
        (*found.span("op" if "op" in found.re.groupindex else 0), put, what)
        for what, pattern, put in RULES
        for found in re.finditer(pattern, bare)
    ]
    for found in _IF.finditer(bare):
        if (end := _closing(bare, found.end() - 1)) is not None:
            inner = text[found.end() : end]
            places.append((found.end(), end, f"!({inner})", TURNED))
    made, seen = [], {}
    for start, end, put, what in sorted(places):
        line = text.count("\n", 0, start)
        held = text.splitlines()[line].strip()
        # The same line can stand in a file more than once, and hold the same rule twice.
        key = (name, held, what, put)
        seen[key] = seen.get(key, 0) + 1
        mark = hashlib.sha256(repr((*key, seen[key])).encode()).hexdigest()[:6]
        changed = text[:start] + put + text[end:]
        made.append(
            {
                "id": f"AUTO-{mark}",
                "what": what,
                "file": name,
                "line": line + 1,
                "was": held[:120],
                "now": changed.splitlines()[line].strip()[:120],
                "text": changed,
            }
        )
    return made


def _bare(text: str) -> str:
    """The text with everything that is not to be changed replaced by spaces, place by place."""

    def blank(found) -> str:
        return re.sub(r"[^\n]", " ", found[0])

    bare = _HIDDEN.sub(blank, text)
    at = 0
    while found := re.compile(r"\binitial\b").search(bare, at):
        at = _end_of_block(bare, found.end())
        bare = bare[: found.start()] + blank([bare[found.start() : at]]) + bare[at:]
    return bare


def _end_of_block(bare: str, at: int) -> int:
    depth = 0
    for word in _WORD.finditer(bare, at):
        if depth == 0 and bare[at : word.start()].strip():
            break
        depth += {"begin": 1, "end": -1}.get(word[0], 0)
        if depth == 0:
            return word.end()
    return (bare.find(";", at) + 1) or len(bare)


def _closing(bare: str, at: int):
    depth = 0
    for place in range(at, len(bare)):
        depth += {"(": 1, ")": -1}.get(bare[place], 0)
        if depth == 0:
            return place
    return None
