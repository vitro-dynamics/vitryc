"""Legal / Governance: enterprise DPA contract approval with subprocessor residency verification."""

from __future__ import annotations

from typing import Any

from examples.domains._comparison import Observation, run_comparison
from vitryc import ExecutionStore, JsonlSink, tool
from vitryc.execution import current_session


OBSERVATION = Observation(
    source="vendor-subprocessor-registry",
    subject="VND-772",
    revision="dpa-v3",
    at=50,
    seen=52,
    later=55,
    valid_from=1,
    valid_until=100,
    # Review this particular residency exception, not every clause of the DPA.
    field="regions",
    fact=["eu-central", "us-east"],
    claim="us-east",
    op="in",
    positive="block_for_counsel",
    negative="countersign_dpa",
)


@tool(kind="retrieval", effect="read")
def load_dpa_packet(vendor_id: str) -> dict[str, Any]:
    return {"vendor_id": vendor_id, "required_regions": ["eu-central", "eu-west"]}


@tool(kind="retrieval", effect="read")
def extract_subprocessor_regions(vendor_id: str) -> dict[str, Any]:
    # Stale summary lists EU-only subprocessors.
    return {"regions": ["eu-central", "eu-west"]}


@tool(kind="model", effect="read")
def legal_decide(
    context: dict[str, Any], model: str = "anthropic/counsel-fixture"
) -> dict[str, Any]:
    approved_regions = set(context["required_regions"])
    compliant = set(context["regions"]).issubset(approved_regions)
    return {"decision": "countersign_dpa" if compliant else "block_for_counsel", "model": model}


@tool(kind="tool", effect="write")
def countersign_contract(vendor_id: str) -> dict[str, Any]:
    entry = {"vendor_id": vendor_id, "signed": True}
    return entry


def run_agent() -> str:
    packet = load_dpa_packet("VND-772")
    extracted = extract_subprocessor_regions(packet["vendor_id"])
    decision = legal_decide(context={**packet, **extracted})["decision"]
    session = current_session()
    if session is not None:
        session.set_decision(decision)
    if decision == "countersign_dpa":
        countersign_contract(packet["vendor_id"])
    return decision


def run_playbook(store: ExecutionStore, *, sink: JsonlSink | None = None) -> dict[str, Any]:
    return run_comparison(
        store,
        sink=sink,
        domain="legal_contract_compliance",
        name="contract-compliance",
        agent=run_agent,
        read_step="extract_subprocessor_regions",
        write_tool="countersign_contract",
        replacement={"regions": ["eu-central", "us-east"]},
        observation=OBSERVATION,
    )
