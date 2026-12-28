"""Shared acceptance and rejection vectors for record and standalone Dissenter."""

from copy import deepcopy
import json
from pathlib import Path
from shutil import which
from subprocess import run
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from vitryc import Observer
from vitryc.observation.canon import issue, pin, verify
from vitryc.observation.runtime import fingerprint

VERIFIER = Path(__file__).resolve().parents[3] / "portable" / "verify.mjs"
DEMO_PIN = "57a7e6e8a0dffff0d74a9bd011969444176be80e5a36951465d11ee18a00ef77"
CEDAR = {"tracking_code": "CEDAR-82"}
MAPLE = {"tracking_code": "MAPLE-17"}


def example(result=CEDAR, response=b"CEDAR-82", *, ok=True, neural=False):
    ob = Observer("demo")
    ob.call("lookup-1", "lookup_order", {"order_id": "A17"})
    if neural:
        ob.neural({"step": 1})
    ob.result("lookup-1", "lookup_order", result, ok=ok)
    if response is not None:
        ob.finish(response)
    return issue(ob.export(), result)


def accepted():
    yield "established", example()
    yield "established", example(dict(MAPLE, color="blue"), b"MAPLE-17", neural=True)
    yield "refuted", example(MAPLE)
    yield "refuted", example(response=b"CEDAR-82\n")
    yield "unknown", example({})
    yield "unknown", example({"color": "blue"})
    yield "unknown", example(response=None)
    yield "unknown", example(ok=False)
    yield "unknown", example(None, ok=False)
    ob = Observer("prefix")
    yield "unknown", issue(ob.export(), None)
    ob.call("lookup-1", "lookup_order", {"order_id": "A17"})
    yield "unknown", issue(ob.export(), None)
    ob.finish(b"CEDAR-82")
    yield "unknown", issue(ob.export(), None)


def rechain(record, events):
    trace = record["trace"]
    head = fingerprint([trace["format"], trace["run"]])
    for event in events:
        head = fingerprint([head, event])
    return dict(record, trace=dict(trace, events=events, checkpoint=head))


def rejected():
    record = example()
    yield dict(record, verdict="unknown")
    yield dict(record, contract="a17-tracking-v2")
    yield dict(record, format="argus-canon-v2")
    yield dict(record, pin=DEMO_PIN)
    yield dict(record, trace=Observer("Bad_Run").export(), result=None, verdict="unknown")
    yield dict(record, trace=dict(record["trace"], format="argus-runtime-v2"))
    yield dict(record, result=MAPLE, verdict="refuted")
    yield dict(record, result=None, verdict="unknown")
    yield dict(issue(Observer("empty").export(), None), result=CEDAR)
    yield dict(example(ok=False), result=MAPLE)
    yield dict(record, trace=dict(record["trace"], checkpoint="0" * 64))
    changed = example(neural=True)
    changed["trace"]["events"][1]["digest"] = "0" * 64
    yield changed

    # Even with a fresh checkpoint, invalid histories and disclosures must fail.
    call, result, response = record["trace"]["events"]
    for events in (
        [dict(call, digest=fingerprint({"order_id": "A18"})), result, response],
        [dict(call, tool="other"), dict(result, tool="other"), response],
        [dict(call, id="other"), dict(result, id="other"), response],
        [call, dict(result, ok=1), response],
        [call, result, dict(response, extra=True)],
        [call, result, dict(response, digest="A" * 64)],
        [result, call, response],
        [call, call, result, response],
        [call, result, result, response],
        [call, result, response, dict(response, kind="neural")],
        [dict(response, kind="neural")] * 254 + [call, result, response],
    ):
        yield rechain(record, events)
    for bad in (None, {"tracking_code": ["CEDAR-82"]}, dict(CEDAR, color="red"), {"x": 1}):
        events = [call, dict(result, digest=fingerprint(bad)), response]
        yield rechain(dict(record, result=bad), events)


class Canon(TestCase):
    def test_verdicts_and_commitments(self):
        for expected, record in accepted():
            self.assertEqual(verify(record), expected)
        for record in rejected():
            with self.assertRaises(ValueError):
                verify(record)
        with self.assertRaises(ValueError):
            issue(example()["trace"], MAPLE)

    def test_pin_and_snapshot(self):
        original = example()
        trace, disclosure = deepcopy(original["trace"]), CEDAR.copy()
        record = issue(trace, disclosure)
        trace["events"].clear()
        disclosure.clear()
        self.assertEqual(record, original)
        self.assertEqual(pin(record), DEMO_PIN)
        self.assertEqual(verify(record, pin=DEMO_PIN), "established")
        # An internally consistent substitution passes unpinned, even with the same verdict.
        replacement = example(neural=True)
        self.assertEqual(verify(replacement), "established")
        with self.assertRaises(ValueError):
            verify(replacement, pin=DEMO_PIN)

    @skipUnless(which("node"), "Verifier requires Node.js 18+")
    def test_standalone_verifier(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "record.json"

            def check(raw, *pins):
                path.write_bytes(raw)
                return run(["node", VERIFIER, path, *pins], cwd=tmp, capture_output=True)

            for expected, record in accepted():
                raw = json.dumps(record, indent=2).encode()
                proc = check(raw, pin(record))
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(json.loads(proc.stdout), {"verdict": expected})
            for record in rejected():
                self.assertNotEqual(check(json.dumps(record).encode()).returncode, 0)
            raw = json.dumps(example(neural=True)).encode()
            self.assertEqual(check(raw).returncode, 0)
            self.assertNotEqual(check(raw, DEMO_PIN).returncode, 0)
            self.assertNotEqual(check(raw, "").returncode, 0)
            duplicate = raw.replace(b'"ok": true', b'"\\u006fk": false, "ok": true')
            for malformed in (duplicate, raw[:-1], b"\xff" + raw):
                self.assertNotEqual(check(malformed).returncode, 0)
