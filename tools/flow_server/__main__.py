"""Start the server the platform's backend talks to. Run from the root of the repository.

    python -m tools.flow_server

It needs AGENT_RUNTIME_AUTH_TOKEN, and AGENT_RUNTIME_APPROVER_TOKEN for decisions: two different
secrets of at least 32 characters, the same ones the backend is started with. It listens on
AGENT_RUNTIME_HOST and AGENT_RUNTIME_PORT.
"""

from __future__ import annotations

from pathlib import Path

from nailong_agent_sdk.mcp.server import main

from .server import flow_tools

if __name__ == "__main__":
    main(extra_groups=[flow_tools(Path())])
