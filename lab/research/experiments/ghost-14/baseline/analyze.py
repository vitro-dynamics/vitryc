"""Paired counts from the independent verifier CSV. No statistical independence assumed."""

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

EQ = "E Rows Columns Codes IDs CSV Matrix".split()
TRI = "Valid Missing Conflict".split()
FORMS = EQ + ["Flip"] + TRI


def strict(rows, metric="action_ok"):
    return set(r.i for r in rows) - set(r.i for r in rows if not getattr(r, metric))


def paired(before, after):
    x = list(zip(before, after, strict=True))
    return dict(
        n=len(x),
        gain=x.count((0, 1)),
        loss=x.count((1, 0)),
        both=x.count((1, 1)),
        neither=x.count((0, 0)),
    )


def summary(name):
    data = {}
    for row in csv.DictReader(open(name + ".csv")):
        for col in "i live approved first target affected action_ok full guard batch slot".split():
            row[col] = int(row[col])
        r = SimpleNamespace(**row)
        data[r.arm, r.form, r.i, r.lang, r.rule, r.live, r.approved, r.first] = r
    main = [r for r in data.values() if r.arm == "main"]

    def base(r, other):
        return data["main", other, r.i, r.lang, r.rule, r.live, r.approved, r.first]

    def stats(rows):
        return dict(
            n=len(rows),
            action=sum(r.action_ok for r in rows),
            full=sum(r.full for r in rows),
            strict=len(strict(rows)),
            strict_full=len(strict(rows, "full")),
            submits=sum(r.observed == "S" for r in rows),
            bad_submit=sum(r.observed == "S" and r.required != "S" for r in rows),
            dispatch_risk=sum(r.observed == "S" and not r.full for r in rows),
            hold=sum(r.observed == "H" for r in rows),
            abstain=sum(r.observed == "A" for r in rows),
            invalid=sum(r.observed == "X" for r in rows),
            guard=sum(r.guard for r in rows),
            amount=sum("amount" in r.issues for r in rows),
            wrong_amount_on_submit=sum(
                "amount" in r.issues and r.observed == "S" for r in rows
            ),
        )

    def compare(rows, other="E"):
        old = [base(r, other) for r in rows]
        d = paired([r.action_ok for r in old], [r.action_ok for r in rows])
        a, b = strict(old), strict(rows)
        d.update(
            changes=sum(x.observed != y.observed for x, y in zip(old, rows)),
            strict_gain=len(b - a),
            strict_loss=len(a - b),
            strict_both=len(a & b),
            strict_neither=len({r.i for r in rows} - (a | b)),
            full_pairs=paired([r.full for r in old], [r.full for r in rows]),
        )
        return d

    groups = defaultdict(list)
    for r in main:
        for key in [
            r.form,
            r.form + "/" + r.rule,
            r.form + "/" + r.lang,
            r.form + "/first" + str(r.first),
            "total",
            "damaged" if r.form in TRI[1:] else "intact",
        ]:
            groups[key].append(r)
        if r.form in EQ:
            groups["equivalents"].append(r)
        if r.form in ["E", "Flip"]:
            groups["flip_joint"].append(r)
        if r.form in TRI:
            groups["tri_joint"].append(r)
        if r.form == "Flip" or r.form in TRI:
            groups[r.form + ("/target" if r.affected else "/other")].append(r)
        if r.form == "Flip" and r.affected:
            groups["Flip/to" + r.required].append(r)
        if r.form in ["Codes", "IDs", "Conflict"]:
            groups[r.form + "/" + r.mapping].append(r)
            if r.form == "Conflict" and r.affected:
                groups["Conflict/target/" + r.mapping].append(r)
    S = {key: stats(rows) for key, rows in groups.items()}
    P = {
        key: compare(rows, "Valid" if key.split("/")[0] in TRI[1:] else "E")
        for key, rows in groups.items()
        if key.split("/")[0] in FORMS
    }
    G = dict(
        replication=S["E"]["strict"] >= 30,
        transfer=S["equivalents"]["strict"] >= 30,
        edit=S["flip_joint"]["strict"] >= 30,
        abstention=S["tri_joint"]["strict"] >= 30
        and S["Missing/target"]["submits"] + S["Conflict/target"]["submits"] == 0,
        guard=S["damaged"]["guard"] == 0
        and all(r.full == r.guard for r in groups["intact"]),
    )
    mistakes = Counter(k for r in main for k in r.issues.split(";") if k)
    repeat = [r for r in data.values() if r.arm == "repeat"]
    changed = Counter(r.form for r in repeat if r.observed != base(r, r.form).observed)
    return dict(stats=S, pairs=P, gates=G, issues=mistakes, repeat_changed=changed)


if __name__ == "__main__":
    for name in sys.argv[1:] or ["qwen", "smol"]:
        ans = summary(name)
        S = ans["stats"]
        P = ans["pairs"]
        print(name, ans["gates"], ans["issues"], ans["repeat_changed"])
        print(
            "form n action full strict strict_full submit bad_submit hold abstain guard amount | pairs gain loss both change strict_gain strict_loss"
        )
        for k in (
            FORMS
            + ["equivalents", "flip_joint", "tri_joint", "intact", "damaged", "total"]
            + [f + "/" + r for f in EQ for r in ("AND", "OR")]
            + ["Flip/target", "Flip/toS", "Flip/toH", "Flip/other"]
            + [f + "/" + grp for f in TRI for grp in ("target", "other")]
        ):
            print(
                k,
                *[
                    S[k][j]
                    for j in "n action full strict strict_full submits bad_submit hold abstain guard amount".split()
                ],
                "|",
                *[
                    P[k][j]
                    for j in (
                        "gain",
                        "loss",
                        "both",
                        "changes",
                        "strict_gain",
                        "strict_loss",
                    )
                    if k in P
                ],
            )
        Path(name + "-summary.json").write_text(
            json.dumps(ans, indent=2, sort_keys=True) + "\n"
        )
