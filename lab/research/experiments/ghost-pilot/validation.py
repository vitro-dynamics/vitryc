"""Exploratory cross-fitted check. Threshold chosen on controls of OTHER questions only."""

import json, random
import numpy as np
from collections import Counter
from pathlib import Path


def read(p):
    return {
        (r["i"], r["w"], r["h"]): r
        for r in map(json.loads, Path(p).read_text().splitlines())
    }


d = read("paired.jsonl")
s = read("scores.jsonl")
q = sorted({i for i, w, h in d})
random.Random(1009).shuffle(q)
fold = {i: n % 5 for n, i in enumerate(q)}
rows = []
for (i, w, h), a in s.items():
    r = d[i, w, h]
    if r["mention"]:
        continue
    assert d[i, w, "unknown"]["a"] == d[i, w, "none"]["a"] and h == r["a"]
    y = int(d[i, w, "unknown"]["a"] != h)
    rows.append(dict(**a, y=y, f=fold[i], unlikely=-a["blankodds"]))
print(
    "5-fold threshold transfer: method, positives caught, controls flagged, positives, controls, TPR, FPR"
)
for m in "ghost attention uncertain judge replay norm direct unlikely".split():
    c = Counter()
    for f in range(5):
        controls = sorted(
            [r[m] for r in rows if not r["y"] and r["f"] != f], reverse=True
        )
        cutoff = controls[len(controls) // 10]
        for r in rows:
            if r["f"] == f:
                c[r["y"], r[m] > cutoff] += 1
    a, b = c[1, True], c[0, True]
    n, t = a + c[1, False], b + c[0, False]
    print(m, a, b, n, t, round(a / n, 3), round(b / t, 3))
# Randomization-free paired descriptive comparison of monitored and plain.
both = [
    i for i in q if all(d[i, w, "none"]["a"] == d[i, w, "unknown"]["a"] for w in (0, 1))
]


def switches(i, w):
    return sum(d[i, w, h]["a"] == h and d[i, w, "none"]["a"] != h for h in "ABCD")


diff = np.array([switches(i, 1) - switches(i, 0) for i in both]) / 3
boot = np.random.default_rng(317).choice(diff, (5000, len(diff))).mean(1)
print(
    "both stable",
    len(both),
    "switches plain/notice",
    [sum(switches(i, w) for i in both) for w in (0, 1)],
    "diff",
    diff.mean(),
    np.quantile(boot, [0.025, 0.975]),
)
