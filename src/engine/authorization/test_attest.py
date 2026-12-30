"""Functional integration with the system OpenSSH binary and throwaway local identities."""

import argparse
import json
from pathlib import Path
from shutil import which
import subprocess
import tempfile
import time
import unittest

from vitryc.authorization import attest
from vitryc.integrations import coding
from vitryc.rules import contracts


@unittest.skipUnless(which("ssh-keygen"), "Host-only OpenSSH receipt check")
class SignedReceipt(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.key = root / "test"
        subprocess.run(
            ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(self.key)], check=True
        )
        allowed = root / "allowed"
        allowed.write_text("ci " + (root / "test.pub").read_text())
        self.args = argparse.Namespace(
            file=root / "bundle",
            signature=root / "bundle.sig",
            signer="ci",
            allowed_signers=allowed,
            contract="ci-v1",
            max_age=60,
            run="job-7",
            base=None,
        )
        self.now = int(time.time())

    def sign(self, doc):
        self.args.file.write_text(json.dumps(doc))
        subprocess.run(
            [
                "ssh-keygen",
                "-q",
                "-Y",
                "sign",
                "-f",
                str(self.key),
                "-n",
                attest.NAMESPACE,
                str(self.args.file),
            ],
            check=True,
        )

    def test_signed_graph_requires_independent_match_and_fresh_observation(self):
        graph = contracts.bind(
            {
                "run": "job-7",
                "model": "test",
                "events": [
                    dict(
                        id="workflow",
                        agent="GitHub Actions",
                        policy="result-v1",
                        at=self.now - 50,
                        seen=self.now - 30,
                        facts={"result": "success"},
                    )
                ],
            },
            "ci-v1",
        )
        self.sign(graph)
        self.assertEqual(attest.verify(self.args)["status"], "clear")
        self.args.max_age = 10
        with self.assertRaisesRegex(ValueError, "Stale"):
            attest.verify(self.args)
        self.args.max_age = 60
        self.args.run = "job-8"
        with self.assertRaisesRegex(ValueError, "Unexpected signed run"):
            attest.verify(self.args)
        self.args.run = "job-7"
        self.args.file.write_text(self.args.file.read_text() + " ")
        with self.assertRaisesRegex(ValueError, "signature"):
            attest.verify(self.args)

    def test_signed_coding_witness(self):
        b = coding.example()
        approval = b["approval"]
        approval.update(approved_at=self.now - 20, timing_basis="execution")
        b["claim"]["reported_at"] = self.now - 10
        for row in [b["repository"], *b["receipts"]]:
            row["observed_at"] = self.now
        b["execution"] = dict(
            source="reviewer-execution",
            task=approval["task"],
            base=approval["base"],
            head=b["claim"]["head"],
            executed_at=self.now - 15,
            observed_at=self.now,
        )
        self.args.run = f"{approval['task']}:{b['claim']['head']}:execution"
        self.args.contract = "@coding"
        self.args.base = approval["base"]
        self.sign(b)
        self.assertEqual(attest.verify(self.args)["execution_status"], "clear")
        self.args.base = "a" * 40
        with self.assertRaisesRegex(ValueError, "matching base"):
            attest.verify(self.args)
