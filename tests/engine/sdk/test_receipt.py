from dataclasses import replace
from hashlib import sha256
import json
from unittest import TestCase

from examples.release_agent import agent, baseline
from vitryc.execution import ExecutionStore, fork_run
from vitryc.sdk.receipt import issue, verify


class Receipts(TestCase):
    def setUp(self):
        store = ExecutionStore()
        self.addCleanup(store.close)
        self.client, self.q, self.evidence, self.root = baseline(store, known=25)
        self.branch = fork_run(store, self.root.id, from_span=self.root.spans[0].id, agent_fn=agent)
        self.data, self.pin = issue(self.client, self.q, self.evidence, self.root, self.branch)

    def check(self, data, **options):
        args = dict(pin=self.pin, client=self.client, evidence=self.evidence, question=self.q)
        return verify(data, **{**args, **options})

    def test_only_observed_cut_is_bound(self):
        earlier = {**self.evidence, "events": self.evidence["events"][:2]}
        self.assertEqual(self.check(self.data, evidence=earlier)["reference_status"], "clear")
        for change in [
            dict(question=replace(self.q, known=30)),
            dict(question=replace(self.q, positive="hold", negative="ship")),
            dict(evidence={**earlier, "events": earlier["events"][:1]}),
        ]:
            with self.assertRaises(ValueError):
                self.check(self.data, **change)

    def test_repinned_false_labels_and_extra_fields_fail(self):
        self.assertNotIn(b"tests passed", self.data)
        self.assertNotIn(b"build-42", self.data)
        for data in [
            self.data.replace(b"supported", b"contradicted"),
            b'{"extra":true,' + self.data[1:],
            self.data + b" ",
            b"{}",
            b'{"observations":[],"observations":[]}',
        ]:
            with self.assertRaises(ValueError):
                self.check(data, pin=sha256(data).hexdigest())
        for bad_pin in ("0" * 64, "é" * 64, None, 123):
            with self.assertRaises(ValueError):
                self.check(self.data, pin=bad_pin)

    def test_simulation_rejected_and_free_text_not_exported(self):
        with self.assertRaises(ValueError):
            issue(
                self.client,
                self.q,
                self.evidence,
                self.root,
                replace(self.branch, mode="simulation"),
            )
        data, pin = issue(
            self.client,
            self.q,
            self.evidence,
            self.root,
            replace(self.branch, decision="private note"),
        )
        self.assertNotIn(b"private note", data)
        self.assertEqual(self.check(data, pin=pin)["observations"][1]["support"], "unknown")
        self.assertIsNone(json.loads(data)["observations"][1]["decision"])
