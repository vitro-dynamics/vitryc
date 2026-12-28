"""Rebuild primary and adaptive outcomes with direct regressions and missing-response checks."""

import numpy as np
from select_states import (
    Y,
    A,
    B,
    C,
    d,
    depth,
    hist,
    inputs,
    riscos,
    flags,
    models,
    boot,
    unseen,
)

W = np.column_stack([np.ones(64), d])
G = np.column_stack([W, *[depth >= k for k in range(3, 7)]])
raw = models(Y)
masked = Y.copy()
masked[:, :, unseen(B)] = np.nan
for name in ["L22", "Q22", "Lcorr", "Qcorr", "L25", "H25"]:
    assert np.allclose(raw[name], models(masked)[name])
for s in (A, B):
    x, err = inputs(Y, s)
    hidden = Y.copy()
    hidden[:, :, unseen(s)] = np.nan
    assert np.allclose(inputs(hidden, s)[0], x)
    u, _ = riscos(Y, s, False)
    # hide one entire test fold of labels for each fit; outputs in that fold must not change
    for ix in np.arange(48).reshape(8, 6):
        y = Y.copy()
        for i in ix:
            y[i, :, unseen(s)] = np.nan
        new, _ = riscos(y, s, False)
        assert np.allclose(u["U"][ix], new["U"][ix])
    print(len(s), "features and OOF predictions unchanged by hiding test outcomes")
for j in range(3):
    n = 0
    count = np.zeros(3, dtype=int)
    for i in range(len(Y)):
        y = Y[i, j]
        m = hist[i]
        n += m.sum()
        for k, (x, s) in enumerate([(W, A), (W, B), (G, B)]):
            z = x[m] @ np.linalg.lstsq(x[s], y[s], rcond=None)[0]
            count[k] += np.sum((z > 0) != (y[m] > 0))
    print(j, n, "L22 L25 H25", count)
    m = unseen(np.r_[A, C])

    def losses(s):
        return (((raw[s][:, j] > 0) != (Y[:, j] > 0)) & m).sum(1)

    diff = losses("L22") - losses("Lforced")
    print(
        "Lforced22 over L22",
        100 * diff.sum() / (48 * m.sum()),
        boot(diff, np.full(48, m.sum())),
    )
paths = np.loadtxt("selections.csv", delimiter=",", dtype=int)
assert len(set(map(tuple, paths[:, :2]))) == 144
for first in [2, 5]:
    counts = np.zeros(6, dtype=int)
    for path in paths:
        i, j = path[:2]
        y = Y[i, j]
        picks = path[first : first + 3]
        s = np.r_[A, picks]
        assert len(set(s)) == 25
        orig = (W @ np.linalg.lstsq(W[A], y[A], rcond=None)[0] > 0) != (y > 0)
        end = (W @ np.linalg.lstsq(W[s], y[s], rcond=None)[0] > 0) != (y > 0)
        left = unseen(s)
        counts += [
            orig[unseen(A)].sum(),
            orig[picks].sum(),
            (left & orig & ~end).sum(),
            (left & ~orig & end).sum(),
            end[left].sum(),
            left.sum(),
        ]
    print(
        "sequential",
        first,
        "original errors, initially wrong queried, fixes elsewhere, breaks elsewhere, final errors, unqueried",
        counts,
    )
