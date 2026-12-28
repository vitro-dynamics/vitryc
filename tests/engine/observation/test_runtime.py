"""Vitryc runtime conservation, checkpoint and integration controls."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase, skipUnless
from unittest.mock import Mock
import json

from vitryc import Observer, correlate, replay
from vitryc.observation import vitryc_run, runtime, runtime_math


class Runtime(TestCase):
    def test_every_prefix_and_checkpoint_resume(self):
        ob = Observer("job")
        states = [
            ob.state(),
            ob.call("a", "lookup", {"name": "private detail"}),
            ob.call("b", "lookup", {}),
            ob.result("b", "lookup", {"ok": 1}),
            ob.neural({"private detail": [1.2]}),
            ob.finish(b"private detail"),
        ]
        trace = ob.export()
        self.assertNotIn("private detail", json.dumps(trace))
        for n, state in enumerate(states):
            self.assertEqual(replay(trace, step=n, checkpoint=state["checkpoint"]), state)
            prefix = dict(trace, events=trace["events"][:n], checkpoint=state["checkpoint"])
            restored = Observer.resume(prefix, checkpoint=state["checkpoint"])
            self.assertEqual(restored.state(), state)
            if n < len(states) - 1:
                with self.assertRaises(ValueError):
                    replay(prefix, checkpoint=trace["checkpoint"])
        with self.assertRaises(ValueError):
            ob.result("a", "lookup", None)
        trace["events"][0]["digest"] = "0" * 64
        with self.assertRaises(ValueError):
            replay(trace)
        self.assertEqual(replay(ob.export()), ob.state())
        self.assertEqual(ob.state()["pending"], ["a"])

    def test_diagnostics_are_separately_bound_in_order(self):
        ob = Observer("run")
        reports = [{"value": 1}, {"value": 2}]
        for report in reports:
            ob.neural(report)
        trace = ob.export()

        def verify(data):
            return runtime.verify_neural(trace, data, checkpoint=trace["checkpoint"])

        self.assertEqual(verify(reports), ob.state())
        for wrong in ([], reports[:1], reports[::-1], [reports[0], {"value": 3}]):
            with self.assertRaises(ValueError):
                verify(wrong)

    def test_invalid_calls_are_atomic(self):
        ob = Observer("run")
        expected = ob.call("one", "lookup", {})
        for rejected in (
            lambda: ob.call("one", "lookup", {}),
            lambda: ob.result("one", "other", {}),
            lambda: ob.result("one", "lookup", None, ok=1),
            lambda: ob.call("two", "tool", {"x": float("nan")}),
            lambda: ob.call("two", "tool", {1: 2}),
            lambda: ob.call("two", "tool", {"x": "a" * 65536}),
        ):
            with self.assertRaises(ValueError):
                rejected()
            self.assertEqual(ob.state(), expected)
        ob.result("one", "lookup", None, False)
        with self.assertRaises(ValueError):
            ob.result("one", "lookup", {})
        ob.call("two", "lookup", {})
        ob.result("two", "lookup", {})
        self.assertEqual(ob.state()["failed"], 1)
        self.assertEqual(ob.state()["succeeded"], 1)

    def test_callback_error_propagates_once_without_message(self):
        fn = Mock(side_effect=RuntimeError("private detail"))
        ob = Observer("run")
        with self.assertRaisesRegex(RuntimeError, "private detail"):
            ob.invoke("a", "lookup", {}, fn)
        self.assertEqual(ob.state()["failed"], 1)
        self.assertNotIn("private detail", json.dumps(ob.export()))
        replay(ob.export())
        fn.assert_called_once_with()
        # A returned non-JSON object has no recordable outcome. Never repeat it.
        bad = Mock(return_value=object())
        with self.assertRaises(ValueError):
            ob.invoke("b", "invalid", {}, bad)
        self.assertEqual(ob.state()["pending"], ["b"])
        bad.assert_called_once_with()

    def test_inflight_callback_reserves_return_slot(self):
        ob = Observer("overlap")
        ready, release = Event(), Event()

        def slow():
            ready.set()
            if not release.wait(3):
                raise TimeoutError()
            return "done"

        with ThreadPoolExecutor(max_workers=1) as pool:
            first = pool.submit(ob.invoke, "a", "slow", {}, slow)
            try:
                self.assertTrue(ready.wait(2))
                self.assertEqual(ob.invoke("b", "fast", {}, lambda: 1), 1)
                with self.assertRaises(ValueError):
                    ob.finish(b"early")
                with self.assertRaises(ValueError):
                    ob.result("a", "slow", None)
                for i in range(runtime.MAX_EVENTS - 4):
                    ob.neural({"step": i})
                with self.assertRaises(ValueError):
                    ob.neural({})
            finally:
                release.set()
            self.assertEqual(first.result(), "done")
        self.assertEqual(ob.state()["step"], runtime.MAX_EVENTS)
        self.assertEqual(ob.state(), replay(ob.export()))

    def test_exhaustive_short_language(self):
        result = runtime_math.run()
        self.assertEqual(result["checked"], 19608)
        self.assertEqual(result["valid_prefixes"] + result["rejected"], 19608)
        self.assertEqual(result["disagreements"], 0)
        self.assertGreater(result["wrong_accepts_by_count_only"], 0)

    @skipUnless(which("ssh-keygen"), "Signed demo requires OpenSSH")
    def test_dyad_link_checks_input_return_response_and_checkpoint(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "example"
            summary = vitryc_run.demo(root)
            self.assertEqual(summary["claim_history"], ["unknown", "established", "refuted"])
            did = summary["decision_id"]
            raw = (root / "response.json").read_bytes()
            trace = runtime.read(root / "trace.json")

            def check(doc, reply=raw, attempt="attempt-1"):
                return correlate(
                    root / "ledger", did, reply, doc, checkpoint=doc["checkpoint"], call_id=attempt
                )

            self.assertEqual(check(trace), runtime.read(root / "report-4.json"))
            with self.assertRaises(ValueError):
                check(trace, raw + b" ")
            with self.assertRaises(ValueError):
                check(trace, attempt="other")
            for kind in ("result", "call", "neural"):
                altered = Observer(did)
                for row in trace["events"][:-1]:
                    altered._append(dict(row, digest="1" * 64) if kind == row["kind"] else row)
                if kind == "neural":
                    altered.neural({"confidence": 1})
                altered.finish(raw)
                if kind == "neural":
                    self.assertEqual(check(altered.export())["pair"], check(trace)["pair"])
                else:
                    with self.assertRaisesRegex(ValueError, "receipt"):
                        check(altered.export())
