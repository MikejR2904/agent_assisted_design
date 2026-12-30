"""What is made from a specification: one readable document, its graph, the gaps and the lock."""

from __future__ import annotations

import hashlib
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from nailong_agent_sdk.tools.requirement_support import (
    OpenQuestion,
    QuestionPolicy,
    Requirement,
    RequirementCatalog,
    SourceKind,
)

from .gaps import Gap, completeness, find_gaps
from .model import Specification, shown

MADE = "generated"
LOCK = "version-metadata.yaml"
SCALE = ("CRITICAL", "IMPORTANT", "OPTIONAL")


def report(spec: Specification, gaps: list[Gap]) -> str:
    count = Counter(gap.severity for gap in gaps)
    lines = [
        f"{spec.design.name} {spec.design.version}: {len(spec.requirements)} requirements, "
        f"{len(spec.values)} values, {len(spec.rules)} rules, {len(spec.tests)} tests.",
        f"{completeness(spec):.0%} of {len(spec.questions)} questions answered. {len(gaps)} gaps: "
        + ", ".join(f"{count[name]} {name.lower()}" for name in SCALE)
        + ".",
    ]
    lines += [
        f"  {gap.severity:<9} {gap.type:<19} {gap.locations[0]}: {gap.description}"
        + (f" ({gap.blast_radius} requirements rest on it)" if gap.blast_radius else "")
        for gap in gaps
    ]
    return "\n".join(lines)


def build(spec: Specification, gaps: list[Gap]) -> None:
    count = Counter(gap.severity.lower() for gap in gaps)
    _write(
        spec.root / MADE / "gap-report.yaml",
        {
            "document_version": spec.design.version,
            "gaps": [gap.model_dump() for gap in gaps],
            "summary": {
                "total_gaps": len(gaps),
                **{name.lower(): count[name.lower()] for name in SCALE},
                "completeness_score": f"{completeness(spec):.0%}",
            },
        },
    )
    edges = spec.leans_on()
    _write(
        spec.root / MADE / "dependency-graph.yaml",
        {
            "nodes": sorted({*edges, *spec.decisions, *spec.assumptions}),
            "edges": [
                {"from": name, "rests_on": below}
                for name in edges
                for below in dict.fromkeys(edges[name])
            ],
        },
    )
    _write(
        spec.root / MADE / "unified-specification.yaml",
        {
            "name": spec.design.name,
            "version": spec.design.version,
            "documents": [
                {
                    "id": tree.document_id,
                    "category": tree.category,
                    "path": tree.relative_path,
                    "sha256": tree.source_hash,
                }
                for tree in spec.documents
            ],
            "requirements": [
                {
                    "id": name,
                    "category": spec.category_of[name],
                    "text": spec.told(item.text),
                    "tests": item.tests,
                    "rests_on": list(dict.fromkeys(edges[name])),
                }
                for name, item in spec.requirements.items()
            ],
        },
    )
    text = readable(spec, gaps, spec.design.categories)
    (spec.root / MADE / "specification.md").write_text(text, encoding="utf-8", newline="\n")


def readable(spec: Specification, gaps: list[Gap], categories: list[str]) -> str:
    """The specification as one text, with every number filled in."""

    lines = [f"# {spec.design.name} {spec.design.version}", ""]
    if gaps:
        lines += [f"Not locked: {len(gaps)} gaps are open. See gap-report.yaml.", ""]
    for category in categories:
        lines += [f"## {category.capitalize()}", ""]
        for tree in spec.documents:
            path = spec.root / tree.relative_path
            if tree.category == category and path.suffix in {".md", ".csv", ".mmd"}:
                lines += [f"### {tree.title}", "", *_document(path), ""]
        mine = [name for name in spec.requirements if spec.category_of[name] == category]
        if mine:
            lines += ["### Requirements", ""]
        for name in mine:
            item = spec.requirements[name]
            rests = ", ".join([*item.depends_on, *item.decided_by, *item.assumes])
            shown_by = ", ".join(item.tests) or "nothing"
            lines.append(
                f"- **{name}** {spec.told(item.text)} *Shown by {shown_by}."
                + (f" Rests on {rests}.*" if rests else "*")
            )
        if mine:
            lines.append("")
        if category == "functional":
            lines += [
                "### Values",
                "",
                "| Value | Number | Unit | Source |",
                "| --- | --- | --- | --- |",
            ]
            lines += [
                f"| {name} | {shown(spec.numbers[name]) if name in spec.numbers else '?'} "
                f"| {item.unit} | {item.source} |"
                for name, item in spec.values.items()
            ]
            lines.append("")
        if category == "verification":
            lines += [
                "### Tests",
                "",
                "| Test | What | Passes when | Stage |",
                "| --- | --- | --- | --- |",
            ]
            lines += [
                f"| {item.id} | {item.text} | {item.passes_when} | {item.stage} |"
                for item in spec.tests.values()
            ]
            lines.append("")
        if category == "assumptions":
            lines += ["### Decisions", ""]
            lines += [
                f"- **{item.id}, {item.status}.** {item.question} {item.default} Why: {item.why} "
                f"Otherwise: {item.otherwise}"
                for item in spec.decisions.values()
            ]
            lines += ["", "### Assumed", ""]
            lines += [
                f"- **{item.id}, {item.status}, {item.confidence} confidence.** {item.text} "
                f"If false: {item.if_false}"
                for item in spec.assumptions.values()
            ]
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _document(path: Path) -> list[str]:
    import csv

    text = path.read_text(encoding="utf-8")
    if path.suffix == ".mmd":
        return ["```mermaid", text.rstrip(), "```"]
    if path.suffix == ".csv":
        head, *rows = csv.reader(text.splitlines())
        return ["| " + " | ".join(row) + " |" for row in [head, ["---"] * len(head), *rows]]
    return [
        f"###{line}" if line.startswith("#") else line
        for line in text.rstrip().splitlines()
        if not line.startswith("# ")
    ]


def context(spec: Specification, stage: str) -> str:
    return readable(spec, find_gaps(spec), _categories(spec, stage))


def catalog(spec: Specification, stage: str) -> RequirementCatalog:
    """The requirements of a stage as the SDK freezes them for a run. A decision nobody has
    approved goes along as a question the agent must ask, so that it cannot settle it silently."""

    chosen = _categories(spec, stage)
    return RequirementCatalog(
        catalog_id=f"{spec.design.name}-{spec.design.version}-{stage}",
        request_sha256=_digest(spec.root),
        requirements=[
            Requirement(id=name, text=spec.told(item.text), source=SourceKind.ACCEPTANCE_CRITERIA)
            for name, item in spec.requirements.items()
            if spec.category_of[name] in chosen
        ],
        questions=[
            OpenQuestion(
                id=item.id,
                text=f"{item.question} Default: {item.default}",
                policy=QuestionPolicy.MUST_ASK,
                source=SourceKind.RISK_LIST,
            )
            for item in spec.decisions.values()
            if item.status == "open"
        ],
    )


def _categories(spec: Specification, stage: str) -> list[str]:
    if stage not in spec.design.stages:
        raise ValueError(f"{stage} is no stage; they are {', '.join(spec.design.stages)}")
    return spec.design.stages[stage]


def lock(spec: Specification, person: str, *, with_gaps: bool) -> str:
    gaps = find_gaps(spec)
    if not person.strip():
        raise ValueError("a lock needs the name of the person who decides it")
    if gaps and not with_gaps:
        raise ValueError(f"{len(gaps)} gaps are open; settle them or lock --with-gaps")
    held = spec.root / MADE / LOCK
    if held.exists() and _load(held)["version"] == spec.design.version:
        raise ValueError(
            f"version {spec.design.version} is locked already; raise it in design.yaml"
        )
    build(spec, gaps)
    _write(
        held,
        {
            "version": spec.design.version,
            "locked_by": person,
            "locked_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "open_gaps": [f"{gap.severity} {gap.locations[0]}" for gap in gaps],
            "files": _files(spec.root),
        },
    )
    return (
        f"Locked {spec.design.name} {spec.design.version} for {person} with {len(gaps)} open gaps."
    )


def changed_since_lock(root: Path) -> list[str]:
    held = root / MADE / LOCK
    if not held.exists():
        return []
    then, now = _load(held)["files"], _files(root)
    if (
        _load(held)["version"]
        != yaml.safe_load((root / "design.yaml").read_text("utf-8"))["version"]
    ):
        return []
    return sorted(name for name in {*then, *now} if then.get(name) != now.get(name))


def _files(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(
            path.read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file() and path.relative_to(root).parts[0] not in {MADE, "README.md"}
    }


def _digest(root: Path) -> str:
    listed = "\n".join(f"{name} {digest}" for name, digest in _files(root).items())
    return hashlib.sha256(listed.encode()).hexdigest()


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _write(path: Path, content: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(content, sort_keys=False, allow_unicode=True, width=100)
    path.write_text(text, encoding="utf-8", newline="\n")
