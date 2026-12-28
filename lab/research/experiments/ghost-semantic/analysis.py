import json
from pathlib import Path
import numpy as np
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from collect import cases, truth, POL, next_index
from score import A, lin


def logits(a):
    return np.asarray(a) @ np.array([1.0, -1.0])


def get(name):
    rs = [
        r for f in sorted(Path(name).glob("*.json")) for r in json.loads(f.read_text())
    ]
    assert [r["i"] for r in rs] == list(range(240))
    out = []
    for r in rs:
        rr, _ = cases(r["i"])
        for p in POL:
            u = r["policies"][p]
            t = u["table"]
            s = list(map(int, t))
            assert s[:22] == A and len(t) == 25
            for n in range(22, 25):
                assert next_index(dict(list(t.items())[:n])) == s[n]
            y = logits(list(t.values()))
            answer = int(y[0] <= 0)
            z = 1 if answer == 0 else -1
            wrong = answer != truth(rr, p)
            pr = u["probes"]
            names = ["orig", "swap", "reverse", "combined", "a", "as", "b", "bs"]
            raw = logits([pr[key] for key in names])
            swapped = np.array([False, True, False, True, False, True, False, True])
            flip = ((raw <= 0) ^ swapped) != answer
            support = z * raw * np.where(swapped, -1, 1)
            pred = lin(s, y)
            scale = np.std(y) or 1.0
            audit = [
                np.mean((y[1:] <= 0) == answer),
                z * pred[0],
                np.mean((pred[s[1:]] <= 0) == answer),
                abs(y[0]) / scale,
                z * np.mean(y),
            ]
            out.append((wrong, abs(y[0]), answer, flip, support, audit, raw, y[0]))
    return [np.asarray(a) for a in zip(*out)]


def flags(scores, n=6):
    q = np.zeros(480, bool)
    for j in (0, 1):
        for k in range(8):
            block = np.arange(j + 60 * k, 60 * (k + 1), 2)
            q[block[np.argsort(-scores[block], kind="stable")[:n]]] = True
    return q


def calibrate(x, y):
    est = np.zeros(480)
    for j in (0, 1):
        for k in range(8):
            idx = np.arange(j, 480, 2)
            test = idx[k * 30 : k * 30 + 30]
            train = np.setdiff1d(idx, test)
            m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
            est[test] = m.fit(x[train], y[train]).predict_proba(x[test])[:, 1]
    return est


def setup(data):
    y, margin, a, flip, support, audit, raw, _ = data
    x = np.column_stack([margin, a])
    scores = {"confidence": -margin}
    for use in [False, True]:
        for suffix, inds in [
            ("", []),
            ("S", [1]),
            ("R", [2]),
            ("SR", [1, 2]),
            ("C", [3]),
        ]:
            label = ("audit" if use else "direct") + suffix
            xx = np.column_stack(
                [x, *([audit] if use else []), flip[:, inds], support[:, inds]]
            )
            scores[label] = calibrate(xx, y)
    for lab, inds in [("minS", [1]), ("minR", [2]), ("minSR", [1, 2])]:
        scores[lab] = -np.minimum(margin, support[:, inds].min(1))
    return scores


rng = np.random.default_rng(292144)
draw = np.hstack([rng.choice(np.arange(k, 240, 6), (20000, 40)) for k in range(6)])


def interval(a, b, y):
    v = ((a & y).astype(int) - (b & y).astype(int)).reshape(240, 2).sum(1)
    den = y.reshape(240, 2).sum(1)
    return np.round(
        np.percentile(v[draw].sum(1) * 100 / den[draw].sum(1), [2.5, 97.5]), 2
    )


def report(name):
    data = get(name)
    y, margin, a, f, support, audit, raw, original = data
    sens = y & f[:, 4:].any(1)
    print(
        name,
        "wrong / valid",
        sum(y),
        sum(~y),
        "wrong priority/vote",
        sum(y[::2]),
        sum(y[1::2]),
        "sensitive wrong",
        sum(sens),
        "fully-stable wrong",
        sum(y & ~f[:, 1:].any(1)),
    )
    print("zero original / probe logits margins", sum(original == 0), np.sum(raw == 0))
    print(
        "raw: name flags TP FP recall% FPR% precision% remaining errors/retained error% sensitive TP confidence TP at equal n per policy"
    )
    rawflags = dict(
        repeat=f[:, 0],
        S=f[:, 1],
        R=f[:, 2],
        either=f[:, 1] | f[:, 2],
        both=f[:, 1] & f[:, 2],
        combined=f[:, 3],
    )
    for lab, v in rawflags.items():
        tp = sum(v & y)
        fp = sum(v & ~y)
        cnt = 0
        for j in [0, 1]:
            idx = np.arange(j, 480, 2)
            cnt += y[idx[np.argsort(margin[idx], kind="stable")[: sum(v[idx])]]].sum()
        print(
            lab,
            sum(v),
            tp,
            fp,
            round(100 * tp / sum(y), 2),
            round(100 * fp / sum(~y), 2),
            round(100 * tp / sum(v), 2) if sum(v) else "-",
            sum(~v & y),
            round(100 * sum(~v & y) / sum(~v), 2),
            sum(v & sens),
            cnt,
        )
    for j in (1, 2):
        print("first probe", j, "cost OR early stop", 2 - f[:, j].mean())
    print("wrong/sensitive/flags S/flags OR/TP S/TP OR by domain set")
    for ids in (
        np.repeat(np.arange(240) % 6 < 3, 2),
        np.repeat(np.arange(240) % 6 >= 3, 2),
    ):
        print(
            [
                int(sum(ids & v))
                for v in (
                    y,
                    sens,
                    f[:, 1],
                    rawflags["either"],
                    y & f[:, 1],
                    y & rawflags["either"],
                )
            ]
        )
    scores = setup(data)
    selected = {k: flags(v) for k, v in scores.items()}
    print(
        "review=96; name TP,FP,recall%,retained error%,sensitive TP, priority/vote TP, by template matched/transfer TP"
    )
    for lab, v in selected.items():
        assert sum(v) == 96
        tp = v & y
        print(
            lab,
            sum(tp),
            sum(v & ~y),
            round(100 * sum(tp) / sum(y), 2),
            round(100 * sum(~v & y) / 384, 2),
            sum(v & sens),
            tp[::2].sum(),
            tp[1::2].sum(),
            tp.reshape(40, 12)[:, :6].sum(),
            tp.reshape(40, 12)[:, 6:].sum(),
        )
    for left, right in [
        ("auditSR", "audit"),
        ("auditSR", "directSR"),
        ("directSR", "directS"),
        ("auditSR", "auditS"),
        ("directSR", "confidence"),
        ("directS", "confidence"),
        ("directS", "direct"),
        ("auditS", "directS"),
        ("directSR", "directC"),
    ]:
        q, r = selected[left], selected[right]
        print(
            left,
            "minus",
            right,
            sum(q & y) - sum(r & y),
            round(100 * (sum(q & y) - sum(r & y)) / sum(y), 2),
            interval(q, r, y),
        )
    np.savez_compressed(name + "-predictions.npz", **scores)


if __name__ == "__main__":
    import sys

    for name in sys.argv[1:]:
        report(name)
