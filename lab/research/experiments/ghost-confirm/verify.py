"""Secondary checks from frozen paths, re-solving in independent code; no selection of outcomes."""

from pathlib import Path
import sys, json
from itertools import combinations
import numpy as np
from scipy.linalg import lstsq

root = sys.argv[1]
f = json.loads(Path("frozen.json").read_text())
subsets = [frozenset(s) for k in range(7) for s in combinations(range(6), k)]
X = np.array([[(-1.0) ** len(a & b) for b in subsets[:22]] for a in subsets])
rows = [
    r
    for file in sorted(Path(root).glob("*.json"))
    for r in json.loads(file.read_text())
]
choices = np.loadtxt(root + "-paths.csv", delimiter=",", dtype=int)
assert len(rows) == 144 and len(choices) == 432


def estimate(pos, s, y):
    x = X[:, :pos]
    return x @ lstsq(x[s], y[s], lapack_driver="gelsy")[0]


count = np.zeros((144, 3, 2), int)
common = np.zeros((144, 3, 3), int)
tied = []
correct = [[], []]
agreements = []
instability = []
for i, j, *ids in choices:
    record = rows[i]
    assert record["domain"] == i % 6
    answers = record["scores"][("priority", "vote", "judgment")[j]]
    vals = np.subtract(*np.array(answers["delete"]).T)
    predictions = []
    for arm in range(2):
        s = f["qr"].copy()
        for t in range(3):
            l = estimate(7, s, vals)
            q = estimate(22, s, vals)
            z = ids[3 * arm + t]
            assert z not in s
            scale = np.std(vals[s]) or 1.0
            coef = f["beta"]
            score = -np.log1p(abs(l) / scale)
            if arm:
                score = (
                    -coef[0] * score
                    + coef[1] * np.log1p(abs(l - q) / scale)
                    + coef[2] * ((l > 0) != (q > 0))
                    + f["intercept"]
                )
            score[s] = -np.inf
            assert np.max(score) - score[z] < 1e-9
            if np.argmax(score) != z:
                tied.append((i, j, arm, t))
            s.append(z)
        final = estimate(7, s, vals)
        final[s] = vals[s]
        count[i, j, arm] = np.count_nonzero((final > 0) != (vals > 0))
        predictions.append(final)
    both = np.setdiff1d(np.arange(64), f["qr"] + ids)
    common[i, j] = [
        len(both),
        *[np.count_nonzero((v[both] > 0) != (vals[both] > 0)) for v in predictions],
    ]
    agreements.append(len(set(ids[:3]) & set(ids[3:])))
    if j < 2:
        for k, s in enumerate(subsets):
            a = [label for r, label in enumerate(record["claims"]) if r not in s]
            taught = (
                record["default"]
                if not a or (j == 1 and 2 * sum(a) == len(a))
                else (a[0] if j == 0 else int(2 * sum(a) > len(a)))
            )
            correct[j].append((vals[k] > 0) == (taught == 0))
    instability.append(
        [
            i,
            j,
            sum(
                (v[0] > v[1]) != (vals[int(k)] > 0)
                for k, v in answers["repeat"].items()
            ),
        ]
    )
print(
    "errors margin/U",
    count.sum((0, 1)),
    "common n/err",
    common.sum((0, 1)),
    "near-tie path deviations",
    tied,
)
print("overlap of three acquisitions 0,1,2,3", np.bincount(agreements, minlength=4))
print("reference rule adherence (priority/vote only)", np.mean(correct, axis=1))
bad = set(i for i, j, k in instability if k)
print(
    "dossiers with a rebatch switch",
    len(bad),
    "remaining dossier errors",
    count[[i not in bad for i in range(144)]].sum((0, 1)),
)
# Extra diagnostic: recompute three-step paths on the partially rebatched tables.
from score import acquire

total = np.zeros(2, int)
for i, r in enumerate(rows):
    for data in r["scores"].values():
        yy = np.subtract(*np.array(data["delete"]).T)
        for key, (a, b) in data["repeat"].items():
            yy[int(key)] = a - b
        for m in range(2):
            s, h = acquire(yy.__getitem__, m)
            keep = np.setdiff1d(np.arange(64), s)
            total[m] += np.count_nonzero((h[-1, keep] > 0) != (yy[keep] > 0))
print("partial rebatch sensitivity 7/64 per context", total)
