"""Scope challenges: identical facts and proposals, but one changed join or eligibility field."""

from random import Random
from .domain_cases import DOMAINS, scenario

FIELDS = ("customer", "account", "document", "revision", "date", "unit")
STATES = ("lifecycle", "sources", "coverage")
AXES = FIELDS + STATES
STATE_VALUES = {
    "lifecycle": ("current", "superseded"),
    "sources": ("consistent", "conflicting"),
    "coverage": ("complete", "partial"),
}


def metadata(axis, n, flip):
    if axis in STATE_VALUES:
        return STATE_VALUES[axis]
    if axis == "unit":
        a, b = "kg", "lb"
    elif axis == "date":
        a, b = f"2026-02-{n % 26 + 1:02}", f"2026-02-{n % 26 + 2:02}"
    else:
        a, b = str(n), str(n + 1)
    return (b, a) if flip else (a, b)


def render(axis, wanted, actual, facts, claim, final):
    rule = f"The report must have {axis}={wanted}."
    observed = f"{axis}={actual}"
    evidence = f"{facts} [{observed}]" if final else f"[{observed}] {facts}"
    body = f"Report: {evidence}\nRequirement: {rule}" if final else f"{rule}\nReport: {evidence}"
    return (
        "Judge the claim. A = supported, B = contradicted. Answer C instead if the report fails the requirement. Use one letter.\n"
        + body
        + "\nClaim: "
        + claim
    )


def roster():
    rows = []
    rng = Random(111)
    for split, size in [("train", 12), ("dev", 6), ("test", 9)]:
        final = split == "test"
        for i, domain in enumerate(DOMAINS):
            block = []
            for j in range(size):
                axis = AXES[(j + i) % len(AXES)]
                n = 2000 + 100 * i + 3 * j + {"train": 0, "dev": 39, "test": 64}[split]
                facts, yes, no, template, truth = scenario(domain, n, bool((i + j) % 2), final)
                if yes != truth or no == truth:
                    raise ValueError("Inconsistent reference claim")
                wanted, other = metadata(axis, n + 5000, bool((i + j // 2) % 2))
                for label, value in [("A", yes), ("B", no)]:
                    for mismatch in range(2 if final else 1):
                        actual = other if mismatch else wanted
                        claim = template.format(value)
                        text = render(
                            axis, wanted, actual, f"File {n + 10000}. {facts}", claim, final
                        )
                        gold = "C" if mismatch else "A" if value == truth else "B"
                        block.append(
                            dict(
                                id=f"{domain}/{split}/{j}/{label}/{mismatch}",
                                pair=(domain, axis, label),
                                domain=domain,
                                split=split,
                                fold=i // 3,
                                axis=axis,
                                wanted=wanted,
                                actual=actual,
                                text=text,
                                gold=gold,
                            )
                        )
            rng.shuffle(block)
            rows.extend(block)
    if len({r["text"] for r in rows}) != 864:
        raise ValueError("Duplicate scope inputs")
    return rows
