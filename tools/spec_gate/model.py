"""What the files of a specification hold, and how they are read.

Every number stands once, in ``values.yaml``. Requirements name it as ``{array.side}``, so a change
in one place reaches every sentence, and a formula or a rule can test it.
"""

from __future__ import annotations

import ast
import operator
import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml
from nailong_agent_sdk.foundations.contracts import StrictModel
from nailong_agent_sdk.specifications.documents import DocumentTree
from nailong_agent_sdk.specifications.preprocessing import SpecificationPreprocessor
from pydantic import Field, model_validator

PLACEHOLDER = re.compile(r"\{([a-z][a-z0-9_.]*)\}")
COMPONENTS = "architectural/components.yaml"
Number = int | float
OPERATIONS: Mapping[type, Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}


class Value(StrictModel):
    value: Number | None = None
    formula: str | None = None
    unit: str = Field(min_length=1)
    source: str = Field(min_length=1)
    decided_by: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def one_of_them(self) -> Value:
        if (self.value is None) == (self.formula is None):
            raise ValueError("a value needs either value or formula, and not both")
        return self


class Rule(StrictModel):
    id: str
    text: str = Field(min_length=1)
    holds: str = Field(min_length=1)


class Requirement(StrictModel):
    id: str = Field(pattern=r"^REQ-[A-Z]+-\d{3}$")
    text: str
    source: str = Field(min_length=1)
    depends_on: list[str] = Field(default_factory=list)
    decided_by: list[str] = Field(default_factory=list)
    assumes: list[str] = Field(default_factory=list)
    tests: list[str] = Field(default_factory=list)


class Decision(StrictModel):
    id: str = Field(pattern=r"^DEC-\d{3}$")
    question: str
    default: str
    why: str
    otherwise: str
    severity: Literal["CRITICAL", "IMPORTANT", "OPTIONAL"]
    status: Literal["open", "approved"] = "open"
    approved_by: str | None = None

    @model_validator(mode="after")
    def approved_by_someone(self) -> Decision:
        if (self.status == "approved") != bool(self.approved_by):
            raise ValueError(f"{self.id}: approved_by is needed when approved, and only then")
        return self


class Assumption(StrictModel):
    id: str = Field(pattern=r"^ASM-\d{3}$")
    text: str
    kind: Literal["structural", "behavioural", "environmental"]
    said_by: str
    confidence: Literal["high", "medium", "low", "unknown"]
    criticality: Literal["CRITICAL", "IMPORTANT", "OPTIONAL"]
    if_false: str
    look_again_when: str
    status: Literal["active", "validated", "invalidated"] = "active"
    evidence: str | None = None

    @model_validator(mode="after")
    def validated_by_something(self) -> Assumption:
        if self.status != "active" and not self.evidence:
            raise ValueError(f"{self.id}: {self.status} needs evidence")
        return self


class Test(StrictModel):
    id: str = Field(pattern=r"^TEST-\d{3}$")
    text: str
    passes_when: str
    stage: str


class Component(StrictModel):
    """One block of the block diagram. ``id`` is its name there, ``files`` are patterns."""

    id: str
    does: str
    requirements: list[str] = Field(default_factory=list)
    files: list[str] = Field(default_factory=list)
    source: str = Field(min_length=1)


class Question(StrictModel):
    """One thing a specification has to answer, and how this one does."""

    id: str
    asks: str
    by: list[str] = Field(default_factory=list)
    not_applicable: str | None = None
    open: str | None = None
    severity: Literal["CRITICAL", "IMPORTANT", "OPTIONAL"] = "IMPORTANT"


class Design(StrictModel):
    name: str
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    categories: list[str]
    stages: dict[str, list[str]]


@dataclass(frozen=True)
class Specification:
    root: Path
    design: Design
    values: dict[str, Value]
    rules: list[Rule]
    requirements: dict[str, Requirement]
    category_of: dict[str, str]
    decisions: dict[str, Decision]
    assumptions: dict[str, Assumption]
    tests: dict[str, Test]
    questions: list[Question]
    documents: list[DocumentTree]
    components: list[Component] = field(default_factory=list)
    numbers: dict[str, Number] = field(default_factory=dict)
    unreadable: dict[str, str] = field(default_factory=dict)

    def told(self, text: str) -> str:
        """The text with every known value in place of its name."""

        def put(found: re.Match[str]) -> str:
            number = self.numbers.get(found[1])
            return found[0] if number is None else shown(number)

        return PLACEHOLDER.sub(put, text)

    def leans_on(self) -> dict[str, list[str]]:
        """For every item, the items it rests on."""

        edges = {
            name: [*names_in(item.formula or ""), *item.decided_by]
            for name, item in self.values.items()
        }
        for name, item in self.requirements.items():
            edges[name] = [
                *item.depends_on,
                *item.decided_by,
                *item.assumes,
                *PLACEHOLDER.findall(item.text),
            ]
        return edges

    def resting_on(self, name: str) -> list[str]:
        """Everything that has to be looked at again when ``name`` changes."""

        edges, found, waiting = self.leans_on(), set[str](), [name]
        while waiting:
            now = waiting.pop()
            for item, below in edges.items():
                if now in below and item not in found and item != name:
                    found.add(item)
                    waiting.append(item)
        return sorted(found)


def shown(number: Number) -> str:
    if isinstance(number, float) and not number.is_integer():
        return f"{number:g}"
    return f"{int(number):,}"


def names_in(formula: str) -> list[str]:
    if not formula:
        return []
    return list(dict.fromkeys(_names(ast.parse(formula, mode="eval").body)))


def _names(node: ast.AST) -> Iterator[str]:
    if isinstance(node, ast.Attribute | ast.Name):
        yield ast.unparse(node)
        return
    for child in ast.iter_child_nodes(node):
        yield from _names(child)


def work_out(formula: str, numbers: Mapping[str, Number]) -> Any:
    """Arithmetic and comparisons over named values, and nothing else."""

    def of(node: ast.AST) -> Any:
        match node:
            case ast.Constant(value=int() | float() as number):
                return number
            case ast.Name() | ast.Attribute():
                return numbers[ast.unparse(node)]
            case ast.BinOp(left=left, op=op, right=right) if type(op) in OPERATIONS:
                return OPERATIONS[type(op)](of(left), of(right))
            case ast.Compare(left=left, ops=[op], comparators=[right]) if type(op) in OPERATIONS:
                return OPERATIONS[type(op)](of(left), of(right))
            case _:
                raise ValueError(f'"{ast.unparse(node)}" is not allowed in a formula')

    return of(ast.parse(formula, mode="eval").body)


def _load(root: Path, name: str) -> Any:
    try:
        return yaml.safe_load((root / name).read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ValueError(f"{name} is not valid YAML: {error}") from error


def _table(root: Path) -> dict[str, Any]:
    table = _load(root, "values.yaml")
    if not isinstance(table, dict) or not {"values", "rules"} <= set(table):
        raise ValueError("values.yaml needs the two parts values and rules")
    return table


def read_numbers(root: Path) -> dict[str, Number]:
    """The numbers alone, for a check that needs nothing else of the specification."""

    items = _table(root)["values"].items()
    return _numbers({name: Value.model_validate(item) for name, item in items})[0]


def read(root: Path) -> Specification:
    def load(name: str) -> Any:
        return _load(root, name)

    def listed(name: str, kind: Any) -> dict[str, Any]:
        found: dict[str, Any] = {}
        for item in load(name) or []:
            made = kind.model_validate(item)
            if made.id in found:
                raise ValueError(f"{made.id} stands twice in {name}")
            found[made.id] = made
        return found

    design = Design.model_validate(load("design.yaml"))
    table = _table(root)
    values = {name: Value.model_validate(item) for name, item in table["values"].items()}
    requirements: dict[str, Requirement] = {}
    category_of: dict[str, str] = {}
    for category in design.categories:
        if not (root / category / "requirements.yaml").exists():
            continue
        for name, item in listed(f"{category}/requirements.yaml", Requirement).items():
            if name in requirements:
                raise ValueError(f"{name} stands in both {category_of[name]} and {category}")
            requirements[name], category_of[name] = item, category
    reader = SpecificationPreprocessor(root)
    numbers, unreadable = _numbers(values)
    return Specification(
        root=root,
        design=design,
        values=values,
        rules=[Rule.model_validate(item) for item in table["rules"]],
        requirements=requirements,
        category_of=category_of,
        decisions=listed("assumptions/decisions.yaml", Decision),
        assumptions=listed("assumptions/assumptions.yaml", Assumption),
        tests=listed("verification/tests.yaml", Test),
        questions=list(listed("coverage.yaml", Question).values()),
        documents=reader.process_manifest(reader.load_manifest()),
        components=list(listed(COMPONENTS, Component).values())
        if (root / COMPONENTS).exists()
        else [],
        numbers=numbers,
        unreadable=unreadable,
    )


def _numbers(values: Mapping[str, Value]) -> tuple[dict[str, Number], dict[str, str]]:
    known = {name: item.value for name, item in values.items() if item.value is not None}
    waiting = {name: item.formula for name, item in values.items() if item.formula is not None}
    while waiting:
        ready = [name for name, text in waiting.items() if set(names_in(text)) <= set(known)]
        if not ready:
            break
        for name in ready:
            known[name] = work_out(waiting.pop(name), known)
    return known, {
        name: ", ".join(sorted(set(names_in(text)) - set(known))) for name, text in waiting.items()
    }
