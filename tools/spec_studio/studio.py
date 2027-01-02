"""An agent to think a specification through with. It writes drafts; a person decides and locks."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml
from nailong_agent_sdk import ContextProjectionPolicy
from nailong_agent_sdk.observability.signers import CheckpointSigner
from nailong_agent_sdk.starter import Agent, ModelSetup, tool
from nailong_agent_sdk.starter.core_tools import multi_root_read_tools

from tools.flow_gates.gates import Gates, Verdict
from tools.flow_lessons.lessons import Lessons
from tools.spec_gate.build import LOCK, MADE, SCALE, build, lock, report
from tools.spec_gate.gaps import find_gaps
from tools.spec_gate.model import read

from .behaviours import FORMAT, REPORT, Behaviours, run_behaviours

GATE = "G1-specification"
DECISIONS = "assumptions/decisions.yaml"
ASSUMPTIONS = "assumptions/assumptions.yaml"
MAX_STEPS = 24
# Whole documents fit. With the usual short previews an agent reads the same file again and again.
ROOM = ContextProjectionPolicy(
    context_token_budget=140_000, episode_token_budget=120_000, tool_result_preview_chars=40_000
)

INSTRUCTIONS = f"""\
You help a person work out the specification of a chip design until it can be locked.

Talk like a colleague at a whiteboard: say what you think, name alternatives with what each costs,
and ask at most two questions at a time, the ones that change the most first.

- The person decides. A choice they have not made goes into assumptions/decisions.yaml as an open
  decision with a default, a reason and what happens otherwise. Never call it settled.
- Read a file before you change it. Numbers live in values.yaml with their source and are named in
  the text as {{array.side}}. Every requirement needs a test. Never invent a source.
- When words are not enough, write a small program in model/ in C++ or Python that shows the
  behaviour, and list it in model/behaviours.yaml. Work out the expected output by hand from the
  specification first and say how in worked_out. When program and expectation differ, find out
  which of them the specification supports, and tell the person. Never change an expectation only
  to make it match.
- After a change run check_specification, and run_model when the model is touched.
- Answer briefly. Say what you changed, and what is still open.

{FORMAT}"""


class Studio:
    def __init__(self, root: Path, gates: Gates, may_run: Callable[[Behaviours], bool]) -> None:
        self.root = root
        self.gates = gates
        self._may_run = may_run
        self.specifications = root / "specifications"
        for name in ("model", "reports"):
            (root / name).mkdir(exist_ok=True)
        _put(root / ".gates/.gitignore", "studio/\n")

    def agent(self, model: ModelSetup, workspace: Path, **options: Any) -> Agent:
        reading = multi_root_read_tools(
            {
                "project": self.specifications,
                "model": self.root / "model",
                "reports": self.root / "reports",
            }
        )
        return Agent(
            name="specification-studio",
            model=model,
            instructions=INSTRUCTIONS,
            tools=[reading, *self.tools(), *Lessons(self.gates).tools("specification-studio")],
            workspace=workspace,
            max_steps=MAX_STEPS,
            context=ROOM,
            recoverable_refusals=True,
            before_tool=[self.gates.before_tool],
            after_tool=[self.gates.after_tool],
            **options,
        )

    def tools(self) -> list[Any]:
        def write_specification(path: str, text: str) -> str:
            """Write a whole file of the specification. The path starts below specifications/."""
            return self._write(path, text)

        def change_specification(path: str, old: str, new: str) -> str:
            """Replace a passage that occurs exactly once in a file of the specification."""
            held = _inside(self.specifications, path)
            if not held.is_file():
                raise ValueError(f"there is no file {path}")
            return self._write(path, _replaced(held, path, old, new))

        def write_model(path: str, text: str) -> str:
            """Write a program or behaviours.yaml. The path starts below model/."""
            held = _inside(self.root / "model", path)
            if held.suffix not in {".py", ".cpp", ".h", ".yaml", ".csv", ".md"}:
                raise ValueError(f"{path}: only .py, .cpp, .h, .yaml, .csv and .md")
            _put(held, text)
            return f"Wrote model/{path}."

        def change_model(path: str, old: str, new: str) -> str:
            """Replace a passage that occurs exactly once in a file of model/."""
            held = _inside(self.root / "model", path)
            if not held.is_file():
                raise ValueError(f"there is no file model/{path}")
            _put(held, _replaced(held, path, old, new))
            return f"Changed model/{path}."

        def check_specification() -> str:
            """List the gaps of the specification and build its generated files."""
            spec = read(self.specifications)
            gaps = find_gaps(spec)
            build(spec, gaps)
            return report(spec, gaps)

        def run_model() -> str:
            """Run every program in model/behaviours.yaml and compare it with what is expected."""
            return run_behaviours(self.root, self._may_run)

        made = (
            write_specification,
            change_specification,
            write_model,
            change_model,
            check_specification,
            run_model,
        )
        return [tool(item) for item in made]

    def _write(self, path: str, text: str) -> str:
        held = _inside(self.specifications, path)
        if held.is_relative_to((self.specifications / MADE).resolve()):
            raise ValueError("generated/ is made by check_specification")
        content = yaml.safe_load(text) if held.suffix == ".yaml" else None
        if held in {_inside(self.specifications, name) for name in (DECISIONS, ASSUMPTIONS)}:
            before = yaml.safe_load(held.read_text("utf-8")) if held.is_file() else []
            if changed := _not_for_an_agent(before or [], content or []):
                raise ValueError(
                    f"only a person settles, removes or plays down {', '.join(changed)}"
                )
        _put(held, text)
        try:
            spec = read(self.specifications)
        except (ValueError, OSError) as error:
            return f"Wrote {path}, but the specification cannot be read now: {error}"
        gaps = find_gaps(spec)
        critical = sum(gap.severity == "CRITICAL" for gap in gaps)
        return f"Wrote {path}. {len(gaps)} gaps, {critical} of them critical."

    # What only the person does.

    def settle(self, name: str, person: str, evidence: str = "", holds: bool = True) -> str:
        """Approve an open decision with its default as it stands, or say that an assumption holds
        or, without ``holds``, that it is wrong. One that is wrong stays a gap of the
        specification, and a critical one keeps the gate shut."""

        if self.gates.verdict(GATE).open:
            raise ValueError("the specification is locked; reopen it first")
        spec = read(self.specifications)
        if name in spec.decisions:
            if spec.decisions[name].status == "approved":
                raise ValueError(f"{name} is approved already")
            _set(self.specifications / DECISIONS, name, status="approved", approved_by=person)
            return spec.decisions[name].default
        if name in spec.assumptions:
            if not evidence.strip():
                shows = "confirms it" if holds else "shows that it is wrong"
                raise ValueError(f"{name} is an assumption; say what {shows}")
            told = f"{evidence.strip()} ({person})"
            status = "validated" if holds else "invalidated"
            _set(self.specifications / ASSUMPTIONS, name, status=status, evidence=told)
            return spec.assumptions[name].text
        raise ValueError(f"there is no decision or assumption {name}")

    def to_look_at(self) -> str:
        """What the numbers of the gate do not say, for the person who is about to lock."""

        spec = read(self.specifications)
        lines = [report(spec, find_gaps(spec))]
        left = [q for q in spec.questions if q.not_applicable]
        lines += ["Questions that are said not to apply:"] if left else []
        lines += [f"  {q.id}: {q.asks} {q.not_applicable}" for q in left]
        ran = self.root / REPORT
        return "\n".join([*lines, ran.read_text("utf-8") if ran.is_file() else "No model was run."])

    def lock(
        self,
        signer: CheckpointSigner,
        digest: str,
        person: str,
        waive: dict[str, str],
        answers: dict[str, str],
        reason: str,
    ) -> Verdict:
        """Sign the state the person looked at, and write down the locked version."""

        spec = read(self.specifications)
        held = self.specifications / MADE / LOCK
        if held.is_file() and yaml.safe_load(held.read_text("utf-8"))["version"] == (
            spec.design.version
        ):
            raise ValueError(
                f"version {spec.design.version} was locked before; raise it in design.yaml"
            )
        verdict = self.gates.decide(
            GATE, signer, digest=digest, waive=waive, answers=answers, reason=reason
        )
        lock(spec, person, with_gaps=True)
        return self.gates.verdict(verdict.gate)

    def reopen(self, signer: CheckpointSigner, reason: str) -> Verdict:
        digest = self.gates.verdict(GATE).digest
        return self.gates.decide(GATE, signer, digest=digest, approved=False, reason=reason)


def said(output: dict[str, Any]) -> str:
    """The answer as text. Some models put the envelope of a final answer into the answer itself."""

    text = str(output["answer"])
    if text.lstrip().startswith("{"):
        try:
            inner = json.loads(text)["output"]["answer"]
        except (ValueError, KeyError, TypeError):
            return text
        return str(inner)
    return text


def _replaced(held: Path, path: str, old: str, new: str) -> str:
    text = held.read_text("utf-8")
    if (times := text.count(old)) != 1:
        raise ValueError(f"the passage occurs {times} times in {path}, not once")
    return text.replace(old, new)


def _inside(folder: Path, path: str) -> Path:
    held = (folder / path).resolve()
    if not held.is_relative_to(folder.resolve()) or held == folder.resolve():
        raise ValueError(f"{path} is outside {folder.name}/")
    return held


def _put(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _set(path: Path, name: str, **fields: str) -> None:
    """Change fields of one entry and leave the rest of the file, with its comments, as it is."""

    lines = path.read_text("utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == f"- id: {name}")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("- ")), len(lines))
    kept = [x for x in lines[start:end] if not x.startswith(tuple(f"  {key}:" for key in fields))]
    while not kept[-1].strip():
        kept.pop()
    kept += [f"  {key}: {json.dumps(value, ensure_ascii=False)}" for key, value in fields.items()]
    _put(path, "\n".join([*lines[:start], *kept, *lines[end:]]) + "\n")


def _not_for_an_agent(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> list[str]:
    """Entries that were settled, changed after that, removed, or made less severe."""

    def settled(item: dict[str, Any] | None) -> dict[str, Any] | None:
        free = item is None or item.get("status") in {None, "open", "active"}
        return None if free and not (item or {}).get("approved_by") else item

    def weight(item: dict[str, Any]) -> int:
        return SCALE.index(str(item.get("severity") or item.get("criticality")))

    old = {str(item["id"]): item for item in before}
    new = {str(item["id"]): item for item in after}
    return sorted(
        name
        for name in {*old, *new}
        if settled(old.get(name)) != settled(new.get(name))
        or (name in old and (name not in new or weight(new[name]) > weight(old[name])))
    )
