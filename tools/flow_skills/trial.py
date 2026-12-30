"""Ask a model the same small questions with and without the skill they belong to.

Each answer is a letter, so the grade needs no judge. The skill is put into the context, so this
tests what the skill says and not whether an agent would have found it.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import yaml
from nailong_agent_sdk.foundations.contracts import StrictModel
from nailong_agent_sdk.starter import Agent, ModelSetup
from pydantic import Field, model_validator

from tools.flow_metrics.measure import taken

from .skills import Skill, skills_for

TASKS = Path(__file__).with_name("tasks.yaml")
TOGETHER = 4
_ANSWER = re.compile(r"ANSWER:\s*\**([A-Z])\b")


class Task(StrictModel):
    id: str
    skill: str
    shows: str
    asks: str
    choices: dict[str, str] = Field(min_length=2)
    answer: str
    why: str

    @model_validator(mode="after")
    def can_be_answered(self) -> Task:
        if self.answer not in self.choices:
            raise ValueError(f"{self.id}: {self.answer} is not one of the choices")
        return self

    def prompt(self) -> str:
        choices = "\n".join(f"{letter}: {text}" for letter, text in self.choices.items())
        return (
            f"{self.shows}\n{self.asks}\n\n{choices}\n\n"
            "Give your reason in at most five sentences. End with a line such as ANSWER: A"
        )


def read_tasks(path: Path = TASKS) -> list[Task]:
    return [Task.model_validate(item) for item in yaml.safe_load(path.read_text("utf-8"))["tasks"]]


async def run_trials(
    model: ModelSetup,
    skills: Sequence[Skill],
    tasks: Sequence[Task],
    workspace: Path,
    *,
    trials: int = 3,
    **options: Any,
) -> list[dict[str, Any]]:
    """One line for each run. A run that broke off counts as not passed and says why."""

    gates = {skill.name: skill.gate for skill in skills}
    if lost := sorted({task.skill for task in tasks} - set(gates)):
        raise ValueError(f"tasks name skills that do not exist: {lost}")
    turn = asyncio.Semaphore(TOGETHER)

    async def one(task: Task, with_skill: bool, trial: int) -> dict[str, Any]:
        given = [s for s in skills_for(skills, gates[task.skill]) if s.id == task.skill]
        name = f"{task.id}-{'with' if with_skill else 'without'}-{trial}"
        async with turn:
            answer = await Agent(
                name="flow-trial",
                model=model,
                instructions="You are an engineer on a chip design. Answer the question.",
                skills=given if with_skill else [],
                workspace=workspace / name,
                max_steps=3,
                **options,
            ).run(task.prompt())
        letters = _ANSWER.findall(answer.text) if answer.ok else []
        chosen = letters[-1] if letters else None
        return {
            "task": task.id,
            "skill": task.skill,
            "version": given[0].version,
            "with_skill": with_skill,
            "trial": trial,
            "answer": chosen,
            "passed": chosen == task.answer,
            "problem": None if answer.ok else answer.reason,
            **taken(answer),
        }

    return list(
        await asyncio.gather(
            *(
                one(task, with_skill, trial)
                for task in tasks
                for with_skill in (False, True)
                for trial in range(trials)
            )
        )
    )


def keep(path: Path, trials: Sequence[dict[str, Any]], model: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(json.dumps({**trial, "model": model}) + "\n" for trial in trials)
    path.write_text(text, encoding="utf-8", newline="\n")
