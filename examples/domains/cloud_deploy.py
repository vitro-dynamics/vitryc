"""Cloud / DevOps: production canary promotion with SLO budget verification & write guard."""

from __future__ import annotations

from typing import Any

from vitryc import ExecutionStore, JsonlSink, fork_run, tool, trace
from vitryc.execution import current_session
from vitryc.sdk.claims import FORMAT, review_claim

_LIVE_PROMOTIONS: list[dict[str, Any]] = []


@tool(kind="retrieval", effect="read")
def fetch_release(service: str) -> dict[str, Any]:
    return {"service": service, "canary_sha": "sha-9a81f", "target_pct": 100}


@tool(kind="retrieval", effect="read")
def read_canary_health(service: str) -> dict[str, Any]:
    # Partial health probe missed regional 5xx spike (reports 2 bps error rate).
    return {"error_rate_bps": 2, "probe": "us-east-only"}


@tool(kind="model", effect="read")
def rollout_decide(context: dict[str, Any], model: str = "openai/sre-fixture") -> dict[str, Any]:
    healthy = context["error_rate_bps"] <= 10
    return {"decision": "promote_100" if healthy else "rollback_canary", "model": model}


@tool(kind="tool", effect="write")
def promote_traffic(service: str, canary_sha: str, target_pct: int) -> dict[str, Any]:
    entry = {"service": service, "canary_sha": canary_sha, "target_pct": target_pct}
    _LIVE_PROMOTIONS.append(entry)
    return {"status": "promoted", **entry}


def run_agent() -> str:
    rel = fetch_release("checkout-api")
    health = read_canary_health(rel["service"])
    decision = rollout_decide(context={**rel, **health})["decision"]
    if decision == "promote_100":
        promote_traffic(rel["service"], rel["canary_sha"], rel["target_pct"])
    session = current_session()
    if session is not None:
        session.set_decision(decision)
    return decision


def run_playbook(store: ExecutionStore, *, sink: JsonlSink | None = None) -> dict[str, Any]:
    _LIVE_PROMOTIONS.clear()
    with trace("cloud-canary-deploy", store=store, on_event=sink) as orig:
        orig.set_decision(run_agent())
    writes_after_orig = len(_LIVE_PROMOTIONS)

    def check_decision(run_id: str, proposal: str) -> dict[str, Any]:
        ref = {"source": "global-slo-aggregator", "subject": run_id, "revision": "slo-window-9"}
        # Direction is `claim op fields[field]`: 10 < 47 (error rate > 10 bps -> rollback).
        request = {
            "expected": ref,
            "at": 100,
            "known": 105,
            "field": "error_rate_bps",
            "op": "lt",
            "claim": 10,
            "positive": "rollback_canary",
            "negative": "promote_100",
            "proposal": proposal,
        }
        snapshot = {
            "format": FORMAT,
            "known": 105,
            "record": {"ref": ref, "valid_from": 90, "valid_until": 120, "seen": 102, "revocation": None},
            "fields": {"error_rate_bps": 47},
        }
        return review_claim(request, snapshot)

    blocked_fork = fork_run(
        store,
        orig.run.id,
        from_span="read_canary_health",
        agent_fn=run_agent,
        overrides={},
        allow_side_effects=False,
        on_event=sink,
    )
    corrected_fork = fork_run(
        store,
        orig.run.id,
        from_span="read_canary_health",
        agent_fn=run_agent,
        overrides={"read_canary_health": {"output": {"error_rate_bps": 47, "probe": "global"}}},
        allow_side_effects=False,
        on_event=sink,
    )
    orig_review = check_decision(orig.run.id, str(orig.run.decision))
    fork_review = check_decision(corrected_fork.id, str(corrected_fork.decision))
    return {
        "domain": "cloud_production_deploy",
        "original_decision": orig.run.decision,
        "original_support": orig_review["reason"],
        "blocked_fork_status": blocked_fork.status,
        "corrected_decision": corrected_fork.decision,
        "corrected_support": fork_review["reason"],
        "guarded_live_writes": len(_LIVE_PROMOTIONS) - writes_after_orig,
    }
