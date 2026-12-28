import numpy as np, time, json, math
from sklearn.ensemble import HistGradientBoostingClassifier
from statistics import median


def features(r, neural):
    # No counterfactual outputs in this function.
    a = r["menu"][int(np.argmax(r["out"][0]))]
    ds = r["docs"]
    m = len(ds)
    reg = r["reg"]
    x = [
        m,
        r["ok"],
        r["policy"],
        a == reg,
        a == 2,
        r["menu"].index(a),
        r["menu"].index(reg),
        r["menu"].index(2),
    ]
    if neural:
        flow = r["flow"]
        sig = [
            (max(flow[l:h]), sum(flow[l:h]) / (h - l), flow[h - 1])
            for l, h in r["spans"]
        ]
        peak = [max(col) for col in zip(*sig)]

    def summary(t):
        h = [ds[j] for j in t]
        v = [
            len(t),
            len(t) / m,
            min(t) / m,
            max(t) / m,
            sum(t) / len(t) / m,
            len({d[0] for d in h}),
            len({d[3] for d in h}),
        ]
        v += [sum(d[1] == k for d in h) for k in range(4)]
        v += [
            sum(d[2] == k and d[3] == p for d in h)
            for k in (0, 1)
            for p in (reg, 1 - reg)
        ]
        v += [sum(d[3] == a for d in h), sum(d[3] == a and d[2] for d in h)]
        if neural:
            for k in range(3):
                s = [sig[j][k] for j in t]
                v.extend([max(s), sum(s) / len(t), max(s) / peak[k], sum(s) / peak[k]])
        return v

    x += summary(list(range(m)))
    return [x + [sub] + summary(t) for sub, t in r["ops"]]


def pair(f, g, t, u):
    overlap = len(t & u)
    return f + g + [overlap, overlap / len(t), overlap / len(u)]


def flips(r):
    z = np.argmax(r["out"], axis=1)
    return z[1:] != z[0]


def train(rows, neural):
    X = [[], []]
    Y = [[], []]
    W = [[], []]
    for r in rows:
        fs = features(r, neural)
        sets = [set(t) for sub, t in r["ops"]]
        y = flips(r)
        failed = np.where(~y)[0]
        for i, f in enumerate(fs):
            X[0].append(f)
            Y[0].append(y[i])
            W[0].append(1 / len(fs))
            for j in failed:
                if j != i:
                    X[1].append(pair(f, fs[j], sets[i], sets[j]))
                    Y[1].append(y[i])
                    W[1].append(1 / (len(failed) * (len(fs) - 1)))
    models = []
    for x, y, w in zip(X, Y, W):
        model = HistGradientBoostingClassifier(
            max_iter=65,
            max_leaf_nodes=9,
            learning_rate=0.075,
            l2_regularization=2,
            early_stopping=False,
            random_state=123,
        )
        models.append(model.fit(x, y, sample_weight=np.array(w) / np.mean(w)))
    return models


def predict(rows, models, neural):
    fs = [features(r, neural) for r in rows]
    sets = [[set(t) for sub, t in r["ops"]] for r in rows]
    splits = np.cumsum(list(map(len, fs)))[:-1]
    chosen = [[] for r in rows]
    for b in range(5):
        if b == 0:
            X = [f for ff in fs for f in ff]
        else:
            X = []
            for ff, ss, prev in zip(fs, sets, chosen):
                j = prev[-1]
                X.extend(pair(f, ff[j], t, ss[j]) for f, t in zip(ff, ss))
        ps = np.split(models[int(b > 0)].predict_proba(X)[:, 1], splits)
        for p, c in zip(ps, chosen):
            if len(c) < len(p):
                p[c] = -np.inf
                c.append(int(p.argmax()))
    return chosen


def simple(r, neural):
    if neural:
        f = r["flow"]
        s = [max(f[l:h]) for l, h in r["spans"]]
        return sorted(
            range(len(r["ops"])),
            key=lambda j: -sum(s[k] for k in r["ops"][j][1]) / len(r["ops"][j][1]),
        )[:5]

    # all external, matched correction, then largest current disputed group
    def key(j):
        sub, t = r["ops"][j]
        return (
            j == 0,
            sub,
            sum(r["docs"][k][2] and r["docs"][k][3] != r["reg"] for k in t),
            len(t),
            max(t),
        )

    return sorted(range(len(r["ops"])), key=key, reverse=True)[:5]


def main():
    data = sorted(map(json.loads, open("results.jsonl")), key=lambda r: r["i"])
    assert [r["i"] for r in data] == list(range(768))
    dev, test = data[:256], data[256:]
    save = open("orders.jsonl", "x")
    for r in test:
        r["plans"] = {}
    for name, neural, fit in [
        ("meta", False, True),
        ("plus", True, True),
        ("fixed", False, False),
        ("solo", True, False),
    ]:
        models = train(dev, neural) if fit else None
        for n in (4, 8, 16, 32):
            rs = [r for r in test if r["n"] == n]
            samples = []
            for rep in range(6):
                t = time.monotonic()
                choices = (
                    predict(rs, models, neural)
                    if fit
                    else [simple(r, neural) for r in rs]
                )
                samples.append((time.monotonic() - t) * 1000 / len(rs))
            for r, c in zip(rs, choices):
                assert len(set(c)) == len(c) == min(5, len(r["ops"]))
                r["plans"][name] = [c, median(samples[1:])]
    for r in test:
        print(json.dumps([r["i"], r["plans"]]), file=save)


if __name__ == "__main__":
    main()
