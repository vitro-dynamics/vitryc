"""120: failures of agreement are first-class outcomes; withholds aren't wins."""

from argparse import ArgumentParser
import json
from collections import Counter

from neural_lab.protocol import read
from neural_lab.review import verdict
from . import hard
from .check_domains import require
from .check_review import metrics, replay


def score(rows):
    gold = [r["gold"] for r in rows]
    base = [r["report"] for r in rows]
    return dict(
        total=len(rows),
        **{k: metrics(gold, base, [r[k] for r in rows]) for k in ("report", "claim", "selective")},
    )


def audit():
    models, cost, sha = replay(hard.ROOT, hard.plan)
    meta = read(hard.ROOT / "plan.json")
    index = {r["case"]: r for r in models}
    rows = []
    for key, gold in meta["labels"].items():
        path = meta["routes"][key]
        if path == "model":
            report, claim = [
                verdict(index[key][o + "-direct"]["margin"]) for o in hard.review.ORDERS
            ]
        else:
            report = claim = path
        rows.append(
            dict(
                case=key,
                gold=gold,
                report=report,
                claim=claim,
                selective=report if report == claim else "review",
            )
        )
    overall = score(rows)
    m = overall["selective"]
    decided = len(rows) - m["review"]
    return dict(
        accounting=cost,
        sha256=sha,
        routing=dict(Counter(meta["routes"].values())),
        overall=overall,
        model_only=score([r for r in rows if r["case"] in index]),
        domains={
            d: score([r for r in rows if r["case"].startswith(d + "/")]) for d in hard.DOMAINS
        },
        joint_errors=[r for r in rows if r["selective"] not in ("review", r["gold"])],
        coverage=decided / len(rows),
        with_unsupported=decided / (len(rows) + 5),
        passed=decided >= 0.85 * len(rows) and m["correct"] == decided,
    )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    dest = hard.ROOT / "summary.json"
    data = audit()
    if args.write:
        with dest.open("x") as f:
            print(json.dumps(data, indent=2, sort_keys=True), file=f)
    require(read(dest) == data)
    print("Hard cases and agreement errors reproduced")
