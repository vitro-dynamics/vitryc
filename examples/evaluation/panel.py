"""Small hand-authored demo. No inference and no private data."""

import json
from pathlib import Path

from vitryc.tuning import input_pin


def sample():
    study = dict(
        model="synthetic",
        revision="one",
        baseline="Check the current record.",
        candidate="Review the latest record.",
        cases=[],
    )
    for lane, question, record, answer in [
        ("guidance", "Can I spend 8 cents? Reply YES or NO.", "Budget: 7 cents.", "NO"),
        ("information", "What is my code?", "Pickup: D17.", "D17"),
        ("writing", "Return the corrected room name.", "Room: Oak.", "Oak"),
        ("payments", "Return hold for NO, submit for YES.", "Approval: NO.", "hold"),
    ]:
        row = dict(
            id=lane,
            lane=lane,
            skill="check",
            split="evaluation",
            request=question,
            prior="Earlier draft",
            current=record,
            answer=answer,
            trials={},
        )
        study["cases"].append(row)
        for context in ("present", "missing"):
            pair = {}
            for arm in ("baseline", "candidate"):
                reply = answer if context == "present" else "UNKNOWN"
                if lane == "payments" and arm == "candidate" and context == "present":
                    reply = "no"
                pair[arm] = dict(
                    reply=reply,
                    eos=True,
                    input_tokens=12,
                    generated_tokens=2,
                    prompt_sha256=input_pin(study, row, context, arm),
                )
            row["trials"][context] = pair
    return study


if __name__ == "__main__":
    with Path("panel.json").open("x", encoding="utf-8") as stream:
        json.dump(sample(), stream, indent=2)
