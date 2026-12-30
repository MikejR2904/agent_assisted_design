"""One question to a model outside a chat: a commit message, or help with some code in the editor.

It goes to the small model of the settings, or to the model of the chats when there is none, so one
key serves everything on the page. What it cost is kept beside the chats.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from nailong_agent_sdk.starter import Agent
from nailong_cli.build import MissingKeyError, build_model
from nailong_cli.config import CliConfig
from nailong_cli.cost import price_table
from pydantic import BaseModel

from .usage import note_small_task

LONGEST = 60_000
STEPS = 2


class Reply(BaseModel):
    text: str


def do_small_task(
    project: Path,
    config: CliConfig,
    environ: Mapping[str, str],
    given: Mapping[str, Any],
    model_factory: Callable[..., Any] | None = None,
) -> str:
    instructions, text = given.get("instructions"), given.get("text")
    if not isinstance(instructions, str) or not isinstance(text, str) or not text.strip():
        raise ValueError("a small task needs instructions and a text")
    if len(text) > LONGEST:
        raise ValueError(f"the text has {len(text)} characters; the most is {LONGEST}")
    config = config.with_model(config.small_model) if config.small_model else config
    try:
        setup = (model_factory or build_model)(config, environ)
    except MissingKeyError as error:
        raise ValueError(f"{config.model_ref} has no key yet; save one under Settings") from error
    with Agent(
        model=setup,
        instructions=f"{instructions} Put the answer, and nothing else, in the field text.",
        output=Reply,
        max_steps=STEPS,
        invalid_output_retries=1,
        model_turn_timeout_seconds=config.model_timeout_seconds or None,
        workspace=config.workspace,
        prices=price_table(config, setup),
        name="small-task",
    ) as writer:
        answer = asyncio.run(writer.run("Do this for the given text.", input={"text": text}))
    cost = answer.cost or {}
    note_small_task(
        project,
        {
            "at": datetime.now(UTC).isoformat(timespec="seconds"),
            "kind": str(given.get("kind") or "other"),
            "model": config.model_ref,
            "usd": cost.get("total"),
            "input_tokens": cost.get("input_tokens"),
            "output_tokens": cost.get("output_tokens"),
        },
    )
    if not answer.ok:
        raise ValueError(str(answer))
    return answer.output.text
