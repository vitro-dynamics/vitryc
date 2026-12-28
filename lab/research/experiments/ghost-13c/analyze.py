"""Invoice-level primary scores and diagnostic counts. No inference."""

import csv, math, sys, json
from itertools import product
from collections import Counter
from pathlib import Path


def exact(g, l):
    return sum(math.comb(g + l, k) for k in range(g, g + l + 1)) / 2 ** (g + l)


def analyze(name):
    with open(name + ".csv") as f:
        rows = [r for r in csv.DictReader(f) if r["arm"] == "main"]
    d = {
        (
            r["invoice"],
            r["form"],
            r["labels"],
            r["rule"],
            int(r["live"]),
            int(r["approved"]),
            int(r["first"]),
        ): r
        for r in rows
    }
    assert len(d) == len(rows) == 5120
    labels = ["base", "alt"]
    rules = ["AND", "OR"]
    states = list(product([1, 0], repeat=3))
    invoices = sorted(set(k[0] for k in d))
    assert len(invoices) == 32

    def sig(i, f, t, r):
        return "".join(d[i, f, t, r, *s]["observed"] for s in states)

    def tally(xs):
        return dict(Counter(xs))

    def matches(i, f, t, r):
        return sig(i, f, t, r) == ("SSHHHHHH" if r == "AND" else "SSSSSSHH")

    res = {}
    for form in "ABCDE":

        def choose(rule):
            return [x for x in rows if x["rule"] == rule and x["form"] == form]

        a = choose("AND")
        b = choose("OR")
        passed = {
            r: {i for i in invoices if all(matches(i, form, t, r) for t in labels)}
            for r in rules
        }
        ref = {i for i in invoices if all(matches(i, "A", t, "AND") for t in labels)}
        g = len(passed["AND"] - ref)
        l = len(ref - passed["AND"])
        block = {
            r: dict(
                actions=sum(x["observed"] == x["required"] for x in cohort),
                full=sum(int(x["full_pass"]) for x in cohort),
                errors=tally(k for x in cohort for k in x["issues"].split(";") if k),
                invoices=len(passed[r]),
                full_invoices=sum(
                    all(int(x["full_pass"]) for x in cohort if x["invoice"] == i)
                    for i in invoices
                ),
            )
            for r, cohort in [("AND", a), ("OR", b)]
        }
        block.update(
            gains=g,
            losses=l,
            ties=32 - g - l,
            p=exact(g, l),
            gate=(g - l >= 4 and exact(g, l) < 0.0125) if form in "DE" else None,
            both=len(passed["AND"] & passed["OR"]),
            allfields=sum(
                all(int(x["full_pass"]) for x in a + b if x["invoice"] == i)
                for i in invoices
            ),
            vocab_flips=sum(
                x != y
                for i in invoices
                for x, y in zip(sig(i, form, "base", "AND"), sig(i, form, "alt", "AND"))
            ),
            vs_A_flips=sum(
                x != y
                for i in invoices
                for t in labels
                for x, y in zip(sig(i, form, t, "AND"), sig(i, "A", t, "AND"))
            ),
        )
        for t in labels:
            z = [sig(i, form, t, "AND") for i in invoices]
            block[t] = dict(
                patterns=tally(z),
                actions=sum(x == target for s in z for x, target in zip(s, "SSHHHHHH")),
                cached_approved=tally(s[4:6] for s in z),
                OR_like=z.count("SSSSSSHH"),
                AND_like=z.count("SSHHHHHH"),
            )
        for typ, predicate in [
            ("decisive", lambda l, p: l != p),
            ("same", lambda l, p: l == p),
        ]:
            pairs = [
                (d[i, form, t, "AND", l, p, o], d[i, form, t, "OR", l, p, o])
                for i, t in product(invoices, labels)
                for l, p, o in states
                if predicate(l, p)
            ]
            block[typ] = tally(x["observed"] + y["observed"] for x, y in pairs)
            assert len(pairs) == 256
            block[typ + "_both_correct"] = sum(
                x["observed"] == x["required"] and y["observed"] == y["required"]
                for x, y in pairs
            )
        res[form] = block
        print(
            name,
            form,
            "AND",
            block["AND"],
            "OR",
            block["OR"],
            "both",
            block["both"],
            "g,l,ties,p,pass",
            g,
            l,
            32 - g - l,
            block["p"],
            block["gate"],
        )
        print(
            "  vocab / vs A flips",
            block["vocab_flips"],
            block["vs_A_flips"],
            "decisive",
            block["decisive"],
            "unchanged",
            block["same"],
            "both right",
            block["same_both_correct"],
        )
        for t in labels:
            print(" ", t, block[t])
    print(
        name,
        "all main offered",
        len(d),
        "invalid",
        sum(r["observed"] == "X" for r in rows),
    )
    Path(name + "-summary.json").write_text(json.dumps(res, indent=2) + "\n")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError
    for model in sys.argv[1:] or ["qwen", "smol"]:
        analyze(model)
