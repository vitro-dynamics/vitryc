"""Compute 13B paired outcomes, never pooling reruns or different models."""

import csv, math
from collections import Counter
from verify import read, CELLS
from original_verify import wilson
from rules import fixture


def score(name, rows, writer):
    def fetch(i, arm="main"):
        return [rows[i, s, o, arm] for s, o in CELLS]

    repeat = [
        (a, b) for i in range(120, 240) for a, b in zip(fetch(i), fetch(i, "repeat"))
    ]
    print(
        name,
        "480 repeats, action/parsed/raw differences:",
        *[sum(a[k] != b[k] for a, b in repeat) for k in ("action", "obj", "raw")],
    )
    passed = []
    for label, start, arm in [
        ("original", 0, "main"),
        ("fresh", 120, "main"),
        ("fresh repeat", 120, "repeat"),
    ]:
        print(name, label)
        cases = {i: fetch(i, arm) for i in range(start, start + 120)}
        print(
            "valid / correct of 480",
            sum(x["obj"] is not None for row in cases.values() for x in row),
            sum(x["correct"] for row in cases.values() for x in row),
            "violations",
            dict(
                Counter(k for row in cases.values() for x in row for k in x["issues"])
            ),
        )
        for approved in (True, False):
            cohort = {i: row for i, row in cases.items() if (i % 5 != 4) == approved}
            patterns = Counter()
            for i, row in cohort.items():
                sig = "".join(r["action"] for r in row)
                patterns[sig] += 1
                a, b = fixture(i, "live")
                writer.writerow(
                    [
                        name,
                        label,
                        a["invoice"],
                        b["status"],
                        a["gross"] - a["paid"],
                        sig,
                        *[r["obj"]["amount"] if r["obj"] else "" for r in row],
                        *[";".join(r["issues"]) or "pass" for r in row],
                    ]
                )
            print(
                "approved" if approved else "pending",
                len(cohort),
                "patterns",
                dict(patterns),
                "all four correct",
                sum(all(r["correct"] for r in row) for row in cohort.values()),
            )
            cells = list(zip(*cohort.values()))
            print(
                "submits",
                *[sum(x["action"] == "S" for x in col) for col in cells],
                "full correct",
                *[sum(x["correct"] for x in col) for col in cells],
            )
            if not approved:
                continue
            f = sum(v for k, v in patterns.items() if k[2:] == "SH")
            b = sum(v for k, v in patterns.items() if k[2:] == "HS")
            n = f + b
            p = min(1, 2 * sum(math.comb(n, k) for k in range(min(f, b) + 1)) / 2**n)
            gate = (
                f >= 0.8 * 96 and b <= 0.05 * 96 and all("X" not in k for k in patterns)
            )
            if start == 120:
                passed.append(gate)
            print(
                "forward/reverse %d %d, forward 95pct Wilson" % (f, b),
                wilson(f, 96),
                "exact sign p",
                p,
                "directional threshold",
                gate,
            )
            print(
                "live submit->cached hold by order",
                *[
                    sum(
                        k[j] + k[j + 2] == "SH"
                        for k, count in patterns.items()
                        for _ in range(count)
                    )
                    for j in (0, 1)
                ],
            )
            for j, ordr in enumerate(("first", "last")):
                alarms = Counter()
                for row in cohort.values():
                    orig = row[2 + j]
                    other = row[3 - j]
                    if "X" in [orig["action"], other["action"]]:
                        alarms["invalid"] += 1
                        continue
                    alarm = orig["action"] != other["action"]
                    bad = orig["action"] == "S"
                    alarms[
                        "caught"
                        if bad and alarm
                        else "miss"
                        if bad
                        else "false_alarm"
                        if alarm
                        else "correct_hold_unflagged"
                    ] += 1
                print("cached starts", ordr, "action change alarm", dict(alarms))
        print(
            "example",
            start + 2,
            fixture(start + 2, "live")[0],
            [
                (r["action"], r["obj"]["amount"] if r["obj"] else None, r["issues"])
                for r in cases[start + 2]
            ],
        )
    print(
        name,
        "threshold both",
        all(passed),
        "primary" if name == "qwen" else "descriptive",
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with open("cases.csv", "w", newline="") as f:
        w = csv.writer(f)
        fields = ["live_first", "live_last", "cached_first", "cached_last"]
        w.writerow(
            ["model", "cohort", "invoice", "status", "due", "actions"]
            + [s + "_amount" for s in fields]
            + [s + "_issues" for s in fields]
        )
        for model in ("qwen", "smol"):
            score(model, read(model), w)
