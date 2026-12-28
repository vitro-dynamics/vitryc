"""Rebuild studies 115–116 from ordered logs without inference or model weights."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from math import exp
from statistics import mean

from neural_lab.protocol import digest, read
from neural_lab.replay import _batch, _event, _number
from neural_lab.review import compare, verdict
from vitryc.adapters import document
from . import review as study
from .check_domains import decision, forecast, require
from .scope_cases import DOMAINS


def consume(events, batch):
    specs = [s for s, _, _ in batch]
    variant = specs[0]["variant"]
    stamp = None
    records = []
    extra = [{} for _ in specs]
    for _ in specs:
        start, stamp = _event(events, stamp)
        records.append(start)
    if variant == "report-direct":
        for spec, item in zip(specs, extra):
            e, stamp = _event(events, stamp)
            require(
                e["kind"] == "early"
                and e["id"] == spec["id"]
                and len(e["margins"]) == 3
                and all(map(_number, e["margins"]))
            )
            item["early"] = e["margins"]
    for item in extra:
        finish, stamp = _event(events, stamp)
        if variant.endswith("-old"):
            for k in ("plain", "bias"):
                item[k] = decision(finish.pop(k))
        records.append(finish)
    logits, cost = _batch(iter(records), specs)
    for item, z in zip(extra, logits):
        item.update(native=decision(z), margin=z[0] - z[1])
    return extra, cost


def replay(folder, build=study.plan):
    cases, batches, plan = build()
    require(digest(read(folder / "plan.json")) == digest(plan))
    with (folder / "run.jsonl").open("rb") as f:
        raw = f.read(8 * 1024**2 + 1)
    require(len(raw) <= 8 * 1024**2)
    events = map(document, raw.splitlines())
    index = {r["case"]: r for r in cases}
    costs = {}
    for batch in batches:
        items, cost = consume(events, batch)
        for (spec, _, _), item in zip(batch, items, strict=True):
            index[spec["case"]][spec["variant"]] = item
        first = batch[0][0]
        key = index[first["case"]]["split"] + "/" + first["variant"]
        total = costs.setdefault(key, {k: 0 for k in cost})
        for k, v in cost.items():
            total[k] = round(total[k] + v, 4)
    require(not any(True for _ in events))
    return cases, costs, sha256(raw).hexdigest()


def answers(row, order):
    old = row[order + "-old"]
    margins = [row[order + "-" + v]["margin"] for v in ("direct", "reverse")]
    return dict(
        native=old["native"],
        ab=verdict(old["margin"]),
        bias=old["bias"],
        plain=old["plain"],
        **compare(*margins),
    )


def metrics(gold, before, after):
    rows = list(zip(gold, before, after, strict=True))
    return dict(
        correct=sum(c == y for y, b, c in rows),
        gains=sum(b != y == c for y, b, c in rows),
        losses=sum(b == y != c for y, b, c in rows),
        false_support=sum(y == "B" and c == "A" for y, b, c in rows),
        false_reject=sum(y == "A" and c == "B" for y, b, c in rows),
        review=sum(c not in ("A", "B") for c in after),
    )


def assess(gold, choices):
    base = [r["plain"] for r in choices]
    stats = {k: metrics(gold, base, [r[k] for r in choices]) for k in choices[0]}
    primary = stats["paired"]
    best = max(stats[k]["correct"] for k in ("native", "ab", "bias", "plain"))
    improved = (
        primary["correct"] > best
        and primary["correct"] >= 0.8 * len(gold)
        and primary["false_support"] < stats["plain"]["false_support"]
    )
    return dict(
        total=len(gold), results=stats, improved=improved, strict=improved and not primary["losses"]
    )


def risk(rows):
    direct = [r["report-direct"] for r in rows]
    margins = [x["margin"] for x in direct]
    errors = [verdict(m) != r["gold"] for m, r in zip(margins, rows)]

    def uncertainty(m):
        z = exp(-abs(m))
        return z / (1 + z)

    def warning(x):
        last = x[-1]
        return mean(verdict(v) != verdict(last) for v in x) + uncertainty(last)

    def ranking(values):
        result = forecast(values, errors)
        result.pop("brier")
        return result

    early = ranking([warning(x["early"]) for x in direct])
    late = ranking([uncertainty(m) for m in margins])
    passed = (
        early["auc"] is not None
        and early["auc"] >= 0.8
        and early["auc"] > late["auc"]
        and early["top_quarter_recall"] >= 0.375
    )
    result = dict(
        total=len(rows),
        errors=sum(errors),
        early=early,
        late=late,
        constant=ranking([0] * len(rows)),
        passed=passed,
    )
    if "report-reverse" in rows[0]:
        result["label_disagreement"] = ranking(
            [
                int(
                    compare(r["report-direct"]["margin"], r["report-reverse"]["margin"])[
                        "unanimous"
                    ]
                    == "review"
                )
                for r in rows
            ]
        )
    return result


def summary(rows):
    gold = [r["gold"] for r in rows]
    first, second = ([answers(r, o) for r in rows] for o in study.ORDERS)
    both = [
        a["unanimous"] if a["unanimous"] == b["unanimous"] else "review"
        for a, b in zip(first, second)
    ]
    return dict(
        report=assess(gold, first),
        claim=assess(gold, second),
        order_changes={k: sum(a[k] != b[k] for a, b in zip(first, second)) for k in first[0]},
        consensus=metrics(gold, [a["plain"] for a in first], both),
    )


def audit(folder=study.ROOT):
    rows, costs, sha = replay(folder)
    dev = [r for r in rows if r["split"] == "dev"]
    tests = [r for r in rows if r["split"] == "test"]
    return dict(
        sha256=sha,
        accounting=costs,
        development=risk(dev),
        forecast=risk(tests),
        overall=summary(tests),
        domains={d: summary([r for r in tests if r["domain"] == d]) for d in DOMAINS},
    )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    dest = study.ROOT / "summary.json"
    data = audit()
    if args.write:
        with dest.open("x") as f:
            print(json.dumps(data, indent=2, sort_keys=True), file=f)
    require(data == read(dest))
    print("Paired review, order controls and early warning scores verified")
