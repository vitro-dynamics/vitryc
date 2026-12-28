"""Fixed paired comparison. Only the reveal callback can see model scores during acquisition."""

import json, sys
from pathlib import Path
import numpy as np
from fresh import MASKS, POLICIES, make

config = json.loads(Path("frozen.json").read_text())
A = config["qr"]
beta = np.array(config["beta"])
intercept = config["intercept"]
d = np.array([[int(j in s) for j in range(6)] for s in MASKS])
Q = (-1.0) ** (d @ d.T)[:, :22]
L = Q[:, :7]
assert np.linalg.matrix_rank(Q[A]) == 22 and len(A) == 22


def lin(s, y):
    return L @ np.linalg.lstsq(L[s], y, rcond=None)[0]


def acquire(reveal, method):
    s = A.copy()
    obs = [reveal(i) for i in s]
    history = []
    for step in range(4):
        l = lin(s, obs)
        history.append(l.copy())
        if step == 3:
            break
        q = Q @ np.linalg.lstsq(Q[s], obs, rcond=None)[0]
        scale = np.std(obs) or 1.0
        x = np.column_stack(
            [np.log1p(abs(l) / scale), np.log1p(abs(l - q) / scale), (l > 0) != (q > 0)]
        )
        score = -x[:, 0] if method == 0 else x @ beta + intercept
        score[s] = -np.inf
        j = int(score.argmax())
        s.append(j)
        obs.append(reveal(j))
    assert len(set(s)) == 25
    return s, np.array(history)


def load(folder):
    rows = [
        r
        for path in sorted(Path(folder).glob("*.json"))
        for r in json.loads(path.read_text())
    ]
    assert len(rows) == 144 and all(
        all(r[k] == v for k, v in make(i).items()) for i, r in enumerate(rows)
    )

    def val(a):
        return np.array(a) @ np.array([1.0, -1.0])

    y = np.array([[val(r["scores"][p]["delete"]) for p in POLICIES] for r in rows])
    assert np.isfinite(y).all() and y.shape == (144, 3, 64)
    ctrl = [
        (y[i, j, int(k)], val(v))
        for i, r in enumerate(rows)
        for j, p in enumerate(POLICIES)
        for k, v in r["scores"][p]["repeat"].items()
    ]
    assert len(ctrl) == 144 * 3 * 7
    print(
        "ties",
        np.sum(y == 0),
        "repeat disagreements",
        sum((u > 0) != (v > 0) for u, v in ctrl),
        "of",
        len(ctrl),
    )
    return y


def interval(diff, domains):
    rng = np.random.default_rng(634115)
    ix = np.hstack([rng.choice(np.arange(k, 144, 6), (20000, 24)) for k in domains])
    return np.percentile(diff[ix].mean(1) * 100 / 126, [2.5, 97.5])


def analyze(folder):
    y = load(folder)
    totals = np.zeros((144, 3, 2, 4), int)
    details = np.zeros((144, 3, 2, 5), int)
    paths = []
    static = 0
    anchors = sorted(set(A).union(MASKS.index(tuple(range(k))) for k in range(3, 7)))
    assert len(anchors) == 25
    for i, j in np.ndindex(y.shape[:2]):
        v = y[i, j]
        static += (
            ((lin(anchors, v[anchors]) > 0) != (v > 0)) & ~np.isin(range(64), anchors)
        ).sum()
        runs = [acquire(v.__getitem__, m) for m in (0, 1)]
        common = ~np.isin(range(64), [r[0] for r in runs])
        for m, (s, preds) in enumerate(runs):
            wrong = (preds > 0) != (v > 0)
            for step in range(4):
                totals[i, j, m, step] = wrong[
                    step, ~np.isin(range(64), s[: 22 + step])
                ].sum()
            unseen = ~np.isin(range(64), s)
            details[i, j, m] = [
                wrong[0, s[22:]].sum(),
                (unseen & wrong[0] & ~wrong[3]).sum(),
                (unseen & ~wrong[0] & wrong[3]).sum(),
                wrong[3, common].sum(),
                common.sum(),
            ]
            a, b, c, _, _ = details[i, j, m]
            assert totals[i, j, m, 0] - a - b + c == totals[i, j, m, 3]
        paths.append([i, j, *runs[0][0][22:], *runs[1][0][22:]])
    np.savetxt(
        folder + "-paths.csv",
        paths,
        delimiter=",",
        fmt="%d",
        header="dossier,policy,m1,m2,m3,u1,u2,u3",
    )
    diff = (totals[:, :, 0, -1] - totals[:, :, 1, -1]).sum(1)
    ci = interval(diff, range(6))
    print(
        "order margin/U; total residual errors by step",
        totals.sum((0, 1)),
        "of",
        144 * 126,
        "static25",
        static,
    )
    print(
        "primary reduction errors,pp,95% CI,pass",
        diff.sum(),
        diff.mean() * 100 / 126,
        ci,
        ci[0] > 0,
    )
    print(
        "wins ties losses dossiers",
        (diff > 0).sum(),
        (diff == 0).sum(),
        (diff < 0).sum(),
    )
    print("policy", totals[:, :, :, -1].sum(0))
    print("domain", totals[:, :, :, -1].reshape(24, 6, 3, 2).sum((0, 2)))
    print(
        "queried originally wrong / fixed elsewhere / broken elsewhere / errors both unqueried / n common",
        details.sum((0, 1)),
    )
    for k in [0, 3]:
        keep = np.arange(144) % 6 // 3 == k // 3
        print(
            "matched" if k == 0 else "transfer",
            totals[keep].sum((0, 1)),
            diff[keep].mean() * 100 / 126,
            interval(diff, range(k, k + 3)),
        )
    print("beta", beta, intercept)


if __name__ == "__main__":
    analyze(sys.argv[1])
