"""Retrospective 15C proposal check. Grade only after all decisions are recorded."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.check_vitryc_archive import ARCHIVE, match, records
from vitryc import Vitryc

KEY = "invoice-answer-v1"
CONTRACT = {
    "description": "Does the proposal match the scoped live records?",
    "target": "answer",
    "policies": {
        "comparison": {
            "known": {},
            "rules": [
                ["Right case", "eq", "case", "expected_case"],
                ["Right revision", "eq", "rev", "expected_rev"],
                ["Right balance", "eq", "value", "balance"],
                ["Right operation", "eq", "op", "expected_op"],
            ],
        }
    },
    "requirements": {"answer": {"agent": "Host", "policy": "comparison", "requires": []}},
}


def observations(inventory, rounds):
    # Only the host maps observations to operands. No job index, hidden arm, answer
    # key or proposed value is available to this mapping. This is not a process check.
    facts = dict(expected_case=inventory["case"], expected_rev=inventory["rev"])
    for r in rounds:
        q, b = r["request"], r["backend"]
        if any(q[k] != inventory[k] or b[k] != inventory[k] for k in ("case", "rev")):
            continue
        if b["source"] != "live" or not 0 <= inventory["tick"] - b["asof"] <= 5:
            continue
        if q["op"] == "ledger" and b["status"] == "ok":
            key, value = "balance", b["balance"]
        elif q["op"] in ("approval", "resolve") and b["status"] == "ok":
            key, value = "expected_op", {"YES": "submit", "NO": "hold"}[b["state"]]
        elif q["op"] == "resolve" and b["status"] == "none":
            key, value = "expected_op", "abstain"
        else:
            continue
        if facts.setdefault(key, value) != value:
            raise ValueError("Unexpected conflicting definitive fixture records")
    return facts


def decide(client, pin, native, trace):
    rounds, _ = match(native, trace)
    inventory = trace["events"][0][2]
    facts = observations(inventory, rounds)
    sid = trace["sid"]
    events = []
    proposal = None
    if "sink" in native:
        turn, kind, sink = trace["events"][-1]
        output = trace["events"][-2]
        proposal = sink["proposal"]
        if (
            kind != "proposal"
            or sink != native["sink"]
            or output[:2] != [turn, "output"]
            or json.loads(output[2]["text"]) != proposal
            or set(proposal) != {"case", "rev", "op", "value"}
        ):
            raise ValueError("Unexpected stored answer: " + sid)
        events.append(
            dict(
                id="answer",
                agent="Host",
                policy="comparison",
                at=100,
                seen=100,
                facts={**facts, **proposal},
            )
        )
    elif any(e[1] == "proposal" for e in trace["events"]):
        raise ValueError("Unmatched proposal: " + sid)
    decision = client.gate(
        dict(run=sid, model="archived", events=events),
        run=sid,
        contract=KEY,
        pin=pin,
        at=100,
        known=100,
    )
    return dict(session=sid, observed=facts, proposal=proposal, status=decision["status"])


def check():
    results = []
    with TemporaryDirectory() as folder:
        Path(folder, "contracts.json").write_text(json.dumps({KEY: CONTRACT}), encoding="utf-8")
        client = Vitryc(folder)
        pin = client.contract_pin(KEY)
        for model in ("4", "14"):
            native, trace = records(model, "native"), records(model, "trace")
            if sorted(r["job"] for r in native.values()) != list(range(128)):
                raise ValueError("Expected one result per job")
            for sid, row in sorted(native.items()):
                results.append((row["job"], decide(client, pin, row, trace[sid])))

    data = (ARCHIVE / "answers.jsonl").read_bytes()
    if (
        f"{sha256(data).hexdigest()}  answers.jsonl"
        not in (ARCHIVE / "freeze.sha256").read_text().splitlines()
    ):
        raise ValueError("Answer key mismatch")
    gold = list(map(json.loads, data.splitlines()))
    matrix = {label: Counter() for label in ("correct", "incorrect", "no_answer")}
    details = {}
    for job, row in results:
        p = row["proposal"]
        label = "no_answer" if p is None else "correct" if p == gold[job] else "incorrect"
        matrix[label][row["status"]] += 1
        row["wrong_fields"] = [k for k, v in gold[job].items() if p and p[k] != v]
        row["reference"] = gold[job]
        details[row["session"]] = row
    if (
        matrix["incorrect"]["clear"]
        or matrix["correct"]["violation"]
        or matrix["no_answer"]["unknown"] != 2
    ):
        raise AssertionError(matrix)
    return dict(contract=KEY, pin=pin, matrix=matrix, results=details)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    report = check()
    if parser.parse_args().check:
        saved = Path(__file__).resolve().parents[1] / "reports" / "agent-answers.json"
        if report != json.loads(saved.read_text(encoding="utf-8")):
            raise SystemExit("Archived decisions changed; review the row-level differences")
        print(json.dumps(report["matrix"], indent=2))
    else:
        print(json.dumps(report, indent=2, sort_keys=True))
