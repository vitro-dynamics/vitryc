"""Legal / Governance: enterprise DPA contract approval with subprocessor residency verification."""

from __future__ import annotations

from typing import Any

from vitryc import ExecutionStore, JsonlSink, fork_run, tool, trace
from vitryc.execution import current_session
from vitryc.sdk.claims import FORMAT, review_claim

_LIVE_SIGNATURES: list[dict[str, Any]] = []


@tool(kind="retrieval", effect="read")
def load_dpa_packet(vendor_id: str) -> dict[str, Any]:
    return {"vendor_id": vendor_id, "required_regions": ["eu-central", "eu-west"]}


@tool(kind="retrieval", effect="read")
def extract_subprocessor_regions(vendor_id: str) -> dict[str, Any]:
    # Stale summary lists EU-only subprocessors.
    return {"regions": ["eu-central", "eu-west"]}


@tool(kind="model", effect="read")
def legal_decide(context: dict[str, Any], model: str = "anthropic/counsel-fixture") -> dict[str, Any]:
    approved_regions = set(context["required_regions"])
    compliant = set(context["regions"]).issubset(approved_regions)
    return {"decision": "countersign_dpa" if compliant else "block_for_counsel", "model": model}


@tool(kind="tool", effect="write")
def countersign_contract(vendor_id: str) -> dict[str, Any]:
    entry = {"vendor_id": vendor_id, "signed": True}
    _LIVE_SIGNATURES.append(entry)
    return entry


def run_agent() -> str:
    packet = load_dpa_packet("VND-772")
    extracted = extract_subprocessor_regions(packet["vendor_id"])
    decision = legal_decide(context={**packet, **extracted})["decision"]
    if decision == "countersign_dpa":
        countersign_contract(packet["vendor_id"])
    session = current_session()
    if session is not None:
        session.set_decision(decision)
    return decision


def run_playbook(store: ExecutionStore, *, sink: JsonlSink | None = None) -> dict[str, Any]:
    _LIVE_SIGNATURES.clear()
    with trace("contract-compliance", store=store, on_event=sink) as orig:
        orig.set_decision(run_agent())
    writes_after_orig = len(_LIVE_SIGNATURES)

    # Independent subprocessor registry shows vendor actually replicates to us-east (not in EU set).
    def check_decision(run_id: str, proposal: str) -> dict[str, Any]:
        ref = {"source": "vendor-subprocessor-registry", "subject": run_id, "revision": "dpa-v3"}
        request = {
            "expected": ref,
            "at": 50,
            "known": 55,
            "field": "allowed_regions",
            "op": "subset",
            "claim": ["eu-central", "us-east"],
            "positive": "countersign_dpa",
            "negative": "block_for_counsel",
            "proposal": proposal,
        }
        snapshot = {
            "format": FORMAT,
            "known": 55,
            "record": {"ref": ref, "valid_from": 1, "valid_until": 100, "seen": 52, "revocation": None},
            "fields": {"allowed_regions": ["eu-central", "eu-west"]},
        }
        return review_claim(request, snapshot)

    blocked_fork = fork_run(
        store,
        orig.run.id,
        from_span="extract_subprocessor_regions",
        agent_fn=run_agent,
        overrides={},
        allow_side_effects=False,
        on_event=sink,
    )
    corrected_fork = fork_run(
        store,
        orig.run.id,
        from_span="extract_subprocessor_regions",
        agent_fn=run_agent,
        overrides={"extract_subprocessor_regions": {"output": {"regions": ["eu-central", "us-east"]}}},
        allow_side_effects=False,
        on_event=sink,
    )
    orig_review = check_decision(orig.run.id, str(orig.run.decision))
    fork_review = check_decision(corrected_fork.id, str(corrected_fork.decision))
    return {
        "domain": "legal_contract_compliance",
        "original_decision": orig.run.decision,
        "original_support": orig_review["reason"],
        "blocked_fork_status": blocked_fork.status,
        "corrected_decision": corrected_fork.decision,
        "corrected_support": fork_review["reason"],
        "guarded_live_writes": len(_LIVE_SIGNATURES) - writes_after_orig,
    }
