"""The coding agent behind the chat of the platform. The backend starts it; by hand:

    AGENT_CHAT_TOKEN=... python -m tools.flow_agent [--port 8002]

It needs a Python that has nailong_cli, and uses the model, key and settings of the nailong command.
"""

from __future__ import annotations

import argparse
import os
import sys
import threading

from .server import Chats, serve

# The commands an agent runs inherit the environment. With these it could approve its own requests.
SECRETS = ("AGENT_CHAT_TOKEN", "AGENT_RUNTIME_AUTH_TOKEN", "AGENT_RUNTIME_APPROVER_TOKEN")


def main() -> int:
    parser = argparse.ArgumentParser(prog="flow_agent", description=__doc__)
    parser.add_argument("--port", type=int, default=8002)
    parser.add_argument("--stop-with-parent", action="store_true", help="end when stdin closes")
    asked = parser.parse_args()
    token = os.environ.get("AGENT_CHAT_TOKEN", "")
    for name in SECRETS:
        os.environ.pop(name, None)
    chats = Chats()
    if asked.stop_with_parent:
        threading.Thread(target=_end_with_parent, args=[chats], daemon=True).start()
    try:
        serve(chats, token, asked.port, lambda text: print(text, flush=True))
    except (OSError, ValueError) as error:
        print(f"flow_agent: {error}", file=sys.stderr)
        return 1
    return 0


def _end_with_parent(chats: Chats) -> None:
    sys.stdin.read()
    chats.close()
    os._exit(0)


if __name__ == "__main__":
    sys.exit(main())
