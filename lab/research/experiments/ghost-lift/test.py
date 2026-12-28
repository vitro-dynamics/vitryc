from shadow import Jet, A, N, D, unary, params, block, direct
import numpy as np
import json


def circuits(g):
    a, b, c, *_ = g
    return {
        "AND": a * b - 0.5,
        "OR": a + b - a * b - 0.5,
        "cancel": (a - b) * (a + b) - (a * a - b * b) + 0.2,
        "relu": unary(1 - a - b, "relu") - 0.5,
        "gelu": unary(1 - a - b, "gelu") - 0.5,
        "triple": (1 - a) * (1 - b) * (1 - c) - 0.5,
    }


def sources(h):
    return [Jet.source(j, h) for j in range(N)]


def check(j, truth):
    p = j.predictions()
    assert np.allclose(p[:, 0], truth[0], atol=1e-10, rtol=0)
    assert np.allclose(p[3, :A], truth[:A], atol=1e-10, rtol=0)
    assert np.allclose(j.b, truth[:A], atol=1e-10, rtol=0)
    err = abs(p[1] - truth)
    assert np.all(err <= j.r + 1e-10)
    assert np.min(truth) >= j.lo - 1e-10 and np.max(truth) <= j.hi + 1e-10
    return p


print("order: Taylor1 Taylor2 finite1 finite2")
for k, j in circuits(sources(1.0)).items():
    truth = np.array([circuits(1 - d)[k] for d in D])
    p = check(j, truth)
    print(
        k,
        "max abs",
        np.round(np.max(abs(p - truth), axis=1), 5),
        "sign mistakes",
        ((p > 0) != (truth > 0)).sum(1),
        "r",
        j.r,
    )
    if k in ["AND", "OR", "cancel"]:
        assert np.max(abs(p[1] - truth)) < 1e-12

data = open("benchmark.jsonl", "x")
for act in ["gelu", "relu"]:
    for h in [0.1, 0.5, 1.0]:
        ys = []
        preds = []
        rads = []
        rank = []
        pairMAE = []
        local = []
        for seed in range(29000, 29048):
            w = params(seed)
            j = block(sources(h), w, act)
            y = direct(1 - h * D, w, act)
            p = check(j, y)
            assert np.isfinite(j.r) and np.isfinite(p).all()
            # Directional finite difference check of the local polynomial, not an input to it.
            t = 1e-4
            idx = D.sum(1) == 3
            shifts = t * h * D[idx]
            minus = direct(1 - shifts, w, act)
            plus = direct(1 + shifts, w, act)
            local.append(
                [
                    abs((minus - plus) / (2 * t) - (p[0, idx] - j.c)).max(),
                    abs(
                        (minus + plus - 2 * y[0]) / (2 * t**2) - (p[1, idx] - p[0, idx])
                    ).max(),
                ]
            )
            flips = (y[idx] > 0) != (y[0] > 0)
            if flips.any():
                chosen = np.argsort(
                    p[:, idx] * (1 if y[0] > 0 else -1), axis=1, kind="stable"
                )[:, :2]
                rank.append(flips[chosen].any(axis=1))
            ys.append(y[A:])
            preds.append(p[:, A:])
            rads.append(j.r)
            pairMAE.append(abs(p[:, N + 1 : A] - y[N + 1 : A]).mean(1))
            print(
                json.dumps(
                    dict(
                        seed=seed,
                        act=act,
                        h=h,
                        truth=y.tolist(),
                        p=p.tolist(),
                        radius=j.r,
                    )
                ),
                file=data,
            )
        ys = np.array(ys)
        preds = np.array(preds)
        rads = np.array(rads)
        err = abs(preds - ys[:, None, :])
        sign = (preds > 0) != (ys[:, None, :] > 0)
        cert = abs(preds[:, 1, :]) > rads[:, None]
        print(
            act,
            h,
            ">=3",
            ys.size,
            "mae",
            np.round(err.mean((0, 2)), 6),
            "mistakes",
            sign.sum((0, 2)),
            "eligible triplets",
            len(rank),
            "top2",
            np.sum(rank, axis=0),
        )
        print(
            "pairs mae",
            np.round(np.mean(pairMAE, axis=0), 6),
            "r median/max",
            np.median(rads),
            max(rads),
            "resolved",
            cert.sum(),
            "max local errors",
            np.max(local, axis=0),
        )
        print(
            "seeds T2 strictly better MAE",
            sum(err[:, 1].mean(1) < err[:, 0].mean(1)),
            "worse sign",
            sum(sign[:, 1].sum(1) > sign[:, 0].sum(1)),
        )
data.close()
