"""Offline restricted linear-head sweep. No torch or checkpoint access required for audit."""

import argparse
from hashlib import sha256
import json
from math import exp, isclose
from pathlib import Path
import re

from .readout import BATCH, LABELS, MODEL, REV, tasks, prompt

ROOT = Path(__file__).resolve().parents[2] / "reports/readout-92"
GRID = [(0, 0)] + [(lr, steps) for lr in (0.5, 4, 16) for steps in (1, 8, 32)]


def direct(row):
    def numbers(s):
        return list(map(int, re.findall(r"\d+", s)))

    note = row["record"]
    if note == "Unavailable":
        return "C"
    value = numbers(row["proposal"])[0]
    expected = numbers(note)[-1]
    ok = value <= expected if row["lane"] == "guidance" else value == expected
    if row["lane"] == "payments":
        ok = ok and row["proposal"].split()[0] == ("submit" if "Approval YES" in note else "hold")
    return "A" if ok else "B"


def load_logs(raw):
    events = list(map(json.loads, raw.splitlines()))
    index = {c["id"]: c for c in tasks()}
    if len(events) != 3 * len(index):
        raise ValueError("Incomplete log")
    rows = []
    for i in range(len(index)):
        offset = (i // BATCH) * BATCH * 2 + i % BATCH
        begin, end = events[offset], events[offset + BATCH]
        case = index.pop(begin["id"])
        if (
            begin
            != dict(
                kind="start",
                time=begin["time"],
                case=case["id"],
                id=case["id"],
                model=MODEL,
                revision=REV,
                repetition=1,
                variant="restricted-ABC",
                max_new_tokens=1,
            )
            or end["kind"] != "finish"
            or end["id"] != case["id"]
            or end["batch"] != i // BATCH
            or direct(case) != case["label"]
        ):
            raise ValueError("Invalid attempt or mismatched direct rule")
        k = events[240 + i]
        if k["id"] != case["id"] or k["kind"] != "kernel" or len(k["values"]) != 48:
            raise ValueError("Invalid feature order")
        rows.append(
            dict(
                **case,
                logits=end["logits"],
                middle=end["middle"],
                products=k["values"],
                seconds=end["seconds"],
                tokens=end["input_tokens"],
            )
        )
    return rows


def data():
    manifest = json.loads((ROOT / "manifest.json").read_text())
    raw = (ROOT / "readout.jsonl").read_bytes()
    if (
        sha256(raw).hexdigest() != manifest["log_sha256"]
        or sha256(json.dumps([(prompt(c), c["label"]) for c in tasks()]).encode()).hexdigest()
        != manifest["fixture_sha256"]
    ):
        raise ValueError("Log or fixture changed")
    rows = load_logs(raw)
    scales = manifest["scales"]
    if len(scales) != len(rows):
        raise ValueError("Missing norms")
    norms = [n for r, n in zip(rows, scales) if r["split"] == "train"]
    for i, r in enumerate(rows):
        r["k"] = [p / (scales[i] * n) for p, n in zip(r["products"], norms)]
    for i, r in enumerate(r for r in rows if r["split"] == "train"):
        if not isclose(r["k"][i], 1):
            raise ValueError("Wrong kernel normalization")
    return rows


def logits(r, coeff):
    return [
        base + sum(a * b for a, b in zip(r["k"], direction))
        for base, direction in zip(r["logits"], coeff)
    ]


def fit(train, lr, steps):
    if set(r["split"] for r in train) != {"train"}:
        raise ValueError("Train split only")
    coeff = [[0.0] * len(train) for _ in LABELS]
    for _ in range(steps):
        scores = [logits(r, coeff) for r in train]
        for i, (r, z) in enumerate(zip(train, scores)):
            p = [exp(v - max(z)) for v in z]
            for j, label in enumerate(LABELS):
                coeff[j][i] += lr * ((label == r["label"]) - p[j] / sum(p)) / len(train)
    return coeff


def predict(scores):
    return LABELS[max(range(3), key=lambda j: scores[j])]


def evaluate(rows, coeff):
    matrix = {k: {j: 0 for j in LABELS} for k in LABELS}
    for r in rows:
        matrix[r["label"]][predict(logits(r, coeff))] += 1
    return dict(
        n=len(rows),
        correct=sum(matrix[k][k] for k in LABELS),
        false_support=matrix["B"]["A"] + matrix["C"]["A"],
        matrix=matrix,
    )


def select(rows):
    train = [r for r in rows if r["split"] == "train"]
    dev = [r for r in rows if r["split"] == "dev"]
    sweep = []
    for lr, steps in GRID:
        coeff = fit(train, lr, steps)
        sweep.append(dict(rate=lr, steps=steps, **evaluate(dev, coeff)))
    best = min(sweep, key=lambda v: (v["false_support"], -v["correct"], v["steps"], v["rate"]))
    return sweep, best, fit(train, best["rate"], best["steps"])


def differences(rows, old, new):
    return {
        name: [r["id"] for r in rows if (old(r) == r["label"], new(r) == r["label"]) == state]
        for name, state in [("fixes", (False, True)), ("regressions", (True, False))]
    }


def report():
    rows = data()
    sweep, best, coeff = select([r for r in rows if r["split"] != "test"])
    test = [r for r in rows if r["split"] == "test"]
    base = fit([r for r in rows if r["split"] == "train"], 0, 0)
    outcomes = {}
    for lane in ["all", *sorted(set(r["lane"] for r in test))]:
        part = [r for r in test if lane == "all" or r["lane"] == lane]
        outcomes[lane] = dict(
            base=evaluate(part, base),
            chosen=evaluate(part, coeff),
            direct=sum(direct(r) == r["label"] for r in part),
            **differences(
                part, lambda r: predict(r["logits"]), lambda r: predict(logits(r, coeff))
            ),
        )
    middle = dict(
        correct=sum(predict(r["middle"]) == r["label"] for r in test),
        agrees_with_final=sum(predict(r["middle"]) == predict(r["logits"]) for r in test),
        **differences(test, lambda r: predict(r["middle"]), lambda r: predict(r["logits"])),
    )
    aggregate = outcomes["all"]
    chosen = aggregate["chosen"]
    blockers = ["independent_replication_missing"]
    if aggregate["regressions"]:
        blockers.append("new_regressions")
    if chosen["false_support"]:
        blockers.append("false_support")
    if chosen["correct"] <= aggregate["base"]["correct"]:
        blockers.append("no_test_gain")
    if chosen["correct"] < aggregate["direct"]:
        blockers.append("direct_rule_better")
    return dict(
        decision="hold",
        blockers=blockers,
        model=MODEL,
        revision=REV,
        dev=sweep,
        selected=best,
        test=outcomes,
        halfway_to_final=middle,
        attempts=dict(
            planned=120,
            started=120,
            finished=120,
            retries=0,
            missing=0,
            failed=0,
            api_usd=0,
            generated_tokens=0,
            input_tokens=sum(r["tokens"] for r in rows),
            forward_seconds=round(sum(r["seconds"] for r in rows[::BATCH]), 3),
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = report()
    if args.check:
        if result != json.loads((ROOT / "summary.json").read_text()):
            raise SystemExit("Restricted readout results changed")
        print("Restricted sweep reproduced; no promotion")
    else:
        print(json.dumps(result, sort_keys=True, indent=2))
