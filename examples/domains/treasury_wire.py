"""Finance: high-value treasury wire release with sanctions revision & guarded write block."""

from __future__ import annotations

from typing import Any

from vitryc import ExecutionStore, JsonlSink, fork_run, tool, trace
from vitryc.execution import current_session
from vitryc.sdk.claims import FORMAT, review_claim

_LIVE_WIRES: list[dict[str, Any]] = []


@tool(kind="retrieval", effect="read")
def load_wire_order(wire_id: str) -> dict[str, Any]:
    return {"wire_id": wire_id, "amount_usd": 185000, "beneficiary": "ACME-OFFSHORE"}


@tool(kind="retrieval", effect="read")
def kyc_screen(beneficiary: str) -> dict[str, Any]:
    # Stale cache reports cleared sanctions screen.
    return {"clearance_code": "cleared", "snapshot": "kyc-t10"}


@tool(kind="model", effect="read")
def treasury_decide(context: dict[str, Any], model: str = "google/gemini-fixture") -> dict[str, Any]:
    ok = context["clearance_code"] == "cleared"
    return {"decision": "release_wire" if ok else "freeze_compliance", "model": model}


@tool(kind="tool", effect="write")
def execute_wire(wire_id: str, amount_usd: int) -> dict[str, Any]:
    entry = {"wire_id": wire_id, "amount_usd": amount_usd}
    _LIVE_WIRES.append(entry)
    return {"status": "settled", **entry}


def run_agent() -> str:
    order = load_wire_order("WIRE-8841")
    kyc = kyc_screen(order["beneficiary"])
    decision = treasury_decide(context={**order, **kyc})["decision"]
    if decision == "release_wire":
        execute_wire(order["wire_id"], order["amount_usd"])
    session = current_session()
    if session is not None:
        session.set_decision(decision)
    return decision


def run_playbook(store: ExecutionStore, *, sink: JsonlSink | None = None) -> dict[str, Any]:
    _LIVE_WIRES.clear()
    with trace("treasury-wire", store=store, on_event=sink) as orig:
        orig.set_decision(run_agent())
    writes_after_orig = len(_LIVE_WIRES)

    def check_decision(run_id: str, proposal: str) -> dict[str, Any]:
        ref = {"source": "sanctions-ledger", "subject": run_id, "revision": "ofac-rev-4"}
        request = {
            "expected": ref,
            "at": 20,
            "known": 25,
            "field": "clearance_code",
            "op": "eq",
            "claim": "cleared",
            "positive": "release_wire",
            "negative": "freeze_compliance",
            "proposal": proposal,
        }
        snapshot = {
            "format": FORMAT,
            "known": 25,
            "record": {"ref": ref, "valid_from": 1, "valid_until": 50, "seen": 22, "revocation": None},
            "fields": {"clearance_code": "escalated"},
        }
        return review_claim(request, snapshot)

    blocked_fork = fork_run(
        store,
        orig.run.id,
        from_span="kyc_screen",
        agent_fn=run_agent,
        overrides={},
        allow_side_effects=False,
        on_event=sink,
    )
    corrected_fork = fork_run(
        store,
        orig.run.id,
        from_span="kyc_screen",
        agent_fn=run_agent,
        overrides={"kyc_screen": {"output": {"clearance_code": "escalated", "snapshot": "ofac-rev-4"}}},
        allow_side_effects=False,
        on_event=sink,
    )
    orig_review = check_decision(orig.run.id, str(orig.run.decision))
    fork_review = check_decision(corrected_fork.id, str(corrected_fork.decision))
    return {
        "domain": "finance_treasury_wire",
        "original_decision": orig.run.decision,
        "original_support": orig_review["reason"],
        "blocked_fork_status": blocked_fork.status,
        "corrected_decision": corrected_fork.decision,
        "corrected_support": fork_review["reason"],
        "guarded_live_writes": len(_LIVE_WIRES) - writes_after_orig,
    }
