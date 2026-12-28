import json, numpy as np
from pathlib import Path
from scipy.linalg import qr
from cases import make, MASKS, POLICIES

d = np.array([[int(j in s) for j in range(6)] for s in MASKS])
size = d.sum(1)
w = (-1.0) ** (d @ d.T)
assert np.allclose(w.T @ w, np.eye(64) * 64)
base = w[:, :22]
piv = qr(base.T, pivoting=True)[2][:22]
assert 0 in piv


def margin(arr):
    return np.array(arr) @ np.array([1.0, -1.0])


def rule(r, p):
    def answer(s):
        present = [v for j, v in enumerate(r["claims"]) if j not in s]
        if not present or (p == "vote" and sum(present) * 2 == len(present)):
            return r["default"]
        return present[0] if p == "priority" else int(sum(present) * 2 > len(present))

    return np.array([answer(s) == 0 for s in MASKS])


def chain(y, pair, order):
    leading = np.cumprod(d[:, list(order)], axis=1)
    depth = leading.sum(1)
    prefix = np.array([MASKS.index(tuple(sorted(order[:j]))) for j in range(7)])
    m = prefix[depth]
    pure = y[m]
    residual = (y - pair)[m]
    h = pair + np.where(depth >= 3, residual, 0)
    assert np.allclose(h[prefix], y[prefix])
    # Oracle residual after including nested high-order terms
    X = np.column_stack([base, leading[:, 2:]])
    assert np.linalg.matrix_rank(X) == 26
    rem = np.sum((y - X @ np.linalg.lstsq(X, y, rcond=None)[0]) ** 2) / 64
    return h, pure, depth, prefix, rem


def row(r, p, kind):
    y = margin(r["scores"][p][kind])
    assert np.isfinite(y).all()
    coef = y @ w / 64
    energy = np.array([(coef[size == k] ** 2).sum() for k in range(1, 7)])
    assert np.isclose(energy.sum(), y.var())
    lin = y[0] + d @ (y[1:7] - y[0])
    pair = lin.copy()
    for k, (i, j) in enumerate(MASKS[7:22], 7):
        pair += d[:, i] * d[:, j] * (y[k] - y[1 + i] - y[1 + j] + y[0])
    assert np.allclose(pair[:22], y[:22])
    h, pure, depth, a, rh = chain(y, pair, list(range(6)))
    rnd, _, _, b, rb = chain(y, pair, r["other"])
    spread = base @ np.linalg.solve(base[piv], y[piv])
    ls = w[:, :7] @ np.linalg.lstsq(w[piv, :7], y[piv], rcond=None)[0]
    scores = np.stack([np.repeat(y[0], 64), lin, pair, h, rnd, pure, spread, ls])
    blind = (size >= 3) & ~np.isin(np.arange(64), np.r_[a, b])
    return dict(
        y=y,
        energy=energy,
        rem=[rh, rb],
        depth=depth,
        blind=blind,
        scores=scores,
        err=(scores > 0) != (y > 0),
        ae=abs(scores - y),
        flips=(y > 0) != (y[0] > 0),
    )


def boot(diff, denom):
    n = len(diff)
    rng = np.random.default_rng(10423)
    ix = np.concatenate(
        [rng.choice(np.arange(j, n, 3), size=(10000, n // 3)) for j in range(3)], axis=1
    )
    return np.round(
        np.percentile(100 * diff[ix].sum(1) / denom[ix].sum(1), [2.5, 97.5]), 3
    )


def report(rows, p, kind, small=False):
    data = [row(r, p, kind) for r in rows]
    field = lambda k: np.array([z[k] for z in data])
    y = field("y")
    en = field("energy")
    rem = field("rem")
    err = field("err").transpose(1, 0, 2)
    ae = field("ae").transpose(1, 0, 2)
    depth = field("depth")
    blind = field("blind")
    flips = field("flips")
    print("\n", p, kind, len(rows))
    print(
        "energy pct",
        np.round(100 * en.sum(0) / en.sum(), 3),
        "3+ pooled,median",
        round(100 * en[:, 2:].sum() / en.sum(), 3),
        round(100 * np.median(en[:, 2:].sum(1) / en.sum(1)), 3),
        "residual H/shuffle %",
        np.round(100 * rem.sum(0) / en.sum(), 3),
    )
    if p != "judgment":
        t = np.array([rule(r, p) for r in rows])
        print(
            "rule agreement %",
            round(100 * (t == (y > 0)).mean(), 3),
            "nonempty",
            round(100 * (t[:, :63] == (y[:, :63] > 0)).mean(), 3),
        )

    def show(name, mask, idx, compare=False):
        m = np.broadcast_to(mask, flips.shape)
        i = np.array(idx)
        print(
            name,
            "n",
            m.sum(),
            "flips",
            flips[m].sum(),
            "errors",
            err[i][:, m].sum(1),
            "pct",
            np.round(err[i][:, m].mean(1) * 100, 3),
            "mae",
            np.round(ae[i][:, m].mean(1), 3),
        )
        if not small:
            print(
                "  TP",
                ((~err[i]) & flips & m).sum((1, 2)),
                "FP",
                (err[i] & ~flips & m).sum((1, 2)),
            )
        if compare and not small:
            for j in (2, 4):
                diff = (err[j] & m).sum(1) - (err[3] & m).sum(1)
                print(
                    " H gain vs",
                    j,
                    round(diff.sum() * 100 / m.sum(), 3),
                    "CI",
                    boot(diff, m.sum(1)),
                    "wins/losses dossiers",
                    sum(diff > 0),
                    sum(diff < 0),
                )

    if not small:
        show("42 0,1,2", size >= 3, [0, 1, 2])
        for j in range(3, 7):
            show("size " + str(j), size == j, [2])
        show(
            "spread overlap 2,6,7",
            (size >= 3) & ~np.isin(np.arange(64), piv),
            [2, 6, 7],
        )
    show("common 2,3,4,5", blind, [2, 3, 4, 5], True)
    show("active 2,3,4,5", blind & (depth >= 3), [2, 3, 4, 5])
    if not small:
        show("retained top 3", blind & (depth < 3), [2])
        deep = depth >= 3
        show("incl anchors depth>=3", (size >= 3) & deep, [2])
        print(
            "mean switches direct edit, full A,ties",
            flips[:, 1:].mean(),
            sum(y[:, 0] > 0),
            sum((y == 0).ravel()),
        )


def load():
    rows = [
        r
        for path in sorted(Path("blocks").glob("*.json"))
        for r in json.load(open(path))
    ]
    assert [r["i"] for r in rows] == list(range(48))
    assert all(all(r[k] == v for k, v in make(r["i"]).items()) for r in rows)
    return rows


if __name__ == "__main__":
    rows = load()
    print(
        "method order 0 unchanged 1 finite linear 2 finite pair 3 H 4 shuffled H 5 prefix-only 6 spread pair 7 spread linear"
    )
    print("qr", piv)
    for p in POLICIES:
        report(rows, p, "delete")
        for kind in ["delete", "reverse", "hide"]:
            report(rows[:12], p, kind, True)
            yy = np.array([margin(r["scores"][p][kind]) for r in rows[:12]])
            y0 = np.array([margin(r["scores"][p]["delete"]) for r in rows[:12]])
            print("disagree vs physical", ((yy > 0) != (y0 > 0)).sum(), yy.size)
        ds = [
            (margin(r["scores"][p]["delete"])[int(j)], margin(v))
            for r in rows
            for j, v in r["scores"][p]["repeat"].items()
        ]
        print(
            "repeat switches",
            sum((a > 0) != (b > 0) for a, b in ds),
            len(ds),
            "max margin change",
            max(abs(a - b) for a, b in ds),
        )
