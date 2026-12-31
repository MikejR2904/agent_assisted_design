"""Find what is missing, unclear, contradictory or untestable in a specification.

The six kinds are those of the framework document. Five are decided here without a model. The
sixth, an assumption nobody stated, cannot be: what is reported here are the decisions and
assumptions that were written down and that nobody has settled yet.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator

from nailong_agent_sdk.foundations.contracts import StrictModel

from .model import PLACEHOLDER, Specification, names_in, shown, work_out

VAGUE = re.compile(
    r"\b(fast|faster|slow|quick(?:ly)?|low|high|small|large|big|efficient(?:ly)?|several|some"
    r"|(?<!how )many"
    r"|few|enough|sufficient|minimal|minimum|maximal|good|better|appropriate|suitable|reasonable"
    r"|typical(?:ly)?|usually|normally|as needed|if possible|etc|user-friendly|robust|flexible)\b",
    re.IGNORECASE,
)
BARE_NUMBER = re.compile(r"(?<![\w.\-{])\d+(?:[.,]\d+)*(?![\w\-])")
PLAIN = {"0", "1", "2"}
SCALE = ("CRITICAL", "IMPORTANT", "OPTIONAL")


class Gap(StrictModel):
    type: str
    locations: list[str]
    description: str
    categories_touched: list[str]
    suggested_fix: str
    severity: str
    blast_radius: int
    source: str


def find_gaps(spec: Specification) -> list[Gap]:
    found = [
        *_absent(spec),
        *_unclear(spec),
        *_contradicting(spec),
        *_untraceable(spec),
        *_untestable(spec),
        *_unsettled(spec),
    ]
    return sorted(found, key=lambda gap: (SCALE.index(gap.severity), -gap.blast_radius))


def _gap(
    spec: Specification, kind: str, where: list[str], what: str, fix: str, severity: str, by: str
) -> Gap:
    resting = {item for name in where for item in spec.resting_on(name)}
    touched = {spec.category_of[item] for item in {*where, *resting} if item in spec.category_of}
    return Gap(
        type=kind,
        locations=where,
        description=what,
        categories_touched=sorted(touched),
        suggested_fix=fix,
        severity=severity,
        blast_radius=len(resting & set(spec.requirements)),
        source=by,
    )


def _absent(spec: Specification) -> Iterator[Gap]:
    held = {tree.category for tree in spec.documents}
    for category in spec.design.categories:
        if category not in held:
            yield _gap(
                spec,
                "absence",
                [f"category:{category}"],
                f'"{category}" has no document.',
                "Add one to specification-manifest.yaml.",
                "CRITICAL",
                "manifest",
            )
    listed = {tree.relative_path for tree in spec.documents}
    for path in sorted(spec.root.rglob("*")):
        name = path.relative_to(spec.root).as_posix()
        if (
            path.is_file()
            and not name.startswith("generated/")
            and name not in {*listed, "README.md", "specification-manifest.yaml"}
        ):
            yield _gap(
                spec,
                "absence",
                [name],
                f"{name} is not in the manifest, so no agent will see it.",
                "List it, or take it away.",
                "IMPORTANT",
                "manifest",
            )
    for item in spec.questions:
        answers = sum((bool(item.by), bool(item.not_applicable), bool(item.open)))
        if answers != 1 or item.open:
            yield _gap(
                spec,
                "absence",
                [item.id],
                f"{item.asks} {item.open or 'Not answered.'}",
                "Answer it with a requirement, or say why it does not apply.",
                item.severity,
                "coverage",
            )


def _unclear(spec: Specification) -> Iterator[Gap]:
    for name, item in spec.requirements.items():
        if not item.text.strip():
            yield _gap(
                spec,
                "absence",
                [name],
                "The requirement has no text.",
                "Write it.",
                "CRITICAL",
                "text",
            )
        if words := sorted({word.lower() for word in VAGUE.findall(item.text)}):
            yield _gap(
                spec,
                "ambiguity",
                [name],
                f"It says {', '.join(words)} without a measure.",
                "Give a number with a unit, or a condition that can be tested.",
                "IMPORTANT",
                "vague words",
            )
        numbers = [
            number
            for number in BARE_NUMBER.findall(PLACEHOLDER.sub("", item.text))
            if number not in PLAIN
        ]
        if numbers:
            yield _gap(
                spec,
                "ambiguity",
                [name],
                f"It holds the number {', '.join(numbers)} by hand.",
                "Put it in values.yaml with its source and name it here.",
                "IMPORTANT",
                "numbers by hand",
            )


def _contradicting(spec: Specification) -> Iterator[Gap]:
    for rule in spec.rules:
        names = names_in(rule.holds)
        if set(names) <= set(spec.numbers) and not work_out(rule.holds, spec.numbers):
            held = ", ".join(f"{name} = {shown(spec.numbers[name])}" for name in names)
            yield _gap(
                spec,
                "inconsistency",
                [rule.id, *names],
                f"{rule.text} This does not hold: {held}.",
                "Correct the value that is wrong; do not change the rule to fit.",
                "CRITICAL",
                "rule",
            )


def _untraceable(spec: Specification) -> Iterator[Gap]:
    known = {*spec.requirements, *spec.values, *spec.decisions, *spec.assumptions}
    links = spec.leans_on() | {rule.id: names_in(rule.holds) for rule in spec.rules}
    links |= {item.id: item.by for item in spec.questions}
    links |= {f"block {item.id}": item.requirements for item in spec.components}
    known_there = known | set(spec.tests) | {tree.document_id for tree in spec.documents}
    for name, below in links.items():
        for missing in sorted(set(below) - (known_there if name not in spec.leans_on() else known)):
            yield _gap(
                spec,
                "traceability",
                [name, missing],
                f"{name} names {missing}, which is nowhere.",
                "Define it or correct the name.",
                "CRITICAL",
                "links",
            )
    for name, item in spec.requirements.items():
        for missing in sorted(set(item.tests) - set(spec.tests)):
            yield _gap(
                spec,
                "traceability",
                [name, missing],
                f"{name} names {missing}, which is nowhere.",
                "Define the test or correct the name.",
                "CRITICAL",
                "links",
            )
    for name in sorted({*spec.requirements, *spec.values}):
        if name in _reached(spec, name):
            yield _gap(
                spec,
                "traceability",
                [name],
                f"{name} rests on itself.",
                "Break the circle.",
                "CRITICAL",
                "links",
            )


def _reached(spec: Specification, name: str) -> set[str]:
    edges, found, waiting = spec.leans_on(), set[str](), [name]
    while waiting:
        for below in edges.get(waiting.pop(), []):
            if below not in found:
                found.add(below)
                waiting.append(below)
    return found


def _untestable(spec: Specification) -> Iterator[Gap]:
    used = Counter(test for item in spec.requirements.values() for test in item.tests)
    for name, item in spec.requirements.items():
        if not item.tests:
            yield _gap(
                spec,
                "verifiability",
                [name],
                "No test shows whether it is met.",
                "Name a test in verification/tests.yaml.",
                "IMPORTANT",
                "tests",
            )
    for name in sorted(set(spec.tests) - set(used)):
        yield _gap(
            spec,
            "verifiability",
            [name],
            "The test shows nothing that is required.",
            "Name it in the requirement it belongs to.",
            "OPTIONAL",
            "tests",
        )


def _unsettled(spec: Specification) -> Iterator[Gap]:
    for name, item in spec.decisions.items():
        if item.status == "open":
            yield _gap(
                spec,
                "unstated_assumption",
                [name],
                f"{item.question} The default is used and nobody has approved it: {item.default}",
                "Approve the default or choose otherwise.",
                item.severity,
                "decisions",
            )
    for name, held in spec.assumptions.items():
        if held.status == "invalidated" or (
            held.status == "active" and held.criticality == "CRITICAL"
        ):
            yield _gap(
                spec,
                "unstated_assumption",
                [name],
                f"{held.text} This is {held.status}.",
                f"Settle it: {held.look_again_when}",
                held.criticality,
                "assumptions",
            )


def completeness(spec: Specification) -> float:
    """The share of the questions of ``coverage.yaml`` that are answered or do not apply."""

    done = sum(not item.open and bool(item.by or item.not_applicable) for item in spec.questions)
    return done / len(spec.questions) if spec.questions else 0.0
