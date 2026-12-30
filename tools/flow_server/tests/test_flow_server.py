"""The server over HTTP, as the backend reaches it, on a copy of the project.

python -m pytest tools/flow_server/tests -p no:cacheprovider
"""

from __future__ import annotations

import asyncio
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

HERE = Path(__file__).parents[3]
HOST, APPROVER = secrets.token_hex(32), secrets.token_hex(32)
GATE_CASES = ("lint-1", "lint-2")
TEXT = {"cause": "Implicit width.", "signs": "Lint says so.", "do": "Write it.", "limits": "None."}


def failed_and_repaired(root: Path) -> None:
    """Two repaired lint cases, written as the gates write them."""

    from tools.flow_gates.__main__ import open_gates

    gates = open_gates(root)
    for number in range(2):
        for missed in (["limit: lint errors"], []):
            gates._note(
                {
                    "kind": "report",
                    "evidence": "lint",
                    "tool": "run_lint",
                    "made_from": {"rtl/unit.sv": f"{number}{not missed}"},
                    "values": {},
                    "missed": missed,
                }
            )


@pytest.fixture(scope="module")
def address(tmp_path_factory):
    root = tmp_path_factory.mktemp("project")
    for name in ("specifications", "skills"):
        shutil.copytree(HERE / name, root / name)
    failed_and_repaired(root)
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    settings = {
        "PYTHONPATH": str(HERE),
        "AGENT_RUNTIME_AUTH_TOKEN": HOST,
        "AGENT_RUNTIME_APPROVER_TOKEN": APPROVER,
        "AGENT_RUNTIME_PORT": str(port),
        "AGENT_RUNTIME_RUN_ROOT": str(root / "runs"),
    }
    with (root / "server.log").open("w") as log:
        server = subprocess.Popen(
            [sys.executable, "-m", "tools.flow_server"],
            cwd=root,
            env=os.environ | settings,
            stdout=log,
            stderr=log,
        )
        try:
            for _ in range(300):
                with socket.socket() as probe:
                    if probe.connect_ex(("127.0.0.1", port)) == 0:
                        break
                assert server.poll() is None, (root / "server.log").read_text()
                time.sleep(0.1)
            yield f"http://127.0.0.1:{port}/mcp"
        finally:
            server.kill()
            server.wait()


def call(address: str, name: str, secret: str = HOST, **arguments: Any) -> dict[str, Any]:
    async def ask() -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {secret}"}
        async with (
            create_mcp_http_client(headers=headers) as http,
            streamable_http_client(address, http_client=http) as streams,
            ClientSession(streams[0], streams[1]) as session,
        ):
            await session.initialize()
            return (await session.call_tool(name, arguments)).structured_content

    return asyncio.run(ask())


def test_the_state_and_the_memory_can_be_read(address):
    gates = call(address, "get_flow_state")["result"]["gates"]
    assert len(gates) == 6 and not gates[0]["open"] and gates[0]["detail"]
    memory = call(address, "get_flow_memory")["result"]
    assert [case["id"] for case in memory["cases"]] == list(GATE_CASES)
    assert len(memory["skills"]) == 7
    assert any(item["id"] == "DEC-009" for item in memory["decisions"])
    assert call(address, "list_telemetry_runs", limit=1)["ok"]


def test_a_lesson_is_proposed_by_the_host_and_decided_by_the_approver(address):
    made = call(address, "propose_lesson", by="designer", cases=list(GATE_CASES), **TEXT)
    lesson = made["result"]
    now = datetime.now(UTC).isoformat()
    decision = {"lesson_id": lesson["id"], "accept": True, "issued_at_utc": now}
    decision |= {"state_hash": lesson["digest"], "approver_label": "Ada"}
    refused = call(address, "decide_lesson", **decision)
    assert refused["errors"][0]["type"] == "OperationNotPermitted"
    stale = call(address, "decide_lesson", APPROVER, **{**decision, "state_hash": "0" * 64})
    assert stale["errors"][0]["type"] == "ApprovalStale"
    decided = call(address, "decide_lesson", APPROVER, **decision)
    assert decided["result"]["status"] == "accepted"
    assert decided["result"]["decided_by"] == "Ada"
    refused = call(address, "propose_lesson", APPROVER, by="x", cases=list(GATE_CASES), **TEXT)
    assert refused["errors"][0]["type"] == "OperationNotPermitted"
