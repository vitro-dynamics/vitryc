"""Reconstruct the 91 comparison and review page offline, without torch or model calls."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from vitryc import diagnose_trials
from vitryc.adapters import document
from vitryc.commands.trials import workbench
from .casebook import BATCH, LANES, LIMIT, PROMPTS, ROOT, cases, cells, grade
from .experiment import MODEL, REVISION, preflight, spec

FOLDER = ROOT / "reports/tuning-91"
LOG_PIN = "9e9198b6a1f9f9169edf49325ae74df4dfa29be22a69e050a09a9fe504d7d233"


def verify_log(raw, rows):
    if sha256(raw).hexdigest() != LOG_PIN:
        raise ValueError("Qwen run changed")
    lines = list(map(document, raw.splitlines()))
    plan = list(cells(rows))
    if len(lines) != len(plan) * 2:
        raise ValueError("Incomplete attempt log")
    trials = {}
    durations = {}
    for i, cell in enumerate(plan):
        batch = i // BATCH
        index = batch * BATCH * 2 + i % BATCH
        begin, end = lines[index], lines[index + BATCH]
        if begin != dict(kind="start", time=begin["time"], batch=batch, **spec(cell)):
            raise ValueError("Changed prompt or attempt")
        if (
            end["id"] != begin["id"]
            or end["kind"] != "finish"
            or end["batch"] != batch
            or end["time"] < begin["time"]
            or not 1 <= end["generated_tokens"] <= LIMIT
        ):
            raise ValueError("Unmatched attempt")
        if durations.setdefault(batch, end["batch_seconds"]) != end["batch_seconds"]:
            raise ValueError("Inconsistent batch duration")
        trials[cell["id"]] = {
            k: end[k] for k in ("reply", "eos", "input_tokens", "generated_tokens")
        }
        trials[cell["id"]]["prompt_sha256"] = begin["prompt_sha256"]
    return trials, dict(
        planned=len(plan),
        started=len(plan),
        finished=len(trials),
        errors=0,
        retries=0,
        missing=0,
        batches=len(durations),
        batch_seconds=round(sum(durations.values()), 3),
        api_usd=0,
        input_tokens=sum(r["input_tokens"] for r in trials.values()),
        generated_tokens=sum(r["generated_tokens"] for r in trials.values()),
    )


def assemble():
    preflight()  # Check the current roster separately from the frozen capture.
    rows = cases()
    for row in rows:
        if row.pop("source", None):
            # Study 91 predates the case-specific prior. Never relabel its recorded replies.
            row["prior"] = "The draft set the amount to zero."
    trials, cost = verify_log((FOLDER / "qwen14.jsonl").read_bytes(), rows)
    for row in rows:
        row["trials"] = {
            context: {
                arm: trials[f"{row['id']}/{context}/{key}"]
                for arm, key in [("baseline", "baseline"), ("candidate", "checklist")]
            }
            for context in ("present", "missing")
        }
    study = dict(
        model=MODEL,
        revision=REVISION,
        baseline=PROMPTS["baseline"],
        candidate=PROMPTS["checklist"],
        cases=rows,
    )
    report = diagnose_trials(study)
    if set(report["by_lane"]) != set(LANES) or any(
        report["by_lane"][k]["pairs"] < 8 for k in LANES
    ):
        raise ValueError("Missing standing benchmark lane")
    index = {r["id"]: r for r in rows}
    for pair in report["pairs"]:
        c = index[pair["id"]]
        expected = c["answer"] if pair["context"] == "present" else "UNKNOWN"
        for arm, attempt in c["trials"][pair["context"]].items():
            if pair[arm] != grade(attempt["reply"], expected, attempt["eos"]):
                raise ValueError("Grading changed")
    return study, report, cost


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write",
        action="store_true",
        help="Create absent derived JSON; never change original logs",
    )
    parser.add_argument("--html", type=Path, help="Write a new standalone report")
    args = parser.parse_args()
    study, report, cost = assemble()
    summary = {k: v for k, v in report.items() if k not in ("pairs", "playback")}
    summary["accounting"] = cost
    for name, payload in [("study", study), ("summary", summary)]:
        path = FOLDER / (name + ".json")
        encoded = json.dumps(payload, sort_keys=True, indent=2) + "\n"
        if args.write and not path.exists():
            with path.open("x", encoding="utf8") as f:
                f.write(encoded)
        if path.read_text(encoding="utf8") != encoded:
            raise ValueError("Stored " + name + " differs from frozen trial")
    if args.html:
        with args.html.open("x", encoding="utf8") as f:
            f.write(workbench(study, report))
    print(
        json.dumps(
            {
                k: summary[k]
                for k in ("decision", "overall", "by_context", "by_split", "accounting")
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
