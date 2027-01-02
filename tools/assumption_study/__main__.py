"""Do the same kinds of assumptions fail in different chip work? A first look at recorded failures.

    python -m tools.assumption_study

It shows which kinds failed where, whether the spread over the kinds differs between the flows by
more than chance, and how many failures it would take to notice a real difference. A list of
failures says nothing about the assumptions that held, so it gives no rate at which a kind fails.
"""

from __future__ import annotations

import random
from collections import Counter
from pathlib import Path

import yaml
from nailong_cli.assumptions import KINDS

CASES = Path(__file__).with_name("cases.yaml")
SLIP = "none"
SHUFFLES = 2_000
TRIALS = 200
LEVEL = 0.05
Flows = dict[str, list[str]]


def read_cases(path: Path = CASES) -> list[dict[str, str]]:
    cases = yaml.safe_load(path.read_text("utf-8"))
    for case in cases:
        if case["kind"] not in {*KINDS, SLIP}:
            raise ValueError(f"{case['id']}: {case['kind']} is not a kind")
        if (case["kind"] == SLIP) != (not case["assumed"]):
            raise ValueError(f"{case['id']}: say what was assumed, or that it was a slip")
    return cases


def by_flow(cases: list[dict[str, str]]) -> Flows:
    found: Flows = {}
    for case in cases:
        found.setdefault(case["flow"], [])
        if case["kind"] != SLIP:
            found[case["flow"]].append(case["kind"])
    return found


def seen_elsewhere(flows: Flows) -> tuple[int, int]:
    """How many wrong assumptions are of a kind that also failed in another flow, and how many
    there are."""

    seen = [
        any(kind in others for name, others in flows.items() if name != flow)
        for flow, kinds in flows.items()
        for kind in kinds
    ]
    return sum(seen), len(seen)


def by_luck(flows: Flows, rng: random.Random) -> float:
    """The same for kinds drawn evenly, whatever the flow: what sharing a kind is worth."""

    drawn = [
        seen_elsewhere({name: rng.choices(list(KINDS), k=len(k)) for name, k in flows.items()})[0]
        for _ in range(SHUFFLES)
    ]
    return sum(drawn) / SHUFFLES


def unlike(flows: Flows) -> float:
    """Chi-square: how far the flows are from one shared spread over the kinds."""

    every = Counter(kind for kinds in flows.values() for kind in kinds)
    total = sum(every.values())
    far = 0.0
    for kinds in flows.values():
        here = Counter(kinds)
        for kind, count in every.items():
            if expected := count * len(kinds) / total:
                far += (here[kind] - expected) ** 2 / expected
    return far


def chance_of(flows: Flows, rng: random.Random, shuffles: int = SHUFFLES) -> float:
    """How often flows that share one spread would differ by as much as these do."""

    kinds, found = [kind for item in flows.values() for kind in item], unlike(flows)
    as_far = 0
    for _ in range(shuffles):
        rng.shuffle(kinds)
        rest = iter(kinds)
        as_far += unlike({n: [next(rest) for _ in k] for n, k in flows.items()}) >= found - 1e-9
    return (as_far + 1) / (shuffles + 1)


def noticed(per_flow: int, flows: int, rng: random.Random, trials: int = TRIALS) -> float:
    """How often the test notices flows whose spreads have nothing to do with each other."""

    hits = 0
    for _ in range(trials):
        made = {}
        for flow in range(flows):
            weights = [rng.expovariate(1) for _ in KINDS]
            made[str(flow)] = rng.choices(list(KINDS), weights, k=per_flow)
        hits += chance_of(made, rng, 200) < LEVEL
    return hits / trials


def report(cases: list[dict[str, str]]) -> str:
    flows, rng = by_flow(cases), random.Random(1)
    used = [kind for kind in KINDS if any(kind in kinds for kinds in flows.values())]
    slips = sum(case["kind"] == SLIP for case in cases)
    lines = [f"{len(cases)} failures: {slips} slips, {len(cases) - slips} wrong assumptions", ""]
    lines.append(f"{'kind':14}" + "".join(f"{flow:>18}" for flow in flows))
    lines += [
        f"{kind:14}" + "".join(f"{kinds.count(kind):>18}" for kinds in flows.values())
        for kind in used
    ]
    seen, of = seen_elsewhere(flows)
    lines += [
        "",
        f"of a kind that also failed in another flow: {seen} of {of}",
        f"the same when kinds fall at random: {by_luck(flows, rng):.0f} of {of}",
        f"chance of flows this unlike if they shared one spread: {chance_of(flows, rng):.2f}",
        "how often this test would notice flows that have nothing in common:",
    ]
    lines += [
        f"  {n:3} failures in each flow: {noticed(n, len(flows), rng):.0%}" for n in (5, 15, 30)
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    print(report(read_cases()))
