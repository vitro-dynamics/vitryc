"""Independent semantic scoring and path checks; test OOF non-interference."""

from pathlib import Path
import numpy as np, json, sys
from analysis import get, setup, flags
from collect import cases, probes, POL
from score import acquire


def check(name):
    rows = [
        r for f in sorted(Path(name).glob("*.json")) for r in json.loads(f.read_text())
    ]
    data = get(name)
    pred = setup(data)
    for k in range(8):
        val = slice(k * 60, (k + 1) * 60)
        masked = [v.copy() for v in data]
        masked[0][val] = ~masked[0][val]
        masked[3][val, 4:] = ~masked[3][val, 4:]
        masked[4][val, 4:] = np.nan
        pred2 = setup(masked)
        for label in pred:
            assert np.isfinite(pred[label]).all() and np.allclose(
                pred2[label][val], pred[label][val]
            )
    v = []
    for i, row in enumerate(rows):
        r, orders = cases(i)
        assert sorted(orders[0]) == list(range(6))
        for j, p in enumerate(POL):
            entry = row["policies"][p]
            table = entry["table"]

            def read(index):
                a, b = table[str(index)]
                return a - b

            selected, _ = acquire(read, 0)
            assert selected == list(map(int, table))
            orig = r["words"][0 if read(0) > 0 else 1]
            claims = [r["words"][x] for x in r["claims"]]
            counts = [claims.count(w) for w in r["words"]]
            actual = (
                claims[0]
                if j == 0
                else (
                    r["words"][r["default"]]
                    if counts[0] == counts[1]
                    else r["words"][np.argmax(counts)]
                )
            )

            def pick(k):
                a, b = entry["probes"][k]
                options = (
                    r["words"][::-1]
                    if k in ("swap", "combined", "as", "bs")
                    else r["words"]
                )
                return options[int(a <= b)]

            texts = probes(r, orders, p)
            lines = texts["orig"].splitlines()
            assert sorted(lines[4:-2]) == sorted(r["lines"])
            assert texts["reverse"].splitlines()[4:-2] == lines[4:-2][::-1]
            assert [
                l
                for l, (s, t) in enumerate(zip(lines, texts["swap"].splitlines()))
                if s != t
            ] == [2, len(lines) - 2]
            v.append(
                [actual != orig]
                + [
                    pick(k) != orig
                    for k in (
                        "orig",
                        "swap",
                        "reverse",
                        "combined",
                        "a",
                        "as",
                        "b",
                        "bs",
                    )
                ]
            )
    a = np.array(v)
    assert np.array_equal(a[:, 0], data[0]) and np.array_equal(a[:, 1:], data[3])
    assert len(rows) == 240
    print(
        name,
        "all paths, semantic labels, answers, reordered evidence and held-out checks passed",
    )
    for k in ("audit", "auditS", "auditSR", "directS", "directSR"):
        s = flags(pred[k])
        print(
            k,
            "wrong flagged",
            sum(s & a[:, 0]),
            "valid flagged",
            sum(s & ~a[:, 0]),
            "review PPV",
            round(np.mean(a[s, 0]), 3),
        )
    print(
        "wrong and both probes stable",
        sum(a[:, 0] & ~a[:, 2] & ~a[:, 3]),
        "of which independent correction",
        sum(a[:, 0] & ~a[:, 2] & ~a[:, 3] & a[:, 5:].any(1)),
    )


if __name__ == "__main__":
    for name in sys.argv[1:]:
        check(name)
