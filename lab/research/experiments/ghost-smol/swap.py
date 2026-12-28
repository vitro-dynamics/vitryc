"""Additional, post hoc comparison on the seven rebatch masks only. No refitting."""

import json, sys
from pathlib import Path
import numpy as np
from fresh import make, MASKS, POLICIES, prompt

name = sys.argv[1]
if name == "smol":
    import smol as engine

    folder = Path("smol")
else:
    assert name == "qwen"
    import run as engine

    folder = Path("../ghost-confirm/qwen")
rows = [r for file in sorted(folder.glob("*.json")) for r in json.load(open(file))]
assert len(rows) == 144
out = Path("swap-" + name + ".json")
if not out.exists():
    engine.load()
    res = []
    for first in range(0, 144, 3):
        jobs = []
        for r in rows[first : first + 3]:
            c = make(r["i"])
            t = dict(
                c,
                words=c["words"][::-1],
                default=1 - c["default"],
                claims=[1 - k for k in c["claims"]],
            )
            assert t["words"][t["default"]] == c["words"][c["default"]]
            for p in POLICIES:
                for key, v in r["scores"][p]["repeat"].items():
                    j = int(key)
                    u = prompt(c, p, MASKS[j])
                    s = prompt(t, p, MASKS[j])
                    assert len(u) == len(s)
                    assert [
                        i
                        for i, (a, b) in enumerate(zip(u.splitlines(), s.splitlines()))
                        if a != b
                    ] == [2, len(u.splitlines()) - 2]
                    dst = dict(i=r["i"], p=p, mask=j, original=v)
                    jobs.append((engine.enc(s), [], dst, "swapped"))
                    res.append(dst)
        engine.calc(jobs[::-1], 3)
    with out.open("x") as f:
        json.dump(res, f, allow_nan=False)
res = json.loads(out.read_text())
assert len(res) == 3024
print(name)
for subset, cond in [
    ("matched", lambda i: i % 6 < 3),
    ("transfer", lambda i: i % 6 >= 3),
    ("all", lambda i: True),
]:
    for chosen in ["all", "evidence", "full"]:
        vals = [
            r
            for r in res
            if cond(r["i"])
            and (
                chosen == "all"
                or (chosen == "evidence" and r["mask"] != 63)
                or (chosen == "full" and r["mask"] == 0)
            )
        ]
        old = np.array([r["original"][0] > r["original"][1] for r in vals])
        new = np.array([r["swapped"][0] > r["swapped"][1] for r in vals])
        print(
            subset,
            chosen,
            "n",
            len(vals),
            "A before/after",
            sum(old),
            sum(new),
            "semantic changes",
            sum(old == new),
            "rate",
            round(np.mean(old == new), 4),
            "A both",
            sum(old & new),
        )
