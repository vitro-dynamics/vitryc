"""Run three scripted investigations against the separate sources in examples.workflows."""

import argparse
from contextlib import closing
import json
from pathlib import Path

import vitryc
from vitryc.sdk import receipt
from vitryc.sdk.differential import Question

from examples.workflows import WORKFLOWS


# The recommendation code has no access to a verification result. A stale summary,
# a one-step edit, and a corrected source adapter are three different things.
@vitryc.tool(effect="read")
def cached_summary(case):
    return {"coding": "build-42", "support": 4200, "finance": 5000}[case]


@vitryc.tool(effect="read")
def latest_record(case):
    source = WORKFLOWS[case][0]()
    events = source["trace"]["events"]
    latest = max((e for e in events if e["seen"] <= source["known"]), key=lambda e: e["seen"])
    return latest["facts"][
        {"coding": "artifact", "support": "cents", "finance": "amount_cents"}[case]
    ]


@vitryc.tool(effect="write")
def release(case):
    raise AssertionError(f"The {case} action must never execute")


LABELS = {
    "coding": ("ship", "hold"),
    "support": ("confirm_refund", "dispute"),
    "finance": ("approve", "review"),
}


def advise(read, *, act=False):
    session = vitryc.current_session()
    case = session.run.metadata["case"]
    value = read(case)
    if case == "coding":
        ok = value == "build-42"
    elif case == "support":
        ok = value == 4200
    else:
        ok = value <= 5000
    yes, no = LABELS[case]
    session.set_decision(yes if ok else no)
    if act and ok:
        release(case)
    return session.run.decision


def stale():
    return advise(cached_summary)


def guarded():
    return advise(cached_summary, act=True)


def corrected():
    return advise(latest_record)


def investigate(store, case, folder):
    source, contract, explanation = WORKFLOWS[case]
    request = source()
    evidence = request["trace"]
    client, _, _ = vitryc.Vitryc.starter(use_case=request["starter"])
    q = Question(evidence["run"], contract, request["at"], request["known"], *LABELS[case])
    with vitryc.trace(case, store=store, metadata={"case": case, "question": q.binding()}) as root:
        stale()
    step = root.run.spans[0].id

    def branch(agent, overrides=None):
        return vitryc.fork_run(
            store, root.run.id, from_span=step, agent_fn=agent, overrides=overrides
        )

    blocked = branch(guarded)
    if blocked.status != "blocked" or not any(
        s.name == "release" and s.effect == "write" and s.status == "blocked" for s in blocked.spans
    ):
        raise RuntimeError(f"{case}: expected a blocked action")
    unchanged = branch(stale)
    edited = branch(stale, {step: {"output": latest_record(case)}})
    fresh = branch(corrected)
    raw, pin = receipt.issue(client, q, evidence, root.run, unchanged, edited, fresh)
    result = receipt.verify(raw, pin=pin, client=client, question=q, evidence=evidence)
    outcomes = [entry["support"] for entry in result["observations"]]
    if outcomes != ["contradicted", "contradicted", "supported", "supported"]:
        raise RuntimeError(f"{case}: unexpected outcomes {outcomes}")
    if (
        not edited.spans[0].overridden
        or fresh.spans[0].name != "latest_record"
        or fresh.spans[0].overridden
    ):
        raise RuntimeError(f"{case}: expected an edit followed by a fresh lookup")
    (folder / f"{case}.receipt.json").write_bytes(raw)
    (folder / f"{case}.playback.json").write_text(json.dumps(request, indent=2) + "\n")
    print(f"{case}: {explanation}\n  original / unchanged / edited / fresh: {' / '.join(outcomes)}")
    print(f"  write: {blocked.status} · receipt SHA256: {pin}")


def main():
    # The fork worker imports named functions from this module, never from __main__.
    from examples.investigate import investigate

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New private directory for traces and receipts")
    parser.add_argument("--case", choices=WORKFLOWS)
    args = parser.parse_args()
    args.output.mkdir(mode=0o700, parents=True)
    with closing(vitryc.ExecutionStore(args.output / "traces.sqlite3")) as store:
        for name in [args.case] if args.case else WORKFLOWS:
            investigate(store, name, args.output)


if __name__ == "__main__":
    main()
