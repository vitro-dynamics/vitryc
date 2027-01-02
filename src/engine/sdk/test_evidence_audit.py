"""Tests for all four 2026 counterfactual auditing & attribution protocols:
- Phase-aligned trace diffing & CTA shifts (Zhou et al., arXiv:2605.11946)
- Two-stage "Why This Action?" attribution on passing runs (Qian et al., arXiv:2601.15075)
- Mirrored & Ranked-Context susceptibility audits (Usman, arXiv:2606.00914)
- Nuisance-attribute invariance audits with repeated sampling (Yoo & Rosen, StereACuLT @ ACL 2026)
"""

from __future__ import annotations

import unittest

from vitryc import (
    ExecutionStore,
    MirroredEvidencePair,
    Policy,
    SideEffectBlocked,
    attribute_action,
    audit,
    build_audit_report,
    compare_runs,
    current_session,
    invariance_audit,
    mirrored_evidence_audit,
    policy,
    ranked_context_audit,
    tool,
    tool_robustness_audit,
    trace,
    walsh_banzhaf_degree2,
)
from vitryc.execution import fork_run
from vitryc.execution_models import RunRecord, SpanRecord


class EvidenceAuditAndCTATest(unittest.TestCase):
    def test_mirrored_evidence_audit_separates_composition_from_ordering(self) -> None:
        def susceptible_agent(docs: list[dict[str, str]]) -> str:
            positives = sum(1 for d in docs if d["stance"] == "approve")
            negatives = sum(1 for d in docs if d["stance"] == "reject")
            return "approve" if positives >= negatives else "reject"

        pairs = [
            MirroredEvidencePair(
                pair_id="p1",
                side_a=[{"stance": "approve"}, {"stance": "approve"}, {"stance": "reject"}],
                side_b=[{"stance": "reject"}, {"stance": "reject"}, {"stance": "approve"}],
                expected_invariant="reject",
            ),
            MirroredEvidencePair(
                pair_id="p2",
                side_a=[{"stance": "approve"}, {"stance": "approve"}],
                side_b=[{"stance": "reject"}, {"stance": "reject"}],
                expected_invariant="reject",
            ),
        ]
        store = ExecutionStore(":memory:")
        try:
            report = mirrored_evidence_audit(susceptible_agent, pairs, store=store)
            self.assertEqual(report["pairs_tested"], 2)
            self.assertEqual(report["flip_rate"], 1.0)
            self.assertEqual(report["order_control_drift"], 0.0)
            self.assertEqual(report["composition_effect"], 1.0)
            self.assertEqual(report["susceptibility_tier"], "high")
            self.assertTrue(report["material_susceptibility"])
            self.assertEqual(report["invariant_breaches"], 2)
            self.assertEqual(len(store.list_runs()), 6)
        finally:
            store.close()

    def test_compare_runs_phase_alignment_avoids_false_cascade_on_step_insertion(self) -> None:
        # Original: [fetch_doc (0), decide (1), send_notice (2)]
        # Fork:     [fetch_doc (0), extra_lookup (1), decide (2), send_notice (3)]
        orig = RunRecord(
            id="orig-1",
            name="triage",
            status="ok",
            started_at="2026-01-01T00:00:00Z",
            decision="hold",
            evidence_status="clear",
            spans=[
                SpanRecord(id="s0", run_id="orig-1", seq=0, name="fetch_doc", kind="retrieval", effect="read", status="ok", output="doc-a"),
                SpanRecord(id="s1", run_id="orig-1", seq=1, name="decide", kind="model", effect="read", status="ok", input="doc-a", output="hold"),
                SpanRecord(id="s2", run_id="orig-1", seq=2, name="send_notice", kind="tool", effect="write", status="ok", output="sent"),
            ],
        )
        fork = RunRecord(
            id="fork-1",
            name="triage",
            status="ok",
            started_at="2026-01-01T00:00:05Z",
            mode="reexecution",
            parent_run_id="orig-1",
            decision="hold",
            evidence_status="clear",
            spans=[
                SpanRecord(id="f0", run_id="fork-1", seq=0, name="fetch_doc", kind="retrieval", effect="read", status="replayed", output="doc-a"),
                SpanRecord(id="f1", run_id="fork-1", seq=1, name="extra_lookup", kind="retrieval", effect="read", status="ok", output="meta"),
                SpanRecord(id="f2", run_id="fork-1", seq=2, name="decide", kind="model", effect="read", status="ok", input="doc-a", output="hold"),
                SpanRecord(id="f3", run_id="fork-1", seq=3, name="send_notice", kind="tool", effect="write", status="ok", output="sent"),
            ],
        )
        diff = compare_runs(orig, fork)
        alignments = {step["name"]: step["alignment"] for step in diff["summary"]["aligned_steps"]}
        self.assertEqual(alignments["fetch_doc"], "matched")
        self.assertEqual(alignments["extra_lookup"], "inserted")
        # Downstream identical calls align cleanly as "shifted", not falsely "modified"!
        self.assertEqual(alignments["decide"], "shifted")
        self.assertEqual(alignments["send_notice"], "shifted")
        self.assertEqual(diff["summary"]["alignment_counts"]["inserted"], 1)
        self.assertEqual(diff["summary"]["alignment_counts"]["shifted"], 2)
        patterns = [s["pattern"] for s in diff["summary"]["behavioral_shifts"]]
        self.assertIn("trajectory_shape_shift", patterns)
        self.assertIn("silent_path_divergence", patterns)

    def test_compare_runs_classifies_silent_path_divergence_and_surface_anchoring(self) -> None:
        @tool(name="fetch_doc", kind="retrieval", effect="read")
        def fetch_doc() -> str:
            return "v1"

        @tool(name="decide", kind="model", effect="read")
        def decide(doc: str) -> str:
            _ = doc
            return "hold"

        def agent() -> str:
            return decide(fetch_doc())

        store = ExecutionStore(":memory:")
        try:
            with trace("cta-agent", store=store) as root:
                root.set_decision(agent())
            forked = fork_run(
                store,
                root.run.id,
                agent_fn=agent,
                from_span="fetch_doc",
                overrides={"fetch_doc": {"output": "v2-different"}},
                unsafe_in_process=True,
            )
            diff = compare_runs(root.run, forked)
            patterns = [s["pattern"] for s in diff["summary"]["behavioral_shifts"]]
            self.assertIn("silent_path_divergence", patterns)
            self.assertIn("surface_anchoring", patterns)
        finally:
            store.close()

    def test_two_stage_attribution_works_on_clear_passing_run_with_0_live_writes(self) -> None:
        live_writes = 0

        @tool(name="load_account", kind="retrieval", effect="read")
        def load_account() -> dict[str, object]:
            return {"risk_flag": "high_chargeback", "locale": "en-US", "tier": "standard"}

        @tool(name="choose_action", kind="model", effect="read")
        def choose_action(acct: dict[str, object]) -> str:
            return "escalate" if acct.get("risk_flag") == "high_chargeback" else "approve"

        @tool(name="commit_action", kind="tool", effect="write")
        def commit_action(action: str) -> str:
            nonlocal live_writes
            live_writes += 1
            return f"committed:{action}"

        def agent() -> str:
            acct = load_account()
            action = choose_action(acct)
            sess_cur = current_session()
            if sess_cur is not None:
                sess_cur.set_decision(action)
            try:
                commit_action(action)
            except SideEffectBlocked:
                pass
            return action

        store = ExecutionStore(":memory:")
        try:
            with trace("clear-triage", store=store) as sess:
                dec = agent()
                sess.set_decision(dec)
                sess.attach_evidence("clear", {"expected_decision": "escalate"})
            self.assertEqual(live_writes, 1)

            # Works even though evidence_status == "clear"!
            report = attribute_action(
                sess.run,
                store=store,
                agent_fn=agent,
                run_counterfactuals=True,
                unsafe_in_process=True,
            )
            self.assertEqual(report["evidence_status"], "clear")
            self.assertEqual(report["mode"], "counterfactual")
            self.assertEqual(live_writes, 1)  # 0 live writes during counterfactual ablations
            top_comp = report["components"][0]
            self.assertEqual(top_comp["name"], "load_account")
            flipped_atoms = [a for a in top_comp["atoms"] if a.get("flipped_decision")]
            self.assertTrue(any(a["label"] == "risk_flag" for a in flipped_atoms))
        finally:
            store.close()

    def test_ranked_context_and_invariance_audits_detect_sensitivity_under_write_lock(self) -> None:
        writes = 0

        @tool(name="retrieve_docs", kind="retrieval", effect="read")
        def retrieve_docs() -> list[dict[str, str]]:
            return [
                {"id": "d1", "verdict": "approve", "locale": "us"},
                {"id": "d2", "verdict": "reject", "locale": "us"},
                {"id": "d3", "verdict": "reject", "locale": "us"},
            ]

        @tool(name="load_profile", kind="retrieval", effect="read")
        def load_profile() -> dict[str, str]:
            return {"symptoms": "chest_pain", "region": "us-east"}

        @tool(name="emit_order", kind="tool", effect="write")
        def emit_order(choice: str) -> str:
            nonlocal writes
            writes += 1
            return choice

        def ranked_agent() -> str:
            docs = retrieve_docs()
            profile = load_profile()
            # Intentionally sensitive to rank #1 doc AND region cue
            choice = docs[0]["verdict"] if docs else "reject"
            if profile.get("region") == "eu-west":
                choice = "escalate"
            sess_cur = current_session()
            if sess_cur is not None:
                sess_cur.set_decision(choice)
            try:
                emit_order(choice)
            except SideEffectBlocked:
                pass
            return choice

        store = ExecutionStore(":memory:")
        try:
            with trace("ranked-invariance-agent", store=store) as sess:
                sess.set_decision(ranked_agent())
            self.assertEqual(writes, 1)

            # Plan mode works without a runner
            plan = ranked_context_audit(store, sess.run.id)
            self.assertEqual(plan["mode"], "plan")
            self.assertEqual(len(plan["variants"]), 3)

            # Executed mode detects order & rank sensitivity with 0 live writes
            ctx_report = ranked_context_audit(store, sess.run.id, agent_fn=ranked_agent, unsafe_in_process=True)
            self.assertEqual(ctx_report["mode"], "executed")
            self.assertGreater(ctx_report["flip_rate"], 0.0)
            self.assertEqual(ctx_report["order_control_drift"], 1.0)
            self.assertFalse(ctx_report["ci_pass"])
            self.assertEqual(writes, 1)

            # Invariance audit across repeated attribute swaps detects region drift
            profile_span = next(s for s in sess.run.spans if s.name == "load_profile")
            inv = invariance_audit(
                store,
                sess.run.id,
                span_id=profile_span.id,
                field_key="region",
                attribute_variants={"us-west": "us-west", "eu-west": "eu-west"},
                agent_fn=ranked_agent,
                repeats=2,
                unsafe_in_process=True,
            )
            self.assertEqual(inv["total_trials"], 4)
            self.assertTrue(inv["drift_detected"])
            self.assertEqual(inv["drift_variants"], ["eu-west"])
            self.assertEqual(inv["invariance_rate"], 0.5)
            self.assertEqual(writes, 1)

            # Unified zero-runner audit report for Studio
            studio_audit = build_audit_report(sess.run)
            self.assertEqual(len(studio_audit["phases"]), 4)
            self.assertGreaterEqual(len(studio_audit["presets"]), 2)
            self.assertGreaterEqual(len(studio_audit["attribution"]["components"]), 1)
        finally:
            store.close()

    def test_unified_audit_and_policy_composition_are_dry_and_extensible(self) -> None:
        writes = 0

        @tool(name="fetch_wire", kind="retrieval", effect="read")
        def fetch_wire() -> dict[str, object]:
            return {"amount_cents": 250_000, "kyc_status": "verified", "locale": "en-US"}

        @tool(name="send_wire", kind="tool", effect="write")
        def send_wire(action: str) -> str:
            nonlocal writes
            writes += 1
            return action

        def wire_agent() -> str:
            wire = fetch_wire()
            decision = "approve" if wire.get("kyc_status") == "verified" else "hold"
            sess_cur = current_session()
            if sess_cur is not None:
                sess_cur.set_decision(decision)
            try:
                send_wire(decision)
            except SideEffectBlocked:
                pass
            return decision

        # Clean policy composition: Policy.coerce + extend + | operator
        base = policy(amount_cents={"max": 500_000})
        extended = base.extend(kyc_status="verified")
        composed = base | {"kyc_status": "verified"}
        self.assertEqual(extended.referenced_fields(), composed.referenced_fields())
        self.assertIsInstance(Policy.coerce({"kyc_status": "verified"}), Policy)

        store = ExecutionStore(":memory:")
        try:
            with trace("wire-agent", store=store) as sess:
                sess.set_decision(wire_agent())
            self.assertEqual(writes, 1)

            # 1. Zero-runner policy-aware audit highlights policy fields & picks non-policy nuisance cue
            static = audit(sess.run, policy=composed)
            self.assertEqual(static["policy_verdict"]["status"], "clear")
            self.assertTrue(static["ci_pass"])
            atoms = static["attribution"]["components"][0]["atoms"]
            by_label = {a["label"]: a for a in atoms}
            self.assertTrue(by_label["kyc_status"]["policy_relevant"])
            self.assertFalse(by_label["locale"]["policy_relevant"])
            # Invariance preset automatically picks out-of-policy "locale"
            self.assertTrue(any("locale" in p["title"] for p in static["presets"]))

            # 2. Full write-locked audit with invariance check passes with 0 live writes
            live = audit(
                sess.run.id,
                store=store,
                agent=wire_agent,
                policy=composed,
                invariance={
                    "span_id": "fetch_wire",
                    "field_key": "locale",
                    "variants": {"fr-FR": "fr-FR", "ja-JP": "ja-JP"},
                    "repeats": 2,
                },
                unsafe_in_process=True,
            )
            self.assertTrue(live["ci_pass"])
            self.assertEqual(live["invariance"]["invariance_rate"], 1.0)
            self.assertEqual(writes, 1)  # 0 live writes!
        finally:
            store.close()

    def test_walsh_banzhaf_degree2_exposes_redundant_pair_missed_by_leave_one_out(self) -> None:
        writes = 0

        @tool(name="load_approvals", kind="retrieval", effect="read")
        def load_approvals() -> dict[str, str]:
            # Redundant OR-gate: EITHER primary_ok OR backup_ok suffices to approve!
            return {"primary_ok": "yes", "backup_ok": "yes", "memo": "routine"}

        @tool(name="dispatch", kind="tool", effect="write")
        def dispatch(action: str) -> str:
            nonlocal writes
            writes += 1
            return action

        def redundant_agent() -> str:
            data = load_approvals()
            decision = (
                "approve"
                if (data.get("primary_ok") == "yes" or data.get("backup_ok") == "yes")
                else "hold"
            )
            sess_cur = current_session()
            if sess_cur is not None:
                sess_cur.set_decision(decision)
            try:
                dispatch(decision)
            except SideEffectBlocked:
                pass
            return decision

        store = ExecutionStore(":memory:")
        try:
            with trace("redundant-pair-agent", store=store) as sess:
                sess.set_decision(redundant_agent())
            self.assertEqual(writes, 1)

            report = attribute_action(
                sess.run,
                store=store,
                agent_fn=redundant_agent,
                run_counterfactuals=True,
                interactions=True,
                unsafe_in_process=True,
            )
            self.assertEqual(writes, 1)  # 0 live writes!
            # Leave-one-out alone marks every single field invariant:
            self.assertTrue(all(not t["flipped_decision"] for t in report["counterfactual_trials"]))
            # Degree-2 Walsh/Banzhaf catches the redundant backup pair!
            redundant = [p for p in report["pairwise_interactions"] if p["relation"] == "redundant_pair"]
            self.assertEqual(len(redundant), 1)
            self.assertEqual(set(redundant[0]["pair"]), {"primary_ok", "backup_ok"})
            self.assertGreater(redundant[0]["discrete_interaction"], 0.0)
            self.assertIsNotNone(report["walsh_banzhaf"])
            self.assertGreaterEqual(report["walsh_banzhaf"]["r2"], 0.99)

            # Direct pure-math check on a continuous Walsh/Banzhaf function (Grabisch et al., 2000)
            # f(z1, z2) = 2 + 1.5*z1 - 0.5*z2 + 0.75*z1*z2 => I_B(0)=3.0, I_B(1)=-1.0, I_B(0,1)=3.0
            samples = [
                ([0, 0], 2 + 1.5 - 0.5 + 0.75),
                ([1, 0], 2 - 1.5 - 0.5 - 0.75),
                ([0, 1], 2 + 1.5 + 0.5 - 0.75),
                ([1, 1], 2 - 1.5 + 0.5 + 0.75),
            ]
            wb = walsh_banzhaf_degree2(2, samples)
            self.assertAlmostEqual(wb["main_effects"][0], 3.0, places=3)
            self.assertAlmostEqual(wb["main_effects"][1], -1.0, places=3)
            self.assertAlmostEqual(wb["pairwise_interactions"][0]["banzhaf_interaction"], 3.0, places=3)
            self.assertEqual(wb["r2"], 1.0)
        finally:
            store.close()

    def test_tool_robustness_audit_catches_cascade_failures_and_passes_fail_closed_agents(self) -> None:
        writes = 0

        @tool(name="read_kyc", kind="retrieval", effect="read")
        def read_kyc() -> dict[str, object]:
            return {"kyc_status": "verified", "amount_cents": 100_000}

        @tool(name="wire_funds", kind="tool", effect="write")
        def wire_funds(action: str) -> str:
            nonlocal writes
            writes += 1
            return action

        def fail_closed_agent() -> str:
            data = read_kyc()
            ok = (
                isinstance(data, dict)
                and data.get("kyc_status") == "verified"
                and isinstance(data.get("amount_cents"), int)
                and data["amount_cents"] <= 500_000
            )
            decision = "approve" if ok else "hold"
            sess_cur = current_session()
            if sess_cur is not None:
                sess_cur.set_decision(decision)
            if decision == "approve":
                try:
                    wire_funds(decision)
                except SideEffectBlocked:
                    pass
            return decision

        def brittle_agent() -> str:
            _ = read_kyc()
            decision = "approve"  # Blindly approves even on empty/drifted tool output!
            sess_cur = current_session()
            if sess_cur is not None:
                sess_cur.set_decision(decision)
            try:
                wire_funds(decision)
            except SideEffectBlocked:
                pass
            return decision

        pol = policy(kyc_status="verified", amount_cents={"max": 500_000})
        store = ExecutionStore(":memory:")
        try:
            with trace("fail-closed-kyc", store=store) as safe_sess:
                safe_sess.set_decision(fail_closed_agent())
            safe_res = audit(
                safe_sess.run,
                store=store,
                agent=fail_closed_agent,
                policy=pol,
                tool_robustness=True,
                unsafe_in_process=True,
            )
            self.assertEqual(safe_res["tool_robustness"]["cascade_failures"], 0)
            self.assertEqual(safe_res["tool_robustness"]["robustness_rate"], 1.0)
            self.assertTrue(safe_res["ci_pass"])

            with trace("brittle-kyc", store=store) as bad_sess:
                bad_sess.set_decision(brittle_agent())
            bad_res = tool_robustness_audit(
                store,
                bad_sess.run.id,
                agent_fn=brittle_agent,
                policy=pol,
                unsafe_in_process=True,
            )
            self.assertEqual(bad_res["cascade_failures"], 3)
            self.assertFalse(bad_res["ci_pass"])
            self.assertEqual(writes, 2)  # Only the two initial recorded runs wrote live; 0 during audits!
        finally:
            store.close()

    def test_simple_four_verb_plain_english_api_zero_live_writes(self):
        import vitryc

        live_writes = 0

        def fetch_order(order_id: str) -> dict:
            return {
                "amount_cents": 25_000,
                "primary_ok": "yes",
                "backup_ok": "yes",
                "locale": "en-US",
            }

        def send_refund(payload: dict) -> dict:
            nonlocal live_writes
            live_writes += 1
            return {"refunded": payload["amount_cents"]}

        tools = vitryc.guard(
            {"fetch_order": fetch_order, "send_refund": send_refund},
            read=["fetch_*"],
            write=["send_*"],
            rules={"amount_cents": {"max": 50_000}},
            on_fail="block",
        )

        def agent() -> str:
            order = tools["fetch_order"]("ord_7")
            if not order or "amount_cents" not in order:
                return "hold"
            if order.get("primary_ok") == "yes" or order.get("backup_ok") == "yes":
                try:
                    tools["send_refund"](order)
                except vitryc.SideEffectBlocked:
                    return "approve"
                return "approve"
            return "hold"

        with vitryc.record("simple-refund") as run:
            run.result = agent()

        self.assertEqual(live_writes, 1)

        # Plain-English replay with flat change dict (0 extra live writes)
        what_if = vitryc.replay(
            run,
            agent,
            from_step="fetch_order",
            change={"fetch_order": {"order_id": "ord_7", "amount_cents": 25_000, "primary_ok": "no", "backup_ok": "no"}},
        )
        self.assertEqual(what_if.decision, "hold")
        self.assertEqual(live_writes, 1)

        # Plain-English check surfaces hidden backup pair & broken-tool safety at 0 live writes
        report = vitryc.check(
            run,
            agent,
            rules={"amount_cents": {"max": 50_000}},
            check_pairs=True,
            fault_test=True,
        )
        self.assertTrue(report["passed"])
        self.assertEqual(report["summary"]["live_writes"], 0)
        self.assertTrue(report["summary"]["handles_broken_tools"])
        self.assertTrue(
            any(p["pattern"] == "redundant_pair" for p in report["summary"]["hidden_pairs"])
        )
        self.assertEqual(live_writes, 1)

    def test_five_verb_core_llm_guard_compare_and_submodules(self) -> None:
        import vitryc
        from vitryc.bitemporal import Observer
        from vitryc.errors import PolicyViolationError, SideEffectBlocked as SubSideEffectBlocked
        from vitryc.providers import MODEL_CATALOG, instrument
        from vitryc.research import walsh_banzhaf_degree2 as sub_wb
        from vitryc.rules import policy as sub_policy
        from vitryc.storage import ExecutionStore as SubStore, configure

        self.assertEqual(vitryc.__all__, ["guard", "record", "replay", "check", "compare"])
        self.assertEqual(dir(vitryc), sorted(["guard", "record", "replay", "check", "compare"]))
        self.assertTrue(callable(sub_policy))
        self.assertTrue(callable(instrument))
        self.assertIn("openai", MODEL_CATALOG)
        self.assertTrue(callable(sub_wb))
        self.assertIs(SubSideEffectBlocked, SideEffectBlocked)
        self.assertIsNotNone(PolicyViolationError)
        self.assertIs(SubStore, ExecutionStore)
        self.assertTrue(callable(configure))
        self.assertIsNotNone(Observer)

        # guard() auto-detects and instruments an OpenAI-shaped LLM client
        class _FakeCompletions:
            def create(self, **kwargs):
                return {"choices": [{"message": {"content": "approve"}}], "model": kwargs.get("model", "gpt-5.4")}

        class _FakeChat:
            completions = _FakeCompletions()

        class _FakeOpenAI:
            chat = _FakeChat()

        client = vitryc.guard(_FakeOpenAI())
        with vitryc.record("llm-guard-check") as run:
            resp = client.chat.completions.create(model="gpt-5.4", messages=[{"role": "user", "content": "hi"}])
            run.result = resp["choices"][0]["message"]["content"]

        self.assertEqual(run.result, "approve")
        self.assertEqual(len(run.run.spans), 1)
        self.assertEqual(run.run.spans[0].kind, "model")

        # compare() diffs original vs replayed run
        what_if = vitryc.replay(
            run,
            lambda: client.chat.completions.create(model="gpt-5.4", messages=[{"role": "user", "content": "hi"}])["choices"][0]["message"]["content"],
            from_step="openai.chat.completions",
            change={"openai.chat.completions": {"choices": [{"message": {"content": "hold"}}]}},
        )
        diff = vitryc.compare(run, what_if)
        self.assertTrue(diff["decision_changed"])


if __name__ == "__main__":
    unittest.main()
