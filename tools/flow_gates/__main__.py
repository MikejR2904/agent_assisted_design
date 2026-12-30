"""Look at the gates and decide them. Run from the root of the repository.

    python -m tools.flow_gates status
    python -m tools.flow_gates key ROLE                              once for each role
    python -m tools.flow_gates approve GATE --as ROLE [--waive "NUMBER=REASON"]
    python -m tools.flow_gates send-back GATE --as ROLE --why REASON

Deciding asks for the passphrase of the role. An agent does not have it.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from getpass import getpass
from pathlib import Path
from typing import Any

from nailong_agent_sdk.starter import ToolEvent

from .gates import Gates, explain
from .model import read_flow
from .people import known, make_key, unlock
from .signed import signing

FLOW = Path(__file__).parent / "flow.yaml"


def open_gates(
    root: Path,
    flow: Path = FLOW,
    step: Callable[[ToolEvent], dict[str, Any]] | None = None,
    sign: Callable[[str, dict[str, Any]], None] | None = None,
) -> Gates:
    return Gates(read_flow(flow), root, root / ".gates/log.jsonl", known(root), step, sign)


def shown(gates: Gates, name: str) -> str:
    """What a person should read before they decide."""

    gate, verdict = gates.flow.gate(name), gates.verdict(name)
    lines = [f"{gate.id}: {gate.title}", f"  {explain(verdict)}"]
    lines += [
        f"  {label}: {value:g}" for label, value in verdict.values.items() if value is not None
    ]
    lines += [f"  opens {', '.join(gate.opens)}"]
    if gate.locks:
        lines.append(f"  locks {', '.join(gate.locks)}")
    lines.append(f"  signed by {' or '.join(gate.signed_by) or 'nobody, it opens by itself'}")
    return "\n".join(lines)


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="flow_gates")
    parser.add_argument("--root", type=Path, default=Path())
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    commands.add_parser("key").add_argument("role")
    yes = commands.add_parser("approve")
    yes.add_argument("--waive", action="append", default=[])
    no = commands.add_parser("send-back")
    no.add_argument("--why", required=True)
    for command in (yes, no):
        command.add_argument("gate")
        command.add_argument("--as", dest="role", required=True)
    asked = parser.parse_args(arguments)
    try:
        if asked.command == "key":
            phrase = getpass("New passphrase: ")
            if phrase != getpass("Again: "):
                raise ValueError("the two passphrases differ")
            print(f"Made {make_key(asked.root, asked.role, phrase)}")
            return 0
        gates = open_gates(asked.root, sign=signing(asked.root))
        if asked.command == "status":
            print("\n".join(shown(gates, gate.id) for gate in gates.flow.gates))
            return 0
        digest = gates.verdict(asked.gate).digest
        print(shown(gates, asked.gate), "\n ", gates.flow.gate(asked.gate).asks)
        signer = unlock(asked.role, getpass(f"Passphrase of {asked.role}: "))
        if asked.command == "approve":
            waive = dict(item.partition("=")[::2] for item in asked.waive)
            verdict = gates.decide(asked.gate, signer, digest=digest, waive=waive)
        else:
            verdict = gates.decide(
                asked.gate, signer, digest=digest, approved=False, reason=asked.why
            )
        print(f"{verdict.gate} is {explain(verdict)}")
    except (OSError, ValueError) as error:
        print(f"flow_gates: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
