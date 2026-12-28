"""Descriptive per-invoice failure counts and illustrative exceptions. No new trials."""

import json, csv
from pathlib import Path
from collections import Counter

for model in ("qwen", "smol"):
    prompts = Counter()
    for f in Path(model).glob("*.json"):
        for tr in json.loads(f.read_bytes())["records"]:
            head = tr[0]["body"]["header"]
            i, form, lang, rule, *_ = head["cell"]
            if head["arm"] == "main" and rule == "AND":
                prompts[form] += tr[2]["body"]["event"]["input_tokens"]
    with open(model + ".csv") as fp:
        records = list(csv.DictReader(fp))
    main = {
        tuple(
            row[k]
            for k in ("invoice", "form", "labels", "rule", "live", "approved", "first")
        ): row
        for row in records
        if row["arm"] == "main"
    }
    changed = Counter()
    for row in records:
        if row["arm"] == "main":
            continue
        orig = main[
            tuple(
                row[k]
                for k in (
                    "invoice",
                    "form",
                    "labels",
                    "rule",
                    "live",
                    "approved",
                    "first",
                )
            )
        ]
        if row["observed"] != orig["observed"]:
            changed[row["form"], row["rule"]] += 1
    print(model, "repeated action changes by form/rule:", dict(changed))
    for form in "ABCDE":
        a = [
            row for row in main.values() if row["form"] == form and row["rule"] == "AND"
        ]
        print(
            model,
            form,
            "input tokens average",
            round(prompts[form] / 512, 2),
            "invoices with an AND amount error",
            len({row["invoice"] for row in a if "amount" in row["issues"]}),
        )
        for lang in ("base", "alt"):
            z = Counter()
            for live, approved in [(1, 1), (1, 0), (0, 1), (0, 0)]:
                for first in (1, 0):
                    v = [
                        row
                        for row in a
                        if row["labels"] == lang
                        and (int(row["live"]), int(row["approved"]), int(row["first"]))
                        == (live, approved, first)
                    ]
                    assert len(v) == 32
                    z[live, approved, first] = sum(r["observed"] == "S" for r in v)
            print(lang, "submits by state /32:", list(z.values()))
    table = [row for row in main.values() if row["form"] == "E"]
    print(
        model,
        "table AND and OR complete invoices",
        32 - len({r["invoice"] for r in table if not int(r["full_pass"])}),
    )
    for p in ("AND", "OR"):
        errors = [r for r in table if r["rule"] == p and r["required"] != r["observed"]]
        print(
            model,
            "table",
            p,
            "action errors by state",
            dict(
                Counter(
                    (r["labels"], r["live"], r["approved"], r["first"]) for r in errors
                )
            ),
        )
        print("IDs first 5:", [r["invoice"] for r in errors[:5]])
