"""Two independent role statements, broker-enforced scope and one-use ledger."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from shutil import which
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from examples.evidence.trust_gate import action, make_key, statement
from vitryc.authorization import guard, trust


class TrustContract(unittest.TestCase):
    def test_every_state_against_independent_possible_worlds(self):
        result = trust.run()
        self.assertEqual(result["broker_states"], 392)
        self.assertEqual(result["decision_counts"]["permit"], 1)
        for key in (
            "wrong_evidence_labels",
            "unsupported_permits",
            "missed_permits",
            "narrative_dependent_states",
        ):
            self.assertEqual(result[key], 0)
        self.assertEqual(trust.compatible("yes", "absent"), [(True, False), (True, True)])
        self.assertEqual(guard.conclusion("yes", "absent"), "unknown")


@unittest.skipUnless(which("ssh-keygen"), "Host-only OpenSSH integration")
class Broker(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.broker = self.root / "broker"
        self.identity, self.approval = (make_key(self.root, k) for k in guard.ROLES)
        self.now = int(time.time())
        self.action = action(self.now)
        self.path = self.root / "request.json"
        self.path.write_text(json.dumps(self.action))
        self.id = statement(self.identity, "identity", self.action)
        self.grant = statement(self.approval, "approval", self.action)
        self.cli(
            0,
            "guard-init",
            self.broker,
            "--identity-key",
            self.identity.with_suffix(".pub"),
            "--approval-key",
            self.approval.with_suffix(".pub"),
        )

    def cli(self, code, *argv):
        p = subprocess.run([sys.executable, "-B", "run.py", *argv], capture_output=True, text=True)
        self.assertEqual(p.returncode, code, p.stderr)
        return json.loads(p.stdout) if p.stdout else None

    def test_consumption_and_cli_exit_codes(self):
        args = ["guard", self.broker, self.path, "--identity", self.id]
        self.assertEqual(self.cli(3, *args)["evidence"], "unknown")
        denial = statement(self.approval, "approval", self.action, "no")
        self.assertEqual(self.cli(1, *args, "--approval", denial)["decision"], "deny")
        self.cli(2, *args, "--approval", self.id)
        result = self.cli(0, *args, "--approval", self.grant)
        self.assertEqual(result["action"], self.action)
        self.assertFalse(result["executed"])
        self.assertIsNone(self.cli(4, *args, "--approval", self.grant)["action"])

    def test_role_keys_and_scope(self):
        pub = self.identity.with_suffix(".pub")
        with self.assertRaisesRegex(ValueError, "Independent"):
            guard.initialize(self.root / "other", pub, pub)
        other = statement(self.identity, "approval", self.action)
        with self.assertRaisesRegex(ValueError, "signature"):
            guard.consume(self.broker, self.path, self.id, other)
        for field, value in dict(
            tenant="other",
            principal="other",
            order="other",
            destination="other",
            policy="new",
            request_id="other",
            currency="CAD",
            amount_minor=3100,
            challenge="0" * 64,
            expires=self.now + 100,
        ).items():
            with self.subTest(field=field):
                grant = statement(self.approval, "approval", {**self.action, field: value})
                result = guard.consume(self.broker, self.path, self.id, grant)
                self.assertEqual(result["decision"], "hold")
                self.assertEqual(result["witnesses"]["approval"], "different scope")

    def test_expiry_after_lock_and_exclusive_end(self):
        grant = statement(
            self.approval, "approval", self.action, issued=self.now + 1, expires=self.now + 30
        )
        for offset in (0, 30, 120):
            with patch("vitryc.authorization.guard.time.time", return_value=self.now + offset):
                self.assertEqual(
                    guard.consume(self.broker, self.path, self.id, grant)["decision"], "hold"
                )

    def test_contended_permit_and_independent_uniqueness_constraints(self):
        def submit(_):
            return guard.consume(self.broker, self.path, self.id, self.grant)["decision"]

        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertCountEqual(pool.map(submit, range(4)), ["permit", "spent", "spent", "spent"])
        for update in ({"request_id": "r-43"}, {"challenge": "1" * 64}):
            changed = {**self.action, **update}
            self.path.write_text(json.dumps(changed))
            identity = statement(self.identity, "identity", changed)
            grant = statement(self.approval, "approval", changed)
            self.assertEqual(
                guard.consume(self.broker, self.path, identity, grant)["decision"], "spent"
            )
