"""Post-run integer check of the two fixed percentile endpoints; no new draws or revised decision rule."""

import numpy as np, json
from pathlib import Path
from fresh import MASKS, POLICIES

f = json.loads(Path("frozen.json").read_text())
a = f["qr"]
x = np.array([[1] + [int(i in t) for i in range(6)] for t in MASKS], float)
cases = [
    r
    for path in sorted(Path("qwen").glob("*.json"))
    for r in json.loads(path.read_text())
]
counts = np.zeros((144, 3, 2), int)
for i, j, *probe in np.loadtxt("qwen-paths.csv", delimiter=",", dtype=int):
    y = np.array(cases[i]["scores"][POLICIES[j]]["delete"]) @ np.array([1.0, -1.0])
    for k in range(2):
        s = a + probe[k * 3 : k * 3 + 3]
        q = np.setdiff1d(range(64), s)
        p = x[q] @ np.linalg.solve(x[s].T @ x[s], x[s].T @ y[s])
        counts[i, j, k] = sum((p > 0) != (y[q] > 0))
delta = (counts[:, :, 0] - counts[:, :, 1]).sum(1)
rng = np.random.default_rng(634115)
draws = np.zeros(20000, int)
for domain in range(6):
    id = rng.choice(np.arange(domain, 144, 6), (20000, 24))
    draws += delta[id].sum(1)
print("errors", counts.sum((0, 1)), "delta", delta.sum())
print(
    "net error reduction resamples <,=,> 0",
    sum(draws < 0),
    sum(draws == 0),
    sum(draws > 0),
)
print(
    "sorted positions 499,500,19499,19500 zero-based",
    np.sort(draws)[[499, 500, 19499, 19500]],
)
print("percentile interval in errors", np.percentile(draws, [2.5, 97.5]))
print(
    "unqueried accuracy %, per initial pool errors %",
    100 * (1 - counts.sum((0, 1)) / (432 * 39)),
    100 * counts.sum((0, 1)) / (432 * 42),
)
