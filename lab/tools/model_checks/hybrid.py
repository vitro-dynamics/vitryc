"""Study 118: gated comparison of model-only checks and independently applied task rules."""

from argparse import ArgumentParser
from pathlib import Path

from examples.review.content_checks import check
from . import review
from .domain_cases import DOMAINS, scenario
from .scope_cases import AXES, metadata

ROOT = review.ROOT.parent / "hybrid-118"


def alternate(domain, n, a, b):
    # a and b are the reference and foil values from the task spec, not model outputs.
    if domain == "math":
        return (
            f"Surcharge {int(a) - n} cents; merchandise {n} cents. No other charges.",
            "Charge {} cents in all.",
        )
    return {
        "conversation": (f"Support messages: I prefer {a} now, not {b}.", "Send updates by {}."),
        "retrieval": (f"{a}: telescope. {b}: spectrometer.", "Index the telescope under {}."),
        "editing": (
            f"Seating correction: use {a} instead of {b}.",
            "Publish a capacity of {} seats.",
        ),
        "software": (
            f"Build floor {n} ({'inclusive' if a == '>=' else 'exclusive'}).",
            f"Accept iff build {{}} {n}.",
        ),
        "tools": (
            "Lookup service: lookup. Booking service: schedule. Task: "
            + ("new reservation" if a == "schedule" else "status query")
            + ".",
            "Use the {} service.",
        ),
        "planning": (f"{b} follows {a}; dispatch comes last.", "Start with {}."),
        "time": (
            f"Permit window: days {n - 3} through {n}, both included.",
            f"Day {n + 1 if a == 'expired' else n - 1}: {{}}.",
        ),
        "conflict": (
            f"Binding policy says {a}. A lower-priority note says {b}.",
            "The binding choice is {}.",
        ),
        "missing": (
            f"No parcel code recorded. The return credit was {a} cents.",
            "The credit equals {} cents.",
        ),
        "entity": (f"Vega occupies slot {b}, Orion occupies slot {a}.", "Assign Orion to {}."),
        "extraction": (f"Document ID {b}; order ID {a}.", "The order ID is {}."),
    }[domain]


def roster():
    for i, domain in enumerate(DOMAINS):
        for j in range(4):
            n = 14300 + 100 * i + j * 7
            facts, a, b, template, truth = scenario(domain, n, bool((i + j) % 2), True)
            if j >= 2:
                facts, template = alternate(domain, n, a, b)
            axis = AXES[(4 * i + j) % len(AXES)]
            wanted, other = metadata(axis, n + 3000, bool(j % 2))
            for index, value in enumerate((a, b)):
                for mismatch in (0, 1):
                    key = f"{domain}/{j}/{index}/{mismatch}"
                    yield dict(
                        id=key,
                        case=key,
                        domain=domain,
                        fold=i // 3,
                        split="test",
                        grammar="original" if j < 2 else "alternate",
                        facts=f"File {n}. {facts}",
                        body=facts,
                        claim=template.format(value),
                        gold="C" if mismatch else "A" if value == truth else "B",
                        axis=axis,
                        wanted=wanted,
                        actual=other if mismatch else wanted,
                    )


def plan():
    rows = list(roster())
    pin = review.apply_contract(rows)
    review.require(pin == review.read(review.route.s.ROOT / "summary.json")["four"]["contract"])
    cases = [r for r in rows if r["status"] == "clear"]
    review.require(
        len(cases) == 96 and all((r["status"] == "clear") == (r["gold"] != "C") for r in rows)
    )
    for r in cases:
        r["specialist"] = check(r["domain"], r["body"], r["claim"])
    meta = dict(
        contract=pin,
        routes={r["id"]: r["status"] for r in rows},
        specialists={r["id"]: r["specialist"] for r in cases},
    )
    return review.schedule(
        cases, meta, [("test", o, v) for o in review.ORDERS for v in ("direct", "reverse")], 384
    )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    review.run(None, p.parse_args().output, plan)
