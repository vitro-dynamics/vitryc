"""Tests for Vitryc fluent Rule, Policy, Contract, and Intervention builders."""

from dataclasses import dataclass
from typing import Literal, TypedDict
import unittest

import vitryc
from vitryc import Contract, Intervention, Policy, Rule, policy_for


class RuleAndInterventionBuilderTests(unittest.TestCase):
    def test_fluent_contract_compiles_and_evaluates_three_valued(self) -> None:
        limit = Policy(
            Rule.total_at_most("Within daily wire limit", "wires", "daily_limit"),
            known={"daily_limit": 500000},
            description="Ensure cumulative outgoing wires never exceed the approved daily limit.",
        )
        gate = Policy(
            Rule.equals("Dual approval granted", "approved", "required"),
            known={"required": "yes"},
            description="Require dual operator approval before wire release.",
        )
        self.assertIn("cumulative outgoing wires", limit.description)
        self.assertEqual(limit.summary()["description"], limit.description)
        self.assertEqual(Rule.at_least("Min reserve", "reserved", "ordered").to_list(), ["Min reserve", "le", "ordered", "reserved"])
        spec = (
            Contract("treasury-wire-v1", description="Approve wire within daily limit.")
            .policy("limit", limit)
            .policy("gate", gate)
            .step("screen", agent="Sanctions", policy="gate")
            .step("limit", agent="Treasury", policy="limit", requires=["screen"])
            .step("release", agent="WireOps", policy="gate", requires=["limit"])
            .target("release")
            .build()
        )
        self.assertEqual(spec["target"], "release")
        self.assertEqual(limit.evaluate({"wires": [200000, 150000]})["status"], "clear")
        self.assertEqual(limit.evaluate({"wires": [600000]})["status"], "violation")
        self.assertEqual(limit.evaluate({})["status"], "unknown")

    def test_contract_rejects_cycle_and_missing_target(self) -> None:
        gate = Policy(Rule.eq("OK", "ok", "req"), known={"req": "yes"})
        with self.assertRaises(ValueError):
            Contract("no-target", description="Missing target").policy("g", gate).step("a", agent="A", policy="g").build()
        with self.assertRaises(ValueError):
            (
                Contract("cycle", description="Self cycle")
                .policy("g", gate)
                .step("a", agent="A", policy="g", requires=["a"])
                .target("a")
                .build()
            )

    def test_intervention_honest_frontier_vs_open_weight_boundary(self) -> None:
        tool_iv = Intervention.tool("fetch_policy", output={"ceiling": 5000})
        prompt_iv = Intervention.prompt("advise", system="Hold on mismatch")
        model_iv = Intervention.model("advise", provider="claude", model="claude-sonnet-4-6")
        token_iv = Intervention.token("advise", max_tokens=128, temperature=0.0)
        logit_iv = Intervention.logit("qwen_gen", token_id=412, delta=2.4)
        act_iv = Intervention.activation("qwen_gen", layers=(9, 12), scale=1.0)
        weight_iv = Intervention.weight("qwen_gen", adapter="lora-v2")

        for iv in (tool_iv, prompt_iv, model_iv, token_iv):
            self.assertFalse(iv.requires_open_weights)
            iv.validate_for_provider("claude")
            iv.validate_for_provider("openai")
            iv.validate_for_provider("qwen")

        for iv in (logit_iv, act_iv, weight_iv):
            self.assertTrue(iv.requires_open_weights)
            iv.validate_for_provider("qwen")
            iv.validate_for_provider("huggingface")
            with self.assertRaises(ValueError):
                iv.validate_for_provider("claude")
            with self.assertRaises(ValueError):
                iv.validate_for_provider("openai")

        self.assertEqual(tool_iv.to_override(), {"fetch_policy": {"output": {"ceiling": 5000}}})
        self.assertIs(vitryc.Contract, Contract)

    def test_inline_rules_json_loading_and_automatic_pii_scoping(self) -> None:
        wire_policy = Policy(
            Rule.max("amount_cents", 500_000, description="Max $5,000 wire"),
            Rule.min("amount_cents", 100),
            Rule.must_equal("kyc_status", "verified"),
            Rule.must_not_equal("country", "NK"),
            Rule.allowed("currency", ["USD", "EUR"]),
            Rule.total_max("daily_wires", 1_000_000),
        )
        raw_payload = {
            "amount_cents": 250_000,
            "kyc_status": "verified",
            "country": "US",
            "currency": "USD",
            "daily_wires": [100_000, 200_000],
            "customer_ssn": "000-00-0000",  # extra unreferenced PII ignored by default
        }
        self.assertEqual(wire_policy.evaluate(raw_payload)["status"], "clear")
        with self.assertRaises(ValueError):
            wire_policy.evaluate(raw_payload, strict=True)

        bad_payload = {**raw_payload, "amount_cents": 750_000}
        verdict = wire_policy.evaluate(bad_payload)
        self.assertEqual(verdict["status"], "violation")
        failed = [c["check"] for c in verdict["checks"] if c["status"] == "violation"]
        self.assertEqual(failed, ["Max $5,000 wire"])

        missing_payload = {"amount_cents": 250_000}
        unk = wire_policy.evaluate(missing_payload)
        self.assertEqual(unk["status"], "unknown")
        self.assertIn("kyc_status", unk["next"])

        # Round-trip plain JSON/dict policy
        loaded = Policy.from_dict(wire_policy.to_dict())
        self.assertEqual(loaded.evaluate(raw_payload)["status"], "clear")
        self.assertEqual(loaded.evaluate(bad_payload)["status"], "violation")

        # Nonnegative integers enforced eagerly on numeric inline helpers
        with self.assertRaises(ValueError):
            Rule.max("amount_cents", -1)
        with self.assertRaises(ValueError):
            Rule.max("amount_cents", 12.5)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            Rule.min("amount_cents", True)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            Rule.total_max("wires", -10)

    def test_shorthand_policy_presets_and_power_dev_overrides(self) -> None:
        # Level 1: 1-line shorthand dict / kwargs
        wire = vitryc.policy(
            amount_cents={"max": 500_000, "min": 100},
            kyc_status="verified",
            currency=["USD", "EUR"],
            country={"not": "NK"},
            daily_wires={"total_max": 1_000_000},
        )
        ok = {
            "amount_cents": 250_000,
            "kyc_status": "verified",
            "currency": "USD",
            "country": "US",
            "daily_wires": [200_000, 300_000],
        }
        self.assertEqual(wire.evaluate(ok)["status"], "clear")
        self.assertEqual(wire.evaluate({**ok, "amount_cents": 750_000})["status"], "violation")

        # Power-dev override: raise limit for VIP tier + add dual approval without rewriting base rules
        vip = wire.override(amount_cents={"max": 2_500_000}, dual_approval="yes")
        self.assertEqual(vip.evaluate({**ok, "amount_cents": 1_200_000, "dual_approval": "yes"})["status"], "clear")
        self.assertEqual(vip.evaluate({**ok, "amount_cents": 1_200_000})["status"], "unknown")

        # Relax one check cleanly with .drop()
        relaxed = vip.drop("country")
        self.assertEqual(
            relaxed.evaluate({**ok, "amount_cents": 1_200_000, "dual_approval": "yes", "country": "NK"})["status"],
            "clear",
        )

        # Starter domain presets with 1-line overrides
        pay = vitryc.policies.payments(max_amount_cents=1_000_000, currencies=["USD", "GBP"])
        self.assertEqual(
            pay.evaluate({"amount_cents": 900_000, "currency": "GBP", "kyc_status": "verified"})["status"],
            "clear",
        )
        dep = vitryc.policies.deploy(max_error_rate_bps=15)
        self.assertEqual(
            dep.evaluate(
                {
                    "error_rate_bps": 12,
                    "sample_requests": 2000,
                    "step_traffic_pct": 20,
                    "target_env": "canary",
                    "telemetry_scope": "global",
                }
            )["status"],
            "clear",
        )
        iac = vitryc.policies.iac(max_resources_changed=20)
        self.assertEqual(
            iac.evaluate(
                {
                    "destructive_changes": 0,
                    "resources_changed": 18,
                    "public_db_exposed": "no",
                    "local_auth_disabled": "yes",
                    "environment": "production",
                }
            )["status"],
            "clear",
        )
        ref = vitryc.policies.refund(max_daily_cents=50_000)
        self.assertEqual(
            ref.evaluate({"refund_cents": 4000, "charged_cents": 5000, "daily_refunds": [10_000, 20_000]})["status"],
            "clear",
        )

    def test_schema_backed_policy_for_catches_typos_literals_and_type_mismatches_eagerly(self) -> None:
        class WireFacts(TypedDict):
            amount_cents: int
            daily_cap: int
            kyc_status: Literal["verified", "pending", "rejected"]
            currency: Literal["USD", "EUR", "GBP"]
            daily_wires: list[int]
            scopes: list[Literal["read", "write", "admin"]]

        @dataclass
        class DeployFacts:
            error_rate_bps: int
            target_env: Literal["staging", "prod"]

        wire = policy_for(
            WireFacts,
            amount_cents={"max": 500_000, "le_field": "daily_cap"},
            kyc_status="verified",
            currency=["USD", "EUR"],
            daily_wires={"total_max": 1_000_000},
            scopes={"subset_of": ["read", "write"]},
        )
        ok = {
            "amount_cents": 200_000,
            "daily_cap": 400_000,
            "kyc_status": "verified",
            "currency": "USD",
            "daily_wires": [100_000, 200_000],
            "scopes": ["read"],
        }
        self.assertEqual(wire.evaluate(ok)["status"], "clear")

        # Valid override & drop keep schema validation active
        vip = wire.override(amount_cents={"max": 2_000_000}).drop("scopes")
        self.assertEqual(vip.evaluate({**ok, "amount_cents": 1_500_000, "daily_cap": 2_000_000})["status"], "clear")

        # Dataclass schema works identically
        dep = policy_for(DeployFacts, error_rate_bps={"max": 10}, target_env="prod")
        self.assertEqual(dep.evaluate({"error_rate_bps": 5, "target_env": "prod"})["status"], "clear")

        # Typos, invalid Literal choices, and wrong operator types fail immediately at definition time
        with self.assertRaises(ValueError):
            policy_for(WireFacts, kyc_stauts="verified")
        with self.assertRaises(ValueError):
            policy_for(WireFacts, kyc_status="verifed")
        with self.assertRaises(ValueError):
            policy_for(WireFacts, currency=["USD", "BTC"])
        with self.assertRaises(TypeError):
            policy_for(WireFacts, amount_cents="500000")
        with self.assertRaises(TypeError):
            policy_for(WireFacts, kyc_status={"max": 10})
        with self.assertRaises(TypeError):
            policy_for(WireFacts, amount_cents={"total_max": 100})
        with self.assertRaises(TypeError):
            policy_for(WireFacts, amount_cents={"le_field": "kyc_status"})
        with self.assertRaises(ValueError):
            wire.override(kyc_stauts="verified")
        with self.assertRaises(ValueError):
            wire.drop("nonexistent_field")

    def test_cross_language_rules_grammar_booleans_tuples_gt_and_not_in(self) -> None:
        # Exact same JSON-compatible rules object works verbatim in both Python and TypeScript
        pol = vitryc.policy(
            {
                "amount_cents": ("<=", 50_000),
                "score": {"gt": 10},
                "approved": True,
                "country": {"not_in": ["KP", "IR", "SY"]},
                "currency": ("in", ["USD", "EUR"]),
            }
        )
        ok_facts = {
            "amount_cents": 25_000,
            "score": 42,
            "approved": True,
            "country": "US",
            "currency": "USD",
        }
        self.assertEqual(pol.evaluate(ok_facts)["status"], "clear")
        self.assertEqual(pol.evaluate({**ok_facts, "approved": False})["status"], "violation")
        self.assertEqual(pol.evaluate({**ok_facts, "country": "IR"})["status"], "violation")
        self.assertEqual(pol.evaluate({**ok_facts, "score": 10})["status"], "violation")
        self.assertEqual(pol.evaluate({**ok_facts, "amount_cents": 50_001})["status"], "violation")
        missing = {k: v for k, v in ok_facts.items() if k != "country"}
        self.assertEqual(pol.evaluate(missing)["status"], "unknown")
