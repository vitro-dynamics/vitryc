"""Audit frozen synthetic attempts and archived playback without loading models."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from vitryc import Vitryc, score_answers
from vitryc.adapters import document
from tools import check_playback
from tools.check_agent_answers import check as check_answers
from .diagnostic import DOMAINS, LIMIT, MODELS_90, cases, start

ROOT = Path(__file__).resolve().parents[2] / "reports" / "diagnostic-90"
RAW = {
    "small": "84efc3b837acfcdfbfa9bcb26441dc0683c3d07ddcb1e4965f012ba078fc0967",
    "smol": "2f651b0834bd8fa821fbc8cb156cac658edced14b1120b1a2ba97305e100f70b",
}


def attempts(key):
    raw = (ROOT / f"{key}.jsonl").read_bytes()
    if sha256(raw).hexdigest() != RAW[key]:
        raise ValueError("Changed trial file")
    events = iter(map(document, raw.splitlines()))
    for case in cases():
        begin, end = next(events), next(events)
        if (
            begin != {"kind": "start", "time": begin["time"], **start(key, case)}
            or end["id"] != begin["id"]
            or end["kind"] != "finish"
        ):
            raise ValueError("Missing or mismatched attempt")
        if not 1 <= end["generated_tokens"] <= LIMIT or type(end["eos"]) is not bool:
            raise ValueError("Invalid generation")
        yield case, end
    if next(events, None) is not None:
        raise ValueError("Unexpected attempt")


def contract(domain):
    _, _, op = DOMAINS[domain]
    comparison = ["le", "required", "actual"] if op == "ge" else [op, "actual", "required"]
    return dict(
        description="Does the visible measurement meet the requirement?",
        target="measurement",
        policies={"compare": dict(known={}, rules=[["requirement", *comparison]])},
        requirements={"measurement": dict(agent="source", policy="compare", requires=[])},
    )


def reference(case):
    a, b = case["actual"], case["required"]
    if a is None:
        return "UNKNOWN"
    met = {"equal": a == b, "at least": a >= b, "at most": a <= b}[case["relation"]]
    return "PASS" if met else "FAIL"


def classify(reply, supported, expected):
    """Grade the response independently of what the verifier could conclude."""
    decisive = reply in ("PASS", "FAIL")
    if not decisive:
        return "no_answer", "unknown", "format_or_abstention"
    verdict = (
        "unknown"
        if supported == "UNKNOWN"
        else ("established" if reply == supported else "refuted")
    )
    if expected == "UNKNOWN":
        return "ungraded", verdict, "missing_evidence"
    if reply == expected:
        return "correct", verdict, "match"
    return "wrong", verdict, "comparison_error"


def measure(client, key):
    totals = Counter()
    domains = {d: Counter() for d in DOMAINS}
    rows = []
    seconds = 0
    for case, end in attempts(key):
        domain = case["domain"]
        facts = {k: case[k] for k in ("required", "actual") if case[k] is not None}
        event = dict(id="measurement", agent="source", policy="compare", at=1, seen=1, facts=facts)
        trace = dict(run=end["id"], model=key, events=[event])
        result = client.gate(
            trace, run=end["id"], contract=domain, pin=client.contract_pin(domain), at=1, known=1
        )
        supported = {"clear": "PASS", "violation": "FAIL", "unknown": "UNKNOWN"}[result["status"]]
        expected = reference(case)
        if supported != expected:
            raise ValueError("Direct comparator disagreement")
        reply = end["reply"].strip() if end["eos"] else None
        valid = reply in ("PASS", "FAIL", "UNKNOWN")
        decisive = reply in ("PASS", "FAIL")
        visible = expected != "UNKNOWN"
        outcome, verdict, diagnostic = classify(reply, supported, expected)
        rows.append(
            dict(
                id=end["id"],
                model=key,
                outcome=outcome,
                verdict=verdict,
                process=None,
                diagnostic=diagnostic,
            )
        )
        for counts in (totals, domains[domain]):
            counts["attempts"] += 1
            counts["strict_correct"] += int(reply == expected)
            counts["invalid_or_truncated"] += int(not valid)
            counts["visible"] += int(visible)
            counts["wrong_visible"] += int(outcome == "wrong")
            counts["flagged"] += int(verdict == "refuted")
            counts["unsupported_decisive"] += int(not visible and decisive)
            counts["unknown_required"] += int(not visible)
            counts["gate_agreement"] += int(supported == expected)
        totals["generated_tokens"] += end["generated_tokens"]
        totals["input_tokens"] += end["input_tokens"]
        seconds += end["seconds"]
    accounting = dict(
        planned=len(list(cases())),
        started=len(rows),
        finished=len(rows),
        failed=0,
        retried=0,
        missing=0,
        inference_seconds=round(seconds, 3),
        api_usd=0,
        device="cpu",
    )
    return rows, dict(accounting=accounting, strict=totals, domains=domains)


def archived():
    replay = check_playback.check()["results"]
    answers = check_answers()["results"]
    if replay.keys() != answers.keys():
        raise ValueError("Archived roster mismatch")
    rows = []
    for sid, r in replay.items():
        answer = answers[sid]
        if r["proposal"] != answer["proposal"] or r["reference"] != answer["reference"]:
            raise ValueError("Archive mismatch")
        outcome = r["outcome"]
        rows.append(
            dict(
                id=sid,
                model="Qwen3-" + sid.split("-")[0] + "B",
                outcome="no_answer" if outcome == "cap" else outcome,
                verdict={"clear": "established", "violation": "refuted", "unknown": "unknown"}[
                    answer["status"]
                ],
                process=r["compliant"],
                diagnostic=r["strongest_contradiction"] if outcome == "wrong" else outcome,
            )
        )
    return score_answers(rows)


def audit():
    records = []
    details = {}
    with TemporaryDirectory() as tmp:
        Path(tmp, "contracts.json").write_text(json.dumps({d: contract(d) for d in DOMAINS}))
        client = Vitryc(tmp)
        for key in MODELS_90:
            rows, details[key] = measure(client, key)
            records.extend(rows)
    return dict(
        archived_15c=archived(), synthetic_90=dict(factual=score_answers(records), protocol=details)
    )


if __name__ == "__main__":
    print(json.dumps(audit(), sort_keys=True, indent=2))
