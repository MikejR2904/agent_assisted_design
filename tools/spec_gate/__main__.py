"""Check, build and lock the specification.

    python -m tools.spec_gate check                 list the gaps
    python -m tools.spec_gate build                 also write specifications/generated/
    python -m tools.spec_gate impact NAME           what to look at again when NAME changes
    python -m tools.spec_gate context STAGE         what an agent is shown at a stage
    python -m tools.spec_gate catalog STAGE         the same as a requirement catalog of the SDK
    python -m tools.spec_gate lock --by PERSON [--with-gaps]

Run from the root of the repository. ``check`` ends with 1 while a critical gap is open. Only a
person decides to lock: ``lock`` needs a name, and ``--with-gaps`` as long as gaps are left.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .build import build, catalog, changed_since_lock, context, lock, report
from .gaps import find_gaps
from .model import read


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="spec_gate", description="Check the specification.")
    parser.add_argument("--root", type=Path, default=Path("specifications"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    commands.add_parser("build")
    commands.add_parser("impact").add_argument("name")
    commands.add_parser("context").add_argument("stage")
    commands.add_parser("catalog").add_argument("stage")
    locking = commands.add_parser("lock")
    locking.add_argument("--by", required=True)
    locking.add_argument("--with-gaps", action="store_true")
    asked = parser.parse_args(arguments)
    try:
        spec = read(asked.root)
        match asked.command:
            case "impact":
                known = {*spec.requirements, *spec.values, *spec.decisions, *spec.assumptions}
                if asked.name not in known:
                    raise ValueError(f"{asked.name} is nowhere in the specification")
                print("\n".join(spec.resting_on(asked.name)) or "Nothing rests on it.")
                return 0
            case "context":
                print(context(spec, asked.stage))
                return 0
            case "catalog":
                print(catalog(spec, asked.stage).model_dump_json(indent=2))
                return 0
            case "lock":
                print(lock(spec, asked.by, with_gaps=asked.with_gaps))
                return 0
        gaps = find_gaps(spec)
        if asked.command == "build":
            build(spec, gaps)
        print(report(spec, gaps))
        if changed := changed_since_lock(asked.root):
            print(f"Changed since it was locked: {', '.join(changed)}. Raise the version.")
            return 1
        return int(any(gap.severity == "CRITICAL" for gap in gaps))
    except (OSError, ValueError) as error:
        print(f"The specification could not be used: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
