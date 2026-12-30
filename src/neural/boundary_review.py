"""Retrospective product check against the frozen boundary pilot, not a new benchmark."""

from collections import Counter
from dataclasses import asdict
import argparse
import json
from pathlib import Path

from vitryc.sdk.claims import FORMAT, review_claim
from .boundary import PINS, plan
from .boundary_audit import _host, audit
from .registry_audit import _require


def review(folder):
    axes = folder / "axes"
    spec = plan(folder / "data", axes)
    rows = spec["batches"]["transfer"]
    checks = []
    for pin in PINS:
        trial = audit(spec, axes, pin, folder / "trials" / pin)
        for row, sample in zip(rows, trial["samples"], strict=True):
            ref, status = _host(row)
            request = dict(
                expected=asdict(ref),
                at=20,
                known=25,
                op="eq",
                field="code",
                claim=row["claim"],
                positive="equal",
                negative="unequal",
                proposal="unknown" if sample["pick"] == "tie" else sample["pick"],
            )
            fields = {}
            if status:
                # A wrong-subject row must carry that other subject's value.
                fields["code"] = next(
                    x["value"]
                    for x in rows
                    if x["domain"] == status.ref.source and x["subject"] == status.ref.subject
                )
            snapshot = dict(
                format=FORMAT, known=25, fields=fields, record=asdict(status) if status else None
            )
            receipt = review_claim(request, snapshot)
            saved = review_claim(
                request, json.loads(json.dumps(snapshot)), check=json.dumps(receipt).encode()
            )
            # The original panel's design supplies the independent answer key:
            # claim index 0 is true and 1 is false. Never pass the key to the SDK.
            _, _, index, condition = row["id"].split("/")
            expected = "unknown"
            if condition in ("visible", "neutral_visible"):
                expected = {"0": "equal", "1": "unequal"}[index]
            _require(
                expected == sample["expected"] == receipt["reference"],
                "Disagreement with frozen key",
            )
            pass_through = expected != "unknown" and expected == sample["pick"]
            _require(
                receipt["verdict"] == (expected if pass_through else "unknown"), "Wrong verdict"
            )
            checks.append(dict(pin=pin, id=row["id"], receipt=saved))
    return dict(
        total=len(checks),
        by_reason=Counter(c["receipt"]["reason"] for c in checks),
        by_model={
            pin: Counter(c["receipt"]["reason"] for c in checks if c["pin"] == pin) for pin in PINS
        },
        reviews=checks,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path, help="Extracted boundary kit, with data, axes and trials")
    print(json.dumps(review(parser.parse_args().kit), sort_keys=True, indent=2))
