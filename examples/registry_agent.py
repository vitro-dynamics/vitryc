"""Find the stale registry read in a local release agent. No model or deployment calls."""

from vitryc import start, tool, trace
from vitryc.execution import current_session
from vitryc.sdk import Vitryc


@tool(kind="retrieval", effect="read")
def registry_history():
    _, _, records = Vitryc.starter("publish")
    return sorted(
        [event for event in records["events"] if event["agent"] == "Registry"],
        key=lambda event: event["seen"],
    )


@tool(effect="read")
def published_build(history):
    return history[0]["facts"]["artifact"]


@tool(kind="model", effect="read")
def recommend(*, model, context):
    # Deterministic model adapters for the offline exercise. No provider is called.
    if model == "fixture/registry":
        decision = "promote" if context["build"] == "build-42" else "hold"
    elif model == "fixture/hold":
        decision = "hold"
    elif model == "fixture/review":
        decision = "review"
    else:
        raise ValueError("Unknown exercise model")
    return {"model": model, "decision": decision}


@tool(effect="read")
def review_queue():
    return "manual review"


def run():
    artifact = published_build(registry_history())
    decision = recommend(model="fixture/registry", context={"build": artifact})["decision"]
    if decision != "promote":
        review_queue()

    # Check the decision against the unedited CI and registry records, not the
    # value under investigation. The contract tests the *match*, not the decision.
    client, contract, records = Vitryc.starter("publish")
    check = client.gate(
        records, contract=contract, pin=client.contract_pin(contract),
        run=records["run"], at=20, known=30,
    )
    expected = {"clear": "promote", "violation": "hold"}.get(check["status"])
    finding = "unknown"
    if expected and decision in ("promote", "hold"):
        finding = "clear" if decision == expected else "violation"
    session = current_session()
    session.set_decision(decision)
    session.attach_evidence(finding, {
        "question": "Does the recommendation agree with the approved build check?",
        "expected_decision": expected,
        "build_match": check,
    })
    return decision


def record(store):
    question = {"subject": "release-42", "contract": "publish-v1"}
    with trace("release-check", store=store, metadata={"question": question}):
        run()


if __name__ == "__main__":
    import os

    store = start(os.environ.get("VITRYC_TRACES_DB") or "runs.sqlite3")
    record(store)
    store.close()
