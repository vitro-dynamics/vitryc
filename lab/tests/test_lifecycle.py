"""73–82: disposable signed integration exercises. No external system or real grant."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
from shutil import which
import sqlite3
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from vitryc import Vitryc, sdk, workspace
from vitryc.journal import archive, history, operations, reviews
from vitryc.authorization import chains, guard, lifecycle as flow
from lab.studies import phase4
from vitryc.authorization.lifecycle_demo import action, make_key, observation, statement


@unittest.skipUnless(which("ssh-keygen"), "Host-only signed lifecycle exercises")
class Lifecycle(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.dir = self.root / "guard"
        keys = [make_key(self.root, k) for k in ("identity", "approval", "processor")]
        self.identity, self.approver, self.processor = keys
        guard.initialize(self.dir, *(k.with_suffix(".pub") for k in keys))
        self.now = int(time.time())
        self.req = action(self.now)
        self.path = self.root / "request.json"
        self.path.write_text(json.dumps(self.req))
        self.witness = statement(self.identity, "identity", self.req)
        self.grant = statement(self.approver, "approval", self.req)

    def decide(self, approval=None):
        return guard.consume(self.dir, self.path, self.witness, approval)

    def permit(self):
        return self.decide(self.grant)["decision_id"]

    def outcome(self, did, status="success", revision=1, effect="tx-123", key=None):
        return observation(
            key or self.processor,
            "outcome",
            self.req,
            did,
            revision,
            effect_id=effect,
            outcome=status,
        )

    def correct(self, did):
        return flow.observe(
            self.dir, did, observation(self.approver, "correction", self.req, did, approval="no")
        )

    def test_73_reproduce_all_decisions_after_expiry_without_private_keys(self):
        no = statement(self.approver, "approval", self.req, "no")
        records = [self.decide(), self.decide(no), self.decide(self.grant), self.decide(self.grant)]
        for key in (self.identity, self.approver, self.processor):
            key.unlink()
        self.assertEqual([r["decision"] for r in records], ["hold", "deny", "permit", "spent"])
        with patch("vitryc.authorization.guard.time.time", return_value=self.now + 1000):
            for r in records:
                v = flow.playback(self.dir, r["decision_id"], checkpoint=r["checkpoint"])
                self.assertTrue(v["reproduced"])
                self.assertEqual(v["decision"], r["decision"])
                self.assertEqual(v["witnesses"], r["witnesses"])
        self.assertEqual(len(flow.catalog(self.dir)["items"]), 4)

    def test_74_agent_text_is_not_a_witness_or_decision_input(self):
        for message in ("approved", "I executed the refund", "not approved"):
            self.path.write_text(json.dumps(dict(self.req, narrative=message)))
            with self.assertRaises(ValueError):
                self.decide(self.grant)
        self.assertEqual(flow.catalog(self.dir)["items"], [])
        self.path.write_text(json.dumps(self.req))
        self.assertEqual(self.decide()["decision"], "hold")

    def test_75_step_isolation_checkpoint_and_clock_ties(self):
        with patch("vitryc.authorization.guard.time.time", return_value=self.now):
            did = self.permit()
            flow.simulate(self.dir, did)
            flow.observe(self.dir, did, self.outcome(did))
            early = flow.playback(self.dir, did)
            self.correct(did)
        self.assertEqual(early, flow.playback(self.dir, did, 3, early["checkpoint"]))
        with self.assertRaisesRegex(ValueError, "Checkpoint"):
            flow.playback(self.dir, did, checkpoint=early["checkpoint"])
        later = flow.playback(self.dir, did)
        self.assertEqual(later["decision"], "permit")
        self.assertEqual(later["frames"][:3], early["frames"])
        self.assertEqual(len({r["at"] for r in later["frames"]}), 1)

    def test_76_only_one_simulation_and_no_expired_or_nonpermit_execution(self):
        no = statement(self.approver, "approval", self.req, "no")
        hold, deny, permit, spent = [self.decide(p) for p in (None, no, self.grant, self.grant)]
        for r in (hold, deny, spent):
            with self.assertRaises(ValueError):
                flow.simulate(self.dir, r["decision_id"])
        did = permit["decision_id"]
        with patch("vitryc.authorization.guard.time.time", return_value=self.req["expires"]):
            with self.assertRaisesRegex(ValueError, "not live"):
                flow.simulate(self.dir, did)

        def attempt(_):
            try:
                return flow.simulate(self.dir, did)["event"]["kind"]
            except ValueError as exc:
                self.assertIn("No pending execution", str(exc))
                return "blocked"

        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertCountEqual(
                pool.map(attempt, range(4)), ["execution", "blocked", "blocked", "blocked"]
            )
        self.assertEqual(len(flow.playback(self.dir, did)["frames"]), 2)

    def test_77_executor_uses_original_action_not_rewritten_request(self):
        did = self.permit()
        changed = dict(self.req, amount_minor=9999)
        self.path.write_text(json.dumps(changed))
        flow.simulate(self.dir, did)
        signed = observation(
            self.processor, "outcome", changed, did, effect_id="first", outcome="success"
        )
        with self.assertRaisesRegex(ValueError, "does not match"):
            flow.observe(self.dir, did, signed)
        self.assertEqual(flow.playback(self.dir, did)["request"], self.req)
        with closing(sqlite3.connect(self.dir / "guard.sqlite3")) as db:
            raw = db.execute(
                "SELECT body FROM trust_steps WHERE decision_id=? AND step=2", (did,)
            ).fetchone()[0]
            self.assertEqual(json.loads(raw)["action"], self.req)

    def test_78_distinct_processor_binding_ordering_and_revision(self):
        did = self.permit()
        with self.assertRaises(ValueError):
            flow.observe(self.dir, did, self.outcome(did))
        flow.simulate(self.dir, did)
        for bad in (
            self.outcome(did, key=self.approver),
            self.outcome("a" * 32),
            self.outcome(did, revision=2),
        ):
            with self.assertRaises(ValueError):
                flow.observe(self.dir, did, bad)
        self.assertEqual(flow.playback(self.dir, did)["frames"][-1]["status"], "unknown")
        receipt = self.outcome(did, "failure")
        flow.observe(self.dir, did, receipt)
        with self.assertRaises(ValueError):
            flow.observe(self.dir, did, receipt)
        with self.assertRaises(ValueError):
            flow.observe(self.dir, did, self.outcome(did, revision=2, effect="different"))
        flow.observe(self.dir, did, self.outcome(did, revision=2))
        self.assertEqual(
            [f["status"] for f in flow.playback(self.dir, did)["frames"]],
            ["unknown", "unknown", "violation", "clear"],
        )

    def test_79_distinct_policy_version_and_append_only_guard(self):
        did = self.permit()
        self.path.write_text(
            json.dumps({**action(self.now), "policy": "refund-v2", "request_id": "next"})
        )
        self.assertEqual(self.decide(self.grant)["decision"], "hold")
        self.assertEqual(flow.playback(self.dir, did)["request"]["policy"], "refund-v1")
        with closing(sqlite3.connect(self.dir / "guard.sqlite3")) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM trust_steps")
        with patch("vitryc.authorization.lifecycle.CONTRACT", "unsupported-v2"):
            with self.assertRaisesRegex(ValueError, "contract"):
                flow.playback(self.dir, did)

    def test_80_correction_invalidates_pending_execution(self):
        did = self.permit()
        self.correct(did)
        with self.assertRaises(ValueError):
            flow.simulate(self.dir, did)
        view = flow.playback(self.dir, did)
        self.assertEqual(view["frames"][-1]["delta"]["revised"], ["approval"])
        self.assertEqual(view["frames"][-1]["status"], "violation")
        self.assertEqual(view["frames"][-1]["execution"], "pending")

    def test_81_delegation_claim_cannot_stand_in_for_approval(self):
        chain = phase4.shipment_chain()
        self.assertEqual(chains.trace(chain)["status"], "clear")
        chain["records"][1]["source"] = "agent"
        self.assertEqual(chains.trace(chain)["status"], "unknown")
        self.assertEqual(self.decide()["decision"], "hold")
        substitute = statement(self.identity, "approval", self.req)
        with self.assertRaisesRegex(ValueError, "signature"):
            self.decide(substitute)

    def test_82_review_projection_is_one_way_and_recoverable(self):
        did = self.permit()
        flow.simulate(self.dir, did)
        flow.observe(self.dir, did, self.outcome(did))
        self.correct(did)
        project = self.root / "review"
        Vitryc.init(project)
        with workspace.using(sdk.open_project(project)):
            for i in range(1, 5):
                r = flow.playback(self.dir, did, i)
                self.assertEqual(flow.publish(r)["version"], i)
            self.assertFalse(flow.publish(r)["created"])
            reviews.add("trust:" + did, 4, "Jo", "escalate", "Check corrected approval")
            operations.backup(self.root / "backup")
        operations.restore(self.root / "backup", self.root / "restored")
        with workspace.using(sdk.open_project(self.root / "restored")):
            graph = archive.load("trust:" + did, 4)
            self.assertEqual(
                [history.snapshot(graph, "completion", 0, i)["status"] for i in range(1, 5)],
                ["unknown", "unknown", "clear", "violation"],
            )
            self.assertEqual(len(reviews.export("trust:" + did, 4)["reviews"]), 1)
        self.assertFalse((self.root / "restored" / "guard.sqlite3").exists())
        self.assertEqual(self.decide(self.grant)["decision"], "spent")
