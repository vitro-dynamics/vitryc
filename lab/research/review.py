"""Read-only spot checks from retained evidence; no inference or remote access.
Run with uv run --offline --no-project --with numpy python review.py.
"""

from pathlib import Path
import json
import numpy as np

ROOT = Path(__file__).resolve().parent / "experiments"


def records(folder):
    return [
        case
        for f in sorted(folder.glob("*.json"))
        for case in json.loads(f.read_text())
    ]


def replay(folder, name, expected):
    policy = ["priority", "vote", "judgment"]
    root = ROOT / folder
    rows = records(root / name)
    anchors = json.loads((ROOT / "ghost-confirm/frozen.json").read_text())["qr"]
    from itertools import combinations

    sets = [t for n in range(7) for t in combinations(range(6), n)]
    x = np.array([[1] + [int(k in s) for k in range(6)] for s in sets], float)
    totals = np.zeros((144, 3, 2), int)
    entries = np.loadtxt(root / (name + "-paths.csv"), delimiter=",", dtype=int)
    assert len(rows) == 144 and len(set(map(tuple, entries[:, :2]))) == 432
    for i, p, *path in entries:
        y = np.array(rows[i]["scores"][policy[p]]["delete"]) @ np.array([1.0, -1.0])
        for arm in range(2):
            known = anchors + path[3 * arm : 3 * arm + 3]
            assert len(set(known)) == 25
            pool = np.setdiff1d(range(64), known)
            pred = x[pool] @ np.linalg.lstsq(x[known], y[known], rcond=None)[0]
            totals[i, p, arm] = sum((pred > 0) != (y[pool] > 0))
    assert list(totals.sum((0, 1))) == expected
    print(name, "25-state errors, margin vs disagreement:", expected)
    if name == "qwen":
        delta = (totals[:, :, 0] - totals[:, :, 1]).sum(1)
        r = np.random.default_rng(634115)
        draws = sum(
            delta[r.choice(np.arange(k, 144, 6), (20000, 24))].sum(1) for k in range(6)
        )
        ci = np.percentile(draws, [2.5, 97.5])
        assert list(ci) == [0, 70]
        print("Qwen paired interval in errors:", ci)


def overlap(name, expected):
    import sys

    folder = ROOT / "ghost-semantic"
    sys.path[:0] = [str(folder), str(ROOT / "ghost-confirm"), str(ROOT / "ghost-qwen")]
    from contextlib import chdir

    with chdir(folder):
        from collect import cases, truth, POL

    rows = records(folder / name)
    wrong = []
    for row in rows:
        case, _ = cases(row["i"])
        for policy in POL:
            a, b = row["policies"][policy]["table"]["0"]
            wrong.append(int(a <= b) != truth(case, policy))
    assert len(wrong) == 480
    pred = np.load(folder / (name + "-predictions.npz"), allow_pickle=False)

    def caught(key):
        flags = np.zeros(480, bool)
        for j in range(2):
            for k in range(8):
                ids = np.arange(60 * k + j, 60 * (k + 1), 2)
                flags[ids[np.argsort(-pred[key][ids], kind="stable")[:6]]] = True
        return flags & np.array(wrong)

    a, b = caught("directSR"), caught("auditSR")
    assert [a.sum(), b.sum(), (a & b).sum()] == expected
    print(name, "3-state / 27-state / common detections:", expected)


def structured(name, expected):
    import sys, os

    folder = ROOT / "ghost-json"
    sys.path.insert(0, str(folder))
    from design import parse, truth, VAR, FIELDS

    rows = records(folder / name)
    results = []
    for row in rows:
        i, p = row["i"], row["p"]
        target = truth(i, p)
        reference = tuple(target[k] for k in FIELDS)
        vals = [parse(i, t, row["out"][t])[0] for t in VAR]
        results.append(
            (
                vals[0] is None,
                vals[0] != reference,
                vals[0] is None or any(v != vals[0] for v in vals[1:3]),
            )
        )
    invalid, wrong, flag = np.array(results).T
    assert len(rows) == 240
    scores = np.load(folder / (name + "-scores.npz"), allow_pickle=False)
    assert np.array_equal(wrong, scores["wrong"])
    counts = [
        sum(invalid),
        sum(wrong),
        sum(flag & wrong),
        sum(flag),
        sum(scores["O"] & wrong),
        sum(scores["RN"] & wrong),
    ]
    assert counts == expected
    print(name, "invalid / wrong / hits / flagged / capped O / capped RN:", expected)
    if not invalid.all():
        import check

        before = Path.cwd()
        try:
            os.chdir(folder)
            check.check(name)
        finally:
            os.chdir(before)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Do not disable assertions")
    replay("ghost-confirm", "qwen", [1241, 1206])
    replay("ghost-smol", "smol", [1307, 1256])
    overlap("qwen", [63, 64, 50])
    overlap("smol", [70, 74, 62])
    structured("qwen", [0, 54, 51, 85, 17, 22])
    structured("smol", [240, 240, 240, 240, 48, 48])
    structured("smol-unwrapped", [0, 134, 117, 175, 35, 39])
    print("All selected numerical checks passed.")
