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


@tool(effect="read")
def recommend(artifact):
    return "promote" if artifact == "build-42" else "hold"


def run():
    decision = recommend(published_build(registry_history()))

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


if __name__ == "__main__":
    import os

    store = start(os.environ.get("VITRYC_TRACES_DB") or "runs.sqlite3")
    with trace("release-check", store=store):
        run()
    store.close()
