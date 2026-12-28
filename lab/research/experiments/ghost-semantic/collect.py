"""Fresh semantic gate. Each LM run makes exactly 25 audit + 2 probe + 6 diagnostic executions/context."""

from fresh import make, prompt, MASKS
from score import A, lin
import numpy as np
import random, itertools, sys, json, time, os
from pathlib import Path

POL = ("priority", "vote")


def cases(i):
    r = make(600 + i)
    g = random.Random(413677 + i)
    rev = r["display"][::-1]
    orders = [r["display"], rev]
    while len(orders) < 4:
        p = g.sample(range(6), 6)
        if p not in orders:
            orders.append(p)
    return r, orders


def version(r, order, swap):
    z = dict(r, display=order)
    if swap:
        z.update(
            words=r["words"][::-1],
            default=1 - r["default"],
            claims=[1 - v for v in r["claims"]],
        )
    assert (
        z["lines"] == r["lines"]
        and z["words"][z["default"]] == r["words"][r["default"]]
    )
    assert [z["words"][c] for c in z["claims"]] == [r["words"][c] for c in r["claims"]]
    return z


def truth(r, p):
    votes = sum(r["claims"])
    return (
        r["claims"][0]
        if p == "priority"
        else (r["default"] if votes == 3 else int(votes > 3))
    )


def probes(r, orders, p):
    vals = {}
    for t, order in enumerate(orders):
        for flip in (0, 1):
            k = ("orig", "swap", "reverse", "combined", "a", "as", "b", "bs")[
                2 * t + flip
            ]
            rr = version(r, order, flip)
            assert truth(rr, p) ^ flip == truth(r, p)
            text = prompt(rr, p, ())
            vals[k] = text
    assert len(set(vals.values())) == 8
    return vals


def validate():
    old = {prompt(make(i), p, ()) for i in range(144) for p in POL}
    fresh = set()
    for i in range(240):
        r, orders = cases(i)
        for p in POL:
            fresh.update(probes(r, orders, p).values())
    assert len(fresh) == 240 * 2 * 8 and not old & fresh
    print("presentations valid", len(fresh))


def next_index(out):
    s = list(map(int, out))
    y = np.array(list(out.values())) @ np.array([1.0, -1.0])
    c = abs(lin(s, y))
    c[s] = np.inf
    return int(c.argmin())


def generate(engine, name):
    folder = Path(name)
    folder.mkdir(exist_ok=True)
    t0 = time.monotonic()
    engine.load()
    for first in range(0, 240, 6):
        path = folder / f"{first:03}.json"
        if path.exists():
            continue
        batch = []
        jobs = []
        controls = []
        rows = []
        for i in range(first, first + 6):
            r, orders = cases(i)
            row = dict(i=i, policies={})
            rows.append(row)
            for p in POL:
                table = {}
                pr = {}
                row["policies"][p] = dict(table=table, probes=pr)
                batch.append((r, p, table))
                for j in A:
                    jobs.append((engine.enc(prompt(r, p, MASKS[j])), [], table, j))
                for key, text in probes(r, orders, p).items():
                    job = (engine.enc(text), [], pr, key)
                    if key == "orig":
                        controls.append(job)
                    else:
                        jobs.append(job)
        engine.calc(sorted(jobs, key=lambda v: len(v[0])), 6)
        # Reconstruct the frozen QR order; insertion order otherwise follows length-sorted inference.
        for _, _, table in batch:
            keep = {j: table[j] for j in A}
            table.clear()
            table.update(keep)
        for k in range(3):
            jobs = []
            for r, p, table in batch:
                j = next_index(table)
                jobs.append((engine.enc(prompt(r, p, MASKS[j])), [], table, j))
            engine.calc(sorted(jobs, key=lambda v: len(v[0])), 6)
        engine.calc(controls[::-1], 3)
        assert all(len(t) == 25 for _, _, t in batch)
        path.with_suffix(".tmp").write_text(json.dumps(rows, allow_nan=False))
        os.replace(path.with_suffix(".tmp"), path)
        print(first + 6, "of 240", round(time.monotonic() - t0, 1), flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "check":
        validate()
    elif sys.argv[1] == "qwen":
        import run

        generate(run, "qwen")
    else:
        assert sys.argv[1] == "smol"
        import smol

        assert "Today Date: 24 December 2026" in smol.chat("test")
        generate(smol, "smol")
