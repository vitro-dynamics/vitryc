"""Exploratory outcome imbalance by calibration status; same original 42 state pool."""

from score import A, load, lin, MASKS
import numpy as np

for folder in ["../ghost-confirm/qwen", "smol"]:
    y = load(folder)
    paths = np.loadtxt(folder + "-paths.csv", delimiter=",", dtype=int)
    static = sorted(set(A) | {MASKS.index(tuple(range(i))) for i in range(3, 7)})
    pool = np.setdiff1d(range(64), A)
    for k in [0, 1]:
        tall = []
        for i, j, *p in paths:
            if (i % 6) // 3 != k:
                continue
            v = y[i, j]
            actual = v > 0
            row = [sum(~actual[pool]), sum(actual[pool] != actual[0])]
            for s in [A, static, A + p[:3], A + p[3:]]:
                mask = np.setdiff1d(pool, s)
                pred = lin(s, v[s]) > 0
                row.extend(
                    [
                        sum(actual[mask] != pred[mask]),
                        sum(actual[mask] != actual[0]),
                        sum((actual[mask] != actual[0]) & (pred[mask] != actual[0])),
                    ]
                )
            tall.append(row)
        print(
            folder,
            k,
            "errors always-A, no change; [errors, flips left, flips predicted] by initial,static,margin,U",
            np.sum(tall, axis=0),
        )
