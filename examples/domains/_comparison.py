"""Host-side review of scripted decisions, separate from the agent and its tool outputs."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from vitryc import ExecutionStore, JsonlSink, fork_run, trace
from vitryc.execution import RunRecord
from vitryc.sdk.claims import FORMAT, review_claim


@dataclass(frozen=True)
class Observation:
    """An invented source record and a host-defined question about it."""

    source: str
    subject: str
    revision: str
    at: int
    seen: int
    later: int
    valid_from: int
    valid_until: int
    field: str
    fact: Any
    claim: Any
    op: str
    positive: str
    negative: str
    wrong_window: str | None = None

    def reviews(self, proposal: str) -> dict[str, Any]:
        ref = {"source": self.source, "subject": self.subject, "revision": self.revision}
        record = {
            "ref": ref,
            "valid_from": self.valid_from,
            "valid_until": self.valid_until,
            "seen": self.seen,
            "revocation": None,
        }

        def case(known: int, observed: dict | None) -> dict:
            question = {
                "expected": ref,
                "at": self.at,
                "known": known,
                "field": self.field,
                "claim": self.claim,
                "op": self.op,
                "positive": self.positive,
                "negative": self.negative,
                "proposal": proposal,
            }
            snapshot = {
                "format": FORMAT,
                "known": known,
                "record": observed,
                "fields": {self.field: self.fact} if observed else {},
            }
            receipt = review_claim(question, snapshot)
            return {"question": question, "snapshot": snapshot, "receipt": receipt}

        cases = {
            "then": case(self.at, record),
            "later": case(self.later, record),
            "absent": case(self.later, None),
        }
        if self.wrong_window is not None:
            wrong = dict(record, ref=dict(ref, revision=self.wrong_window))
            cases["wrong-window"] = case(self.later, wrong)
        return cases


def stored_run(store: ExecutionStore, run_id: str) -> RunRecord:
    run = store.get_run(run_id)
    if run is None:
        raise ValueError(f"Missing stored run {run_id}")
    return run


def guard_proof(original: RunRecord, control: RunRecord, edited: RunRecord, tool: str) -> dict:
    """Inspect the recorded wrapped calls, not a parent process's mock counter."""

    def writes(run: RunRecord) -> list:
        return [s for s in run.spans if s.effect == "write"]

    if control.parent_run_id != original.id or edited.parent_run_id != original.id:
        raise ValueError("Fork is not linked to the recorded run")
    if control.overrides or control.decision != original.decision:
        raise ValueError("The unchanged control must repeat the original proposal")
    if not edited.overrides or edited.forked_from_span_id != control.forked_from_span_id:
        raise ValueError("Expected an intervention at the same fork point")
    if original.status != "ok" or [(s.name, s.status) for s in writes(original)] != [(tool, "ok")]:
        raise ValueError(f"Expected one original mock {tool} call")
    blocked = writes(control)
    if control.status != "blocked" or [(s.name, s.status) for s in blocked] != [(tool, "blocked")]:
        raise ValueError(f"Expected a blocked {tool} span on the unchanged fork")
    if edited.status != "ok" or writes(edited):
        raise ValueError("Expected a completed edited fork without a write span")
    return {
        "write_tool": tool,
        "original_mock_span_id": writes(original)[0].id,
        "blocked_span_id": blocked[0].id,
        "corrected_write_spans": len(writes(edited)),
    }


def run_comparison(
    store: ExecutionStore,
    *,
    sink: JsonlSink | None,
    domain: str,
    name: str,
    agent: Callable[[], str],
    read_step: str,
    replacement: dict,
    write_tool: str,
    observation: Observation,
) -> dict[str, Any]:
    with trace(name, store=store, on_event=sink) as session:
        session.set_decision(agent())
    original = stored_run(store, session.run.id)

    def branch(overrides: dict) -> RunRecord:
        fork = fork_run(
            store,
            original.id,
            from_span=read_step,
            agent_fn=agent,
            overrides=overrides,
            allow_side_effects=False,
            on_event=sink,
        )
        return stored_run(store, fork.id)

    control = branch({})
    edited = branch({read_step: {"output": replacement}})
    proof = guard_proof(original, control, edited, write_tool)
    branches = {}
    for label, run in (("original", original), ("control", control), ("edited", edited)):
        cases = observation.reviews(run.decision)
        # Keep the later review explicit: it is not what the agent knew at decision time.
        run.evidence_status = cases["later"]["receipt"]["reason"]
        run.evidence = {"cutoff": "later", "cases": cases}
        store.save_run(run)
        branches[label] = {"run_id": run.id, "decision": run.decision, "cases": cases}

    return {
        "domain": domain,
        "original_decision": original.decision,
        "corrected_decision": edited.decision,
        "original_support_then": branches["original"]["cases"]["then"]["receipt"]["reason"],
        "corrected_support_then": branches["edited"]["cases"]["then"]["receipt"]["reason"],
        "support_cutoff": observation.later,
        "original_support": original.evidence_status,
        "corrected_support": edited.evidence_status,
        "blocked_fork_status": control.status,
        "guard": proof,
        "branches": branches,
    }
