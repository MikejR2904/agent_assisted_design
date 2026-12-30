"""Signs what is written into a log of the flow, so that a changed, added or missing line shows.

The logs in ``.gates`` are chained, which shows a change in the middle but not one by somebody who
writes the whole file again. So each record also gets a small run of its own in the signed record
of the project, whose checkpoint lies outside the folder. A record is known by what it says, not by
its place, because keeping a fork writes its records into another log.
"""

from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from nailong_agent_sdk.agent.retention import TERMINAL_EVENT_TYPE
from nailong_agent_sdk.agent.runtime import AgentRuntimeServices
from nailong_agent_sdk.foundations.errors import AgentSdkError
from nailong_agent_sdk.foundations.hashing import canonical_hash
from nailong_agent_sdk.observability.telemetry_models import (
    TelemetryActor,
    TelemetryAuthority,
    TelemetryContext,
)

WORKSPACE = Path(".nailong/workspace")
RECORDED = "flow.recorded"
OF_THE_LOG = {"hash", "previous_hash", "from_fork", "again"}
ABOUT = (
    "kind", "evidence", "gate", "tool", "what", "choice", "approved", "chat", "call", "run", "step",
)  # fmt: skip


def digest_of(record: dict[str, Any]) -> str:
    return canonical_hash({key: value for key, value in record.items() if key not in OF_THE_LOG})


def signing(root: Path) -> Callable[[str, dict[str, Any]], None]:
    """What signs a record of the log with this name. When it cannot, the record stays unsigned,
    and the evidence of the project says so."""

    def sign(log: str, record: dict[str, Any]) -> None:
        try:
            _sign(root, log, record)
        except (AgentSdkError, OSError, sqlite3.Error):
            return

    return sign


def _sign(root: Path, log: str, record: dict[str, Any]) -> None:
    services = AgentRuntimeServices.open(root / WORKSPACE)
    name = f"flow-{uuid.uuid4().hex[:12]}"
    context = TelemetryContext(run_id=name, task_id=name)
    actor = TelemetryActor(kind="system", identifier="chip-flow", role="record")
    about = {key: record[key] for key in ABOUT if record.get(key) is not None}
    signed = {"log": log, "digest": digest_of(record), **about}
    ended = {"details": {"status": "completed", "reason": None}}
    try:
        for kind, status, payload in (
            (RECORDED, "recorded", signed),
            (TERMINAL_EVENT_TYPE, "completed", ended),
        ):
            services.telemetry.emit(
                kind,
                context,
                actor=actor,
                authority=TelemetryAuthority.SYSTEM,
                status=status,
                payload=payload,
            )
        services.checkpoint_run(name, final=True)
    finally:
        services.telemetry.close()
        services.audit_logs.close()
