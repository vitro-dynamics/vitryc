from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from vitryc import Vitryc, VersionConflict, operations, sdk, workspace
from vitryc.journal import admission


class VerificationTasks(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root / "live"
        self.client = Vitryc.init(self.project)
        self.publish, self.review, self.correction = json.loads(
            (self.project / "trace.json").read_text()
        )["events"]
        self.task = self.client.tasks.create(
            "deploy",
            contract="publish-v1",
            pin=self.client.contract_pin("publish-v1"),
            model="agent",
            at=20,
        )

    def claim(self):
        self.task.claim("clear", actor="publisher", known=20, expected_version=1, request="assert")

    def test_replay_crosses_correction_and_expiration_without_resurrection(self):
        self.claim()
        self.task.observe(self.publish, expected_version=2, request="first", cost=3)
        self.task.observe(self.review, expected_version=3, request="second", exposure=1)
        with workspace.using(sdk.open_project(self.project)):
            before = operations.backup(self.root / "before")
        self.task.observe(self.correction, expected_version=4, request="third", expires=35)
        reopened = Vitryc(self.project).tasks.get("deploy")
        self.assertEqual(reopened.status(known=25)["state"], "established")
        self.assertEqual(reopened.status(known=40, version=4)["state"], "established")
        self.assertEqual(reopened.status(known=30)["state"], "refuted")
        view = reopened.status(known=35)
        self.assertEqual(view["expired"], ["publish"])
        self.assertEqual(view["state"], "awaiting_evidence")
        self.assertEqual((view["cost"], view["exposure"]), (3, 1))
        self.assertEqual(self.client.tasks.pending(known=35)["items"], [view])
        self.assertEqual(
            [x["change"] for x in reopened.playback(known=35)["frames"]],
            ["claim", "observe", "observe", "correction", "expiry"],
        )
        self.assertEqual(reopened.plan(known=30)["action"]["records"], ["publish"])
        self.assertEqual(reopened.playback(known=30)["frames"][-1]["changed_fields"], ["artifact"])
        self.assertEqual(len(reopened.records(known=25)), 4)
        self.assertNotIn("build-99", json.dumps(reopened.records(known=25)))
        self.assertTrue(
            self.client.check_continuity(self.root / "before", journal_pin=before["journal_pin"])[
                "retained"
            ]
        )
        self.assertEqual(
            Vitryc(self.root / "before").tasks.get("deploy").status(known=35)["state"],
            "established",
        )

    def test_duplicate_race_and_conflicting_retry(self):
        self.claim()

        def submit(_):
            return self.task.observe(self.publish, request="receipt", expected_version=2)["created"]

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(submit, range(2))), [False, True])
        with self.assertRaises(VersionConflict):
            self.task.observe(self.review, request="receipt", expected_version=3)
        with self.assertRaises(VersionConflict):
            self.task.observe(self.review, request="late", expected_version=2)
        self.assertEqual(self.task.status(known=22)["version"], 3)

    def test_permissions_budget_and_terminal_escalation(self):
        self.claim()
        labels = self.task.status(known=20)["next"]
        offers = [
            dict(
                source=name,
                covers=targets,
                cost=cost,
                exposure=exposure,
                permitted=allowed,
                authority=authority,
            )
            for name, targets, cost, exposure, allowed, authority in (
                ("one", labels[:1], 1, 3, True, "a"),
                ("other", labels[1:], 1, 2, True, "b"),
                ("all", labels, 5, 1, True, "c"),
                ("denied", labels, 0, 0, False, "d"),
            )
        ]
        self.assertEqual(
            self.task.plan(known=20, offers=offers)["action"]["sources"], ["one", "other"]
        )
        self.assertEqual(
            self.task.plan(known=20, offers=offers, objective="exposure")["action"]["sources"],
            ["all"],
        )
        self.assertEqual(
            self.task.plan(known=20, offers=offers, budget=1)["action"]["mode"], "escalate"
        )
        offers[1]["authority"] = "a"
        self.assertEqual(
            self.task.plan(known=20, offers=offers, budget=2)["action"]["mode"], "escalate"
        )
        self.task.escalate("need reviewer", known=21, request="manual", expected_version=2)
        with self.assertRaises(ValueError):
            self.task.observe(self.review, expected_version=3, request="blocked")
        self.assertFalse(self.client.tasks.pending(known=21)["items"])

    def test_backpressure_releases_slot(self):
        with admission.turn(self.project, capacity=1):
            with self.assertRaises(BlockingIOError), admission.turn(self.project, capacity=1):
                pass
            with self.assertRaises(TimeoutError), admission.turn(self.project, timeout=0):
                pass
        with admission.turn(self.project, capacity=1, timeout=0):
            pass
