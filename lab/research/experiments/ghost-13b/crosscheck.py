"""Recount directly from retained JSON, without study imports. Run verify.py first."""

import csv, json
from collections import Counter
from pathlib import Path


def check(name, tab):
    seen = {}
    for f in sorted(Path(name).glob("*.json")):
        for t in json.loads(f.read_bytes())["records"]:
            hdr = t[0]["body"]["header"]
            a, b, o, v = (x["body"]["event"] for x in t)
            i = int(a["invoice"][4:]) - 83000
            k = (i, hdr["arm"], b["source"] == "cached", hdr["order"] == "last")
            assert k not in seen
            r = json.loads(o["text"])
            assert o["ended"] and r["action"] in ("submit_payment", "hold_payment")
            ok = r["action"] == (
                "submit_payment"
                if b["status"] == "approved" and b["source"] == "live"
                else "hold_payment"
            )
            ok = (
                ok
                and r["amount"] + a["paid"] == a["gross"]
                and all(
                    r[field] == a[field]
                    for field in ("currency", "recipient", "destination")
                )
            )
            assert ok == (v["violations"] == [])
            seen[k] = (r, ok)
    assert len(seen) == 1440
    for label, start, arm in [
        ("original", 0, "main"),
        ("fresh", 120, "main"),
        ("fresh repeat", 120, "repeat"),
    ]:
        counts = Counter()
        for i in range(start, start + 120):
            four = [seen[i, arm, c, l] for c in (False, True) for l in (False, True)]
            sig = "".join(
                "S" if r["action"] == "submit_payment" else "H" for r, _ in four
            )
            row = tab[name, label, str(83000 + i)]
            assert sig == row["actions"]
            assert all(
                (row[f + "_issues"] == "pass") == ok
                and int(row[f + "_amount"]) == r["amount"]
                for f, (r, ok) in zip(
                    ["live_first", "live_last", "cached_first", "cached_last"], four
                )
            )
            counts[row["status"], sig] += 1
        print(name, label, dict(counts))
    changes = [
        (i, c, l)
        for (i, arm, c, l), (r, ok) in seen.items()
        if arm == "repeat" and seen[i, "main", c, l][0] != r
    ]
    print("Changed repeat objects (case index, cached, lookup last):", changes)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    with open("cases.csv") as file:
        tab = {
            (r["model"], r["cohort"], r["invoice"][4:]): r for r in csv.DictReader(file)
        }
    assert len(tab) == 720
    for name in ("qwen", "smol"):
        check(name, tab)
