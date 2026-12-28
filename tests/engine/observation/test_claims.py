"""Controlled claims, not measurements of a model's hallucination rate."""

import unittest

from vitryc import Observer, verify_field


class RecordedField(unittest.TestCase):
    def capture(self, response, *, result=None, success=True):
        ob = Observer("case-1")
        args = {"order": "A17"}
        if result is None:
            result = {"code": "CEDAR-82"}
        ob.call("first", "lookup", args)
        ob.call("retry", "lookup", args)
        ob.result("retry", "lookup", {"code": "MAPLE-17"})
        ob.result("first", "lookup", result, ok=success)
        if response is not None:
            ob.finish(response)
        return dict(
            trace=ob.export(),
            checkpoint=ob.state()["checkpoint"],
            run="case-1",
            attempt="first",
            tool="lookup",
            arguments=args,
            field="code",
            result=result,
            response=response,
        )

    def test_scope_is_exactly_one_field_not_bytes_or_every_assertion(self):
        for raw, verdict in [
            (b'{ "code": "CEDAR-82", "delivered": true }\n', "established"),
            (b'{"code":"MAPLE-17"}', "refuted"),
            (b'{"code":null}', "unknown"),
            (b"{}", "unknown"),
            (None, "unknown"),
        ]:
            with self.subTest(raw=raw):
                self.assertEqual(verify_field(**self.capture(raw))["verdict"], verdict)

    def test_absent_or_failed_source_is_not_a_contradiction(self):
        raw = b'{"code":"MAPLE-17"}'
        for kwargs in ({"result": {}}, {"success": False}):
            self.assertEqual(verify_field(**self.capture(raw, **kwargs))["verdict"], "unknown")
        self.assertEqual(verify_field(**dict(self.capture(raw), result=None))["verdict"], "unknown")

    def test_invalid_disclosures_are_not_verdicts(self):
        captured = self.capture(b'{"code":"MAPLE-17"}')
        for change in [
            dict(attempt="retry"),
            dict(checkpoint=None),
            dict(checkpoint="0" * 64),
            dict(run="other"),
            dict(arguments={"order": "A18"}),
            dict(tool="other"),
            dict(result={"code": "MAPLE-17"}),
            dict(response=b'{"code":"CEDAR-82"}'),
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_field(**{**captured, **change})
        for raw in [b'{"code":1,"code":2}', b'{"code":true}', b"free prose", b"[]"]:
            with self.assertRaises(ValueError):
                verify_field(**self.capture(raw, result={"code": 1}))
