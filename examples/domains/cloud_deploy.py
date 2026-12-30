"""Cloud / DevOps: production canary promotion with SLO budget verification & write guard."""

from __future__ import annotations

from typing import Any

from examples.domains._comparison import Observation, run_comparison
from vitryc import ExecutionStore, JsonlSink, tool
from vitryc.execution import current_session


OBSERVATION = Observation(
    source="global-slo-aggregator",
    subject="checkout-api:sha-9a81f",
    revision="slo-window-9",
    at=100,
    seen=102,
    later=105,
    valid_from=90,
    valid_until=120,
    field="error_rate_bps",
    fact=47,
    claim=10,
    op="lt",  # claim < observed rate
    positive="rollback_canary",
    negative="promote_100",
    wrong_window="slo-window-8",
)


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
    return {"status": "promoted", **entry}


def run_agent() -> str:
    rel = fetch_release("checkout-api")
    health = read_canary_health(rel["service"])
    decision = rollout_decide(context={**rel, **health})["decision"]
    session = current_session()
    if session is not None:
        session.set_decision(decision)
    if decision == "promote_100":
        promote_traffic(rel["service"], rel["canary_sha"], rel["target_pct"])
    return decision


def run_playbook(store: ExecutionStore, *, sink: JsonlSink | None = None) -> dict[str, Any]:
    return run_comparison(
        store,
        sink=sink,
        domain="cloud_production_deploy",
        name="cloud-canary-deploy",
        agent=run_agent,
        read_step="read_canary_health",
        write_tool="promote_traffic",
        replacement={"error_rate_bps": 47, "probe": "global"},
        observation=OBSERVATION,
    )
