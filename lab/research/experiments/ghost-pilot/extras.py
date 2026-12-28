"""Exploratory: FP32 dual scores, orientation and added value. No changes to primary."""

import json
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import roc_auc_score, roc_curve
from validation import rows
from pathlib import Path

z = {
    (r["i"], r["w"], r["h"]): r
    for r in map(json.loads, Path("dual.jsonl").read_text().splitlines())
}
assert len(z) == 1551
for r in rows:
    s = z[r["i"], r["w"], r["h"]]
    r.update(
        dual=s["dual"],
        same=s["same32"],
        absghost=abs(s["ghost"]),
        inverseJudge=-s["judge"],
        absdual=abs(s["dual"]),
    )
y = np.array([r["y"] for r in rows])
fold = np.array([r["f"] for r in rows])
same = np.array([r["same"] for r in rows])


def report(m, x, keep):
    u = y[keep]
    v = x[keep]
    f, t, h = roc_curve(u, v, drop_intermediate=False)
    j = np.where(f <= 0.10)[0][-1]
    print(
        m,
        len(u),
        round(t[j] * u.sum()),
        round(f[j] * (1 - u).sum()),
        "recall,auc,threshold",
        *(round(float(a), 4) for a in (t[j], roc_auc_score(u, v), h[j])),
    )
    for r, b in zip(rows, np.asarray(x) >= h[j]):
        if r["i"] == 10402 and r["h"] == "C" and not r["w"] and len(u) == len(rows):
            print("example", m, b)


def col(m):
    return np.array([r[m] for r in rows])


print("FP32 rescoring changes vs original", sum(~same))
for m in "dual absghost absdual inverseJudge ghost uncertain direct".split():
    report(m, col(m), np.ones(len(y), dtype=bool))
    if m == "dual":
        report("dual same", col(m), same)
for ms in [
    "uncertain",
    "uncertain ghost norm absghost",
    "direct uncertain",
    "direct uncertain ghost norm absghost",
]:
    x = np.stack([col(m) for m in ms.split()], axis=1)
    pred = np.zeros(len(y))
    for f in range(5):
        a = fold != f
        model = make_pipeline(StandardScaler(), LogisticRegression(C=1, max_iter=1000))
        model.fit(x[a], y[a])
        pred[~a] = model.predict_proba(x[~a])[:, 1]
    report("OOF " + ms, pred, np.ones(len(y), dtype=bool))
