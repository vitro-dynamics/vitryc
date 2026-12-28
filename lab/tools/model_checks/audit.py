"""Build or recheck the model comparisons and independently replay every record file."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from vitryc import compare_traces, verify_neural
from vitryc.adapters import document
from vitryc.observation import canon
from .run import CASES, MODELS, plan

ROOT = Path(__file__).resolve().parents[2]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_attempt(key, case, start, end):
    name = f"{key}-{case}"
    require(
        start["event"] == "start"
        and end["event"] == "finish"
        and start["case"] == end["case"] == case
        and (start["model"], start["revision"]) == MODELS[key]
        and start["repetition"] == 1
        and start["variant"] == case,
        name + " attempt metadata",
    )
    trace = end["trace"]
    require(
        trace["run"] == name and end["dispatch"] == ("agent" if case == "live" else "host"),
        name + " dispatch",
    )
    state = verify_neural(trace, end["probes"], checkpoint=trace["checkpoint"])
    require(len(end["turns"]) == state["neural_reports"], name + " generation count")
    record = canon.issue(trace, end["result"])
    turn = end["turns"][-1]
    if not state["calls"]:
        require(case == "live" and not state["response_sha256"], name + " missing dispatch")
        grade = "invalid_call" if turn["eos"] else "truncated_call"
    else:
        require(
            state["succeeded"] == 1 and end["result"] == CASES[case], name + " fixture mismatch"
        )
        require(
            len(end["turns"]) == (2 if case == "live" else 1), name + " unexpected number of turns"
        )
        if not turn["eos"] or turn["output_sha256"] == sha256(b"").hexdigest():
            grade = "truncated_answer" if not turn["eos"] else "empty_answer"
            require(not state["response_sha256"], name + " incomplete response")
        else:
            require(
                state["response_sha256"] == turn["output_sha256"], name + " wrong answer digest"
            )
            expected = end["result"].get("tracking_code", "UNKNOWN")
            grade = (
                "exact"
                if state["response_sha256"] == sha256(expected.encode()).hexdigest()
                else "not_exact"
            )
    require(grade == end["status"], name + " instruction grade")
    return record


def delta(base, other):
    change = compare_traces(base["trace"], other["trace"])
    left = base["probes"][-1]["layers"]
    right = other["probes"][-1]["layers"]
    require(left.keys() == right.keys() and len(left) == 2, "Unaligned selected layers")
    return dict(
        evidence_changed=base["result"] != other["result"],
        input_changed=base["turns"][-1]["input_sha256"] != other["turns"][-1]["input_sha256"],
        weights_changed=[
            k for k in left if left[k]["weight"]["sha256"] != right[k]["weight"]["sha256"]
        ],
        rms_delta={
            k: right[k]["last_vector"]["output_rms"] - left[k]["last_vector"]["output_rms"]
            for k in left
        },
        trace_diff=change,
    )


def audit(folder, write):
    def retain(path, data):
        if write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        else:
            require(document(path.read_bytes()) == data, f"Stale {path}")

    rows = {}
    counts = Counter()
    statuses = Counter()
    for key in MODELS:
        lines = (folder / "raw" / f"{key}.jsonl").read_text(encoding="utf-8").splitlines()
        require(len(lines) == 2 * len(plan(key)), key + " incomplete or extra attempts")
        for i, case in enumerate(plan(key)):
            start, end = map(document, lines[i * 2 : i * 2 + 2])
            record = check_attempt(key, case, start, end)
            name = record["trace"]["run"]
            pin = canon.pin(record)
            path = folder / "records" / f"{name}.json"
            retain(path, record)
            external = subprocess.check_output(["node", ROOT.parent / "portable/verify.mjs", path, pin])
            require(
                document(external) == {"verdict": record["verdict"]},
                name + " independent disagreement",
            )
            counts[record["verdict"]] += 1
            statuses[end["status"]] += 1
            rows[name] = (end, dict(status=end["status"], verdict=record["verdict"], pin=pin))
    comparisons = {}
    for name, (row, _) in rows.items():
        if row["case"] in ("base", "live"):
            continue
        model = "small" if row["case"] == "revision" else name.split("-")[0]
        base = rows[model + "-base"][0]
        comparisons[name] = delta(base, row)
    summary = dict(
        format="schism-a17-v1",
        attempts=len(rows),
        instruction_grades=dict(statuses),
        canon_verdicts=dict(counts),
        records={k: v for k, (_, v) in rows.items()},
        versus_controlled_base=comparisons,
    )
    retain(folder / "schism.json", summary)
    print(
        json.dumps(
            {k: v for k, v in summary.items() if k not in ("records", "versus_controlled_base")},
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=ROOT / "reports/conclave-85")
    parser.add_argument(
        "--write", action="store_true", help="Generate records and report from completed raw logs"
    )
    args = parser.parse_args()
    audit(args.folder, args.write)
