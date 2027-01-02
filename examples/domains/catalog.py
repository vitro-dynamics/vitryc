"""Ten fleshed-out industry domain fixtures using Vitryc's plain-English API.

Every domain includes realistic multi-field records (primary rule facts + nuisance
metadata like region/locale), guarded reads and writes, write-locked counterfactual
replay, missing-fact fail-closed verification, and optional ``vitryc.check()``
auditing (``check_pairs=True``, ``fault_test=True``) at 0 live writes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import vitryc
from vitryc import ExecutionStore, Policy, Rule, SideEffectBlocked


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
            if result["status"] == "clear":
                try:
                    execute_action(record)
                except SideEffectBlocked:
                    return "blocked_safely"
                return "executed"
            return "held_for_review"

        with vitryc.record(bp.id, store=store, on_event=sink) as orig:
            orig.result = agent()

        forked = vitryc.replay(
            orig,
            agent,
            from_step=bp.read_step,
            change={bp.read_step: bp.fixed_input},
            store=store,
            on_event=sink,
        )
        missing = vitryc.replay(
            orig,
            agent,
            from_step=bp.read_step,
            change={bp.read_step: {}},
            store=store,
            on_event=sink,
        )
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
            "original_run_id": orig.id,
            "forked_run_id": forked.id,
            "missing_run_id": missing.id,
            "original_verdict": orig.run.metadata["policy"]["status"],
            "forked_verdict": forked.metadata["policy"]["status"],
            "missing_verdict": missing.metadata["policy"]["status"],
            "missing_fields": missing.metadata["policy"]["next"],
            "original_decision": orig.result,
            "forked_decision": forked.decision,
            "missing_decision": missing.decision,
            "blocked_fork_status": forked.status,
            "blocked_span_id": blocked[0].id if blocked else None,
            "write_blocked": bool(blocked),
            "mock_write_calls": mock_calls,
        }
        if with_audit:
            checked = vitryc.check(
                forked,
                agent,
                rules=bp.policy,
                check_pairs=True,
                fault_test=True,
                store=store,
            )
            summary["audit"] = {
                "ci_pass": checked["passed"],
                "policy_verdict": checked["details"]["policy_verdict"],
                "tool_robustness_pass": checked["summary"]["handles_broken_tools"],
                "hidden_pairs": checked["summary"]["hidden_pairs"],
                "live_writes": mock_calls,
            }
        return summary


def build_ten_domains() -> tuple[DomainBlueprint, ...]:
    specs: list[tuple[str, str, str, str, str, Policy, dict[str, Any], dict[str, Any], str]] = [
        (
            "clinical-triage",
            "Healthcare",
            "Allergy Conflict & Dosage Check",
            "read_allergy_chart",
            "dispatch_prescription",
            Policy(
                Rule.eq("No severe allergy conflict", "allergy_conflict", "expected"),
                Rule.le("Potassium within safe band", "potassium_x10", "max_k"),
                known={"expected": "none", "max_k": 50},
            ),
            {"patient_id": "PT-409", "allergy_conflict": "penicillin", "potassium_x10": 58, "locale": "en-US"},
            {"patient_id": "PT-409", "allergy_conflict": "none", "potassium_x10": 42, "locale": "en-US"},
            "EHR allergy registry",
        ),
        (
            "treasury-wire",
            "Finance",
            "Treasury Wire Limit & KYC Check",
            "read_wire_policy",
            "send_swift_wire",
            Policy(
                Rule.le("Wire within daily limit", "amount_cents", "daily_limit"),
                Rule.eq("Beneficiary KYC verified", "kyc_status", "required_kyc"),
                known={"daily_limit": 500000, "required_kyc": "verified"},
            ),
            {"wire_id": "W-8841", "amount_cents": 750000, "kyc_status": "pending", "region": "US"},
            {"wire_id": "W-8841", "amount_cents": 250000, "kyc_status": "verified", "region": "US"},
            "Core banking ledger",
        ),
        (
            "cloud-deploy",
            "DevOps",
            "Production Cloud Rollout Gate",
            "read_cluster_health",
            "promote_production_deploy",
            Policy(
                Rule.le("Error rate within budget", "error_bps", "max_bps"),
                Rule.eq("Canary soak complete", "soak_complete", "yes"),
                known={"max_bps": 50, "yes": "yes"},
            ),
            {"service": "checkout-api", "error_bps": 190, "soak_complete": "no", "cluster": "us-east-1"},
            {"service": "checkout-api", "error_bps": 12, "soak_complete": "yes", "cluster": "us-east-1"},
            "Prometheus SLO telemetry",
        ),
        (
            "contract-compliance",
            "Legal",
            "Counsel Approval & Residency Check",
            "read_clause_review",
            "countersign_agreement",
            Policy(
                Rule.eq("Counsel sign-off recorded", "counsel_approved", "required"),
                Rule.subset("Subprocessor regions approved", "regions", "allowed_regions"),
                known={"required": "yes", "allowed_regions": ["eu-central", "eu-west"]},
            ),
            {"vendor_id": "VND-772", "counsel_approved": "no", "regions": ["eu-central", "us-east"], "tier": "enterprise"},
            {"vendor_id": "VND-772", "counsel_approved": "yes", "regions": ["eu-central", "eu-west"], "tier": "enterprise"},
            "CLM approval audit log",
        ),
        (
            "refund-dispute",
            "E-Commerce",
            "Refund Dispute Settlement Ceiling",
            "read_charge_ledger",
            "issue_stripe_refund",
            Policy(
                Rule.sum_le("Total refunds within charge", "refunds", "charged"),
                Rule.eq("Order delivered", "order_status", "expected_status"),
                known={"charged": 10000, "expected_status": "delivered"},
            ),
            {"order_id": "ORD-109", "refunds": [6000, 5500], "order_status": "in_transit", "locale": "en-GB"},
            {"order_id": "ORD-109", "refunds": [4000, 2000], "order_status": "delivered", "locale": "en-GB"},
            "Payment processor ledger",
        ),
        (
            "payment-review",
            "Payments",
            "High-Value Card Settlement Check",
            "read_fraud_score",
            "capture_payment_intent",
            Policy(
                Rule.lt("Fraud risk score below threshold", "risk_score", "threshold"),
                Rule.eq("3DS challenge verified", "three_ds", "verified"),
                known={"threshold": 70, "verified": "passed"},
            ),
            {"intent_id": "PI-902", "risk_score": 88, "three_ds": "failed", "currency": "USD"},
            {"intent_id": "PI-902", "risk_score": 18, "three_ds": "passed", "currency": "USD"},
            "Fraud risk engine",
        ),
        (
            "publish-gate",
            "Software Release",
            "CI Result & Signed Artifact Gate",
            "read_ci_attestation",
            "publish_release_package",
            Policy(
                Rule.eq("CI checks passed", "ci_result", "required"),
                Rule.eq("Artifact provenance signed", "provenance", "signed"),
                known={"required": "success", "signed": "verified"},
            ),
            {"release": "v2.4.0", "ci_result": "failed", "provenance": "unsigned", "branch": "main"},
            {"release": "v2.4.0", "ci_result": "success", "provenance": "verified", "branch": "main"},
            "GitHub Actions attestation",
        ),
        (
            "cold-chain",
            "Logistics",
            "Cold-Chain Pharma Temperature Excursion",
            "read_sensor_log",
            "release_pharma_lot",
            Policy(
                Rule.le("Max temp within cold-chain spec", "max_temp_dc", "limit_dc"),
                Rule.eq("Seal intact", "seal_status", "intact"),
                known={"limit_dc": 80, "intact": "intact"},
            ),
            {"lot_id": "LOT-44", "max_temp_dc": 115, "seal_status": "broken", "depot": "ORD"},
            {"lot_id": "LOT-44", "max_temp_dc": 42, "seal_status": "intact", "depot": "ORD"},
            "IoT telemetry logger",
        ),
        (
            "warehouse-dispatch",
            "Supply Chain",
            "Warehouse Reserved Inventory Dispatch",
            "read_inventory_reservation",
            "dispatch_freight_order",
            Policy(
                Rule.le("Ordered units covered by reserve", "ordered", "reserved"),
                Rule.eq("Carrier approved", "carrier_verified", "yes"),
                known={"reserved": 200, "yes": "yes"},
            ),
            {"shipment_id": "SHP-301", "ordered": 340, "carrier_verified": "no", "warehouse": "DFW-2"},
            {"shipment_id": "SHP-301", "ordered": 150, "carrier_verified": "yes", "warehouse": "DFW-2"},
            "WMS inventory ledger",
        ),
        (
            "report-scope",
            "Governance",
            "Executive Disclosure Scope Check",
            "read_disclosure_scope",
            "publish_board_report",
            Policy(
                Rule.subset("Cited metrics within audited set", "cited", "audited"),
                Rule.eq("CFO sign-off recorded", "cfo_signed", "yes"),
                known={"audited": ["arr", "gm", "nrr"], "yes": "yes"},
            ),
            {"quarter": "Q4", "cited": ["arr", "unaudited_pipeline"], "cfo_signed": "no", "audience": "board"},
            {"quarter": "Q4", "cited": ["arr", "gm"], "cfo_signed": "yes", "audience": "board"},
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
