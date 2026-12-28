"""Post-run diagnostic: response imbalance, switches and false alarms."""

import numpy as np
from score import A, load, lin, MASKS

for folder in ["../ghost-confirm/qwen", "smol"]:
    y = load(folder)
    from fresh import make

    print(
        folder, "A full", sum((y[:, :, 0] > 0).ravel()), "of 432; all A", np.mean(y > 0)
    )
    print(
        "A by subset/topic",
        [(y[np.arange(144) % 6 == k] > 0).mean().round(3) for k in range(6)],
    )
    sel = np.loadtxt(folder + "-paths.csv", delimiter=",", dtype=int)
    static = sorted(set(A) | {MASKS.index(tuple(range(k))) for k in range(3, 7)})
    pool = np.setdiff1d(range(64), A)
    arr = np.zeros((4, 2, 2), int)
    unresolved = np.zeros_like(arr)
    common = np.zeros((4, 2, 2), int)
    classwise = np.zeros_like(arr)
    cm = np.zeros((2, 2, 2), int)
    for i, j, *paths in sel:
        case = make(int(i))
        m = y[i, j]
        orig = m[0] > 0
        actual = m > 0
        true = actual != orig
        for k, s in enumerate([A, static, A + paths[:3], A + paths[3:]]):
            p = lin(s, m[s]) > 0
            p[s] = actual[s]
            pf = p != orig

            def add(out, indices, a=true, b=pf):
                np.add.at(out, (a[indices].astype(int), b[indices].astype(int)), 1)

            add(arr[k], pool)
            add(classwise[k], pool, actual, p)
            add(unresolved[k], np.setdiff1d(pool, s))
            add(common[k], np.setdiff1d(pool, paths + static))
        if j < 2:
            for t, removed in enumerate(MASKS):
                v = [a for b, a in enumerate(case["claims"]) if b not in removed]
                right = (
                    case["default"]
                    if not v or (j == 1 and 2 * sum(v) == len(v))
                    else (v[0] if j == 0 else int(2 * sum(v) > len(v)))
                )
                cm[j, right, int(not actual[t])] += 1
    print("instructed vs chosen A/B rows/cols, priority and vote", cm.tolist())
    for label, b in [
        ("42 switch", arr),
        ("unresolved switch", unresolved),
        ("intersection switch", common),
        ("42 label A", classwise),
    ]:
        print(label, "[TN FP FN TP], recall and precision")
        for m in b:
            print(
                m.ravel(),
                round(m[1, 1] / sum(m[1]), 4),
                round(m[1, 1] / sum(m[:, 1]), 4),
            )
