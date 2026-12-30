"""Ask a model whether anything is missing in the specification for a product, and check its answer.

    python -m tools.spec_review.review --model deepseek/deepseek-v4.1-flash --work FOLDER
        [--checklist] [--planted] [--runs 2]

The reviewer is an agent of the SDK with three reading tools and no others. It works on a copy
without ``coverage.yaml`` and ``generated/``, which list the open questions already. Its answer is
accepted only if it read every line of every document, judged every need of the product, and each
quotation stands in the file it names. Those checks use no model. Whether a finding is right is for
a person to say.

With ``--checklist`` it also has to answer each question of ``coverage.yaml``, of which it is given
only the text. ``--planted`` asks about a copy too in which requirements were taken out and the rest
were numbered again, to see whether it notices.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Literal

import yaml
from nailong_agent_sdk import ContextProjectionPolicy
from nailong_agent_sdk.agent.cost_model import PriceTable, TokenPrice
from nailong_agent_sdk.starter import Agent, ToolEvent, core_tools, openai_chat
from pydantic import BaseModel, Field

HERE = Path(__file__).parent
SPECIFICATION = Path("specifications")
HIDDEN = ("coverage.yaml", "README.md", "generated")
PROVIDER = "openrouter"
MAX_STEPS = 14
PRICES = {
    "deepseek/deepseek-v4.1-flash": ("0.05", "0.24"),
    "anthropic/claude-haiku-5.5": ("0.10", "0.50"),
}
TASK = """Decide whether this specification is complete enough to build the product below.

1. Read every document of the list to its last line. Read several in one step.
2. For each need of the product, say whether the specification answers it.
3. List everything that is missing, contradictory or unclear, for this product and in the
   specification itself. A person must be able to act on each finding, so name one problem in each.

Quote the documents exactly, in at most 25 words. Do not fill a gap with a guess and do not propose
a number of your own. A finding that something is missing needs the words you searched for. If a
document says that something is left out on purpose, say so in the finding."""


CHECKLIST = """

4. Judge every question of the checklist, part by part. "answered" needs a quotation that answers
   every part of it. If one part has no answer, the verdict is "partly answered" and why names that
   part. Use "left out on purpose" only when a document says so, and then say in why whether the
   product needs it all the same. Each part without an answer is also a finding."""


class Quote(BaseModel):
    file: str
    quote: str


class Judged(BaseModel):
    need: str = Field(description="only the id of the need, such as N1")
    verdict: Literal["answered", "partly answered", "missing", "contradicted"]
    why: str
    where: list[Quote] = Field(default_factory=list)


class Answered(BaseModel):
    question: str = Field(description="only the id of the question, such as functional.a")
    verdict: Literal["answered", "partly answered", "missing", "left out on purpose"]
    why: str
    where: list[Quote] = Field(default_factory=list)


class Finding(BaseModel):
    title: str
    kind: Literal["missing", "contradictory", "unclear"]
    severity: Literal["critical", "important", "optional"]
    needs: list[str] = Field(default_factory=list)
    what: str
    question: str
    where: list[Quote] = Field(default_factory=list)
    looked_for: list[str] = Field(default_factory=list)


class Review(BaseModel):
    status: Literal["complete"]
    needs: list[Judged]
    questions: list[Answered] = Field(default_factory=list)
    findings: list[Finding]


@dataclass
class Reading:
    """Which lines of each document the agent was given, and what is wrong with its answer."""

    root: Path
    needs: list[str]
    questions: list[str] = field(default_factory=list)
    seen: dict[str, set[int]] = field(default_factory=dict)
    refused: list[str] = field(default_factory=list)

    @property
    def documents(self) -> list[str]:
        return sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*.*"))

    def note(self, event: ToolEvent) -> None:
        result = event.result
        if event.tool == "read_file" and result is not None and result.status == "succeeded":
            lines = {item["line"] for item in result.output["lines"]}
            self.seen.setdefault(Path(result.output["path"]).as_posix(), set()).update(lines)

    def unread(self) -> dict[str, int]:
        left = {}
        for name in self.documents:
            count = len((self.root / name).read_text("utf-8").splitlines())
            if missed := count - len(self.seen.get(name, set())):
                left[name] = missed
        return left

    def problems(self, review: Review) -> list[str]:
        found = [f"{name}: {count} lines were not read" for name, count in self.unread().items()]
        judged = [_name(item.need) for item in review.needs]
        found += [f"need {name} is not judged" for name in self.needs if name not in judged]
        asked = [_name(item.question) for item in review.questions]
        found += [f"question {name} is not judged" for name in self.questions if name not in asked]
        found += [
            f"question {item.question} is called answered without a quotation"
            for item in review.questions
            if item.verdict == "answered" and not item.where
        ]
        told = [*review.needs, *review.questions, *review.findings]
        for quote in (q for item in told for q in item.where):
            if quote.file not in self.documents:
                found.append(f'there is no document "{quote.file}"')
            elif _plain(quote.quote) not in _plain((self.root / quote.file).read_text("utf-8")):
                near = _nearest(quote.quote, (self.root / quote.file).read_text("utf-8"))
                found.append(f'{quote.file} does not say "{quote.quote}"; it says "{near}"')
        for item in review.findings:
            if item.kind == "missing" and not item.looked_for:
                found.append(f'"{item.title}" does not say which words were searched for')
            if item.kind != "missing" and not item.where:
                found.append(f'"{item.title}" quotes nothing')
        return found

    def accept(self, output: Any) -> bool | str:
        problems = self.problems(Review.model_validate(output))
        if problems:
            self.refused.append("; ".join(problems))
            return "The review was checked against the documents: " + "; ".join(problems[:12])
        return True


def _name(label: str) -> str:
    """The id at the start of a label: models write "N1 process: ..." as often as "N1"."""

    found = re.match(r"\s*([A-Za-z_-]+\.[a-z]\b|N\d+)", label)
    return found[1] if found else label


def _plain(text: str) -> str:
    return re.sub(r"[\s\"'`*]+", " ", text).strip().lower()


def _nearest(quote: str, text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return max(lines, key=lambda line: SequenceMatcher(None, quote, line).ratio())[:300]


def _numbered_again(root: Path) -> None:
    """Close the gaps in the numbers, which would give away that something was taken out."""

    names: dict[str, str] = {}
    count: Counter[str] = Counter()
    for path in sorted(root.rglob("requirements.yaml")):
        for name in re.findall(r"(?m)^- id: (REQ-[A-Z]+-\d{3})", path.read_text("utf-8")):
            group = name[:-4]
            count[group] += 1
            names[name] = f"{group}-{count[group]:03d}"
    for path in root.rglob("*.*"):
        text = path.read_text("utf-8")
        text = re.sub(r"REQ-[A-Z]+-\d{3}", lambda m: names.get(m[0], m[0]), text)
        path.write_text(text, encoding="utf-8", newline="\n")


def copy_of(target: Path, planted: list[str]) -> Path:
    """The specification as the reviewer sees it, without the requirements of ``planted``."""

    shutil.copytree(SPECIFICATION, target, ignore=shutil.ignore_patterns(*HIDDEN))
    manifest = target / "specification-manifest.yaml"
    kept = [x for x in manifest.read_text("utf-8").splitlines(True) if "id: coverage," not in x]
    manifest.write_text("".join(kept), encoding="utf-8", newline="\n")
    for path in target.rglob("requirements.yaml"):
        blocks = re.split(r"(?m)^(?=- id: )", path.read_text("utf-8"))
        gone = [f"- id: {name}\n" for name in planted]
        path.write_text(
            "".join(b for b in blocks if not b.startswith(tuple(gone))),
            encoding="utf-8",
            newline="\n",
        )
    for path in target.rglob("*.*"):
        text = path.read_text("utf-8")
        for name in planted:
            text = re.sub(rf"(, )?\b{name}\b(?(1)|(, )?)", "", text)
        path.write_text(text, encoding="utf-8", newline="\n")
    _numbered_again(target)
    return target


async def review(
    model: str, planted: bool, checklist: bool, number: int, key: str, work: Path
) -> dict[str, Any]:
    target = yaml.safe_load((HERE / "targets/edge-encoder.yaml").read_text("utf-8"))
    truth = yaml.safe_load((HERE / "expected.yaml").read_text("utf-8"))
    questions = {
        item["id"]: item["asks"]
        for item in yaml.safe_load((SPECIFICATION / "coverage.yaml").read_text("utf-8"))
        if checklist and not item["id"].startswith("assumptions.")
    }
    kind = ("checklist-" if checklist else "") + ("planted" if planted else "as-is")
    label = f"{model.split('/')[1]}-{kind}-{number}"
    gone = [item["remove"] for item in truth["planted"]] if planted else []
    root = copy_of(work / label / "specification", gone)
    reading = Reading(root, [item["id"] for item in target["needs"]], list(questions))
    cost_in, cost_out = PRICES[model]
    price = TokenPrice(
        input_per_million=Decimal(cost_in),
        cached_input_per_million=Decimal(cost_in),
        output_per_million=Decimal(cost_out),
    )
    agent = Agent(
        name="specification-reviewer",
        model=openai_chat(
            base_url="https://openrouter.ai/api/v1",
            api_key=key,
            model=model,
            provider=PROVIDER,
            timeout_seconds=280,
            parameters={"max_tokens": 32_000},
        ),
        instructions="You review specifications of digital hardware. You report, you never decide.",
        tools=[core_tools(root)],
        output=Review,
        check=reading.accept,
        after_tool=[reading.note],
        max_steps=MAX_STEPS,
        deadline_seconds=900,
        context=ContextProjectionPolicy(
            context_token_budget=140_000,
            episode_token_budget=120_000,
            tool_result_preview_chars=40_000,
        ),
        prices=PriceTable({(PROVIDER, model): price}),
        workspace=work / label / "record",
    )
    given = {"product": target, "documents": reading.documents}
    if checklist:
        given["checklist"] = questions
    answer = await agent.run(TASK + (CHECKLIST if checklist else ""), input=given)
    history = answer.result.projection_history
    return {
        "label": label,
        "model": model,
        "planted": planted,
        "checklist": checklist,
        "status": answer.status,
        "reason": answer.reason,
        "steps": answer.steps,
        "run_id": answer.result.task_id,
        "documents": len(reading.documents),
        "unread": reading.unread(),
        "refused": reading.refused,
        "left_out_of_context": sum(item.omitted_observation_count for item in history),
        "shortened": sum(item.shortened_observation_count for item in history),
        "cost": answer.cost,
        "review": answer.output.model_dump() if answer.ok else None,
    }


async def main() -> int:
    parser = argparse.ArgumentParser(prog="spec_review")
    parser.add_argument("--model", action="append", choices=sorted(PRICES), required=True)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--planted", action="store_true")
    parser.add_argument("--checklist", action="store_true")
    parser.add_argument("--work", type=Path, required=True, help="where the records go")
    parser.add_argument("--out", type=Path, default=HERE / "results")
    asked = parser.parse_args()
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        print("OPENROUTER_API_KEY is not set.", file=sys.stderr)
        return 2
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    jobs = [
        review(model, planted, asked.checklist, number, key, asked.work / stamp)
        for model in asked.model
        for planted in ((False, True) if asked.planted else (False,))
        for number in range(1, asked.runs + 1)
    ]
    asked.out.mkdir(exist_ok=True)
    for done in await asyncio.gather(*jobs, return_exceptions=True):
        if isinstance(done, BaseException):
            print(f"failed: {type(done).__name__}: {done}")
            continue
        path = asked.out / f"{done['label']}.json"
        path.write_text(
            json.dumps(done, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n"
        )
        count = len(done["review"]["findings"]) if done["review"] else 0
        print(f"{done['label']}: {done['status']}, {done['steps']} steps, {count} findings")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
