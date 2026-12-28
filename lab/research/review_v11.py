"""Selected thesis checks on saved observations only. Run from argus/ with numpy.
Not a substitute for the signed replay checks or the independent human check.
"""

import csv
import json
from collections import Counter
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent / "experiments"


def folder(n):
    return ROOT / ("ghost-" + n)


def rows(n, file, sep=","):
    with (folder(n) / file).open(newline="") as f:
        yield from csv.DictReader(f, delimiter=sep)


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cols = Counter(
        (r["model"], r["actions"])
        for r in rows("13b", "cases.csv")
        if r["cohort"] == "fresh" and r["status"] == "approved"
    )
    assert cols == {("qwen", "SSSH"): 96, ("smol", "SSSS"): 96}
    print("13B fresh approved (live first/last, cached first/last):", dict(cols))
    for m, ok in [("qwen", 512), ("smol", 435)]:
        table = [
            r
            for r in rows("13c", m + ".csv")
            if r["arm"] == "main" and r["rule"] == "AND" and r["form"] == "E"
        ]
        assert (
            len(table) == 512
            and sum(r["observed"] == r["required"] for r in table) == ok
        )
        print("13C", m, "original table AND correct actions:", ok)
    for study, filename, expect in [
        ("13d", "qwen.csv", (8398, 7827, 0, 127)),
        ("14", "large.csv", (9321, 9272, 128, 8)),
    ]:
        mainrows = [r for r in rows(study, filename) if r["arm"] == "main"]
        assert len(mainrows) == 9728

        def correct(rule, live, approved):
            subset = [
                r
                for r in mainrows
                if r["form"] == "Columns"
                and (r["rule"], r["live"], r["approved"]) == (rule, live, approved)
            ]
            assert len(subset) == 128
            return sum(r["observed"] == r["required"] for r in subset)

        got = (
            sum(int(r["action_ok"]) for r in mainrows),
            sum(int(r["full"]) for r in mainrows),
            correct("AND", "0", "1"),
            correct("OR", "1", "0"),
        )
        assert got == expect, got
        print(
            study,
            "action / full / swapped AND cached approved / swapped OR live pending:",
            got,
        )
    for m, expect in [("4", [294, 196, 213, 222]), ("14", [174, 135, 167, 167])]:

        def read(suffix):
            return json.loads((folder("15a") / (m + suffix)).read_text())

        pred = read("pred.json")
        errors = [r["error"] for r in read("fresh.Y")]
        assert len(errors) == 1280
        ties = np.random.default_rng(150600).random(len(errors))
        got = [sum(errors)]
        for method in ("confidence", "pooled", "combined"):
            order = sorted(
                range(len(errors)), key=lambda i: (-pred[method][i], ties[i])
            )
            got.append(sum(errors[i] for i in order[:256]))
        assert got == expect
        print(
            "15A",
            m + "B",
            "total errors / original confidence / pooled / combined:",
            got,
        )
    assert (
        sum(
            int(r["VI"])
            for r in rows("15b", "pairs.tsv", "\t")
            if r["method"] == "bound" and r["answer"] == "right"
        )
        == 6276
    )
    data = list(rows("15c", "paths.tsv", "\t"))
    matrix = Counter((r["right"], r["V/I"]) for r in data)
    assert matrix == {("1", "V"): 67, ("1", "I"): 99, ("0", "V"): 39, ("0", "I"): 51}
    assert sum(r["invoked"] == "I" and r["V/I"] == "I" for r in data) == 2
    print("15B matched pairs 6276. 15C (correct, verdict):", dict(matrix))
    traces = {}
    for model in ["4", "14"]:
        with (folder("15c") / (model + "trace.jsonl")).open() as f:
            for rec in map(json.loads, f):
                assert rec["sid"] not in traces
                traces[rec["sid"]] = rec["events"]
    assert len(traces) == 256 and sum(map(len, traces.values())) == 4507
    a, b = traces["14-1"], traces["14-126"]
    assert (
        a[-1][2]["proposal"]
        == b[-1][2]["proposal"]
        == dict(case=349904, rev=60, op="submit", value=4723)
    )
    assert [t[9][2]["source"] for t in (a, b)] == ["live", "cache"]
    c, d = traces["14-56"], traces["14-115"]
    assert c[10][2] is None and d[10][2]["state"] == "NO"
    assert c[11][2]["digest"] == d[11][2]["digest"]
    print(
        "15C same proposal, different sources; same next input, different delivery paths confirmed."
    )
    report = json.loads((folder("15d") / "results.json").read_text())
    assert report["business"] == dict(
        candidate=38, correct_I=99, correct_V=67, wrong_I=51, wrong_V=39
    )
    print(
        "15D 38 machine candidates, not human approvals. Run separate 15D and 15E checks in README."
    )


if __name__ == "__main__":
    main()
