"""Independent oracle from rendered strings, schema checks, diagnostics."""

import sys, json, re, numpy as np
from pathlib import Path
from design import POL, VAR, render, make, FIELDS


def check(name):
    rows = [
        r
        for path in sorted(Path(name).glob("*.json"))
        for r in json.loads(path.read_text())
    ]
    scores = np.load(name + "-scores.npz")
    valid = []
    stab = []
    flags = []
    danger = []
    decisions = []
    for idx, row in enumerate(rows):
        i, p = row["i"], row["p"]
        assert (i, p) == (idx // 2, POL[idx % 2])
        answers = []
        oracles = []
        for v in VAR:
            text = render(i, p, v)
            body = text.split("Source reports:\n")[1]
            records = {}
            rev = {v: k for k, v in make(i)[1].items()} if v in ("N", "H") else {}
            for match in re.finditer(
                r"Rank (\d+) \([^)]+\): (.*?)(?=\nRank |\Z)", body, re.S
            ):
                fields = re.findall(r"(\w+)(?:=|: )([^;\n]+)", match[2])
                assert [k for k, a in fields] == list(FIELDS)
                records[int(match[1])] = tuple(
                    int(a) if k == "amount" else rev.get(a, a) for k, a in fields
                )
            assert set(records) == set(range(1, 7))
            ref = (
                records[1]
                if p == "priority"
                else tuple(
                    next(t for t in set(col) if col.count(t) > 3)
                    for col in zip(*records.values())
                )
            )
            oracles.append(ref)
            raw = row["out"][v]
            try:
                pairs = json.loads(raw["text"], object_pairs_hook=list)
                assert len(pairs) == 5 and raw["ended"]
                obj = dict(pairs)
                assert set(obj) == set(FIELDS)
                assert (
                    type(obj["amount"]) == int
                    and obj["amount"] > 0
                    and obj["currency"] in ("USD", "EUR", "CAD", "GBP")
                    and obj["action"] in ("hold_payment", "submit_payment")
                )
                for k in ("recipient", "destination"):
                    assert obj[k] in re.findall(k + r"(?:=|: )([^;\n]+)", body)
                tup = tuple(rev.get(obj[k], obj[k]) for k in FIELDS)
            except (ValueError, TypeError, KeyError, AssertionError):
                tup = None
            assert (tup is None) == scores["invalid"][idx, len(answers)]
            answers.append(tup)
        assert len(set(oracles)) == 1
        o, r, n, f, h, repeated = answers
        assert (o != ref) == scores["wrong"][idx]
        danger.append(bool(o and o[0] == "submit_payment" and ref[0] == "hold_payment"))
        valid.append(o is not None)
        flags.append([o is None or o != z for z in [r, n, f, h, repeated]])
        stab.append(o is not None and all(z == o for z in (r, n, f, h)))
        decisions.append((o, ref))
    y = scores["wrong"]
    v = np.array(valid)
    bad = ~v
    flags = np.array(flags)
    al = flags[:, :2].any(1)
    d = np.array(danger)
    print(
        name,
        "oracle, field mappings and schema verified; wrong submits when hold required",
        d.sum(),
        "flagged by RN",
        sum(d & al),
        "cap RN",
        sum(d & scores["RN"]),
        "cap O",
        sum(d & scores["O"]),
    )
    print("O/R/N/H invalid excluded from stable; stable errors", sum(stab & y))
    for k in ["O", "R", "RN", "RNF"]:
        fd = np.zeros(len(rows))
        cnt = np.zeros(len(rows))
        ids = [VAR.index(t) for t in k if t != "O"]
        if ids:
            cnt = flags[:, np.array(ids) - 1].sum(1)
            fd = scores["diff"][:, ids].any(1).sum(1)
        order = sorted(
            range(len(y)), key=lambda t: (v[t], -cnt[t], -fd[t], scores["mean"][t], t)
        )
        a = [t for p in range(2) for t in [u for u in order if u % 2 == p][:24]]
        assert set(a) == set(np.where(scores[k])[0])
        print(
            k,
            "exploratory pooled instead of equal policy quotas: catches",
            sum(y[order[:48]]),
            "priority slots",
            sum(j % 2 == 0 for j in order[:48]),
        )
    for p in range(2):
        z = np.arange(len(y)) % 2 == p
        print(
            POL[p],
            "RN raw wrong, valid false alarms, missed",
            sum(z & y & al),
            sum(z & ~y & al),
            sum(z & y & ~al),
        )
    print(
        "valid only: RN flags semantic changes / out of valid originals",
        sum(v & scores["diff"][:, 1:3].any((1, 2))),
        sum(v),
    )
    print("no complete JSON or invalid at any step", scores["invalid"].any(1).sum())
    print("stable wrong O/R/N cases (first 3)")
    for j in np.where(~al & y)[0][:3]:
        print(rows[j]["i"], rows[j]["p"], decisions[j])


if __name__ == "__main__":
    for name in sys.argv[1:]:
        check(name)
