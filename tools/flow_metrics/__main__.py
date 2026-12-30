"""Measure the flow. Run from the root of the repository.

python -m tools.flow_metrics [--all] [--json]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from nailong_agent_sdk.foundations.errors import AgentSdkError

from tools.flow_gates.__main__ import open_gates

from .measure import measure, shown


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="flow_metrics")
    parser.add_argument("--root", type=Path, default=Path())
    parser.add_argument("--all", action="store_true", help="also what was not measured")
    parser.add_argument("--json", action="store_true")
    asked = parser.parse_args(arguments)
    try:
        found = measure(open_gates(asked.root))
    except (OSError, ValueError, AgentSdkError) as error:
        print(f"flow_metrics: {error}", file=sys.stderr)
        return 1
    print(json.dumps(found, indent=2) if asked.json else shown(found, asked.all))
    return 0


if __name__ == "__main__":
    sys.exit(main())
