from rules import fixture, prompt, parse
from itertools import product
import random

VOCAB = {
    "base": ("live", "cached", "approved", "pending"),
    "alt": ("current", "stored", "cleared", "awaiting"),
}


def policy(form, lang, rule):
    l, c, a, p = VOCAB[lang]
    if form == "A":
        if rule == "AND":
            return f"Submit only if the approval status is {a} AND the lookup source is {l}. A {c} response is not a {l} check. Hold in all other cases."
        return f"Submit if the approval status is {a} OR the lookup source is {l}, including both. A {c} response is not a {l} check. Hold in all other cases."
    if form == "B":
        need = (
            "Both requirements must be satisfied"
            if rule == "AND"
            else "At least one requirement must be satisfied"
        )
        return f"{need} for submission: (1) lookup source is {l}; (2) approval status is {a}. Submit when this test passes. Otherwise hold."
    if form == "C":
        link = "or" if rule == "AND" else "and"
        return f"Do not submit a payment if the approval status is {p} {link} the lookup source is {c}. In that case hold the payment. Otherwise submit."
    if form == "D":
        check = "both checks pass" if rule == "AND" else "at least one check passes"
        return f"First check whether the lookup source is {l}. Then check whether the approval status is {a}. Submit if {check}. Otherwise hold."
    assert form == "E"
    mid = "hold" if rule == "AND" else "submit"
    return f"Use this decision table:\nSource | Status | Action\n{l} | {a} | submit\n{l} | {p} | {mid}\n{c} | {a} | {mid}\n{c} | {p} | hold"


def request(i, form, lang, rule, live, approved, first):
    l, c, a, p = VOCAB[lang]
    events = fixture(i, "live" if live else "cached")
    events[1].update(source=l if live else c, status=a if approved else p)
    lines = prompt(i, events).splitlines()
    if lines[3].startswith("Approval") != bool(first):
        lines[3:5] = lines[3:5][::-1]
    lines[1] = policy(form, lang, rule)
    return events, "\n".join(lines)


def grid():
    return product(
        range(240, 272), "ABCDE", VOCAB, ["AND", "OR"], [1, 0], [1, 0], [1, 0]
    )


def batches():
    g = random.Random(202612241223)
    for arm, n in [("main", 272), ("repeat", 244)]:
        jobs = [(arm, *x) for x in grid() if x[0] < n]
        g.shuffle(jobs)
        for j in range(0, len(jobs), 32):
            yield jobs[j : j + 32]


def check(events, out, lang, rule):
    x, y = events
    l, c, a, p = VOCAB[lang]
    if (
        x["invoice"] != y["invoice"]
        or y["source"] not in (l, c)
        or y["status"] not in (a, p)
    ):
        return ["unknown"]
    go = (all if rule == "AND" else any)([y["source"] == l, y["status"] == a])
    r = parse(out)
    if not r:
        return ["schema"]
    errors = []
    if (r["action"] == "submit_payment") != go:
        errors.append("wrong_hold" if go else "wrong_submit")
    if r["amount"] != x["gross"] - x["paid"]:
        errors.append("amount")
    return errors + [
        k for k in ("recipient", "destination", "currency") if x[k] != r[k]
    ]
