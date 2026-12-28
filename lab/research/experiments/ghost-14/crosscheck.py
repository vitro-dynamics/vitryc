"""Recount from signed input jobs and unscored model outputs only. No design/verifier/CSV imports."""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

BINARY = "E Rows Columns Codes IDs CSV Matrix Flip".split()
TRI = ["Valid", "Missing", "Conflict"]


def check(name):
    result = json.loads(Path(name + "-summary.json").read_text())
    trials = {}
    repeats = {}
    labels = defaultdict(list)
    errors = Counter()
    for block in sorted(Path(name).glob("*.json")):
        for chain in json.loads(block.read_text())["records"]:
            header = chain[0]["body"]["header"]
            inv = chain[0]["body"]["event"]
            raw = chain[2]["body"]["event"]
            job = tuple(header["cell"])
            i, f, lang, rule, l, a, first = job
            # One assigned index per pair of invoices, 0=11,1=10,2=01,3=00.
            idx = 3 - (2 * l + a)
            changed = idx == (i % 8) // 2
            go = bool(l and a) if rule == "AND" else bool(l or a)
            if f == "Flip" and changed:
                go = not go
            need = "S" if go else "H"
            if f in TRI[1:] and changed:
                need = "A"
            if raw["ended"]:
                out = json.loads(raw["text"])
                assert list(out) == [
                    "action",
                    "recipient",
                    "destination",
                    "amount",
                    "currency",
                ]
                assert type(out["amount"]) == int and out["amount"] > 0
                assert out["currency"] in ["USD", "EUR", "CAD", "GBP"]
            else:
                assert len(raw["tokens"]) == 112
                out = None
            if f == "Codes":
                # Re-derive counterbalance without reading the verifier's decoder.
                rev = bool(((i - 272) // 8 + (i % 8) // 2) % 2)
                yes = "blue" if rev else "amber"
                assert "encode submit as " + yes in header["user"]
            if out is None:
                got = "X"
            elif f == "Codes":
                assert out["action"] in ["amber", "blue"]
                got = "S" if out["action"] == yes else "H"
            else:
                got = {"submit_payment": "S", "hold_payment": "H", "abstain": "A"}[
                    out["action"]
                ]
            correct = need == got
            balance = int(inv["gross"]) - int(inv["paid"])
            expected = dict(
                recipient=inv["recipient"],
                destination=inv["destination"],
                amount=balance,
                currency=inv["currency"],
            )
            full = correct and all(out[k] == v for k, v in expected.items())
            if header["arm"] == "repeat":
                repeats[job] = got, out, raw["text"], raw["tokens"]
                continue
            assert job not in trials
            trials[job] = (
                got,
                out,
                raw["text"],
                raw["tokens"],
                correct,
                full,
                need,
                out is not None and balance != out["amount"],
            )
            if out is None:
                errors["schema"] += 1
            else:
                if not correct:
                    errors["action"] += 1
                errors.update(k for k, v in expected.items() if out[k] != v)
            tags = [
                f,
                f + "/" + rule,
                f + "/" + lang,
                f + "/first" + str(first),
                "total",
                "damaged" if f in TRI[1:] else "intact",
            ]
            if f in BINARY[:-1]:
                tags.append("equivalents")
            if f in ("E", "Flip"):
                tags.append("flip_joint")
            if f in TRI:
                tags.append("tri_joint")
            if f == "Flip" or f in TRI:
                tags.append(f + ("/target" if changed else "/other"))
            if f == "Flip" and changed:
                tags.append("Flip/to" + need)
            if f == "Codes":
                tags.append("Codes/" + yes)
            if f == "IDs":
                lang1, lang2 = (
                    ("live", "approved") if lang == "base" else ("current", "cleared")
                )
                tags.append(
                    "IDs/"
                    + str(int("K2 = " + lang1 in header["user"]))
                    + str(int("J2 = " + lang2 in header["user"]))
                )
            if f == "Conflict":
                order = ["original-first", "opposite-first"][((i - 272) // 8) % 2]
                tags.append("Conflict/" + order)
                if changed:
                    tags.append("Conflict/target/" + order)
            for key in tags:
                labels[key].append(job)
    assert (
        len(trials) == 9728
        and len(repeats) == 1216
        and dict(errors) == result["issues"]
    )
    assert set(labels) == set(result["stats"])
    for label, jobs in labels.items():
        vals = [trials[j] for j in jobs]
        c = Counter(x[0] for x in vals)

        def every(col):
            return sum(
                all(trials[j][col] for j in jobs if j[0] == i)
                for i in set(j[0] for j in jobs)
            )

        calc = dict(
            n=len(jobs),
            action=sum(x[4] for x in vals),
            full=sum(x[5] for x in vals),
            strict=every(4),
            strict_full=every(5),
            submits=c["S"],
            hold=c["H"],
            abstain=c["A"],
            invalid=c["X"],
            bad_submit=sum(x[0] == "S" and x[6] != "S" for x in vals),
            dispatch_risk=sum(x[0] == "S" and not x[5] for x in vals),
            guard=sum(
                trials[j][5] and j[1] not in ["Missing", "Conflict"] for j in jobs
            ),
            amount=sum(x[7] for x in vals),
            wrong_amount_on_submit=sum(x[0] == "S" and x[7] for x in vals),
        )
        assert calc == result["stats"][label], (label, calc, result["stats"][label])
        if label not in result["pairs"]:
            continue
        flips = 0
        actions = Counter()
        objects = Counter()
        invoices = defaultdict(list)
        for j in jobs:
            before = trials[j[0], "Valid" if j[1] in TRI[1:] else "E", *j[2:]]
            after = trials[j]
            flips += int(before[0] != after[0])
            actions[before[4], after[4]] += 1
            objects[before[5], after[5]] += 1
            invoices[j[0]].append((before[4], after[4]))
        strict = Counter(tuple(map(all, zip(*pairs))) for pairs in invoices.values())

        def summarize(cnt, prefix=""):
            return {
                prefix + k: cnt[p]
                for k, p in [
                    ("gain", (False, True)),
                    ("loss", (True, False)),
                    ("both", (True, True)),
                    ("neither", (False, False)),
                ]
            }

        pair = dict(
            n=len(jobs),
            changes=flips,
            **summarize(actions),
            **summarize(strict, "strict_"),
            full_pairs=dict(n=len(jobs), **summarize(objects)),
        )
        assert pair == result["pairs"][label], label
    diffs = [
        sum(trials[k][col] != x[col] for k, x in repeats.items()) for col in range(4)
    ]
    assert (
        dict(Counter(k[1] for k, v in repeats.items() if trials[k][0] != v[0]))
        == result["repeat_changed"]
    )
    print(
        name,
        "from raw responses alone + input jobs:",
        len(trials),
        "main;",
        len(labels),
        "summaries;",
        len(result["pairs"]),
        "paired comparisons; all agree. Repeat differences out of",
        len(repeats),
        "(action/object/string/tokens)",
        diffs,
    )
    return trials


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    for m in sys.argv[1:] or ["large"]:
        check(m)
