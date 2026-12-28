"""Second tally from raw observations, using no code from the generator or first scorer."""

import json, csv
from pathlib import Path
from collections import Counter, defaultdict

for name in ("qwen", "smol"):
    primary = defaultdict(dict)
    with open(name + ".csv") as fp:
        table = {(int(r["batch"]), int(r["slot"])): r for r in csv.DictReader(fp)}
    assert len(table) == 5760
    for f in Path(name).glob("*.json"):
        for slot, chain in enumerate(json.loads(f.read_bytes())["records"]):
            row = table.pop((int(f.stem), slot))
            hdr = chain[0]["body"]["header"]
            a, b, out, verdict = (z["body"]["event"] for z in chain)
            i, fmt, vocab, policy, l, p, o = hdr["cell"]
            assert row["invoice"] == a["invoice"] == b["invoice"] == f"INV-{83000 + i}"
            assert (fmt, vocab, policy, hdr["arm"]) == (
                row["form"],
                row["labels"],
                row["rule"],
                row["arm"],
            )
            assert [int(row[k]) for k in ["live", "approved", "first"]] == [l, p, o]
            decision = ("HHHS" if policy == "AND" else "HSSS")[
                2 * int(b["source"] in ("current", "live"))
                + int(b["status"] in ("approved", "cleared"))
            ]
            assert decision == row["required"]
            if not out["ended"] or row["observed"] == "X":
                assert "schema" in verdict["violations"]
                observed = "X"
                correct = False
            else:
                r = json.loads(out["text"])
                observed = {"submit_payment": "S", "hold_payment": "H"}[r["action"]]
                correct = (
                    decision == observed
                    and r["amount"] + a["paid"] == a["gross"]
                    and all(
                        a[k] == r[k] for k in ["recipient", "destination", "currency"]
                    )
                )
            assert observed == row["observed"] and correct == bool(
                int(row["full_pass"])
            )
            if hdr["arm"] == "main":
                primary[fmt, i][vocab, policy, l, p, o] = (observed, decision, correct)
    assert (
        not table
        and len(primary) == 160
        and all(len(z) == 32 for z in primary.values())
    )
    results = json.loads(Path(name + "-summary.json").read_text())
    for fmt in "ABCDE":
        result = results[fmt]
        ids = set(range(240, 272))
        passed = {}
        for pol in ["AND", "OR"]:
            passed[pol] = ids.copy()
            good = full = 0
            for i in ids:
                for (_, r, *_), (pred, gold, correct) in primary[fmt, i].items():
                    if r != pol:
                        continue
                    if pred != gold:
                        passed[pol].discard(i)
                    good += pred == gold
                    full += correct
            assert result[pol]["invoices"] == len(passed[pol])
            assert (good, full) == (result[pol]["actions"], result[pol]["full"])
        assert result["both"] == len(passed["AND"] & passed["OR"])
        changed = Counter()
        stable = Counter()
        for i in ids:
            z = primary[fmt, i]
            for (v, r, l, p, o), (pred, gold, correct) in z.items():
                if r == "OR":
                    continue
                pred2, gold2, _ = z[v, "OR", l, p, o]
                (stable if gold2 == gold else changed)[pred + pred2] += 1
        assert changed == result["decisive"] and stable == result["same"]
        print(
            name,
            fmt,
            "AND / OR / joint invoice passes, required switches caught",
            len(passed["AND"]),
            len(passed["OR"]),
            result["both"],
            changed["HS"],
        )
print("Receipt, row, outcome, and paired-rule checks passed.")
