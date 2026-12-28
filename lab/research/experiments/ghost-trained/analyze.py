"""Training fidelity, exact spectral decomposition and extrapolation."""

import numpy as np
import torch
from scipy.linalg import qr
from run import S, D, TASKS, target, data

d = D.numpy()
a = 22
w = (-1.0) ** (d @ d.T)
assert np.allclose(w @ w.T, 64 * np.eye(64))
deg = d.sum(1)
x = data(64, torch.Generator().manual_seed(916171)).double()
# Square interpolation, 22 anchors each. QR pivots use no output. All row norms equal at start.
_, _, pivot = qr(w[:, :a].T, pivoting=True)
mix = pivot[:a]
assert 0 in mix
common = np.setdiff1d(np.arange(a, 64), mix)


def interpolation(index):
    return np.linalg.solve(w[index, :a].T, w[:, :a].T)


anch = interpolation(np.arange(a))
spread = interpolation(mix)


def percentage(y):
    return np.round(100 * np.asarray(y), 3)


def spectrum(y):
    coeff = y @ w / 64
    power = (coeff**2).sum(axis=(0, 1))
    assert np.allclose(
        ((y - y.mean(2, keepdims=True)) ** 2).sum() / 64, power[1:].sum()
    )
    return np.array([power[deg == i].sum() for i in range(1, 7)]) / power[1:].sum()


def checks(y, q):
    e = y[:, :, a:]
    err = abs(q[:, :, :, a:] - e)
    wrong = (q[:, :, :, a:] > 0) != (e > 0)
    sw = (e > 0) != (y[:, :, :1] > 0)
    print(
        "switches",
        sw.sum(),
        "of",
        sw.size,
        "mae",
        np.round(err.mean(axis=(1, 2, 3)), 5),
    )
    print("mistakes", wrong.sum((1, 2, 3)), "pct", percentage(wrong.mean((1, 2, 3))))
    print("hits/false", ((~wrong) & sw).sum((1, 2, 3)), (wrong & ~sw).sum((1, 2, 3)))
    print("by seed Taylor2, M2", wrong[[2, 4]].sum(axis=(2, 3)))
    for k in range(3, 7):
        print(
            "K", k, "wrong %", percentage(wrong[:, :, :, deg[a:] == k].mean((1, 2, 3)))
        )
    trip = q[:, :, :, deg == 3] * np.where(y[:, :, :1] > 0, 1, -1)
    best = np.argsort(trip, axis=-1, kind="stable")[:, :, :, :2]
    flips = (y[:, :, deg == 3] > 0) != (y[:, :, :1] > 0)
    print(
        "triplet eligible",
        flips.any(-1).sum(),
        "top2",
        np.take_along_axis(flips[None], best, axis=-1).any(-1).sum((1, 2)),
    )
    # Exploratory equal-anchor-budget spread comparison
    both = np.stack([q[4], y[:, :, mix] @ spread])
    print(
        "common",
        common.size,
        "mae",
        abs(both[:, :, :, common] - y[:, :, common]).mean(axis=(1, 2, 3)),
        "mistakes %",
        percentage(
            ((both[:, :, :, common] > 0) != (y[:, :, common] > 0)).mean(axis=(1, 2, 3))
        ),
    )


print("mixed points", mix, "common", common)
print("method order unchanged / Taylor1 / Taylor2 / finite1 / finite2")
for task in ("init", *TASKS):
    print("\n" + task)
    z = [np.load(task + str(i) + ".npz") for i in range(4070, 4075)]
    y, g, h, errs = (np.stack([r[k] for r in z]) for k in ("y", "grad", "hess", "err"))
    print("derivative check max", errs.max(0))
    if task != "init":
        t = target(x[:, None, :, :], D[None, :, :], task).numpy()
        print(
            "teacher agreement %",
            percentage(((y > 0) == (t > 0)).mean(axis=(1, 2))),
            "mean %",
            percentage(((y > 0) == (t > 0)).mean()),
        )
        print("R2", np.round(1 - ((y - t) ** 2).mean((1, 2)) / t.var(), 4))
        print("teacher spectrum %", percentage(spectrum(t[None])))
        print(
            "teacher finite2 wrong pct",
            percentage(((t[:, :a] @ anch[:, a:] > 0) != (t[:, a:] > 0)).mean()),
        )
    print(
        "variance share %",
        percentage(spectrum(y)),
        "3+ %",
        percentage(spectrum(y)[2:].sum()),
        "3+ by seed",
        percentage([spectrum(i[None])[2:].sum() for i in y]),
    )
    zero = np.broadcast_to(y[:, :, :1], y.shape)
    t1 = zero + g @ d.T
    t2 = t1 + 0.5 * np.einsum("bi,rsij,bj->rsb", d, h, d)
    f1 = zero + (y[:, :, 1:7] - y[:, :, :1]) @ d.T
    f2 = y[:, :, :a] @ anch
    assert np.allclose(f2[:, :, :a], y[:, :, :a])
    checks(y, np.stack([zero, t1, t2, f1, f2]))
