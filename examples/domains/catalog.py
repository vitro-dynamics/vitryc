"""Unified 10 High-Impact Domain Playbooks for Vitryc.

Demonstrates one DRY, declarative playbook pattern across 10 regulated and
high-consequence industries:
  1. Healthcare        · clinical-triage
  2. Finance           · treasury-wire
  3. DevOps            · cloud-deploy
  4. Legal             · contract-compliance
  5. E-Commerce        · refund-dispute
  6. Payments          · payment-review
  7. Software Release  · publish-gate
  8. Logistics         · cold-chain
  9. Supply Chain      · warehouse-dispatch
 10. Governance        · report-scope

Every domain defines its business rule with the fluent `Contract` / `Policy` / `Rule`
builder, runs a recorded failure + write-locked safe replay (`0` live writes), and
evaluates its before/after outcome against the contract in 3-valued fail-closed mode.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import vitryc
from vitryc import Contract, ExecutionStore, Intervention, Policy, Rule, SideEffectBlocked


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
    contract_spec: dict[str, Any]
    evidence_source: str

    def run(self, store: ExecutionStore, *, sink: Any = None) -> dict[str, Any]:
        live_writes = 0
        bp = self

        @vitryc.tool(name=bp.read_step, kind="retrieval", effect="read")
        def fetch_record() -> dict[str, Any]:
            return dict(bp.bad_input)

        @vitryc.tool(name=bp.write_tool, kind="tool", effect="write")
        def execute_action(payload: dict[str, Any]) -> dict[str, Any]:
            nonlocal live_writes
            live_writes += 1
            return {"executed": True, "payload": payload}

        def agent() -> str:
            record = fetch_record()
            verdict = bp.policy.evaluate(record)["status"]
            if verdict == "clear":
                try:
                    execute_action(record)
                except SideEffectBlocked:
                    return "blocked_safely"
                return "executed"
            return "held_for_review"

        with vitryc.trace(bp.id, store=store, on_event=sink) as orig:
            orig.set_decision(agent())
            orig_verdict = bp.policy.evaluate(bp.bad_input)["status"]

        iv = Intervention.tool(bp.read_step, output=bp.fixed_input)
        forked = vitryc.fork_run(
            store,
            orig.run.id,
            from_span=bp.read_step,
            agent_fn=agent,
            unsafe_in_process=True,
            overrides=iv.to_override(),
            allow_side_effects=False,
        )
        fixed_verdict = bp.policy.evaluate(bp.fixed_input)["status"]
        blocked_spans = [s for s in forked.spans if s.status == "blocked"]

        return {
            "domain": bp.id,
            "industry": bp.industry,
            "title": bp.title,
            "policy_description": bp.policy.description,
            "evidence_source": bp.evidence_source,
            "write_tool": bp.write_tool,
            "original_verdict": orig_verdict,
            "forked_verdict": fixed_verdict,
            "original_support": "contradicted" if orig_verdict == "violation" else "supported",
            "corrected_support": "supported" if fixed_verdict == "clear" else "contradicted",
            "blocked_fork_status": "blocked" if blocked_spans else "ok",
            "original_decision": orig.run.decision,
            "forked_decision": forked.decision,
            "guarded_live_writes": live_writes,
            "write_blocked": bool(blocked_spans),
        }


def _simple_contract(cid: str, desc: str, policy_name: str, policy: Policy, step: str, agent: str) -> dict[str, Any]:
    return (
        Contract(cid, description=desc)
        .policy(policy_name, policy)
        .step(step, agent=agent, policy=policy_name)
        .target(step)
        .build()
    )


def build_ten_domains() -> tuple[DomainBlueprint, ...]:
    specs: list[tuple[str, str, str, str, str, Policy, dict[str, Any], dict[str, Any], str]] = [
        (
            "clinical-triage",
            "Healthcare",
            "Clinical Triage & Dosage Safety",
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
            "Treasury Wire Limit & Dual Approval",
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
            Policy(Rule.le("Error rate below budget", "error_bps", "max_bps"), known={"max_bps": 50}),
            {"error_bps": 190},
            {"error_bps": 12},
            "Prometheus SLO telemetry",
        ),
        (
            "contract-compliance",
            "Legal",
            "MSA Clause & Sanctions Approval",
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
            "Signed Artifact Publish Gate",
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
            contract_spec=_simple_contract(f"{cid}-v1", title, "rule", pol, "verify", industry),
            evidence_source=src,
        )
        for cid, industry, title, read_step, write_tool, pol, bad_in, fix_in, src in specs
    )


TEN_DOMAINS: tuple[DomainBlueprint, ...] = build_ten_domains()
