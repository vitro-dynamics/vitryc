"""Finance: high-value treasury wire release with sanctions revision & guarded write block."""

from __future__ import annotations

from typing import Any

from examples.domains._comparison import Observation, run_comparison
from vitryc import ExecutionStore, JsonlSink, tool
from vitryc.execution import current_session


OBSERVATION = Observation(
    source="sanctions-ledger",
    subject="WIRE-8841:ACME-OFFSHORE",
    revision="ofac-rev-4",
    at=20,
    seen=22,
    later=25,
    valid_from=1,
    valid_until=50,
    field="clearance_code",
    fact="escalated",
    claim="cleared",
    op="eq",
    positive="release_wire",
    negative="freeze_compliance",
)


@tool(kind="retrieval", effect="read")
def load_wire_order(wire_id: str) -> dict[str, Any]:
    return {"wire_id": wire_id, "amount_usd": 185000, "beneficiary": "ACME-OFFSHORE"}


@tool(kind="retrieval", effect="read")
def kyc_screen(beneficiary: str) -> dict[str, Any]:
    # Stale cache reports cleared sanctions screen.
    return {"clearance_code": "cleared", "snapshot": "kyc-t10"}


@tool(kind="model", effect="read")
def treasury_decide(
    context: dict[str, Any], model: str = "google/gemini-fixture"
) -> dict[str, Any]:
    ok = context["clearance_code"] == "cleared"
    return {"decision": "release_wire" if ok else "freeze_compliance", "model": model}


@tool(kind="tool", effect="write")
def execute_wire(wire_id: str, amount_usd: int) -> dict[str, Any]:
    entry = {"wire_id": wire_id, "amount_usd": amount_usd}
    return {"status": "settled", **entry}


def run_agent() -> str:
    order = load_wire_order("WIRE-8841")
    kyc = kyc_screen(order["beneficiary"])
    decision = treasury_decide(context={**order, **kyc})["decision"]
    session = current_session()
    if session is not None:
        session.set_decision(decision)
    if decision == "release_wire":
        execute_wire(order["wire_id"], order["amount_usd"])
    return decision


def run_playbook(store: ExecutionStore, *, sink: JsonlSink | None = None) -> dict[str, Any]:
    return run_comparison(
        store,
        sink=sink,
        domain="finance_treasury_wire",
        name="treasury-wire",
        agent=run_agent,
        read_step="kyc_screen",
        write_tool="execute_wire",
        replacement={"clearance_code": "escalated", "snapshot": "ofac-rev-4"},
        observation=OBSERVATION,
    )
