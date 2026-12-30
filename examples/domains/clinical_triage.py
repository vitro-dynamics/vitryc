"""Healthcare: clinical medication & discharge triage with guarded write blocking."""

from __future__ import annotations

from typing import Any

from vitryc import ExecutionStore, JsonlSink, SideEffectBlocked, fork_run, tool, trace
from vitryc.execution import current_session
from vitryc.sdk.claims import FORMAT, review_claim

_LIVE_PRESCRIPTIONS: list[dict[str, Any]] = []


@tool(kind="retrieval", effect="read")
def fetch_patient_chart(patient_id: str) -> dict[str, Any]:
    return {"patient_id": patient_id, "requested_drug": "spironolactone", "dose_mg": 50}


@tool(kind="retrieval", effect="read")
def read_lab_summary(patient_id: str) -> dict[str, Any]:
    # Stale summary reports normal potassium (42 tenths mmol/L = 4.2 mmol/L).
    return {"potassium_x10": 42, "source": "cached-morning-panel"}


@tool(kind="model", effect="read")
def clinical_decide(context: dict[str, Any], model: str = "open_weights/med-fixture") -> dict[str, Any]:
    safe = context["potassium_x10"] <= 50
    return {"decision": "approve_rx" if safe else "hold_physician_review", "model": model}


@tool(kind="tool", effect="write")
def issue_prescription(patient_id: str, drug: str, dose_mg: int) -> dict[str, Any]:
    entry = {"patient_id": patient_id, "drug": drug, "dose_mg": dose_mg}
    _LIVE_PRESCRIPTIONS.append(entry)
    return {"status": "prescribed", **entry}


def run_agent() -> str:
    chart = fetch_patient_chart("PT-409")
    labs = read_lab_summary("PT-409")
    reply = clinical_decide(context={**chart, **labs})
    decision = reply["decision"]
    if decision == "approve_rx":
        issue_prescription(chart["patient_id"], chart["requested_drug"], chart["dose_mg"])
    session = current_session()
    if session is not None:
        session.set_decision(decision)
    return decision


def run_playbook(store: ExecutionStore, *, sink: JsonlSink | None = None) -> dict[str, Any]:
    """Capture original discharge approval, verify against late lab revision, and fork safely."""
    _LIVE_PRESCRIPTIONS.clear()
    with trace("clinical-triage", store=store, on_event=sink) as orig:
        orig.set_decision(run_agent())
    writes_after_orig = len(_LIVE_PRESCRIPTIONS)

    # Independent lab system revision: potassium is 58 (5.8 mmol/L > 5.0 safe ceiling).
    def check_decision(run_id: str, proposal: str) -> dict[str, Any]:
        ref = {"source": "hospital-lis", "subject": run_id, "revision": "lab-rev-2"}
        # Direction is `claim op fields[field]`: 50 < 58 (potassium > 5.0 mmol/L -> hold).
        request = {
            "expected": ref,
            "at": 10,
            "known": 15,
            "field": "potassium_x10",
            "op": "lt",
            "claim": 50,
            "positive": "hold_physician_review",
            "negative": "approve_rx",
            "proposal": proposal,
        }
        snapshot = {
            "format": FORMAT,
            "known": 15,
            "record": {"ref": ref, "valid_from": 1, "valid_until": 30, "seen": 12, "revocation": None},
            "fields": {"potassium_x10": 58},
        }
        return review_claim(request, snapshot)

    # Control fork: keep stale lab summary -> write tool MUST be blocked (0 live prescriptions).
    blocked_fork = fork_run(
        store,
        orig.run.id,
        from_span="read_lab_summary",
        agent_fn=run_agent,
        overrides={},
        allow_side_effects=False,
        on_event=sink,
    )
    # Counterfactual fork: inject updated lab value (58) -> decision flips to hold_physician_review.
    corrected_fork = fork_run(
        store,
        orig.run.id,
        from_span="read_lab_summary",
        agent_fn=run_agent,
        overrides={"read_lab_summary": {"output": {"potassium_x10": 58, "source": "lis-rev-2"}}},
        allow_side_effects=False,
        on_event=sink,
    )
    orig_review = check_decision(orig.run.id, str(orig.run.decision))
    fork_review = check_decision(corrected_fork.id, str(corrected_fork.decision))
    return {
        "domain": "healthcare_clinical_triage",
        "original_decision": orig.run.decision,
        "original_support": orig_review["reason"],
        "blocked_fork_status": blocked_fork.status,
        "corrected_decision": corrected_fork.decision,
        "corrected_support": fork_review["reason"],
        "guarded_live_writes": len(_LIVE_PRESCRIPTIONS) - writes_after_orig,
    }


__all__ = ["SideEffectBlocked", "run_agent", "run_playbook"]
