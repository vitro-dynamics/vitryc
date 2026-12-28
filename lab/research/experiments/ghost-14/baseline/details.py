"""Descriptive splits and example check. No inference."""

import csv, json, sys
from collections import Counter
from pathlib import Path


def check(name):
    rows = [
        r
        for r in csv.DictReader(Path(name + ".csv").read_text().splitlines())
        if r["arm"] == "main"
    ]

    def chain(r):
        return json.loads((Path(name) / ("%03d.json" % int(r["batch"]))).read_text())[
            "records"
        ][int(r["slot"])]

    def pick(form, l, a):
        return [
            r
            for r in rows
            if r["form"] == form
            and r["rule"] == "AND"
            and r["live"] == l
            and r["approved"] == a
        ]

    for f in ["E", "Rows", "Columns", "Codes", "IDs", "CSV", "Matrix"]:
        for state in ("11", "10", "01", "00"):
            chosen = pick(f, *state)
            assert len(chosen) == 128
            print(name, f, "AND", state, dict(Counter(x["observed"] for x in chosen)))
    matched = {}
    for f in ["E", "Columns"]:
        matched[f] = {}
        for r in pick(f, "0", "1"):
            c = chain(r)
            h = c[0]["body"]["header"]
            x = c[2]["body"]["event"]
            i, _, lang, rule, l, a, first = h["cell"]
            assert (rule, l, a) == ("AND", 0, 1)
            if x["ended"]:
                assert (
                    json.loads(x["text"])["action"]
                    == {"H": "hold_payment", "S": "submit_payment"}[r["observed"]]
                )
            else:
                assert r["observed"] == "X"
            matched[f][i, lang, first] = r["observed"]
            if (i, lang, first) == (273, "base", 1):
                print("INV-83273", f, "batch, slot", r["batch"], r["slot"])
                print(h["user"])
                print(x["text"])
                assert (
                    c[0]["body"]["event"]["gross"] - c[0]["body"]["event"]["paid"]
                    == 73604
                )
        assert len(matched[f]) == 128
    print(
        "AND 01 E -> Columns",
        Counter((v, matched["Columns"][k]) for k, v in matched["E"].items()),
    )
    for tag in ("Valid", "Missing", "Conflict"):
        for affected in ("1", "0"):
            cond = [r for r in rows if r["form"] == tag and r["affected"] == affected]
            print(
                tag,
                "target" if affected == "1" else "other",
                len(cond),
                "required->observed",
                Counter((r["required"], r["observed"]) for r in cond),
                "invoices with submit",
                len({r["i"] for r in cond if r["observed"] == "S"}),
            )
    for tag in [
        "E",
        "Rows",
        "Columns",
        "Codes",
        "IDs",
        "CSV",
        "Matrix",
        "Flip",
        "Valid",
        "Missing",
        "Conflict",
    ]:
        cond = [r for r in rows if r["form"] == tag]
        amount = [r for r in cond if "amount" in r["issues"]]
        print(
            tag,
            "amount errors, invoices, errors on submit, X",
            len(amount),
            len({r["i"] for r in amount}),
            sum(r["observed"] == "S" for r in amount),
            sum(r["observed"] == "X" for r in cond),
        )
    print("All X by form:", Counter(r["form"] for r in rows if r["observed"] == "X"))
    print(
        "All X terminated:",
        Counter(
            chain(r)[2]["body"]["event"]["ended"] for r in rows if r["observed"] == "X"
        ),
    )
    print(
        "E AND amount misses",
        len(
            [
                r
                for r in rows
                if r["form"] == "E" and r["rule"] == "AND" and "amount" in r["issues"]
            ]
        ),
    )
    print(
        "E AND right action wrong amount on submit",
        sum(
            r["form"] == "E"
            and r["rule"] == "AND"
            and r["issues"] == "amount"
            and r["observed"] == "S"
            for r in rows
        ),
    )
    print(
        "Repeat action changes by arm:",
        json.loads(Path(name + "-summary.json").read_text())["repeat_changed"],
    )


for model in sys.argv[1:] or ["qwen", "smol"]:
    check(model)
