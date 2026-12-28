import unittest

from vitryc.journal import history
from vitryc.authorization.trust_history import project


ID = "0123456789abcdef" * 2
NOW = 1798320000
DECISION = dict(kind="decision", at=NOW, identity="yes", approval="yes")
EXECUTION = dict(kind="execution", at=NOW)
SUCCESS = dict(kind="outcome", at=NOW, outcome="success", effect_id="effect-1")
FAILURE = dict(SUCCESS, outcome="failure")
CORRECTION = dict(kind="correction", at=NOW, approval="no")


class TrustHistoryTests(unittest.TestCase):
    def test_revisions_keep_every_prefix_even_with_tied_clocks(self):
        events = [DECISION, EXECUTION, SUCCESS, FAILURE, SUCCESS, dict(CORRECTION, at=NOW + 1)]
        result = project(ID, "permit", events)
        doc, frames = result["graph"], result["frames"]
        self.assertEqual(doc["run"], "trust:" + ID)
        self.assertEqual(doc["engine"], "dag-v1")
        self.assertTrue(all(row["at"] == 0 for row in doc["events"]))
        self.assertEqual(
            [f["status"] for f in frames],
            ["unknown", "unknown", "clear", "violation", "clear", "violation"],
        )
        self.assertEqual(frames[0]["execution"], "pending")
        self.assertEqual(frames[1]["outcome"], "unknown")
        self.assertEqual(frames[3]["delta"]["revised"], ["outcome"])
        self.assertEqual(frames[-1]["delta"]["revised"], ["approval"])
        self.assertEqual(frames[-2]["authorization"], "established")
        self.assertEqual(frames[-1]["authorization"], "refuted")
        self.assertEqual(frames[-1]["execution"], "simulated")
        self.assertEqual(frames[-1]["outcome"], "success")
        for step, frame in enumerate(frames, 1):
            prefix = project(ID, "permit", events[:step])
            visible = [r for r in doc["events"] if r["seen"] <= step]
            self.assertEqual(prefix["graph"], dict(doc, events=visible))
            self.assertEqual(prefix["frames"], frames[:step])
            self.assertEqual(frame["step"], step)
            self.assertEqual(frame["at"], events[step - 1]["at"])
            self.assertEqual(
                frame["status"], history.snapshot(doc, "completion", 0, step)["status"]
            )

    def test_decision_and_witnesses_are_independent_requirements(self):
        for decision, approval, authorization, status in [
            ("deny", "no", "refuted", "violation"),
            ("spent", "yes", "established", "violation"),
            ("hold", "absent", "unknown", "unknown"),
            ("hold", "no", "refuted", "unknown"),
        ]:
            first = dict(DECISION, approval=approval)
            frame = project(ID, decision, [first])["frames"][0]
            self.assertEqual((frame["authorization"], frame["status"]), (authorization, status))
            with self.assertRaises(ValueError):
                project(ID, decision, [first, EXECUTION])
        for role in ("identity", "approval"):
            for value, status in [("expired", "unknown"), ("no", "violation")]:
                first = {**DECISION, role: value}
                frames = project(ID, "permit", [first, EXECUTION, SUCCESS])["frames"]
                self.assertEqual(frames[-1]["status"], status)

    def test_late_success_cannot_undo_correction(self):
        frames = project(ID, "permit", [DECISION, EXECUTION, CORRECTION, SUCCESS])["frames"]
        self.assertEqual(frames[-1]["status"], "violation")
        self.assertEqual(frames[-1]["authorization"], "refuted")

    def test_reject_invalid_transitions(self):
        for events in [
            [],
            [EXECUTION],
            [DECISION, DECISION],
            [DECISION, SUCCESS],
            [DECISION, EXECUTION, EXECUTION],
            [DECISION, EXECUTION, SUCCESS, dict(FAILURE, effect_id="other")],
            [DECISION, CORRECTION, EXECUTION],
            [DECISION, CORRECTION, CORRECTION],
            [DECISION, dict(CORRECTION, approval="yes")],
            [DECISION, dict(EXECUTION, at=NOW - 1)],
        ]:
            with self.subTest(events=events), self.assertRaises(ValueError):
                project(ID, "permit", events)
