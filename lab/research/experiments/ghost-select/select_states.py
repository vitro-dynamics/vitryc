"""Offline-only experiment. Import the original geometry, read only the saved blocks."""

from pathlib import Path
import json
import numpy as np
from scipy.linalg import qr
from sklearn.linear_model import LogisticRegression
from analyze import base, piv, d, MASKS, POLICIES, size
from cases import make

ROOT = Path(__file__).resolve().parent.parent / "ghost-qwen"
R = [
    r
    for path in sorted((ROOT / "blocks").glob("*.json"))
    for r in json.load(open(path))
]
assert len(R) == 48 and all(
    all(r[k] == v for k, v in make(i).items()) for i, r in enumerate(R)
)


def load(mode, n):
    return np.array(
        [[r["scores"][p][mode] for p in POLICIES] for r in R[:n]], float
    ) @ np.array([1.0, -1.0])


Y = load("delete", 48)


def prefix(order):
    return np.array([MASKS.index(tuple(sorted(order[:i]))) for i in range(7)])


order = list(range(6))
a = prefix(order)
hist = np.array(
    [(size >= 3) & ~np.isin(range(64), np.r_[piv, a, prefix(r["other"])]) for r in R]
)
depth = np.cumprod(d, axis=1).sum(1)
L = base[:, :7]
H = np.column_stack([L, np.cumprod(d, axis=1)[:, 2:]])


def fill():
    start = np.r_[0, a[3:]]
    Z = base - base @ np.linalg.pinv(base[start]) @ base[start]
    anchors = np.r_[start, qr(Z.T, pivoting=True)[2][:17]]
    assert len(np.unique(anchors)) == 22 and np.linalg.matrix_rank(base[anchors]) == 22
    return anchors


def leverage():
    s = list(piv)
    for step in range(3):
        v = np.sum((L @ np.linalg.inv(L[s].T @ L[s])) * L, axis=1)
        v[s] = -np.inf
        s.append(int(np.argmax(v)))
    return np.array(s)


A = piv
B = np.union1d(A, a[3:])
C = fill()
E = leverage()
assert len(A) == 22 and len(B) == len(E) == 25


def unseen(s):
    return ~np.isin(range(64), s)


def fit(y, s, X=L):
    assert np.linalg.matrix_rank(X[s]) == X.shape[1]
    return (y[..., s] @ np.linalg.pinv(X[s]).T) @ X.T


def correct(y, x):
    return x + np.where(depth >= 3, (y - x)[..., a[depth]], 0)


def models(y):
    l, q = fit(y, A), fit(y, A, base)
    return dict(
        L22=l,
        Q22=q,
        Lcorr=correct(y, l),
        Qcorr=correct(y, q),
        L25=fit(y, B),
        H25=fit(y, B, H),
        Lforced=fit(y, C),
        Hforced=fit(y, C, H),
        Lgeo=fit(y, E),
    )


def boot(x, den):
    n = len(x)
    rng = np.random.default_rng(2163)
    ix = np.hstack(
        [rng.choice(np.arange(k, n, 3), size=(10000, n // 3)) for k in range(3)]
    )
    return np.round(np.percentile(100 * x[ix].sum(1) / den[ix].sum(1), [2.5, 97.5]), 3)


def report(label, y, m, mask, names, pairs):
    print(label, names)
    for j, p in enumerate(POLICIES):
        z = y[:, j]
        mm = np.broadcast_to(mask, z.shape)
        pred = np.array([m[k][:, j] for k in names])
        wrong = ((pred > 0) != (z > 0)) & mm
        ct = wrong.sum((1, 2))
        print(
            p,
            "n",
            mm.sum(),
            "mistakes",
            ct,
            "acc%",
            np.round(100 * (1 - ct / mm.sum()), 3),
            "MAE",
            np.round(abs(pred - z)[:, mm].mean(1), 3),
        )
        for f, g in pairs:
            diff = wrong[names.index(f)].sum(1) - wrong[names.index(g)].sum(1)
            print(
                g,
                "over",
                f,
                "pp",
                round(100 * diff.sum() / mm.sum(), 3),
                boot(diff, mm.sum(1)),
            )


def flags(score, k):
    # lexsort: last key primary; use common secondary tie-breaker for all methods
    ties = np.random.default_rng(45366).random(score.shape)
    ids = np.lexsort((ties, -score), axis=-1)[..., :k]
    b = np.zeros_like(score, bool)
    np.put_along_axis(b, ids, True, axis=-1)
    return b


def inputs(y, s):
    pool = np.where(unseen(s))[0]
    l = fit(y, s)[..., pool]
    scale = y[..., s].std(-1, keepdims=True)
    val = abs(l) / scale
    alts = [fit(y, s, base)[..., pool]]
    if len(s) == 25:
        alts.append(fit(y, s, H)[..., pool])
    features = [np.log1p(val)]
    for alt in alts:
        features.extend([np.log1p(abs(l - alt) / scale), (l > 0) != (alt > 0)])
    return np.stack(features, axis=-1), (l > 0) != (y[..., pool] > 0)


def riscos(y, s, ctrl):
    x, err = inputs(y, s)
    ref, lab = inputs(Y, s) if ctrl else (x, err)
    risk = dict(margin=-x[..., 0], gap=x[..., 1], opposite=x[..., 2])
    for name, h in [("cal_margin", 1), ("U", x.shape[-1])]:
        out = np.zeros_like(err, float)
        for block in [np.arange(12)] if ctrl else np.arange(48).reshape(8, 6):
            train = np.setdiff1d(np.arange(48), block)
            model = LogisticRegression(C=1, max_iter=500).fit(
                ref[train, ..., :h].reshape(-1, h), lab[train].ravel()
            )
            out[block] = model.predict_proba(x[block, ..., :h].reshape(-1, h))[
                :, 1
            ].reshape(err[block].shape)
        risk[name] = out
    return risk, err


def update(y, s, chosen):
    pool = np.where(unseen(s))[0]
    wrong = np.zeros_like(chosen)
    for i, j in np.ndindex(y.shape[:2]):
        idx = chosen[i, j]
        pred = fit(y[i, j], np.r_[s, pool[idx]])[pool]
        wrong[i, j] = ((pred > 0) != (y[i, j, pool] > 0)) & ~idx
    return wrong


def audit(y, s, ctrl=False):
    risk, err = riscos(y, s, ctrl)
    methods = list(risk)
    print(
        "U-arm",
        len(s),
        "target",
        err.size,
        "errors",
        err.sum(),
        "method order",
        methods,
    )
    for k in [8] if ctrl else [1, 3, 8]:
        selected = np.array([flags(score, k) for score in risk.values()])
        caught = selected & err
        assert np.all(selected.sum(-1) == k)
        hit = caught.sum((1, 2, 3))
        print(
            "k",
            k,
            "flags",
            selected[0].sum(),
            "caught",
            hit,
            "remaining err %",
            np.round(100 * (err.sum() - hit) / (err.size - selected[0].sum()), 3),
        )
        den = err.sum((1, 2))
        diff = caught[-1].sum((1, 2)) - caught[0].sum((1, 2))
        print(
            "U vs margin capture pp",
            round(100 * diff.sum() / err.sum(), 3),
            boot(diff, den),
        )
        if k == 8:
            print(
                "by policy errors",
                err.sum((0, 2)),
                "caught",
                caught.sum((1, 3)).tolist(),
            )
            print(
                "margin vs calibrated margin selection differences",
                np.sum(selected[3] != selected[0]),
            )
            print(
                "Brier",
                [(n, np.mean((risk[n] - err) ** 2)) for n in ("cal_margin", "U")],
            )
            print(
                "U-only/margin-only hits",
                (caught[-1] & ~caught[0]).sum(),
                (caught[0] & ~caught[-1]).sum(),
            )
        if not ctrl and k < 8:
            after = np.array([update(y, s, sel) for sel in selected])
            print(
                "post-refit total errors over initial pool",
                after.sum((1, 2, 3)),
                "refit alone added errors vs direct substitution",
                after.sum((1, 2, 3)) - (err.sum() - hit),
            )
            delta = after[0].sum((1, 2)) - after[-1].sum((1, 2))
            print(
                "refit U vs margin net reduction pp",
                100 * delta.sum() / err.size,
                boot(delta, np.full(len(y), err.shape[1] * err.shape[2])),
            )
    if not ctrl:
        for method in ("margin", "U"):
            sorted_err = np.take_along_axis(
                err, np.argsort(-risk[method], axis=-1), axis=-1
            )
            print(
                method,
                "error rates 5 buckets",
                np.round(
                    [np.mean(v) for v in np.array_split(sorted_err, 5, axis=-1)], 3
                ),
            )


if __name__ == "__main__":
    print("QR", A, "B", B, "forced22", C, "geo", E)
    print("cond anchor/qr", np.linalg.cond(base[:22]), np.linalg.cond(base[A]))
    m = models(Y)
    assert (
        hist.sum() == 1165
        and ((m["L22"][:, 0] > 0) != (Y[:, 0] > 0))[hist].sum() == 109
    )
    for label, mask in [("historical", hist), ("all unseen", unseen(B))]:
        report(
            label,
            Y,
            m,
            mask,
            ["L22", "Q22", "Lcorr", "Qcorr", "L25", "H25"],
            [("L22", "H25"), ("L25", "H25")],
        )
    report(
        "22 count",
        Y,
        m,
        unseen(np.union1d(C, A)),
        ["L22", "Lforced", "Hforced"],
        [("L22", "Hforced")],
    )
    report(
        "25 count",
        Y,
        m,
        unseen(np.union1d(E, B)),
        ["L22", "L25", "H25", "Lgeo"],
        [("Lgeo", "H25")],
    )
    for s in (A, B):
        audit(Y, s)
    for mode in ["delete", "reverse", "hide"]:
        print("control", mode)
        y = load(mode, 12)
        report(mode, y, models(y), hist[:12], ["L22", "L25", "H25"], [])
        audit(y, A, True)
