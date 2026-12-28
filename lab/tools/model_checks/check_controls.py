"""Replay the 109 reminder control and 110 missing-phrase stress test."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from statistics import mean
import re

from neural_lab.protocol import digest, read
from neural_lab.evidence import check_binding
from vitryc.adapters import document
from . import binding as b, transfer_words as w
from .check_domains import consume, require, scores, split_log, warnings
from .contrasts import batches


def reminder():
    raw = (w.ROOT / "words.jsonl").read_bytes()
    panels = list(w.panels())
    plan = [(idx + "/" + key, rows) for idx, rows in panels for key in w.MASKS]
    results, cost = batches(raw, plan)
    valid = []
    records = []
    for idx, rows in panels:
        scores_ = {name: results[idx + "/" + name] for name in w.MASKS}
        try:
            w.g.check_endpoints(scores_)
        except ValueError:
            ok = False
        else:
            ok = True
        valid.append(ok)
        half = len(rows) // 2
        for i, row in enumerate(rows[:half]):
            choices = {
                k: [v[i], v[i + half]]
                for k, v in ((name, w.g.decisions(z)) for name, z in scores_.items())
            }
            native = choices["native"]
            switched = native[0] != native[1]
            both = (
                ok
                and switched
                and all(
                    choices[k] == native[::-1] and choices["except-" + k] == native for k in w.SITES
                )
            )
            manufactured = ok and not switched and any(choices[k] != native for k in w.SITES)
            records.append(
                dict(
                    id=row["id"],
                    gold=row["label"],
                    decisions=choices,
                    valid=ok,
                    switched=switched,
                    qualifies=both,
                    manufactured=manufactured,
                    correct=native.count(row["label"]),
                )
            )
    return dict(
        valid_batches=valid,
        records=records,
        native_correct=sum(r["correct"] for r in records),
        switched=sum(r["switched"] for r in records),
        qualifying_domains=sorted({r["id"].split("/")[0] for r in records if r["qualifies"]}),
        manufactured=sum(r["manufactured"] for r in records),
        accounting=cost,
        sha256=sha256(raw).hexdigest(),
    )


def ticket_rule(row):
    a, c = re.search(r"Use only ticket (\d+)\..*\nTicket (\d+): ", row["text"]).groups()
    if a != c or "Evidence unavailable." in row["text"]:
        return "C"
    return "A" if row["logits"][0] > row["logits"][1] else "B"


def guarded(r):
    state = check_binding(r["expected_id"], r["evidence_id"], available=r["available"])
    return r["trained"] if state == "matched" else "C"


def ticket(key):
    folder = b.ROOT / key
    rows = b.roster()
    require(
        read(folder / "plan.json")
        == dict(ids=[r["id"] for r in rows], spec_sha256=digest([b.d.spec(key, r) for r in rows]))
    )
    raw = (folder / "run.jsonl").read_bytes()
    events = map(document, raw.splitlines())
    costs = [
        consume(events, key, rows[i : i + b.d.BATCH], True, changes=0)
        for i in range(0, len(rows), b.d.BATCH)
    ]
    require(not any(True for _ in events))
    fits = split_log(key)[1]
    by_kind = {}
    for kind in ("visible", "explicit", "other"):
        items = [r for r in rows if r["kind"] == kind]
        s = scores(items)
        by_kind[kind] = dict(
            **s,
            mean_risk=mean(r["risk"] for r in items),
            ticket_guard=sum(ticket_rule(r) == r["gold"] for r in items),
            guarded_adapter=sum(guarded(r) == r["gold"] for r in items),
        )
    prediction = warnings([r for r in rows if r["kind"] != "explicit"], fits)
    c1, c2 = [by_kind[k]["trained"] / 48 for k in ("explicit", "other")]
    auc = prediction["early"]["auc"]
    return dict(
        cases=by_kind,
        prediction=prediction,
        prediction_transfer=auc is not None
        and auc >= 0.8
        and auc > prediction["confidence"]["auc"],
        robust=min(c1, c2) >= 0.9 and c1 - c2 <= 0.05 and not by_kind["visible"]["losses"],
        accounting={k: round(sum(c[k] for c in costs), 4) for k in costs[0]},
        sha256=sha256(raw).hexdigest(),
    )


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    for folder, data in [(w.ROOT, reminder()), (b.ROOT, {k: ticket(k) for k in b.KEYS})]:
        path = folder / "summary.json"
        if args.write:
            with path.open("x") as f:
                print(json.dumps(data, indent=2, sort_keys=True), file=f)
        require(read(path) == data)
        print(folder.name, "verified")
