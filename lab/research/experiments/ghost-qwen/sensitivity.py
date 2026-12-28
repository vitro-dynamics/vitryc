"""Exploratory diagnostics after primary results: common holdout and shuffled-chain sensitivity."""

import numpy as np, itertools
from analyze import row, load, POLICIES, piv, size, d, MASKS

rows = load()
orders = list(itertools.permutations(range(6)))
lookup = np.array(
    [[MASKS.index(tuple(sorted(o[:k]))) for k in range(7)] for o in orders]
)
depth = np.cumprod(d[:, orders], axis=2).sum(2).T
idx = np.take_along_axis(lookup, depth, axis=1)
elig = (size[None, :] >= 3) & (size[None, :] != depth)
assert np.all(elig.sum(1) == 38)
common = elig & elig[0]
print("methods pair H shuffledH spreadQ spreadLinear")
for p in POLICIES:
    cube = [row(r, p, "delete") for r in rows]
    y = np.stack([r["y"] for r in cube])
    blind = np.stack([r["blind"] for r in cube])
    m = blind & ~np.isin(np.arange(64), piv)
    scores = np.stack([r["scores"] for r in cube])[:, [2, 3, 4, 6, 7]]
    err = (scores > 0) != (y[:, None, :] > 0)
    mae = abs(scores - y[:, None, :])
    ne = (err & m[:, None, :]).sum(2)
    print(
        p,
        "n",
        m.sum(),
        "errors",
        ne.sum(0),
        "pct",
        np.round(100 * ne.sum(0) / m.sum(), 2),
        "mae",
        np.round((mae * m[:, None, :]).sum((0, 2)) / m.sum(), 3),
    )
    rng = np.random.default_rng(10423)
    ix = np.concatenate(
        [rng.choice(np.arange(j, 48, 3), size=(10000, 16)) for j in range(3)], axis=1
    )
    diff = ne[:, 1] - ne[:, 4]
    print(
        "H minus linear error pp",
        np.round(
            np.percentile(100 * diff[ix].sum(1) / m.sum(1)[ix].sum(1), [2.5, 97.5]), 2
        ),
    )
    # Every chain compared with true order on the intersection of their unseen cells.
    # Equal weight per alternative chain, per dossier. Exclude matching top-three sets.
    delta = []
    chg = []
    for b in range(len(y)):
        pair = scores[b, 0]
        pred = pair + np.where(depth >= 3, (y[b] - pair)[idx], 0.0)
        assert np.allclose(pred[0], scores[b, 1])
        errors = ((pred > 0) != (y[b] > 0)).astype(float)
        delta.append(((errors - errors[0]) * common).sum(1) / common.sum(1))
        chg.append(((pred != pair) & elig).sum(1))
    keep = lookup[:, 3] != lookup[0, 3]
    deltas = np.array(delta)[:, keep].mean(1)
    print(
        "H error reduction vs average nonmatching chain pp",
        100 * deltas.mean(),
        np.percentile(100 * deltas[ix].mean(1), [2.5, 97.5]),
    )
    print(
        "all 38 pair and H",
        err[:, 0, :][:, elig[0]].sum(),
        err[:, 1, :][:, elig[0]].sum(),
        "n",
        48 * 38,
    )
    b = (size >= 3) & (depth[0] < 3)
    c = (size >= 3) & (depth[0] >= 3)
    print(
        "pair errors keep/missing top three",
        err[:, 0, b].sum(),
        48 * b.sum(),
        err[:, 0, c].sum(),
        48 * c.sum(),
    )
    print(
        "true-rule H activates on",
        int((elig[0] & (depth[0] >= 3)).sum()),
        "unseen per dossier",
    )
