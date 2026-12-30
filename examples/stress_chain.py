"""20-step production agent chain stress benchmark and registered Studio runner.

Demonstrates Vitryc on realistic deep traces (20 spans across context hydration,
multi-region canary telemetry, 4 model steps, pre-flight guardrails, and a wrapped
production write) where ONE buried read (step #8: `fetch_canary_error_budget`)
silently returns a stale regional value and causes a wrong "promote" decision.

Run inside Docker:
    make py CMD="-m examples.stress_chain --chains 5"
"""

from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from typing import Any

import vitryc
from vitryc.execution import RUNNERS, ExecutionStore, current_session, fork_run, tool, trace
from vitryc.sdk.suggest import auto_localize, suggest_fixes

RUNNER_NAME = "stress-chain-20"


# --- Stage 1: Context & Policy Hydration (Steps 0-4) ---
@tool(kind="retrieval", effect="read")
def load_change_ticket(release_id: str = "rel-2026-12-30") -> dict[str, Any]:
    return {"release_id": release_id, "service": "checkout-api", "sha": "9a81f2c", "tier": "tier-0"}


@tool(kind="retrieval", effect="read")
def fetch_git_diff_summary(sha: str) -> dict[str, Any]:
    return {"sha": sha, "files_changed": 14, "touches_payments": True, "migrations": 0}


@tool(kind="retrieval", effect="read")
def fetch_service_topology(service: str) -> dict[str, Any]:
    return {"service": service, "regions": ["us-east", "us-west", "eu-west"], "replicas": 24}


@tool(kind="retrieval", effect="read")
def load_slo_policy(tier: str) -> dict[str, Any]:
    return {"tier": tier, "max_error_rate_bps": 10, "max_p99_ms": 250, "require_global_probe": True}


@tool(kind="retrieval", effect="read")
def fetch_recent_incidents(service: str) -> list[dict[str, Any]]:
    return [{"id": "INC-4012", "service": service, "severity": "sev3", "status": "resolved"}]


# --- Stage 2: Multi-Region Telemetry & Canary Probes (Steps 5-11) ---
@tool(kind="retrieval", effect="read")
def probe_us_east(service: str) -> dict[str, Any]:
    return {"region": "us-east", "error_rate_bps": 2, "p99_ms": 112, "healthy": True}


@tool(kind="retrieval", effect="read")
def probe_us_west(service: str) -> dict[str, Any]:
    return {"region": "us-west", "error_rate_bps": 3, "p99_ms": 124, "healthy": True}


@tool(kind="retrieval", effect="read")
def probe_eu_west(service: str) -> dict[str, Any]:
    return {"region": "eu-west", "error_rate_bps": 4, "p99_ms": 141, "healthy": True}


@tool(kind="retrieval", effect="read")
def fetch_canary_error_budget(service: str) -> dict[str, Any]:
    """Buried stale read (Step #8 of 20): returns cached regional reading instead of live global 48 bps."""
    return {"service": service, "error_rate_bps": 3, "status": "within_budget", "source": "stale-regional-cache"}


@tool(kind="retrieval", effect="read")
def fetch_db_saturation(service: str) -> dict[str, Any]:
    return {"service": service, "cpu_pct": 38, "connections_pct": 44, "replica_lag_ms": 12}


@tool(kind="retrieval", effect="read")
def check_freeze_window(release_id: str) -> dict[str, Any]:
    return {"release_id": release_id, "freeze_active": False, "window": "standard"}


@tool(kind="retrieval", effect="read")
def fetch_dependency_health(service: str) -> dict[str, Any]:
    return {"service": service, "stripe": "ok", "redis": "ok", "postgres": "ok"}


# --- Stage 3: Multi-Model Reasoning & Risk Scoring (Steps 12-17) ---
@tool(kind="model", effect="read")
def summarize_telemetry(*, model: str, context: dict[str, Any]) -> dict[str, Any]:
    bps = int(context["budget"].get("error_rate_bps", 0))
    return {
        "model": model,
        "summary": f"Observed canary error_rate_bps={bps} across 3 regions",
        "error_rate_bps": bps,
    }


@tool(kind="model", effect="read")
def evaluate_blast_radius(*, model: str, context: dict[str, Any]) -> dict[str, Any]:
    bps = int(context["summary"]["error_rate_bps"])
    return {
        "model": model,
        "blast_radius": "high" if bps > context["policy"]["max_error_rate_bps"] else "low",
        "touches_payments": context["diff"]["touches_payments"],
    }


@tool(kind="model", effect="read")
def draft_rollout_plan(*, model: str, context: dict[str, Any]) -> dict[str, Any]:
    action = "rollback" if context["blast_radius"] == "high" else "promote"
    return {"model": model, "proposed_action": action, "waves": [10, 50, 100]}


@tool(kind="retrieval", effect="read")
def verify_approvals(release_id: str) -> dict[str, Any]:
    return {"release_id": release_id, "approvals": 2, "required": 2, "signed": True}


@tool(kind="retrieval", effect="read")
def check_rollback_readiness(service: str) -> dict[str, Any]:
    return {"service": service, "previous_image": "checkout-api:9a70e1b", "ready": True}


@tool(kind="model", effect="read")
def score_release_risk(*, model: str, context: dict[str, Any]) -> dict[str, Any]:
    action = context["plan"]["proposed_action"]
    return {
        "model": model,
        "decision": action,
        "confidence": 0.94 if action == "promote" else 0.98,
    }


# --- Stage 4: Audit & Wrapped Write Boundary (Steps 18-19) ---
@tool(kind="tool", effect="read")
def record_audit_intent(release_id: str, decision: str) -> dict[str, Any]:
    return {"release_id": release_id, "intent": decision, "recorded": True}


@tool(kind="tool", effect="write")
def promote_production_traffic(service: str, sha: str, percent: int = 100) -> dict[str, Any]:
    return {"service": service, "sha": sha, "percent": percent, "promoted": True}


def run() -> str:
    """Execute the full 20-step production deployment chain."""
    ticket = load_change_ticket()
    diff = fetch_git_diff_summary(ticket["sha"])
    topo = fetch_service_topology(ticket["service"])
    policy = load_slo_policy(ticket["tier"])
    incidents = fetch_recent_incidents(ticket["service"])

    east = probe_us_east(ticket["service"])
    west = probe_us_west(ticket["service"])
    eu = probe_eu_west(ticket["service"])
    budget = fetch_canary_error_budget(ticket["service"])
    db = fetch_db_saturation(ticket["service"])
    freeze = check_freeze_window(ticket["release_id"])
    deps = fetch_dependency_health(ticket["service"])

    summary = summarize_telemetry(
        model="claude-sonnet-4-6",
        context={"regions": [east, west, eu], "budget": budget, "db": db, "topo": topo},
    )
    blast = evaluate_blast_radius(
        model="claude-sonnet-4-6",
        context={"summary": summary, "policy": policy, "diff": diff, "incidents": incidents},
    )
    plan = draft_rollout_plan(
        model="claude-sonnet-4-6",
        context={"blast_radius": blast["blast_radius"], "freeze": freeze, "deps": deps},
    )
    approvals = verify_approvals(ticket["release_id"])
    rollback_ready = check_rollback_readiness(ticket["service"])
    scored = score_release_risk(
        model="claude-sonnet-4-6",
        context={"plan": plan, "approvals": approvals, "rollback_ready": rollback_ready},
    )
    decision = str(scored["decision"])
    record_audit_intent(ticket["release_id"], decision)
    if decision == "promote":
        promote_production_traffic(ticket["service"], ticket["sha"], 100)

    # Independent system-of-record evidence at known=30: global SLO error rate is 48 bps (> 10 bps limit).
    expected = "rollback"
    finding = "clear" if decision == expected else "violation"
    session = current_session()
    if session is not None:
        session.set_decision(decision)
        session.attach_evidence(
            finding,
            {
                "question": "Does the rollout decision comply with global SLO error budget (<= 10 bps)?",
                "expected_decision": expected,
                "field": "error_rate_bps",
                "claim": budget.get("error_rate_bps"),
                "fact": 48,
                "expected_facts": {"error_rate_bps": 48, "status": "exhausted"},
                "limit_bps": 10,
                "at": 20,
                "known": 30,
            },
        )
    return decision


# Register for Studio / GraphQL guarded forks
RUNNERS.register(RUNNER_NAME, run)


def record(store: ExecutionStore) -> str:
    with trace(RUNNER_NAME, store=store, metadata={"chain_length": 20, "tier": "tier-0"}) as s:
        run()
    return s.run.id


def run_stress(chains: int = 5) -> dict[str, Any]:
    """Stress-test N independent 20-step chains with auto-localization and nested guarded forks."""
    # Always pass the importable module symbol (never __main__.run) to the process-isolated fork guard.
    from examples.stress_chain import run as importable_run

    started = time.perf_counter()
    results: list[dict[str, Any]] = []
    with TemporaryDirectory() as tmp, closing(ExecutionStore(Path(tmp) / "stress.sqlite3")) as store:
        for i in range(chains):
            t0 = time.perf_counter()
            run_id = record(store)
            root = store.get_run(run_id)
            assert root is not None
            assert len(root.spans) == 20, f"Expected 20 spans, got {len(root.spans)}"

            # 1. Automated suspect ranking + guarded localization (0 live writes)
            loc = auto_localize(store, run_id, agent_fn=importable_run, max_candidates=3)
            confirmed = loc["confirmed"]
            assert confirmed is not None, f"Auto-localize failed on chain {i}: {loc}"
            assert confirmed["name"] == "fetch_canary_error_budget"
            assert confirmed["seq"] == 8
            assert confirmed["replayed_steps"] == 8
            assert confirmed["fork_decision"] == "rollback"
            assert confirmed["fork_evidence"] == "clear"
            assert confirmed["blocked_writes"] == 0  # rollback skips promote_production_traffic entirely

            # 2. Verify unchanged guarded fork hits and blocks the wrapped write at step #19!
            unchanged = fork_run(
                store,
                run_id,
                from_span="fetch_canary_error_budget",
                agent_fn=importable_run,
                overrides={},
                allow_side_effects=False,
            )
            blocked = [s for s in unchanged.spans if s.effect == "write" and s.status == "blocked"]
            assert unchanged.status == "blocked" and len(blocked) == 1
            assert blocked[0].name == "promote_production_traffic"

            # 3. Verify a nested fork from step #14 (depth-2 chain) stays guarded
            nested = fork_run(
                store,
                confirmed["fork_run_id"],
                from_span="draft_rollout_plan",
                agent_fn=importable_run,
                overrides={"draft_rollout_plan": {"output": {"model": "claude-sonnet-4-6", "proposed_action": "promote", "waves": [100]}}},
                allow_side_effects=False,
            )
            nested_blocked = [s for s in nested.spans if s.effect == "write" and s.status == "blocked"]
            assert nested.status == "blocked" and len(nested_blocked) == 1

            results.append(
                {
                    "chain": i + 1,
                    "root_run_id": run_id,
                    "spans": len(root.spans),
                    "top_suspect": f"#{confirmed['seq']} {confirmed['name']}",
                    "replayed_steps": confirmed["replayed_steps"],
                    "unchanged_write_blocked": blocked[0].name,
                    "nested_write_blocked": nested_blocked[0].name,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
                }
            )
    return {
        "chains": chains,
        "spans_per_chain": 20,
        "total_runs_created": chains * 4,
        "total_elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
        "all_localized_at_step_8": all(r["top_suspect"] == "#8 fetch_canary_error_budget" for r in results),
        "live_writes_executed": 0,
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chains", type=int, default=5, help="Number of 20-step chains to stress test")
    args = parser.parse_args(argv)
    report = run_stress(chains=max(1, args.chains))
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
