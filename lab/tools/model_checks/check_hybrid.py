"""118–119. Keep full comparisons, specialist decisions and withheld cases separate."""

from argparse import ArgumentParser
import json

from neural_lab.protocol import read
from neural_lab.review import compare
from . import hybrid as h
from .check_review import replay, metrics, risk, require


def decisions(r):
    predictions = {}
    for order in h.review.ORDERS:
        margins = [r[order + "-" + v]["margin"] for v in ("direct", "reverse")]
        pred = compare(*margins)
        predictions[order] = dict(
            single=pred["single"], paired=pred["paired"], hybrid=r["specialist"] or pred["paired"]
        )
    a, b = (predictions[o]["single"] for o in h.review.ORDERS)
    predictions["canonical"] = r["specialist"] or a
    predictions["selective"] = r["specialist"] or (a if a == b else "review")
    return predictions


def scores(rows):
    gold = [r["gold"] for r in rows]
    outputs = [r["outputs"] for r in rows]
    result = {}
    for order in h.review.ORDERS:
        base = [r[order]["paired"] for r in outputs]
        result[order] = {
            k: metrics(gold, base, [r[order][k] for r in outputs])
            for k in ("single", "paired", "hybrid")
        }
    base = [r["report"]["single"] for r in outputs]
    for mode in ("canonical", "selective", "budget"):
        result[mode] = metrics(gold, base, [r[mode] for r in outputs])
    return dict(total=len(rows), **result)


def triage(rows):
    pool = [r for r in rows if r["specialist"] is None]
    require(len(pool) == 56)
    ranked = sorted(pool, key=lambda r: (abs(r["report-direct"]["margin"]), r["case"]))
    flagged = ranked[: len(pool) // 4]
    for r in rows:
        r["outputs"]["budget"] = r["outputs"]["canonical"]
    for r in flagged:
        r["outputs"]["budget"] = "review"

    def errors(cases):
        return sum(r["outputs"]["canonical"] != r["gold"] for r in cases)

    lift = 4 * errors(flagged) / errors(pool) if errors(pool) else None
    return dict(
        model_items=len(pool),
        errors=errors(pool),
        flagged=len(flagged),
        caught=errors(flagged),
        lift=lift,
    )


def passed(all_results, alternate, order):
    t = all_results[order]
    main = t["hybrid"]
    return (
        main["correct"] >= 0.90 * all_results["total"]
        and main["correct"] > max(t["single"]["correct"], t["paired"]["correct"])
        and main["false_support"] < t["paired"]["false_support"]
        and not main["losses"]
        and alternate[order]["hybrid"]["correct"] >= 0.85 * alternate["total"]
    )


def audit():
    rows, costs, sha = replay(h.ROOT, h.plan)
    for row in rows:
        row["outputs"] = decisions(row)
    budget = triage(rows)
    total = scores(rows)
    grammar = {
        name: scores([r for r in rows if r["grammar"] == name])
        for name in ("original", "alternate")
    }
    selective = total["selective"]
    budget["passed"] = (
        budget["lift"] is not None and budget["lift"] >= 2 and not total["budget"]["false_support"]
    )
    return dict(
        sha256=sha,
        accounting=costs,
        overall=total,
        grammar=grammar,
        domains={d: scores([r for r in rows if r["domain"] == d]) for d in h.DOMAINS},
        specialist=scores([r for r in rows if r["specialist"] is not None]),
        forecast=risk(rows),
        budget=budget,
        selective_pass=selective["review"] <= 0.15 * len(rows) and not selective["false_support"],
        passes={o: passed(total, grammar["alternate"], o) for o in h.review.ORDERS},
    )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    dest = h.ROOT / "summary.json"
    data = audit()
    if args.write:
        with dest.open("x") as f:
            print(json.dumps(data, indent=2, sort_keys=True), file=f)
    require(read(dest) == data)
    print("Specialists, paired comparisons, warnings and review queue verified")
