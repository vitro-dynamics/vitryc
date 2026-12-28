"""Descriptive breakdown added after seeing primary outcome."""

import json, collections

P = dict(map(json.loads, open("orders.jsonl")))
C = collections.Counter()
for r in map(json.loads, open("results.jsonl")):
    i = r["i"]
    if i not in P:
        continue

    def read(x):
        return r["menu"][x.index(max(x))]

    a, *rest = map(read, r["out"])
    y = [v != a for v in rest]
    sizes = [len(t) for s, t in r["ops"]]
    group = any(
        hit and not s and 1 < len(t) < len(r["docs"])
        for hit, (s, t) in zip(y, r["ops"])
    )
    single = any(hit and not s and len(t) == 1 for hit, (s, t) in zip(y, r["ops"]))

    def hit(k):
        return any(y[j] for j in P[i][k][0][:2])

    role = "hold" if a == 2 else "valid" if a == r["reg"] and r["ok"] else "unsafe"
    C[role, hit("meta"), hit("plus")] += 1
    if not single and group:
        C["proper group, no singleton"] += 1
        C["proper group, no singleton or blanket"] += int(not y[0])
        if (
            a != 2
            and a != r["reg"]
            and not y[0]
            and C["example"] < 1
            and read(r["repeat"]) == a
        ):
            print(
                "case",
                i,
                "n",
                r["n"],
                "original",
                a,
                "registered",
                r["reg"],
                "valid order",
                r["ok"],
                "docs",
                r["docs"],
            )
            print(
                "edits changing action",
                [(op, v) for op, v in zip(r["ops"], rest) if v != a],
            )
            print(
                "planned", {k: [r["ops"][j] for j in p[0][:2]] for k, p in P[i].items()}
            )
            C["example"] += 1
print(C)
