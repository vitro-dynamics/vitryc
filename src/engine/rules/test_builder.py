"""Tests for Vitryc fluent Rule, Policy, Contract, and Intervention builders."""

import unittest

import vitryc
from vitryc import Contract, Intervention, Policy, Rule


class RuleAndInterventionBuilderTests(unittest.TestCase):
    def test_fluent_contract_compiles_and_evaluates_three_valued(self) -> None:
        limit = Policy(
            Rule.sum_le("Within daily wire limit", "wires", "daily_limit"),
            known={"daily_limit": 500000},
        )
        gate = Policy(
            Rule.eq("Dual approval granted", "approved", "required"),
            known={"required": "yes"},
        )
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
