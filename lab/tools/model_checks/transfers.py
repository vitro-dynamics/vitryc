"""121: replay forward, generate ground truth by tracing the claimant back to the start."""

from argparse import ArgumentParser
import json
from pathlib import Path
from random import Random

from examples.review.custody import verify
from neural_lab.protocol import read
from neural_lab.review import verdict
from . import review
from .check_review import replay, require

ROOT = review.ROOT.parent / "transfers-121"
PEOPLE = ("Ana", "Bo", "Cam", "Dee")


def ledger(depth, i):
    rng = Random(12100 + depth * 10 + i)
    start = {p: f"K{18100 + 100 * depth + 10 * i + n}" for n, p in enumerate(rng.sample(PEOPLE, 4))}
    person = PEOPLE[(i + depth) % 4]
    swaps = [(k, *rng.sample(PEOPLE, 2)) for k in range(1, depth + 2)]
    if depth:
        swaps[depth - 1] = (depth, person, rng.choice([p for p in PEOPLE if p != person]))
    origin = person
    for _, a, b in reversed(swaps[:depth]):
        origin = {a: b, b: a}.get(origin, origin)
    foil = next(p for p in PEOPLE if p != origin)
    return start, swaps, person, start[origin], start[foil]


def controls(start, swaps, person, true):
    a, b = PEOPLE[:2]
    yield {k: v for k, v in start.items() if k != a}, swaps, 0
    yield dict(start, Ana=start[b]), swaps, 0
    yield start, [(2, a, b)], 1
    yield start, [(1, person, "Unknown")], 1
    yield start, [(1, a, b), (1, a, b)], 2


def plan():
    rows = []
    checks = {}
    invalid = 0
    for depth in range(4):
        for i in range(6):
            start, swaps, person, true, foil = ledger(depth, i)
            for initial, events, cutoff in controls(start, swaps, person, true):
                require(verify(initial, events, cutoff, person, true, participants=PEOPLE) is None)
                invalid += 1
            facts = "Initial badges: " + ", ".join(f"{k}: {v}" for k, v in start.items()) + ". "
            facts += " ".join(f"Step {k}: {a} and {b} swap badges." for k, a, b in swaps)
            for j, badge in enumerate((true, foil)):
                key = f"{depth}/{i}/{j}"
                result = verify(start, swaps, depth, person, badge, participants=PEOPLE)
                checks[key] = {True: "A", False: "B", None: "review"}[result]
                when = f"After step {depth}, before step {depth + 1}" if depth else "Before step 1"
                rows.append(
                    dict(
                        case=key,
                        gold="AB"[j],
                        depth=depth,
                        split="test",
                        fold=0,
                        facts=facts,
                        claim=f"{when}, {person} holds badge {badge}.",
                    )
                )
    return review.schedule(
        rows, dict(ledger=checks, withheld=invalid), [("test", "report", "direct")], 48
    )


def audit():
    rows, costs, sha = replay(ROOT, plan)
    meta = read(ROOT / "plan.json")
    results = {}
    for depth in range(4):
        subset = [r for r in rows if r["depth"] == depth]
        results[str(depth)] = dict(
            model=sum(verdict(r["report-direct"]["margin"]) == r["gold"] for r in subset),
            ledger=sum(meta["ledger"][r["case"]] == r["gold"] for r in subset),
        )
    correct = sum(v["ledger"] for v in results.values())
    base = sum(v["model"] for v in results.values())
    return dict(
        sha256=sha,
        accounting=costs,
        depths=results,
        model=base,
        ledger=correct,
        invalid_withheld=meta["withheld"],
        passed=correct == 48 and base < 48 and meta["withheld"] == 120,
    )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    a = p.add_mutually_exclusive_group(required=True)
    a.add_argument("--run", type=Path)
    a.add_argument("--write", action="store_true")
    a.add_argument("--audit", action="store_true")
    args = p.parse_args()
    if args.run:
        review.run(None, args.run, plan)
    else:
        data = audit()
        dest = ROOT / "summary.json"
        if args.write:
            with dest.open("x") as f:
                print(json.dumps(data, indent=2, sort_keys=True), file=f)
        require(read(dest) == data)
        print("Custody transfer outcomes verified")
