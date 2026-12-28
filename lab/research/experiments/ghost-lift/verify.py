"""Post-run diagnostics, reconstructed from the saved margins. No learned fitting."""

import numpy as np, json, itertools

sets = [s for k in range(7) for s in itertools.combinations(range(6), k)]
idx = {s: i for i, s in enumerate(sets)}
rows = list(map(json.loads, open("benchmark.jsonl")))
assert len(rows) == 288
for r in rows:
    y = np.array(r["truth"])
    for i, t in enumerate(sets):
        f = y[0] + sum(y[idx[(j,)]] - y[0] for j in t)
        assert abs(f - r["p"][2][i]) < 1e-9
        v = f + sum(
            y[idx[(j, k)]] - y[idx[(j,)]] - y[idx[(k,)]] + y[0]
            for j, k in itertools.combinations(t, 2)
        )
        assert abs(v - r["p"][3][i]) < 1e-9
    assert max(abs(y - r["p"][1])) <= r["radius"] + 1e-10
print(
    "All discrete expansions match direct inclusion-exclusion for all masks; all quadratic residuals contained."
)
for act in ["gelu", "relu", "both"]:
    z = [r for r in rows if r["h"] == 1 and act in [r["act"], "both"]]
    y = np.array([r["truth"] for r in z])
    p = np.array([r["p"] for r in z])[:, :, 22:]
    truth = y[:, 22:]
    flip = (truth > 0) != (y[:, 0:1] > 0)
    flags = (p > 0) != (y[:, 0, None, None] > 0)
    print(
        act,
        "total",
        truth.size,
        "switches",
        flip.sum(),
        "min true abs",
        abs(truth).min(),
    )
    print(
        "errors",
        (flags != flip[:, None, :]).sum((0, 2)),
        "true switches found",
        (flags & flip[:, None, :]).sum((0, 2)),
        "false alarms",
        (flags & ~flip[:, None, :]).sum((0, 2)),
    )
    print("mae", abs(p - truth[:, None, :]).mean((0, 2)))
    if act == "both":
        rng = np.random.default_rng(9138)
        sel = rng.integers(48, size=(10000, 48))
        losses = (flags != flip[:, None, :]).reshape(2, 48, 4, 42).mean((0, 3))
        for a, b in [(1, 0), (3, 1), (3, 2)]:
            d = (losses[:, a] - losses[:, b]) * 100
            print(
                "error difference pp",
                a,
                b,
                d.mean(),
                np.percentile(d[sel].mean(axis=1), [2.5, 97.5]),
            )
        for k in range(3, 7):
            mask = [len(t) == k for t in sets[22:]]
            print(
                "size",
                k,
                "cases",
                flip[:, mask].size,
                "flips",
                flip[:, mask].sum(),
                "errors",
                (flags != flip[:, None, :])[:, :, mask].sum((0, 2)),
            )
