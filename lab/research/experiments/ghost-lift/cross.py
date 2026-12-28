"""Exploratory ablation: keep same Taylor diagonal curvature, zero all mixed terms."""

import json
import numpy as np
from shadow import params, block, Jet, N, D, A

for act in ("gelu", "relu"):
    err = []
    mist = []
    for r in map(json.loads, open("benchmark.jsonl")):
        if r["h"] != 1 or r["act"] != act:
            continue
        j = block([Jet.source(i, 1.0) for i in range(N)], params(r["seed"]), act)
        y = np.array(r["truth"])[A:]
        p = j.predictions()
        assert np.allclose(p, r["p"])
        # d_i^2=d_i only at evaluation on vertices
        ps = np.stack([p[0], p[0] + D @ np.diag(j.q), p[1]])[:, A:]
        err.append(abs(ps - y))
        mist.append((ps > 0) != (y > 0))
    print(
        act,
        "linear / plus diagonal / full quadratic MAE",
        np.mean(err, axis=(0, 2)),
        "errors",
        np.sum(mist, axis=(0, 2)),
    )
