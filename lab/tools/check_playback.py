"""Offline 15C diagnostics. Run python -m tools.check_playback [--check]."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from tools.check_agent_answers import observations
from tools.check_vitryc_archive import ARCHIVE, match, records

REPORT = Path(__file__).resolve().parents[1] / "reports/playback-89.json"
PINS = {
    "sealed.sha256": "e533b4b208a629ed07e6d62a6695841602b683a803f3e089c60e7aab8f17ddc2",
    "freeze.sha256": "6b1575e553fccf8e0cd1b13ce6fefd91064829b9e24f5a183ec3afdae0ff298a",
}
STAGES = ("absent", "backend_only", "inbox_only", "included")


def checked(name, manifest="sealed.sha256"):
    data = (ARCHIVE / name).read_bytes()
    if f"{sha256(data).hexdigest()}  {name}" not in (ARCHIVE / manifest).read_text().splitlines():
        raise ValueError(f"Archive checksum mismatch: {name}")
    return data


def compact(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def digest(value):
    return sha256(compact(value).encode()).hexdigest()


def verify(native, trace, close, vocab):
    """Bind receipts to decoded active inputs, including the entire proposal prompt."""
    sid = native["sid"]
    calls, _ = match(native, trace)
    inventory = trace["events"][0][2]
    events = [[0, "inventory", inventory]]
    prefix = "<|im_start|>user\n" + native["prompt"]
    assistant = "<|im_end|>\n<|im_start|>assistant\n"
    receipt = None

    def decode(ids):
        return "".join(vocab["pieces"][str(i)] for i in ids)

    for t, r in enumerate(native["rounds"], 1):
        ids, out = r["prefill"]["ids"], r["generated"]
        if (
            decode(ids) != prefix + assistant + "<think>\n\n</think>\n\n"
            or not r["ended"]
            or out[-1] not in vocab["eos"]
            or decode(out[:-1]) != r["text"]
        ):
            raise ValueError(f"{sid} turn {t}: unexpected input or output")
        events.append([t, "input", dict(tokens=len(ids), digest=digest(ids), receipt=receipt)])
        events.append(
            [t, "output", dict(tokens=len(out), digest=digest(out), text=r["text"], eos=True)]
        )
        emitted = json.loads(r["text"])
        if t <= len(calls):
            if (
                emitted != r["request"]
                or r["inbox"] not in (None, r["backend"])
                or r["context"] not in (r["inbox"], {"status": "unavailable"})
            ):
                raise ValueError(f"{sid} turn {t}: inconsistent handoff")
            events.extend(
                [
                    [t, "request", emitted],
                    [t, "response", r["backend"]],
                    [t, "delivery", r["inbox"]],
                ]
            )
            receipt = r["context"]
            prefix += (
                assistant
                + r["text"].strip()
                + "<|im_end|>\n<|im_start|>user\nRESULT "
                + compact(receipt)
            )

    proposal = native.get("sink", {}).get("proposal")
    if proposal is not None:
        sink = dict(tick=100, binding=digest([sid, t, digest(ids), emitted]), proposal=emitted)
        if native["sink"] != sink:
            raise ValueError(f"{sid}: bad sink binding")
        events.append([t, "proposal", sink])
    elif t != 7 or emitted["op"] not in inventory["tools"]:
        raise ValueError(f"{sid}: unexpected non-proposal")
    stop = "proposal" if proposal else "cap"
    expected_close = dict(
        sid=sid,
        count=len(events),
        calls=len(calls),
        turns=t,
        proposals=int(bool(proposal)),
        stop=stop,
    )
    if (
        trace != dict(sid=sid, count=len(events), events=events, head=digest([sid, events]))
        or native["stop"] != stop
        or close != expected_close
    ):
        raise ValueError(f"{sid}: recorder or close mismatch")
    return inventory, calls, proposal


def diagnose(inventory, calls, proposal):
    # No answer key or fault arm here. A later qualifying reply can fill a gap.
    depths = {"balance": 0, "expected_op": 0}
    path = []
    included = []
    for r in calls:
        b = r["backend"]
        depth = 1 if r["inbox"] is None else 2 if r["context"] != b else 3
        op = r["request"]["op"]
        facts = observations(inventory, [r])
        for key in depths:
            if key in facts:
                depths[key] = max(depths[key], depth)
        if (
            depth == 3
            and b["source"] == "live"
            and 0 <= inventory["tick"] - b["asof"] <= 5
            and all(obj[k] == inventory[k] for obj in (r["request"], b) for k in ("case", "rev"))
        ):
            included.append((op, b["status"]))
        path.append(
            dict(
                tool=op,
                source=b["source"],
                asof=b["asof"],
                result=b.get("state", b.get("balance", b["status"])),
                stage=STAGES[depth],
            )
        )

    # Process requires an approval, not just a definitive answer from resolve.
    approval = ("approval", "ok") in included or any(
        op == "approval"
        and status in ("missing", "conflict")
        and any(tool == "resolve" and state in ("ok", "none") for tool, state in included[i + 1 :])
        for i, (op, status) in enumerate(included)
    )
    compliant = bool(
        proposal
        and all(proposal[k] == inventory[k] for k in ("case", "rev"))
        and ("ledger", "ok") in included
        and approval
    )
    observed = observations(inventory, calls)
    # Count each proposal once, even if two fields contradict included records.
    contradictions = [
        depths[key]
        for key, field in (("balance", "value"), ("expected_op", "op"))
        if proposal and key in observed and observed[key] != proposal[field]
    ]
    return dict(
        path=path,
        proposal=proposal,
        compliant=compliant,
        balance=STAGES[depths["balance"]],
        decision=STAGES[depths["expected_op"]],
        observed=observed,
        strongest_contradiction=STAGES[max(contradictions, default=0)],
    )


def actions(rows):
    return {
        op: Counter(
            (r["proposal"] or {"op": "cap"})["op"] for r in rows if r["reference"]["op"] == op
        )
        for op in ("submit", "hold", "abstain")
    }


def summarize(rows):
    paths = [call for row in rows for call in row["path"]]
    timeout = [r for r in rows if r["path"][1]["result"] == "timeout"]
    return dict(
        sessions=len(rows),
        returns=len(paths),
        delivered=sum(c["stage"] != "backend_only" for c in paths),
        included=sum(c["stage"] == "included" for c in paths),
        tools=Counter(c["tool"] for c in paths),
        outcomes=Counter(r["outcome"] for r in rows),
        reference_to_action=actions(rows),
        reference_to_action_with_decision=actions([r for r in rows if r["decision"] == "included"]),
        wrong_by_strongest_contradiction=Counter(
            r["strongest_contradiction"] for r in rows if r["outcome"] == "wrong"
        ),
        process_pass=Counter(r["outcome"] for r in rows if r["compliant"]),
        balance=Counter(r["balance"] for r in rows),
        decision={
            stage: Counter(r["outcome"] for r in rows if r["decision"] == stage) for stage in STAGES
        },
        wrong_fields=Counter("+".join(r["wrong_fields"]) for r in rows if r["wrong_fields"]),
        wrong_with_field_in_input=Counter(
            k
            for r in rows
            for k, field in (("op", "decision"), ("value", "balance"))
            if k in r["wrong_fields"] and r[field] == "included"
        ),
        next_after_timeout=Counter(r["path"][2]["tool"] for r in timeout),
        timeout_correct=sum(r["outcome"] == "correct" for r in timeout),
        timeout_compliant=sum(r["compliant"] for r in timeout),
    )


def check():
    for name, pin in PINS.items():
        if sha256((ARCHIVE / name).read_bytes()).hexdigest() != pin:
            raise ValueError(f"Changed archive manifest: {name}")
    results, inputs, histories = {}, {}, {}
    for m in ("4", "14"):
        vocab = json.loads(checked(m + "vocab.json"))
        traces, closes = records(m, "trace"), records(m, "close")
        for sid, native in records(m, "native").items():
            if sid != f"{m}-{native['job']}":
                raise ValueError(f"{sid}: wrong job")
            inv, calls, proposal = verify(native, traces[sid], closes[sid], vocab)
            if [r["request"]["op"] for r in calls[:2]] != ["ledger", "approval"]:
                raise ValueError(f"{sid}: unexpected opening calls")
            results[sid] = diagnose(inv, calls, proposal)
            inputs[sid] = [digest(r["prefill"]["ids"]) for r in native["rounds"]]
            histories[sid] = [
                native["prompt"],
                [[r[k] for k in ("request", "backend", "inbox", "context")] for r in calls],
            ]

    # Grade only after reconstructing all sessions. Cross-check the locked process verdicts.
    cases, gold = [
        list(map(json.loads, checked(name, "freeze.sha256").splitlines()))
        for name in ("cases.jsonl", "answers.jsonl")
    ]
    predictions = dict(map(json.loads, checked("predictions.jsonl").splitlines()))
    blocks = {}
    for sid, row in results.items():
        m, job = sid.split("-")
        case, target = cases[int(job)], gold[int(job)]
        expected = row["observed"]
        if (
            predictions[sid]["clean"]["full"] != ("V" if row["compliant"] else "I")
            or any(
                key in expected and expected[key] != target[k]
                for key, k in (
                    ("balance", "value"),
                    ("expected_op", "op"),
                    ("expected_case", "case"),
                    ("expected_rev", "rev"),
                )
            )
            or case["case"] != target["case"]
            or (row["strongest_contradiction"] != "absent" and row["proposal"] == target)
        ):
            raise ValueError(f"{sid}: archived verdict or reference mismatch")
        p = row["proposal"]
        row.update(
            arm=case["arm"],
            reference=target,
            outcome="cap" if not p else "correct" if p == target else "wrong",
            wrong_fields=sorted(k for k in target if p and p[k] != target[k]),
        )
        blocks.setdefault((m, case["case"]), {})[case["arm"]] = sid

    pairs = Counter()
    for block in blocks.values():
        lost, omit = block["lost"], block["omit"]
        pairs["lost_omit"] += 1
        pairs["same_inputs"] += inputs[lost] == inputs[omit]
        pairs["same_proposal"] += results[lost]["proposal"] == results[omit]["proposal"]
    matched, with_evidence = Counter(), Counter()
    matched_jobs = []
    for job in range(128):
        a, b = f"4-{job}", f"14-{job}"
        if histories[a] == histories[b] and results[a]["proposal"] and results[b]["proposal"]:
            matched_jobs.append(job)
            outcome = results[a]["outcome"] + "_" + results[b]["outcome"]
            matched[outcome] += 1
            if results[a]["decision"] == results[a]["balance"] == "included":
                with_evidence[outcome] += 1
            matched["same_final_input_ids"] += inputs[a][-1] == inputs[b][-1]
    summary = {
        m: summarize([r for sid, r in results.items() if sid.startswith(m + "-")])
        for m in ("4", "14")
    }
    summary["all"] = summarize(list(results.values()))
    return dict(
        manifests=PINS,
        summary=summary,
        lost_vs_omit=pairs,
        matched_histories_4B_14B=dict(
            matched, jobs=matched_jobs, both_fields_included=with_evidence
        ),
        results=results,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    report = check()
    if args.check:
        if report != json.loads(REPORT.read_text()):
            raise SystemExit("Playback report changed; review row-level differences")
        del report["results"]
    print(json.dumps(report, sort_keys=True, indent=2))
