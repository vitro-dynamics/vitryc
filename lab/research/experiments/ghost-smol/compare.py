"""Cross-family paired diagnostics from paths. Positive pp = fewer errors with right-hand arm."""

import numpy as np
from score import A, load, lin, MASKS
from fresh import POLICIES

N = 144
ix = np.arange(N)
domain = ix % 6
r = np.random.default_rng(634115)
draw = np.hstack([r.choice(np.arange(k, 144, 6), (20000, 24)) for k in range(6)])


def estimate(effect, block="all", p=range(3)):
    col = {"all": slice(None), "old": slice(0, 72), "new": slice(72, 144)}[block]
    values = effect[:, list(p)].sum(1)
    sampled = values[draw[:, col]].mean(1)
    keep = {"all": domain >= 0, "old": domain < 3, "new": domain >= 3}[block]
    # first entry is the point estimate
    return np.r_[values[keep].mean(), sampled] * 100 / (42 * len(p))


def result(name, x, adj=False):
    print(
        name,
        round(x[0], 4),
        "CI95",
        np.round(np.percentile(x[1:], [2.5, 97.5]), 4),
        ("CI97.5 " + str(np.round(np.percentile(x[1:], [1.25, 98.75]), 4)))
        if adj
        else "",
    )


def contrasts(g):
    return np.stack(
        [
            estimate(g),
            estimate(g, "new") - estimate(g, "old"),
            estimate(g, p=[1, 2]) - estimate(g, p=[0]),
        ]
    )


def review(folder):
    y = load(folder)
    paths = np.loadtxt(folder + "-paths.csv", delimiter=",", dtype=int)
    static = sorted(set(A) | {MASKS.index(tuple(range(i))) for i in range(3, 7)})
    assert len(static) == 25
    v = np.arange(64)
    z = np.zeros((N, 3, 5), int)
    breakdown = np.zeros((N, 3, 5, 3), int)
    common = np.zeros((N, 3, 6), int)
    for i, j, *added in paths:
        m = y[i, j]
        x0 = lin(A, m[A])
        base = (x0 > 0) != (m > 0)
        pool = np.setdiff1d(v, A)
        fixed = list(pool[np.argsort(abs(x0[pool]), kind="stable")[:3]])
        assert fixed[0] == added[0]
        sl = [A, static, A + fixed, A + added[:3], A + added[3:]]
        unqueried = np.setdiff1d(v, np.concatenate(sl))
        common[i, j, 0] = len(unqueried)
        for k, s in enumerate(sl):
            un = ~np.isin(v, s)
            bad = (lin(s, m[s]) > 0) != (m > 0)
            z[i, j, k] = sum(bad & un)
            common[i, j, k + 1] = bad[unqueried].sum()
            breakdown[i, j, k] = [
                sum(base[np.setdiff1d(s, A)]),
                sum(un & base & ~bad),
                sum(un & ~base & bad),
            ]
            b, c, e = breakdown[i, j, k]
            assert z[i, j, k] == z[i, j, 0] - b - c + e
    print(folder, "order QR22 / static25 / onebatch / adaptive margin / U")
    print(
        "total errors",
        z.sum((0, 1)),
        "remaining accuracy",
        100 * (1 - z.sum((0, 1)) / (432 * np.array([42, 39, 39, 39, 39]))),
    )
    print("common across all: n,errors", common.sum((0, 1)))
    print("direct, fixed, broken", breakdown.sum((0, 1)))
    print("by domain", z.reshape(24, 6, 3, 5).sum((0, 2)))
    print("by policy", z.sum(0))
    print(
        "flips vs full on all 63",
        ((y[:, :, 1:] > 0) != (y[:, :, :1] > 0)).sum((0, 2)),
        "of",
        144 * 63,
    )
    print(
        "full A", (y[:, :, 0] > 0).sum(0), "pooled margin SD", np.std(y, axis=2).mean()
    )
    print("no-change errors on 42", ((y[:, :, pool] > 0) != (y[:, :, :1] > 0)).sum())
    for start, ref in [("vs static", 1), ("vs onebatch", 2), ("vs unprobed", 0)]:
        gain = z[:, :, ref] - z[:, :, 3]
        result("margin " + start, estimate(gain))
        print(
            "  dossier W/T/L",
            *[sum(a) for a in (gain.sum(1) > 0, gain.sum(1) == 0, gain.sum(1) < 0)],
        )
    gain = z[:, :, 3] - z[:, :, 4]
    print(
        "J gain errors by policy rows=old,new",
        np.stack([gain[domain < 3].sum(0), gain[domain >= 3].sum(0)]),
    )
    for t in ("all", "old", "new"):
        result("J " + t, estimate(gain, t))
    for i, p in enumerate(POLICIES):
        result("J " + p, estimate(gain, p=[i]))
    result("J vote/judgment", estimate(gain, p=[1, 2]))
    con = contrasts(gain)
    result("J domain interaction", con[1], True)
    result("J instruction interaction", con[2], True)
    return z, y


if __name__ == "__main__":
    q, qy = review("../ghost-confirm/qwen")
    s, sy = review("smol")
    print(
        "model disagreements by policy",
        ((qy > 0) != (sy > 0)).sum((0, 2)),
        "of",
        N * 64,
    )
    print("Smol minus Qwen")
    for a, b, n in [
        (1, 3, "margin over static"),
        (2, 3, "sequential over batch"),
        (3, 4, "U over margin"),
    ]:
        des = (s[:, :, a] - s[:, :, b]) - (q[:, :, a] - q[:, :, b])
        result(n, estimate(des))
        if b == 4:
            result("domain difference of contrasts", contrasts(des)[1])
            result("instruction difference of contrasts", contrasts(des)[2])
