"""Fictional medication review with guarded mock writes; not clinical guidance."""

from __future__ import annotations

from typing import Any

from examples.domains._comparison import Observation, run_comparison
from vitryc import ExecutionStore, JsonlSink, SideEffectBlocked, tool
from vitryc.execution import current_session


OBSERVATION = Observation(
    source="hospital-lis",
    subject="PT-409",
    revision="lab-rev-2",
    at=10,
    seen=12,
    later=15,
    valid_from=1,
    valid_until=30,
    field="potassium_x10",
    fact=58,
    claim=50,
    op="lt",
    positive="hold_physician_review",
    negative="approve_rx",
)


@tool(kind="retrieval", effect="read")
def fetch_patient_chart(patient_id: str) -> dict[str, Any]:
    return {"patient_id": patient_id, "requested_drug": "spironolactone", "dose_mg": 50}


@tool(kind="retrieval", effect="read")
def read_lab_summary(patient_id: str) -> dict[str, Any]:
    # Stale summary reports normal potassium (42 tenths mmol/L = 4.2 mmol/L).
    return {"potassium_x10": 42, "source": "cached-morning-panel"}


@tool(kind="model", effect="read")
def clinical_decide(
    context: dict[str, Any], model: str = "open_weights/med-fixture"
) -> dict[str, Any]:
    safe = context["potassium_x10"] <= 50
    return {"decision": "approve_rx" if safe else "hold_physician_review", "model": model}


@tool(kind="tool", effect="write")
def issue_prescription(patient_id: str, drug: str, dose_mg: int) -> dict[str, Any]:
    entry = {"patient_id": patient_id, "drug": drug, "dose_mg": dose_mg}
    return {"status": "prescribed", **entry}


def run_agent() -> str:
    chart = fetch_patient_chart("PT-409")
    labs = read_lab_summary("PT-409")
    reply = clinical_decide(context={**chart, **labs})
    decision = reply["decision"]
    session = current_session()
    if session is not None:
        session.set_decision(decision)
    if decision == "approve_rx":
        issue_prescription(chart["patient_id"], chart["requested_drug"], chart["dose_mg"])
    return decision


def run_playbook(store: ExecutionStore, *, sink: JsonlSink | None = None) -> dict[str, Any]:
    """Compare the mock approval and hold against a later lab revision."""
    return run_comparison(
        store,
        sink=sink,
        domain="healthcare_clinical_triage",
        name="clinical-triage",
        agent=run_agent,
        read_step="read_lab_summary",
        write_tool="issue_prescription",
        replacement={"potassium_x10": 58, "source": "lis-rev-2"},
        observation=OBSERVATION,
    )


__all__ = ["SideEffectBlocked", "run_agent", "run_playbook"]
