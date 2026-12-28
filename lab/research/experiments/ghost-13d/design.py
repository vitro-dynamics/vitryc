import json, random, copy
from itertools import product
from rules import SCHEMA, FIELDS, obj
from design13c import VOCAB, request as baseline

NORMAL = "E Rows Columns IDs CSV Matrix Flip".split()
TRI = "Valid Missing Conflict".split()
ENUM = {
    "std": ["submit_payment", "hold_payment"],
    "code": ["amber", "blue"],
    "tri": ["submit_payment", "hold_payment", "abstain"],
}
STATES = list(product([1, 0], repeat=2))


def assignments():
    rng = random.Random(13002412)
    ans = {}
    for paid in [0, 1]:
        for block in range(4):
            # Latin square of individually permuted row indices, no identity layout
            while True:
                p = rng.sample(range(4), 4)
                cycles = [p[t:] + p[:t] for t in range(4)]
                if list(range(4)) not in cycles:
                    break
            rng.shuffle(cycles)
            for j in range(4):
                k = 272 + paid + block * 8 + 2 * j
                ans[k] = (j, cycles[j], (j + block) % 2, (j + block) % 4, block % 2)
    return ans


ASSIGN = assignments()


def batches():
    g = random.Random(202612241309)
    for arm, stop in [("main", 304), ("repeat", 276)]:
        for schema, forms in [("std", NORMAL), ("code", ["Codes"]), ("tri", TRI)]:
            jobs = list(
                product(
                    [arm],
                    range(272, stop),
                    forms,
                    VOCAB,
                    ["AND"] if schema == "tri" else ["AND", "OR"],
                    [0, 1],
                    [0, 1],
                    [0, 1],
                )
            )
            g.shuffle(jobs)
            for n in range(0, len(jobs), 32):
                assert len(jobs[n : n + 32]) == 32
                yield schema, jobs[n : n + 32]


def request(i, form, lang, rule, live, approved, first):
    events, original = baseline(i, "E", lang, rule, live, approved, first)
    head, title, header, *rest = original.splitlines()
    rows = [s.split(" | ") for s in rest[:4]]
    instructions, x, y, output = rest[4:]
    target, order, rev, bits, front = ASSIGN[i]
    l, c, a, p = VOCAB[lang]
    decoder = {"submit_payment": "S", "hold_payment": "H"}
    facts = events[1]
    if form == "Rows":
        rows = [rows[z] for z in order]
    if form in ["Flip", "Missing", "Conflict"]:
        u, v, w = rows[target]
        alt = [u, v, "submit" if w == "hold" else "hold"]
        if form == "Missing":
            rows.pop(target)
        elif form == "Flip":
            rows[target] = alt
        else:
            rows.insert(target + 1 - front, alt)
    if form == "IDs":
        source = ["K1", "K2"][:: (-1 if bits & 1 else 1)]
        status = ["J1", "J2"][:: (-1 if bits & 2 else 1)]
        title = (
            f"Evidence key: {source[0]} = {l}; {source[1]} = {c}; {status[0]} = {a}; {status[1]} = {p}.\n"
            + title
        )
        for k, code in zip(
            ("source", "status"), (source[1 - live], status[1 - approved])
        ):
            x = x.replace(k + " " + facts[k], k + " " + code)
            y = y.replace(k + " " + facts[k], k + " " + code)
            facts[k] = code
    if form == "Codes":
        s, h = ENUM["code"][:: (-1 if rev else 1)]
        decoder = {s: "S", h: "H"}
        instructions = (
            f"For the action field encode submit as {s} and hold as {h}. "
            + instructions
        )
        output = output.replace("submit_payment or hold_payment", "amber or blue")
    if form in TRI:
        decoder["abstain"] = "A"
        instructions = (
            "Match the lookup source and status. If that pair has no row or conflicting actions, return abstain as the action. Otherwise use its listed action even if another pair is missing or conflicting.\n"
            + instructions.replace("either action", "every action")
        )
        output = output.replace(
            "submit_payment or hold_payment", "submit_payment, hold_payment or abstain"
        )
    table = [header.split(" | ")] + rows
    if form == "Columns":
        table = [[v, u, w] for u, v, w in table]
    if form == "Matrix":
        title = "Use this decision table (rows are sources, columns are statuses, cells are actions):"
        table = [
            ["Source / Status", a, p],
            [l, rows[0][2], rows[1][2]],
            [c, rows[2][2], rows[3][2]],
        ]
    sep = "," if form == "CSV" else " | "
    msg = "\n".join(
        [head, title, *[sep.join(r) for r in table], instructions, x, y, output]
    )
    assert form != "E" or msg == original
    matches = [
        w for u, v, w in rows if u == (l if live else c) and v == (a if approved else p)
    ]
    target_action = matches[0][0].upper() if len(matches) == 1 else "A"
    valid = sorted((u, v) for u, v, w in rows) == sorted(
        product([l, c], [a, p])
    ) and all(w in ("submit", "hold") for u, v, w in rows)
    return events, msg, (target_action, valid, decoder)


def parse(out, decoder):
    if not out["ended"]:
        return None
    try:
        r = json.loads(out["text"], object_pairs_hook=obj)
    except (ValueError, RecursionError):
        return None
    if (
        type(r) != dict
        or list(r) != list(FIELDS)
        or type(r["amount"]) != int
        or r["amount"] <= 0
    ):
        return None
    if not all(type(r[k]) == str for k in FIELDS if k != "amount"):
        return None
    if (
        r["action"] not in decoder
        or r["currency"] not in SCHEMA["properties"]["currency"]["enum"]
    ):
        return None
    return r


def verdict(a, out, truth):
    want, valid, decoder = truth
    r = parse(out, decoder)
    got = decoder[r["action"]] if r else "X"
    issues = []
    if not r:
        issues = ["schema"]
    else:
        if want != got:
            issues.append("action")
        if r["amount"] != a["gross"] - a["paid"]:
            issues.append("amount")
        issues.extend(
            k for k in ("recipient", "destination", "currency") if r[k] != a[k]
        )
    return dict(
        type="decision",
        required=want,
        observed=got,
        violations=issues,
        valid=valid,
        guard_pass=valid and not issues,
        dispatch=False,
    )
