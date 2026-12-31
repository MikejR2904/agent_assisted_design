"""The design as its documents describe it: the blocks, what belongs to each, what rests on what,
and the order of the work.

Nothing here is made up. The blocks are those of the diagrams, and what belongs to a block stands in
``architectural/components.yaml``. A part that no document gives is empty, and the page says so.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any

from tools.spec_gate.model import Specification, read, shown

STAGES = "verification/order-of-work.csv"
AFTER = re.compile(r"\bcan start after (\w+)")
MOST_FILES = 50


def design_map(project: Path) -> dict[str, Any]:
    root = project / "specifications"
    if not (root / "design.yaml").is_file():
        return {"here": False}
    spec = read(root)
    return {
        "here": True,
        "name": spec.design.name,
        "version": spec.design.version,
        "diagrams": _diagrams(spec),
        "blocks": [
            {**item.model_dump(), "found": _found(project, item.files)} for item in spec.components
        ],
        "items": _items(spec),
        "rests_on": {name: list(dict.fromkeys(below)) for name, below in spec.leans_on().items()},
        "stages": _stages(spec),
    }


def _diagrams(spec: Specification) -> list[dict[str, str]]:
    return [
        {
            "path": f"specifications/{tree.relative_path}",
            "title": tree.title,
            "text": (spec.root / tree.relative_path).read_text("utf-8"),
        }
        for tree in spec.documents
        if tree.relative_path.endswith((".mmd", ".mermaid"))
    ]


def _found(project: Path, patterns: list[str]) -> list[str]:
    """The files of a block that are there. A pattern never leads out of the project."""

    inside = [p for p in patterns if ".." not in Path(p).parts and not Path(p).anchor]
    found = {
        path.relative_to(project).as_posix()
        for pattern in inside
        for path in project.glob(pattern)
        if path.is_file()
    }
    return sorted(found)[:MOST_FILES]


def _items(spec: Specification) -> dict[str, dict[str, Any]]:
    items: dict[str, dict[str, Any]] = {}
    for name, value in spec.values.items():
        number = shown(spec.numbers[name]) if name in spec.numbers else "?"
        unit = "" if value.unit == "none" else f" {value.unit}"
        items[name] = {
            "kind": "value",
            "text": f"{number}{unit}",
            "more": value.formula or "",
            "source": value.source,
            "path": "values.yaml",
        }
    for name, need in spec.requirements.items():
        items[name] = {
            "kind": "requirement",
            "text": spec.told(need.text),
            "source": need.source,
            "tests": need.tests,
            "path": f"{spec.category_of[name]}/requirements.yaml",
        }
    for name, choice in spec.decisions.items():
        items[name] = {
            "kind": "decision",
            "text": choice.question,
            "more": choice.default,
            "state": choice.status,
            "path": "assumptions/decisions.yaml",
        }
    for name, belief in spec.assumptions.items():
        items[name] = {
            "kind": "assumption",
            "text": belief.text,
            "more": belief.if_false,
            "state": belief.status,
            "path": "assumptions/assumptions.yaml",
        }
    for name, test in spec.tests.items():
        items[name] = {
            "kind": "test",
            "text": test.text,
            "more": test.passes_when,
            "stage": test.stage,
            "path": "verification/tests.yaml",
        }
    for item in items.values():
        item["path"] = f"specifications/{item['path']}"
    return items


def _stages(spec: Specification) -> list[dict[str, Any]]:
    """The rows of the plan. A row that says after which one it can start waits for that one. Any
    other waits for all rows above it that nothing else waits for."""

    path = spec.root / STAGES
    if not path.is_file():
        return []
    rows = [row for row in csv.reader(path.read_text("utf-8").splitlines()) if row][1:]
    names = [row[0].split()[0] for row in rows]
    made: list[dict[str, Any]] = []
    ends: list[str] = []
    for index, row in enumerate(rows):
        name, _, title = row[0].partition(" ")
        result, condition = (*row[1:3], "", "")[:2]
        after = AFTER.search(result)
        waits = [after[1]] if after and after[1] in names[:index] else ends
        ends = [end for end in ends if end not in waits] + [name]
        made.append(
            {
                "id": name,
                "title": title,
                "result": result,
                "go_on": condition,
                "after": waits,
                "tests": [
                    test.id
                    for test in spec.tests.values()
                    if test.id in condition
                    or (not test.stage.startswith("after") and name in test.stage.split())
                ],
                "decisions": [item for item in spec.decisions if item in condition],
            }
        )
    return made
