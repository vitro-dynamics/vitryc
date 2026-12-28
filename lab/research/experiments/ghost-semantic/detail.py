"""Exploratory paired diagnostics, after seeing Qwen results."""

import numpy as np
from analysis import get, flags, interval
import sys

for model in sys.argv[1:]:
    y, margin, a, f, support, audit, raw, original = get(model)
    s = np.load(model + "-predictions.npz")
    sensitive = y & f[:, 4:].any(1)
    print(
        model,
        "correct can be made wrong under four independent prompts",
        sum(~y & f[:, 4:].any(1)),
    )
    print("error counts by instruction, majority tie split")
    from collect import cases

    ties = np.array([sum(cases(i)[0]["claims"]) == 3 for i in range(240)])
    print(
        "ties",
        ties.sum(),
        "wrong in tie vote",
        sum(y[1::2] & ties),
        "other votes wrong",
        sum(y[1::2] & ~ties),
    )
    for z in ("directR", "directS", "directSR", "audit", "auditR", "auditS", "auditSR"):
        print(
            z,
            "6.7%,10%,20%,30% review TP",
            [int(sum(y & flags(s[z], k))) for k in [2, 3, 6, 9]],
        )
    for p, q in [
        ("auditSR", "audit"),
        ("auditSR", "directSR"),
        ("directSR", "directR"),
        ("directR", "confidence"),
    ]:
        left = flags(s[p])
        right = flags(s[q])
        print(
            p,
            q,
            "unique wins losses",
            sum(y & left & ~right),
            sum(y & right & ~left),
            "recall gap interval",
            interval(left, right, y),
            "sensitive gap",
            sum(left & sensitive) - sum(right & sensitive),
            interval(left, right, sensitive),
        )
    for j in [0, 1]:
        print(
            "priority/vote",
            j,
            "raw swap reverse either combined: flags and wrong flagged",
        )
        for a1 in [f[:, 1], f[:, 2], f[:, 1] | f[:, 2], f[:, 3]]:
            print(sum(a1[j::2]), sum((a1 & y)[j::2]))
    for j, z in enumerate([f[:, 1], f[:, 2], f[:, 1] | f[:, 2], f[:, 3]]):
        print(
            "both rule candidates under different presentations, raw alarm",
            j,
            "sensitive hits and wrong unflagged",
            sum(z & sensitive),
            sum(~z & y),
        )
