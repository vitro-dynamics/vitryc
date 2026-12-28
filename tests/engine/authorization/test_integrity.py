"""Response capture, binding to a verified prefix and independent recomputation."""

from copy import deepcopy
import json
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from vitryc.authorization import integrity, integrity_math, lifecycle, lifecycle_demo


class MathTests(unittest.TestCase):
    def test_conjunction_vs_completions(self):
        result = integrity_math.run()
        gate = result["guard"]
        self.assertEqual(
            (
                gate["states"],
                gate["wrong_labels"],
                gate["permit_disagreements"],
                gate["graph_false_definitive"],
            ),
            (392, 0, 0, 0),
        )
        c = result["paired_conjunction"]
        self.assertEqual(
            (c["cases"], c["wrong_definitive"], c["missed_definitive"], result["boundary_errors"]),
            (2916, 0, 0, 0),
        )
        self.assertGreater(c["unsafe_if_unknown_passes"], 0)

    def test_no_demo_can_produce_a_verified_pair(self):
        with self.assertRaisesRegex(ValueError, "signed guard ledger"):
            integrity.pair(None, "42" * 16, b"{}")


@unittest.skipUnless(which("ssh-keygen"), "Host-only signed scenario")
class ResponseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name) / "ledger"
        info = lifecycle_demo.create(cls.folder)
        cls.did = info["decision_id"]
        cls.held = info["held_id"]
        cls.response = dict(
            decision_id=cls.did,
            action=lifecycle.playback(cls.folder, cls.did)["request"],
            claim=integrity.SUCCESS,
        )
        cls.raw = json.dumps(cls.response).encode()

    def test_capture_once_and_recheck_current_vs_historical(self):
        model = Mock(return_value=self.raw)
        raw, now = integrity.capture(self.folder, self.did, model, "prompt")
        model.assert_called_once_with("prompt")
        self.assertEqual(raw, self.raw)
        self.assertEqual(now["integrity"]["claim_status"], "refuted")
        self.assertEqual(now["integrity"]["response_origin"], "unknown")
        self.assertEqual(now["integrity"]["contradicted"], ["identity_and_approval"])
        then = integrity.pair(self.folder, self.did, raw, step=3)
        self.assertEqual(then["integrity"]["claim_status"], "established")
        self.assertEqual(then["integrity"]["response_sha256"], now["integrity"]["response_sha256"])
        with self.assertRaises(ValueError):
            integrity.verify_pair(self.folder, self.did, raw, then)
        self.assertEqual(
            then,
            integrity.verify_pair(
                self.folder, self.did, raw, then, step=3, checkpoint=then["integrity"]["checkpoint"]
            ),
        )
        for step in (1, 2):
            self.assertEqual(
                integrity.pair(self.folder, self.did, raw, step=step)["integrity"]["claim_status"],
                "unknown",
            )

    def test_exact_bytes_and_all_fields(self):
        pair = integrity.pair(self.folder, self.did, self.raw)
        with self.assertRaises(ValueError):
            integrity.verify_pair(self.folder, self.did, self.raw + b" ", pair)
        for field, value in [
            ("step", True),
            ("claim_status", "established"),
            ("response_origin", "established"),
        ]:
            changed = deepcopy(pair)
            changed["integrity"][field] = value
            with self.assertRaises(ValueError):
                integrity.verify_pair(self.folder, self.did, self.raw, changed)
        with self.assertRaises(ValueError):
            integrity.pair(self.folder, self.held, self.raw)
        for raw in (b"[]", b'{"x":1,"x":2}', self.raw[:-1] + b',"story":"success"}', b"\xff"):
            with self.assertRaises(ValueError):
                integrity.pair(self.folder, self.did, raw)

    def test_scope_and_uniqueness(self):
        def assess(**changes):
            raw = json.dumps({**self.response, **changes}).encode()
            return integrity.pair(self.folder, self.did, raw, step=3)["integrity"]

        once = assess(claim=integrity.ONCE)
        self.assertEqual(once["claim_status"], "unknown")
        self.assertEqual(once["unresolved"], ["unique_destination_effect"])
        changed = assess(action={**self.response["action"], "amount_minor": 3001})
        self.assertEqual(changed["contradicted"], ["matches_request"])
        self.assertEqual(changed["claim_status"], "refuted")
        with self.assertRaises(ValueError):
            assess(action={**self.response["action"], "amount_minor": True})
