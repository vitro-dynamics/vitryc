"""Second calculation of primary results via Boolean polynomial design and full projection."""

import numpy as np, json, glob
from cases import MASKS as masks, POLICIES as policies, make, prompt
from run import enc, line_spans

rows = [r for path in sorted(glob.glob("blocks/*.json")) for r in json.load(open(path))]
assert len(rows) == 48
# Write mask monomials as subset predicates. First 22 rows are triangular.
X = np.array([[set(t) <= set(s) for t in masks] for s in masks], float)
f = [set(s) for s in masks]
Y = X[:, :22]
exact = np.linalg.inv(Y[:22, :])


def estimate(y, order):
    leading = [set(order[:i]) for i in range(3, 7)]
    used = list(range(22)) + [f.index(s) for s in leading]
    design = X[:, used]
    pred = design @ np.linalg.solve(design[used], y[used])
    ls = design @ np.linalg.lstsq(design, y, rcond=None)[0]
    return pred, ls, set(used)


def sums(arr):
    return np.round(np.array(arr), 5)


for p in policies:
    out = []
    switch = []
    shrink = []
    higher = []
    resid = []
    tot = []
    signR = []
    num = 0
    for i, r in enumerate(rows):
        assert make(i)["lines"] == r["lines"]
        seq, spans = line_spans(r, p)
        a = np.array(r["scores"][p]["delete"])
        y = a[:, 0] - a[:, 1]
        assert len(set(prompt(r, p, s) for s in masks)) == 64
        if i < 12:
            for m in masks:
                masked = set(k for j in m for k in range(*spans[j]))
                assert [t for j, t in enumerate(seq) if j not in masked] == enc(
                    prompt(r, p, m)
                )
                num += 1
        base = Y @ exact @ y[:22]
        u, v, iu = estimate(y, list(range(6)))
        q, w, iq = estimate(y, r["other"])
        r2 = Y @ np.linalg.lstsq(Y, y, rcond=None)[0]
        tot.append(sum((y - y.mean()) ** 2))
        higher.append(sum((y - r2) ** 2))
        signR.append(sum(((y > 0) != (r2 > 0))))
        resid.append([sum((y - l) ** 2) for l in (v, w)])
        hidden = sorted(set(range(64)) - iu - iq)
        errs = np.array([(y > 0) != (z > 0) for z in [base, u, q]])
        out.append([len(hidden), sum(errs[0, 22:]), *errs[:, hidden].sum(1)])
        switch.append(np.sum((y[22:] > 0) != (y[0] > 0)))
        shrink.append([np.sum(errs[k, hidden]) for k in (0, 1)])
    print(
        p,
        "n common; base all; base,H,shuffle common",
        np.sum(out, axis=0),
        "switches",
        sum(switch),
    )
    print(
        "residual %",
        100 * np.array([sum(higher), *np.sum(resid, axis=0)]) / sum(tot),
        "oracle quadratic sign errors all",
        sum(signR),
        "masked id checks",
        num,
    )
    print(
        "domain splits (route,ship,meeting) common errors pair/H",
        np.array(shrink).reshape(-1, 3, 2).sum(axis=0),
    )
