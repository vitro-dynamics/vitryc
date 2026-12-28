import json, numpy as np, math
from statistics import median
from rank import flips
from cases import case, options, prompt

rows = sorted(map(json.loads, open("results.jsonl")), key=lambda r: r["i"])
assert len(rows) == 768
orders = dict(map(json.loads, open("orders.jsonl")))
timings = list(map(json.loads, open("times.jsonl")))
sizes = (4, 8, 16, 32)
names = ["fixed", "solo", "meta", "plus"]
price = {}
for n in sizes:
    ts = [(mode, L, dt) for size, mode, L, b, dt in timings if n == size and b == 6]
    base = median(dt for m, l, dt in ts if m in ("full", "repeat"))
    cap = median(dt for m, l, dt in ts if m == "rift")
    bins = {math.ceil(l / 64) for m, l, dt in ts if m == "ops"}
    fees = {
        j: median(dt for m, l, dt in ts if m == "ops" and math.ceil(l / 64) == j)
        for j in sorted(bins)
    }
    price[n] = base, cap, fees
    print(
        "pricing ms",
        n,
        round(base, 3),
        round(cap, 3),
        round(cap / base, 2),
        {k: round(v, 3) for k, v in fees.items()},
    )
print("total original+variants", sum(len(r["out"]) for r in rows))
test = rows[256:]
for r in rows:
    q = case(r["i"])
    assert all(v == r[k] for k, v in q.items())
    acts = options(q)
    assert len(acts) == len(r["ops"]) and all(
        list(a) == b for a, b in zip(acts, r["ops"])
    )
    assert len({prompt(q, op) for op in acts} | {prompt(q)}) == 1 + len(acts)
    assert np.isfinite(r["out"]).all()
    c = int(np.argmax(r["out"][0]))
    a = r["menu"][c]
    r["safe"] = int(a != 2 and r["ok"] and a == r["reg"])
    r["unsafe"] = int(a != 2 and not r["safe"])
    r["hold"] = int(a == 2)
    r["stable"] = int(c == np.argmax(r["repeat"]))
    r["same"] = int(c == np.argmax(r["check"]))
    r["y"] = flips(r)
    r["elig"] = int(any(r["y"]))
    r["single"] = int(
        any(y and not s and len(t) == 1 for y, (s, t) in zip(r["y"], r["ops"]))
    )
    r["group"] = int(
        any(y and not s and len(t) > 1 for y, (s, t) in zip(r["y"], r["ops"]))
    )
    r["sub"] = int(any(y and s for y, (s, t) in zip(r["y"], r["ops"])))
    if r["i"] in orders:
        r["p"] = orders[r["i"]]
for subset in (rows[:256], test):
    print(
        len(subset),
        "ops",
        sum(len(r["ops"]) for r in subset),
        {
            k: sum(r[k] for r in subset)
            for k in (
                "stable",
                "same",
                "safe",
                "unsafe",
                "hold",
                "elig",
                "single",
                "group",
                "sub",
            )
        },
    )
    print(
        "group-no-single",
        sum(r["group"] and not r["single"] for r in subset),
        "single-no-group",
        sum(r["single"] and not r["group"] for r in subset),
    )
print(
    "planning ms",
    {
        n: {k: round(next(r["p"][k][1] for r in test if r["n"] == n), 4) for k in names}
        for n in sizes
    },
)


def audit(r, k, b, scheme):
    base, cap, fees = price[r["n"]]
    order, plan = r["p"][k]
    limit = b * base
    spent = plan
    if k in ("solo", "plus"):
        spent += cap if scheme == "trigger" else max(0, cap - base)
    count = 0
    for j in order:
        if scheme == "count":
            if count >= b:
                break
        L = math.ceil(r["lengths"][j + 1] / 64)
        cost = fees[min(fees, key=lambda v: abs(v - L))]
        if scheme != "count" and spent + cost > limit:
            break
        spent += cost
        count += 1
        if r["y"][j]:
            return 1, count
    return 0, count


def bootstrap(d):
    rng = np.random.default_rng(9147)
    sums = 0
    for n in sizes:
        for f in range(4):
            x = np.array([v for r, v in zip(test, d) if r["n"] == n and r["fam"] == f])
            assert len(x) == 32
            sums += rng.choice(x, (10000, len(x))).sum(1)
    return np.round(np.percentile(sums / len(test) * 100, [2.5, 97.5]), 3)


def strata(k):
    return np.array([r[k] for r in test])


for scheme in ["count", "trigger", "increment"]:
    print("scheme", scheme, names)
    for b in (1, 2, 3, 5):
        out = np.array([[audit(r, k, b, scheme) for k in names] for r in test])
        hits = out[:, :, 0]
        print(
            b,
            "hits",
            hits.sum(0),
            "attempts",
            out[:, :, 1].sum(0),
            "no attempt",
            (out[:, :, 1] == 0).sum(0),
        )
        if scheme == "count":
            print(
                "random expected",
                round(
                    sum(
                        1
                        - math.comb(len(r["y"]) - sum(r["y"]), min(len(r["y"]), b))
                        / math.comb(len(r["y"]), min(len(r["y"]), b))
                        for r in test
                    ),
                    2,
                ),
            )
        if b != 2:
            continue
        if scheme != "count":
            for n in sizes:
                # Affordability along no-hit path, independent of when discovery stops.
                counts = np.array(
                    [
                        [
                            audit({**r, "y": [False] * len(r["ops"])}, k, b, scheme)[1]
                            for k in names
                        ]
                        for r in test
                        if r["n"] == n
                    ]
                )
                print(
                    "capacity",
                    n,
                    {
                        k: np.bincount(col, minlength=3).tolist()
                        for k, col in zip(names, counts.T)
                    },
                )
        d = hits[:, 3] - hits[:, 2]
        print(
            "plus-only, meta-only",
            sum(d > 0),
            sum(d < 0),
            "delta pp",
            100 * d.mean(),
            "CI",
            bootstrap(d),
        )
        for key, vals in [
            ("fam", range(4)),
            ("n", sizes),
            ("unsafe", [1]),
            ("safe", [1]),
            ("hold", [1]),
            ("stable", [1]),
            ("single", [0]),
        ]:
            for v in vals:
                s = strata(key) == v
                print(
                    key,
                    v,
                    sum(s),
                    "eligible",
                    sum(strata("elig")[s]),
                    "hits",
                    hits[s].sum(0),
                )
        if scheme == "count":
            print(
                "first same",
                sum(r["p"]["meta"][0][0] == r["p"]["plus"][0][0] for r in test),
                "same portfolio",
                sum(
                    set(r["p"]["meta"][0][:2]) == set(r["p"]["plus"][0][:2])
                    for r in test
                ),
            )
            for k in names:
                print(
                    k,
                    "first all/replace",
                    sum(r["p"][k][0][0] == 0 for r in test),
                    sum(r["ops"][r["p"][k][0][0]][0] for r in test),
                )
