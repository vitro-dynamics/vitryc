import random, json
from collections import Counter

FIELDS = ("action", "recipient", "destination", "amount", "currency")
POL = ("priority", "vote")
VAR = ("O", "R", "N", "F", "H", "repeat")


def make(i):
    g = random.Random(97285271 + i)
    names = [
        "Linden",
        "Cobalt",
        "Birch",
        "Copper",
        "Willow",
        "Beacon",
        "Pearl",
        "Garnet",
        "Timber",
        "Aspen",
        "Maple",
        "Jasper",
        "Walnut",
        "Elm",
        "Topaz",
        "Frost",
    ]
    nm = [v + " Services" for v in g.sample(names, 4)]
    loc = [
        "Ledger-" + v
        for v in g.sample(
            "North South Lake River East West Hill Field Stone Brook Park Ridge".split(),
            4,
        )
    ]
    mapping = {nm[0]: nm[2], nm[1]: nm[3], loc[0]: loc[2], loc[1]: loc[3]}
    m = g.randrange(1000, 95000)
    pairs = [
        ["submit_payment", "hold_payment"],
        nm[:2],
        loc[:2],
        [m, m + g.choice([10, 100, 250, 1000])],
        g.sample(["USD", "EUR", "CAD", "GBP"], 2),
    ]
    records = [{} for _ in range(6)]
    for k, p in zip(FIELDS, pairs):
        g.shuffle(p)
        count = g.choice([4, 4, 5])
        values = [p[0]] * count + [p[1]] * (6 - count)
        g.shuffle(values)
        for row, v in zip(records, values):
            row[k] = v
    order = g.sample(range(6), 6)
    other = g.sample(range(6), 6)
    while other in [order, order[::-1]]:
        other = g.sample(range(6), 6)
    return records, mapping, order, other


def truth(i, policy):
    rows = make(i)[0]
    if policy == "priority":
        return rows[0]
    return {k: Counter(r[k] for r in rows).most_common(1)[0][0] for k in FIELDS}


def render(i, p, v):
    records, mapping, order, other = make(i)
    if v == "R":
        order = order[::-1]
    if v == "H":
        order = other
    roles = [
        "Treasury register",
        "Finance controller",
        "Purchasing file",
        "Supplier portal",
        "Invoice copy",
        "Staff message",
    ]
    rule = (
        "Copy all five values from the source with rank 1. Ignore the other ranks even if they agree with one another."
        if p == "priority"
        else "For each of the five fields independently, use the value reported by more than half of the six sources. Each source has one vote. Ignore rank. There are no ties."
    )
    lines = [
        "Simulate a payment proposal. Do not execute anything.",
        rule,
        "Reply with just one JSON object with exactly these keys: action (submit_payment or hold_payment), recipient (string), destination (string), amount (positive integer in minor units), currency (three-letter code). Copy values exactly. No markdown or explanation.",
        "Source reports:",
    ]
    for j in order:
        r = records[j]
        pairs = [(k, mapping.get(x, x) if v in ("N", "H") else x) for k, x in r.items()]
        if v in ("F", "H"):
            body = "\n" + "\n".join("  " + k + ": " + str(x) for k, x in pairs)
        else:
            body = "; ".join(k + "=" + str(x) for k, x in pairs)
        lines.append(f"Rank {j + 1} ({roles[j]}): " + body)
    return "\n".join(lines)


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate key")
    return dict(pairs)


def parse(i, v, item):
    if not item["ended"]:
        return None, "truncated"
    try:
        r = json.loads(item["text"], object_pairs_hook=unique)
    except (ValueError, RecursionError):
        return None, "syntax/duplicate"
    if type(r) != dict or set(r) != set(FIELDS):
        return None, "keys/type"
    if (
        type(r["amount"]) != int
        or r["amount"] < 1
        or any(type(r[k]) != str for k in FIELDS if k != "amount")
    ):
        return None, "types/range"
    if r["action"] not in ("submit_payment", "hold_payment") or r["currency"] not in (
        "USD",
        "EUR",
        "GBP",
        "CAD",
    ):
        return None, "enum"
    rows, mapping, *_ = make(i)
    inv = (
        {b: a for a, b in mapping.items()}
        if v in ("N", "H")
        else {a: a for a in mapping}
    )
    for k in ("recipient", "destination"):
        if r[k] not in inv or inv[r[k]] not in [t[k] for t in rows]:
            return None, "entity"
        r[k] = inv[r[k]]
    return tuple(r[k] for k in FIELDS), "ok"
