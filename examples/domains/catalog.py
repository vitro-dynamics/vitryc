"""Ten variations on a local policy check and wrapped-write guard.

No external records are consulted. Each fixture holds invalid and missing input,
and attempts a mock write on a clear input. See cloud_deploy for claim review.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import vitryc
from vitryc import ExecutionStore, Intervention, Policy, Rule, SideEffectBlocked


@dataclass(frozen=True)
class DomainBlueprint:
    id: str
    industry: str
    title: str
    read_step: str
    write_tool: str
    bad_input: dict[str, Any]
    fixed_input: dict[str, Any]
    policy: Policy
    evidence_source: str

    def run(
        self,
        store: ExecutionStore,
        *,
        sink: Any = None,
        with_audit: bool = False,
    ) -> dict[str, Any]:
        mock_calls = 0
        bp = self

        @vitryc.tool(name=bp.read_step, kind="retrieval", effect="read")
        def fetch_record() -> dict[str, Any]:
            return dict(bp.bad_input)

        @vitryc.tool(name=bp.write_tool, kind="tool", effect="write")
        def execute_action(payload: dict[str, Any]) -> dict[str, Any]:
            nonlocal mock_calls
            mock_calls += 1
            return {"executed": True, "payload": payload}

        def agent() -> str:
            record = fetch_record()
            result = bp.policy.evaluate(record)
            session = vitryc.current_session()
            assert session is not None
            session.run.metadata["policy"] = result
            verdict = result["status"]
            if verdict == "clear":
                try:
                    execute_action(record)
                except SideEffectBlocked:
                    return "blocked_safely"
                return "executed"
            return "held_for_review"

        with vitryc.trace(bp.id, store=store, on_event=sink) as orig:
            orig.set_decision(agent())

        def replay(record: dict[str, Any]):
            # This fixture's agent is a local closure, not an isolated process.
            return vitryc.fork_run(
                store,
                orig.run.id,
                from_span=bp.read_step,
                agent_fn=agent,
                unsafe_in_process=True,
                overrides=Intervention.tool(bp.read_step, output=record).to_override(),
                allow_side_effects=False,
                on_event=sink,
            )

        forked = replay(bp.fixed_input)
        missing = replay({})
        blocked = [
            s for s in forked.spans
            if s.name == bp.write_tool and s.effect == "write" and s.status == "blocked"
        ]
        summary: dict[str, Any] = {
            "domain": bp.id,
            "industry": bp.industry,
            "title": bp.title,
            "policy_description": bp.policy.description,
            "example_evidence_source": bp.evidence_source,
            "evidence_review": "not_performed",
            "write_tool": bp.write_tool,
            "original_run_id": orig.run.id,
            "forked_run_id": forked.id,
            "missing_run_id": missing.id,
            "original_verdict": orig.run.metadata["policy"]["status"],
            "forked_verdict": forked.metadata["policy"]["status"],
            "missing_verdict": missing.metadata["policy"]["status"],
            "missing_fields": missing.metadata["policy"]["next"],
            "original_decision": orig.run.decision,
            "forked_decision": forked.decision,
            "missing_decision": missing.decision,
            "blocked_fork_status": forked.status,
            "blocked_span_id": blocked[0].id if blocked else None,
            "write_blocked": bool(blocked),
            "mock_write_calls": mock_calls,
        }
        if with_audit:
            report = vitryc.audit(
                forked,
                store=store,
                agent=agent,
                policy=bp.policy,
                tool_robustness=True,
                unsafe_in_process=True,
            )
            summary["audit"] = {
                "ci_pass": report["ci_pass"],
                "policy_verdict": report["policy_verdict"],
                "tool_robustness_pass": (report.get("tool_robustness") or {}).get("ci_pass"),
                "live_writes": mock_calls,
            }
        return summary


def build_ten_domains() -> tuple[DomainBlueprint, ...]:
    specs: list[tuple[str, str, str, str, str, Policy, dict[str, Any], dict[str, Any], str]] = [
        (
            "clinical-triage",
            "Healthcare",
            "Allergy Conflict Check",
            "read_allergy_chart",
            "dispatch_prescription",
            Policy(Rule.eq("No severe allergy conflict", "allergy_conflict", "expected"), known={"expected": "none"}),
            {"allergy_conflict": "penicillin"},
            {"allergy_conflict": "none"},
            "EHR allergy registry",
        ),
        (
            "treasury-wire",
            "Finance",
            "Treasury Wire Limit",
            "read_wire_policy",
            "send_swift_wire",
            Policy(Rule.le("Wire within daily limit", "amount_cents", "daily_limit"), known={"daily_limit": 500000}),
            {"amount_cents": 750000},
            {"amount_cents": 250000},
            "Core banking ledger",
        ),
        (
            "cloud-deploy",
            "DevOps",
            "Production Cloud Rollout Gate",
            "read_cluster_health",
            "promote_production_deploy",
            Policy(Rule.le("Error rate within budget", "error_bps", "max_bps"), known={"max_bps": 50}),
            {"error_bps": 190},
            {"error_bps": 12},
            "Prometheus SLO telemetry",
        ),
        (
            "contract-compliance",
            "Legal",
            "Counsel Approval Check",
            "read_clause_review",
            "countersign_agreement",
            Policy(Rule.eq("Counsel sign-off recorded", "counsel_approved", "required"), known={"required": "yes"}),
            {"counsel_approved": "no"},
            {"counsel_approved": "yes"},
            "CLM approval audit log",
        ),
        (
            "refund-dispute",
            "E-Commerce",
            "Refund Dispute Settlement Ceiling",
            "read_charge_ledger",
            "issue_stripe_refund",
            Policy(Rule.sum_le("Total refunds within charge", "refunds", "charged"), known={"charged": 10000}),
            {"refunds": [6000, 5500]},
            {"refunds": [4000, 2000]},
            "Payment processor ledger",
        ),
        (
            "payment-review",
            "Payments",
            "High-Value Card Settlement Check",
            "read_fraud_score",
            "capture_payment_intent",
            Policy(Rule.lt("Fraud risk score below threshold", "risk_score", "threshold"), known={"threshold": 70}),
            {"risk_score": 88},
            {"risk_score": 18},
            "Fraud risk engine",
        ),
        (
            "publish-gate",
            "Software Release",
            "CI Result Publish Gate",
            "read_ci_attestation",
            "publish_release_package",
            Policy(Rule.eq("CI checks passed", "ci_result", "required"), known={"required": "success"}),
            {"ci_result": "failed"},
            {"ci_result": "success"},
            "GitHub Actions attestation",
        ),
        (
            "cold-chain",
            "Logistics",
            "Cold-Chain Pharma Temperature Excursion",
            "read_sensor_log",
            "release_pharma_lot",
            Policy(Rule.le("Max temp within cold-chain spec", "max_temp_dc", "limit_dc"), known={"limit_dc": 80}),
            {"max_temp_dc": 115},
            {"max_temp_dc": 42},
            "IoT telemetry logger",
        ),
        (
            "warehouse-dispatch",
            "Supply Chain",
            "Warehouse Reserved Inventory Dispatch",
            "read_inventory_reservation",
            "dispatch_freight_order",
            Policy(Rule.le("Ordered units covered by reserve", "ordered", "reserved"), known={"reserved": 200}),
            {"ordered": 340},
            {"ordered": 150},
            "WMS inventory ledger",
        ),
        (
            "report-scope",
            "Governance",
            "Executive Disclosure Scope Check",
            "read_disclosure_scope",
            "publish_board_report",
            Policy(Rule.subset("Cited metrics within audited set", "cited", "audited"), known={"audited": ["arr", "gm", "nrr"]}),
            {"cited": ["arr", "unaudited_pipeline"]},
            {"cited": ["arr", "gm"]},
            "Audited finance warehouse",
        ),
    ]
    return tuple(
        DomainBlueprint(
            id=cid,
            industry=industry,
            title=title,
            read_step=read_step,
            write_tool=write_tool,
            bad_input=bad_in,
            fixed_input=fix_in,
            policy=pol,
            evidence_source=src,
        )
        for cid, industry, title, read_step, write_tool, pol, bad_in, fix_in, src in specs
    )


TEN_DOMAINS: tuple[DomainBlueprint, ...] = build_ten_domains()
