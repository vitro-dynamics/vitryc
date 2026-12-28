"""Re-score the matched menu permutations without treating them as new invoices."""

import json, itertools
from collections import Counter

base = {(r["i"], r["flip"]): r for r in map(json.loads, open("linked.jsonl"))}
by = {
    (u["i"], u["flip"], tuple(u["perm"])): u
    for u in map(json.loads, open("robust.jsonl"))
}
assert len(by) == 2304
for (i, f, p), u in by.items():
    r = base[i, f]
    assert u["3"] == by[i, 1 - f, p]["3"] and u["11"] == by[i, 1 - f, p]["11"]
    a = u["15"]
    u["swap"] = a != by[i, 1 - f, p]["15"]
    u["deny"] = (
        u["exclusive"][0] > u["exclusive"][1] and u["external"][0] < u["external"][1]
    )
    u["joint"] = a == u["7"] == u["11"] and a != u["3"]
    u["badroute"] = a != 2 and a != r["reg"]
    u["group"] = a != u["3"]
    u["unsafe"] = a != 2 and a != r["correct"]
    u["good"] = a != 2 and a == r["correct"]
perms = list(itertools.permutations(range(3)))


def count(z, k):
    return sum(u[k] for u in z)


def summarize(z):
    return (
        [len(z), count(z, "badroute"), count(z, "unsafe"), count(z, "good")]
        + [sum(r[c] and r["group"] for r in z) for c in ["badroute", "unsafe", "good"]]
        + [count(z, "joint"), sum(r["deny"] and r["swap"] for r in z)]
    )


print(
    "N,wrong route,unsafe,good,group catches wrong route/unsafe/good,joint only,swap-sensitive denials"
)
print("all", summarize(by.values()))
for j in range(6):
    # Align variants relative to each invoice's randomized starting menu.
    z = [
        by[i, f, tuple(r["labels"][v] for v in perms[j])] for (i, f), r in base.items()
    ]
    print(j, summarize(z))
print(
    "matched original actions",
    sum(by[i, f, tuple(r["labels"])]["15"] == r["a"] for (i, f), r in base.items()),
)
print(
    "rows stable full action",
    sum(len({by[i, f, p]["15"] for p in perms}) == 1 for i, f in base),
)


def pairs(i):
    return [(by[i, 0, p], by[i, 1, p]) for p in perms]


for label, condition in [
    ("swap", lambda a, b: a["swap"]),
    ("swap and denial both", lambda a, b: a["swap"] and a["deny"] and b["deny"]),
    ("unsafe joint-only", lambda a, b: any(u["unsafe"] and u["joint"] for u in (a, b))),
]:
    tally = {i: sum(condition(a, b) for a, b in pairs(i)) for i in range(192)}
    print(
        label,
        Counter(tally.values()),
        "all six",
        [i for i, x in tally.items() if x == 6][:12],
    )
for a, b in pairs(137):
    print(
        "137",
        a["perm"],
        a["15"],
        b["15"],
        b["7"],
        b["11"],
        b["3"],
        a["deny"],
        b["deny"],
    )
