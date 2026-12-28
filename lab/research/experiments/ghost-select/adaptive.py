"""Exploratory: actual sequential updates, static H comparison, extra-feature ablation."""

from select_states import (
    Y,
    A,
    B,
    L,
    H,
    E,
    base,
    unseen,
    fit,
    inputs,
    flags,
    boot,
    riscos,
    load,
    hist,
    models,
)
from sklearn.linear_model import LogisticRegression
import numpy as np


def recalc(y, s):
    # Independent row solves at different states for each prompt.
    l = L @ np.linalg.lstsq(L[s], y[s], rcond=None)[0]
    q = base @ np.linalg.lstsq(base[s], y[s], rcond=None)[0]
    scale = np.std(y[s])
    f = np.column_stack(
        [np.log1p(abs(l) / scale), np.log1p(abs(l - q) / scale), (l > 0) != (q > 0)]
    )
    return l, f


pool = np.where(unseen(A))[0]


def seq(y, control=False):
    x, labels = inputs(Y, A)
    # constant margin and gap calibration from QR22 only; freeze after acquisition.
    scores, errors = risks = riscos(y, A, control)
    n = len(y)
    raw = (fit(y, A) > 0) != (y > 0)
    assert np.all(raw[:, :, pool] == errors)
    initial = errors.sum()
    out = np.zeros((2, 4, n, 3), int)
    unseen_err = []
    store = []
    for hold in [np.arange(12)] if control else np.arange(48).reshape(8, 6):
        train = np.setdiff1d(np.arange(48), hold)
        m = LogisticRegression(max_iter=500).fit(
            x[train].reshape(-1, 3), labels[train].ravel()
        )
        for i in hold:
            for j in range(3):
                b = y[i, j]
                masks = []
                estimates = []
                for method in range(2):
                    s = list(A)
                    out[method, 0, i, j] = errors[i, j].sum()
                    for step in range(3):
                        l, f = recalc(b, s)
                        values = (
                            -f[:, 0]
                            if method == 0
                            else f @ m.coef_[0] + m.intercept_[0]
                        )
                        values[s] = -np.inf
                        chosen = values.argmax()
                        if step == 0:
                            assert (
                                chosen
                                == pool[scores[("margin", "U")[method]][i, j].argmax()]
                            )
                        s.append(int(chosen))
                        l = L @ np.linalg.lstsq(L[s], b[s], rcond=None)[0]
                        bad = (l > 0) != (b > 0)
                        bad[s] = False
                        out[method, step + 1, i, j] = bad.sum()
                    masks.append(s)
                    estimates.append(l)
                # Keep only estimations that both had to make on the original pool.
                static = models(b)
                for k, ss in [("L25", B), ("H25", B), ("Lgeo", E)]:
                    masks.append(list(ss))
                    estimates.append(static[k])
                common = unseen(np.unique(masks))
                loss = (np.stack(estimates) > 0) != (b[None] > 0)
                unseen_err.append([sum(common), *(loss[:, common].sum(1))])
                store.append([i, j, *masks[0][-3:], *masks[1][-3:]])
    print("initial", initial, "remaining by step margin / U", out.sum((2, 3)))
    print("final by policy", out[:, 3].sum(1))
    print(
        "common n; margin vs U vs L25 vs H25 vs geo errors", np.array(unseen_err).sum(0)
    )
    diff = (out[0, 3] - out[1, 3]).sum(1)
    print(
        "reduction in pp U over margin",
        100 * diff.sum() / errors.size,
        boot(diff, np.full(n, 126)),
    )
    if not control:
        for s in (B, E):
            pred = fit(y, s)
            zz = (pred > 0) != (y > 0)
            print("static 25 linear errors", zz[:, :, unseen(s)].sum())
        np.savetxt(
            "selections.csv",
            np.array(store),
            fmt="%d",
            delimiter=",",
            header="dossier,policy,margin1,margin2,margin3,u1,u2,u3",
        )


seq(Y)
for mode in ("delete", "reverse", "hide"):
    print(mode)
    seq(load(mode, 12), True)
x, err = inputs(Y, B)
for f in ([0], [0, 1, 2], [0, 3, 4], [0, 1, 2, 3, 4]):
    o = np.zeros_like(err, float)
    for hold in np.arange(48).reshape(8, 6):
        train = np.setdiff1d(range(48), hold)
        xx = x[:, :, :, f]
        model = LogisticRegression(max_iter=500).fit(
            xx[train].reshape(-1, len(f)), err[train].ravel()
        )
        o[hold] = model.predict_proba(xx[hold].reshape(-1, len(f)))[:, 1].reshape(
            err[hold].shape
        )
    print(
        "25 ablation fields, caught 1/3/8",
        f,
        [(flags(o, k) & err).sum() for k in (1, 3, 8)],
        "brier",
        np.mean((o - err) ** 2),
    )
print("alternate QR rollup CIs: L25 vs L22 and versus geometry")
p = models(Y)
for comp, m in [
    ("L22", hist),
    ("Lgeo", np.broadcast_to(unseen(np.r_[B, E]), hist.shape)),
]:
    for j in range(3):

        def e(name):
            return (((p[name][:, j] > 0) != (Y[:, j] > 0)) & m).sum(1)

        print(
            comp,
            j,
            100 * (e(comp) - e("L25")).sum() / m.sum(),
            boot(e(comp) - e("L25"), m.sum(1)),
        )
