"""Verify the complete study 93 roster and recompute results without torch."""

import argparse
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path

from .intervention import cases, MODES, LANES, MODEL, REV, prompt
from .sweep import fit, logits, predict

ROOT = Path(__file__).resolve().parents[2] / "reports/intervention-93"


def require(ok):
    if not ok:
        raise ValueError("Study 93 capture or roster mismatch")


def reconstruct(raw):
    data = list(map(json.loads, raw.splitlines()))
    rows = list(cases())
    require(len(data) == 576 and len(rows) == 72)
    events = iter(data)
    tokens = 0
    seconds = 0.0
    for i in range(0, 72, 6):
        part = rows[i : i + 6]
        for mode, donors in MODES.items():
            starts = [next(events) for _ in part]
            finishes = [next(events) for _ in part]
            seconds += finishes[0]["seconds"]
            for j, c in enumerate(part):
                start, end = starts[j], finishes[j]
                require(
                    start
                    == dict(
                        kind="start",
                        time=start["time"],
                        id=c["id"] + "/" + mode,
                        case=c["id"],
                        model=MODEL,
                        revision=REV,
                        repetition=1,
                        variant=mode,
                        donor=part[donors[j]]["id"],
                        layer=20,
                        max_new_tokens=1,
                    )
                )
                require(
                    end["id"] == start["id"]
                    and end["kind"] == "finish"
                    and end["time"] >= start["time"]
                    and end["seconds"] == finishes[0]["seconds"]
                )
                tokens += end["input_tokens"]
                require(len(end["logits"]) == 3 and all(map(isfinite, end["logits"])))
                c[mode] = predict(end["logits"])
                if mode != "original":
                    c[mode + "_changed"] = end["logits"] != c["logits"]
                if mode == "original":
                    c["logits"] = end["logits"]
                if c["label"] == "C":
                    require(c["logits"] == end["logits"])
    for c in rows:
        k = next(events)
        require(
            k["kind"] == "kernel"
            and k["id"] == c["id"]
            and len(k["values"]) == 24
            and all(map(isfinite, k["values"]))
        )
        c["k"] = k["values"]
    coeff = fit([c for c in rows if c["split"] == "train"], 16, 32)
    for c in rows:
        saved = next(events)
        c["adapted"] = predict(logits(c, coeff))
        require(
            saved["kind"] == "adapted"
            and saved["id"] == c["id"]
            and saved["decision"] == c["adapted"]
        )
    return rows, dict(
        attempts=216,
        completed=216,
        errors=0,
        retries=0,
        input_tokens=tokens,
        batch_seconds=round(seconds, 3),
        hosted_usd=0,
    )


def compare(rows):
    visible = [r for r in rows if r["label"] != "C"]

    def correct(key):
        return sum(c[key] == c["label"] for c in rows)

    def flips(key):
        return sum(c[key] != c["original"] for c in visible)

    def false(key):
        return sum(c[key] == "A" and c["label"] != "A" for c in rows)

    return dict(
        test=len(rows),
        visible=len(visible),
        original=correct("original"),
        adapted=correct("adapted"),
        original_false_support=false("original"),
        adapted_false_support=false("adapted"),
        changed_control_scores=sum(c["control_changed"] for c in visible),
        changed_opposite_scores=sum(c["opposite_changed"] for c in visible),
        control_flips=flips("control"),
        opposite_flips=flips("opposite"),
        changed_to_opposite_label=sum(
            c["original"] == c["label"] and c["opposite"] == {"A": "B", "B": "A"}[c["label"]]
            for c in visible
        ),
        gained=[c["id"] for c in rows if c["original"] != c["label"] == c["adapted"]],
        lost=[c["id"] for c in rows if c["original"] == c["label"] != c["adapted"]],
    )


def report():
    raw = (ROOT / "experiment.jsonl").read_bytes()
    rows, cost = reconstruct(raw)
    test = [c for c in rows if c["split"] == "test"]
    return dict(
        log=sha256(raw).hexdigest(),
        roster=sha256(json.dumps([(prompt(c), c["label"]) for c in rows]).encode()).hexdigest(),
        accounting=cost,
        overall=compare(test),
        by_lane={lane: compare([r for r in test if r["lane"] == lane]) for lane in LANES},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    if parser.parse_args().check:
        require(report() == json.loads((ROOT / "summary.json").read_text()))
        print("Study 93: controlled intervention and fixed readout reproduced")
    else:
        print(json.dumps(report(), indent=2, sort_keys=True))
