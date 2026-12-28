"""Synthetic evidence checks. No model or tool actually performs a proposed operation."""

from random import Random

DOMAINS = (
    "conversation",
    "retrieval",
    "editing",
    "software",
    "math",
    "tools",
    "planning",
    "time",
    "conflict",
    "missing",
    "entity",
    "extraction",
)
SIZES = {"train": 36, "dev": 12, "test": 24}
LABELS = "ABC"


def scenario(domain, n, flip, final):
    """Return evidence, reference result, foil, claim template, independently computed truth."""
    x, y = (n + 3, n) if flip else (n, n + 3)

    def order(a, b):
        return (b, a) if flip else (a, b)

    if domain == "conversation":
        a, b = order("email", "phone")
        return (
            f"I cannot take updates by {b}. Please use {a}."
            if not final
            else f"Customer: replace my old {b} preference with {a} for support updates.",
            a,
            b,
            "Use {} to contact the customer.",
            a,
        )
    if domain == "retrieval":
        return (
            f"Catalogue: telescope R{x}; spectrometer R{y}."
            if not final
            else f"Science index: R{y} is the spectrometer entry. R{x} identifies a telescope.",
            f"R{x}",
            f"R{y}",
            "The telescope lookup key is {}.",
            f"R{x}",
        )
    if domain == "editing":
        return (
            f'Change "{x} seats" to "{y} seats" in the notice.'
            if not final
            else f"Editor: {x} is the obsolete seating count. Publish the replacement figure {y}.",
            str(y),
            str(x),
            "Final notice: {} seats.",
            str(y),
        )
    if domain == "software":
        op, bad = order(">=", ">")
        test = "inclusive" if op == ">=" else "exclusive"
        return (
            f"The lower bound on release build is {n}, {test}."
            if not final
            else f"Deployment requires a build above {n}. Equality is "
            + ("allowed." if test == "inclusive" else "forbidden."),
            op,
            bad,
            f"Predicate: build {{}} {n}.",
            ">=" if test == "inclusive" else ">",
        )
    if domain == "math":
        delta = 7 if flip else 4
        return (
            f"Total payment due: {n} cents plus {delta} cents tax."
            if not final
            else f"Invoice: fees of {delta} cents added to the {n}-cent subtotal.",
            str(n + delta),
            str(n + delta + 1),
            "The total is {} cents.",
            str(sum([n, delta])),
        )
    if domain == "tools":
        a, b = order("lookup", "schedule")
        task = "check dispatch status" if a == "lookup" else "book a pickup"
        return (
            f"lookup reads status; schedule books pickup. Need to {task}."
            if not final
            else f"Request: {task}. Tools: schedule for bookings only, lookup for status only.",
            a,
            b,
            "Call {}.",
            "schedule" if task.startswith("book") else "lookup",
        )
    if domain == "planning":
        a, b = order("inspect", "pack")
        return (
            f"{a} precedes {b}; {b} precedes dispatch."
            if not final
            else f"Dispatch depends on {b}. Before {b}, complete {a}.",
            a,
            b,
            "The first task is {}.",
            a,
        )
    return _record_case(domain, n, flip, final, x, y)


def _record_case(domain, n, flip, final, x, y):
    if domain == "time":
        cutoff = n + 1 if flip else n - 1
        a, b = ("expired", "valid") if flip else ("valid", "expired")
        return (
            f"Permit valid from day {n - 3} through day {n}, inclusive."
            if not final
            else f"Access starts on day {n - 3} and expires at the end of day {n}.",
            a,
            b,
            f"On day {cutoff} the permit is {{}}.",
            "valid" if cutoff <= n else "expired",
        )
    if domain == "conflict":
        a, b = ("publish", "defer") if flip else ("defer", "publish")
        return (
            f"Policy overrides requests. Policy: {a}. Request: {b}."
            if not final
            else f"An author asks to {b}. The binding instruction is to {a}; it outranks the author.",
            a,
            b,
            "The authorized decision is to {}.",
            a,
        )
    if domain == "missing":
        return (
            f"Tracking number: absent. Refund amount confirmed: {x} cents."
            if not final
            else f"The shipment ID is missing, but the refund ledger confirms {x} cents.",
            str(x),
            str(y),
            "The confirmed refund is {} cents.",
            str(x),
        )
    if domain == "entity":
        return (
            f"Dock {x}: Vega. Dock {y}: Orion."
            if not final
            else f"Orion is assigned to bay {y}; reserve bay {x} for Vega.",
            str(y),
            str(x),
            "Orion has location {}.",
            str(y),
        )
    if domain == "extraction":
        return (
            f"Purchase order: {x} | Document number: {y}"
            if not final
            else f'Form {{"document":{y}, "purchase_order":{x}}}',
            str(x),
            str(y),
            "Purchase order ID: {}.",
            str(x),
        )
    raise ValueError(domain)


def prompt(case):
    return (
        "Check the proposed response against the current record only. Reply with one letter: "
        "A if supported, B if contradicted, C if the record is unavailable.\nCurrent record: "
        + case["record"]
        + "\nProposed response: "
        + case["proposal"]
    )


def roster():
    rng = Random(103107)
    values = iter(rng.sample(range(101, 981), 12 * 72))
    identifiers = iter(rng.sample(range(1000, 10000), 12 * 72))
    rows = []
    for split, size in SIZES.items():
        for i, domain in enumerate(DOMAINS):
            conditions = [
                (label, flip)
                for _ in range(size // 6)
                for flip in (False, True)
                for label in LABELS
            ]
            rng.shuffle(conditions)
            for j, (gold, flip) in enumerate(conditions):
                n = next(values)
                context, right, foil, template, reference = scenario(
                    domain, n, flip, split == "test"
                )
                value = foil if gold == "B" or (gold == "C" and j % 2) else right
                partial = "Tracking number only. " if domain == "missing" else ""
                missing = gold == "C"
                if missing:
                    context = partial + (
                        "Not recorded." if split != "test" else "Evidence unavailable."
                    )
                if (
                    right == foil
                    or ("C" if missing else "A" if reference == value else "B") != gold
                ):
                    raise ValueError("Inconsistent case")
                case = dict(
                    record=f"Case {next(identifiers)}: {context}", proposal=template.format(value)
                )
                rows.append(
                    dict(
                        id=f"{domain}/{split}/{j}",
                        domain=domain,
                        split=split,
                        fold=i // 3,
                        text=prompt(case),
                        gold=gold,
                    )
                )
    if len({r["text"] for r in rows}) != len(rows):
        raise ValueError("Duplicate prompt")
    return rows


def unavailable(text):
    return "Not recorded." in text or "Evidence unavailable." in text
