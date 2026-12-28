from design import FIELDS, VAR, POL, truth, parse, make, render
import numpy as np, json, sys
from pathlib import Path
from collections import Counter


def evaluate(name):
    rows = [r for f in sorted(Path(name).glob("*.json")) for r in json.load(f.open())]
    assert [(r["i"], r["p"]) for r in rows] == [(i, p) for i in range(120) for p in POL]
    n = len(rows)
    parsed = []
    good = []
    scores = []
    weakest = []
    gold = []
    for r in rows:
        i, p = r["i"], r["p"]
        t = truth(i, p)
        gold.append(tuple(t[k] for k in FIELDS))
        parsed.append([parse(i, v, r["out"][v]) for v in VAR])
        lp = r["out"]["O"]["lp"]
        scores.append(np.mean(lp) if lp else -1e12)
        weakest.append(min(lp, default=-1e12))
    invalid = np.array([[z[0] is None for z in a] for a in parsed])
    vals = [[z[0] for z in a] for a in parsed]
    wrong = np.array([a[0] != t for a, t in zip(vals, gold)])
    bad = invalid[:, 0]
    valid = ~bad
    diff = np.array(
        [
            [
                [
                    v is not None and a[0] is not None and v[j] != a[0][j]
                    for j in range(5)
                ]
                for v in a
            ]
            for a in vals
        ]
    )
    unstable = diff.any(2) | invalid
    changes = diff.any(2)
    field_error = np.array(
        [
            [a[0] is not None and a[0][j] != t[j] for j in range(5)]
            for a, t in zip(vals, gold)
        ]
    )
    print(
        name,
        n,
        "errors",
        sum(wrong),
        "invalid",
        bad.sum(),
        "wrong valid",
        sum(wrong & valid),
        "invalid each",
        invalid.sum(0),
    )
    print(
        "error rank/vote",
        wrong.reshape(-1, 2).sum(0),
        "invalid rank/vote",
        bad.reshape(-1, 2).sum(0),
    )
    print("invalid reasons O", Counter(r[0][1] for r in parsed))
    print(
        "field errors only valid",
        FIELDS,
        field_error.sum(0),
        "changes by probe",
        diff.sum(0),
    )
    print("per policy valid field errors", field_error.reshape(120, 2, 5).sum(0))
    for j in range(6):
        print(
            VAR[j],
            "input/out mean",
            np.round(
                np.mean(
                    [
                        (r["out"][VAR[j]]["tokens"], len(r["out"][VAR[j]]["ids"]))
                        for r in rows
                    ],
                    axis=0,
                ),
                2,
            ),
            "valid changed",
            changes[:, j].sum(),
        )
    print(
        "O invalid hold, plus any-change: reviewed, TP, FP, wrong retained, valid semantic TP, valid semantic TP w/o malformed probe"
    )
    variants = ["", "R", "N", "F", "RN", "RF", "NF", "RNF", "H", "repeat"]
    picks = {}

    def rank(score, u, fd):
        keep = np.zeros(n, bool)
        for k in range(2):
            x = np.arange(k, n, 2)
            order = np.lexsort(
                (x, np.asarray(score)[x], -fd[x], -u[x], -bad[x].astype(int))
            )
            keep[x[order[:24]]] = True
        return keep

    for lab in variants:
        sel = [VAR.index(k) for k in ([lab] if lab == "repeat" else lab)]
        u = unstable[:, sel].sum(1)
        fd = diff[:, sel].any(1).sum(1)
        alarm = bad | (u > 0)
        print(
            lab or "schema",
            alarm.sum(),
            sum(alarm & wrong),
            sum(alarm & ~wrong),
            sum(~alarm & wrong),
            sum(valid & alarm & wrong),
            sum(valid & (fd > 0) & wrong),
        )
        picks[lab or "O"] = rank(scores, u, fd)
        if lab in ["RN", "RNF"]:
            print(
                "  valid wrong heldout correct among stable",
                sum(
                    not al and a[0] != t and a[4] == t
                    for al, a, t in zip(alarm, vals, gold)
                ),
            )
    picks["weak"] = rank(weakest, np.zeros(n), np.zeros(n))
    draws = np.random.default_rng(29170).integers(0, 120, (20000, 120))

    def bs(v):
        x = v.reshape(-1, 2).sum(1)
        return x[draws].sum(1)

    den = bs(wrong)
    print(
        "cap: method, TP,FP, TP per policy, recall% gain vs O + 95%, unique gains/losses"
    )
    for lab, k in picks.items():
        t = k & wrong
        b = picks["O"] & wrong
        ci = np.percentile(100 * bs(t.astype(int) - b) / den, [2.5, 97.5])
        print(
            lab,
            sum(t),
            sum(k & ~wrong),
            t.reshape(-1, 2).sum(0),
            round(100 * (sum(t) - sum(b)) / sum(wrong), 2),
            np.round(ci, 3),
            sum(t & ~b),
            sum(b & ~t),
        )
    print("stable errors all O RNFH", sum(wrong & valid & ~unstable[:, 1:5].any(1)))
    print(
        "identical raw O R/N/F/rep",
        [sum(r["out"]["O"]["text"] == r["out"][j]["text"] for r in rows) for j in VAR],
    )
    print(
        "same semantic O rep including both invalid", sum(a[0] == a[-1] for a in vals)
    )
    for label, mask in [
        ("stablewrong", valid & wrong & ~unstable[:, 1:5].any(1)),
        ("unstablecorrect", valid & ~wrong & unstable[:, 1:3].any(1)),
        ("detected", valid & wrong & changes[:, 1:3].any(1)),
    ]:
        ids = np.where(mask)[0]
        if ids.size:
            j = ids[0]
            print(label, rows[j]["i"], rows[j]["p"], "gold", gold[j], vals[j][:3])
    np.savez(
        name + "-scores.npz",
        wrong=wrong,
        invalid=invalid,
        diff=diff,
        fields=field_error,
        mean=scores,
        **picks,
    )


if __name__ == "__main__":
    for n in sys.argv[1:]:
        evaluate(n)
