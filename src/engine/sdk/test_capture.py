"""Capture 129: no live services, SDK dependencies, provider calls or real sockets."""

from __future__ import annotations

from hashlib import sha256
from io import BytesIO, StringIO
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from vitryc.capture import SubmissionError, from_otlp, observe, submit, validate


SPAN = dict(
    name="lookup", kind="tool", status="ok", duration_ms=2, input_tokens=None, output_tokens=None
)
GOOD = dict(
    format="vitryc-capture-1",
    run="order-42",
    source="example",
    status="ok",
    duration_ms=5,
    spans=[SPAN],
)
PRIVATE = "private-example-do-not-export"


class CaptureChecks(unittest.TestCase):
    def test_observe_and_export_are_local_and_detached(self) -> None:
        with (
            patch("socket.create_connection", side_effect=AssertionError),
            patch(
                "vitryc.capture.perf_counter_ns", side_effect=[0, 1_900_000, 4_000_000, 5_500_000]
            ),
        ):
            with observe("order-42", source="example") as run:
                with run.span("lookup", kind="tool") as span:
                    with self.assertRaises(RuntimeError):
                        run.export()
            capture = run.export()
            self.assertEqual(capture, GOOD)
            checked = validate(capture)
            checked["spans"][0]["name"] = "modified"
            self.assertEqual(capture, GOOD)
            capture["spans"].clear()
            self.assertEqual(run.export(), GOOD)
        with self.assertRaises(RuntimeError):
            span.fail()
        with self.assertRaises(RuntimeError), run.span("late"):
            pass

    def test_nested_caught_failure_and_manual_usage(self) -> None:
        with observe("r", source="host") as run:
            with run.span("outer"):
                with self.assertRaises(TimeoutError), run.span("retry-1", kind="tool"):
                    raise TimeoutError(PRIVATE)
                with run.span("retry-2", kind="model") as span:
                    span.tokens(input_tokens=None, output_tokens=0)
        data = run.export()
        self.assertEqual(data["status"], "error")
        self.assertEqual([s["status"] for s in data["spans"]], ["ok", "error", "ok"])
        self.assertEqual(data["spans"][2]["output_tokens"], 0)
        self.assertNotIn(PRIVATE, json.dumps(data))

    def test_never_replace_host_failure_even_for_unexportable_run(self) -> None:
        failure = KeyboardInterrupt(PRIVATE)
        with self.assertRaises(KeyboardInterrupt) as caught, observe("r", source="host") as run:
            with run.span("active"):
                raise failure
        self.assertIs(caught.exception, failure)
        self.assertEqual(run.export()["spans"][0]["status"], "error")
        self.assertNotIn(PRIVATE, json.dumps(run.export()))
        with self.assertRaises(KeyboardInterrupt), observe("r", source="host") as later:
            with later.span("finished"):
                pass
            raise failure
        self.assertEqual(later.export()["status"], "error")
        with self.assertRaises(KeyboardInterrupt), observe("r", source="host") as empty:
            raise failure
        with self.assertRaises(ValueError):
            empty.export()
        with patch("vitryc.capture.perf_counter_ns", side_effect=[0, 0, 10**15, 10**15]):
            with self.assertRaises(KeyboardInterrupt), observe("r", source="host") as long_run:
                with long_run.span("slow"):
                    raise failure
        with self.assertRaises(ValueError):
            long_run.export()

    def test_strict_schema(self) -> None:
        obj: object
        bad: object
        for obj in (
            None,
            [],
            {**GOOD, "extra": PRIVATE},
            {**GOOD, "format": "vitryc-capture-2"},
            {**GOOD, "status": "clear"},
            {**GOOD, "spans": []},
            {**GOOD, "spans": (SPAN,)},
            {**GOOD, "spans": [SPAN] * 257},
            {**GOOD, "spans": [None]},
            {**GOOD, "duration_ms": None},
            {k: v for k, v in GOOD.items() if k != "source"},
        ):
            with self.subTest(obj=type(obj)), self.assertRaises(ValueError):
                validate(obj)
        for bad in ("", None, False, "-abc", "x\n", "é", "secret content", "a" * 97):
            for key in ("run", "source"):
                with self.assertRaises(ValueError):
                    validate({**GOOD, key: bad})
            with self.assertRaises(ValueError):
                validate({**GOOD, "spans": [{**SPAN, "name": bad}]})
        for span in (
            {**SPAN, "body": PRIVATE},
            {**SPAN, "kind": "chat"},
            {**SPAN, "status": "error"},
            {**SPAN, "status": "clear"},
            {k: v for k, v in SPAN.items() if k != "input_tokens"},
        ):
            with self.assertRaises(ValueError):
                validate({**GOOD, "spans": [span]})
        for bad in (False, True, -1, 1.0, "1", 1_000_000_001):
            with self.assertRaises(ValueError):
                validate({**GOOD, "duration_ms": bad})
            for field in ("input_tokens", "output_tokens", "duration_ms"):
                with self.assertRaises(ValueError):
                    validate({**GOOD, "spans": [{**SPAN, field: bad}]})

    def test_inclusive_limits(self) -> None:
        with observe("A" * 96, source="0_.:/-") as run:
            for _ in range(256):
                with run.span("s") as span:
                    span.tokens(input_tokens=0, output_tokens=10**9)
            with self.assertRaises(ValueError), run.span("overflow"):
                pass
        data = run.export()
        self.assertEqual(len(data["spans"]), 256)
        data["duration_ms"] = data["spans"][0]["duration_ms"] = 86_400_000
        self.assertEqual(validate(data), data)
        data["spans"][0]["duration_ms"] += 1
        with self.assertRaises(ValueError):
            validate(data)


class ProviderChecks(unittest.TestCase):
    def test_sdk_objects_and_decoded_responses(self) -> None:
        usage = dict(input_tokens=25, output_tokens=8)
        with observe("r", source="app") as run:
            with run.span("chat", kind="model") as s:
                s.openai(
                    SimpleNamespace(
                        usage=SimpleNamespace(prompt_tokens=25, completion_tokens=8),
                        choices=PRIVATE,
                    )
                )
            with run.span("responses", kind="model") as s:
                s.openai({"status": "completed", "usage": usage, "output": PRIVATE})
            with run.span("messages", kind="model") as s:
                s.anthropic(SimpleNamespace(usage=SimpleNamespace(**usage), content=PRIVATE))
            with run.span("local", kind="model") as s:
                s.ollama(dict(done=True, prompt_eval_count=25, eval_count=8, response=PRIVATE))
            with run.span("agent", kind="model") as s:
                s.langchain(SimpleNamespace(usage_metadata=usage, content=PRIVATE))
            with run.span("call", kind="tool") as s:
                s.mcp({"jsonrpc": "2.0", "result": {"content": [PRIVATE]}})
        data = run.export()
        self.assertEqual(data["status"], "ok")
        self.assertNotIn(PRIVATE, json.dumps(data))
        for span in data["spans"][:5]:
            self.assertEqual((span["input_tokens"], span["output_tokens"]), (25, 8))
        self.assertIsNone(data["spans"][5]["input_tokens"])

    def test_returned_failures(self) -> None:
        with observe("r", source="app") as run:
            with run.span("responses", kind="model") as s:
                s.openai({"status": "incomplete"})
            with run.span("messages", kind="model") as s:
                s.anthropic({"error": {"message": PRIVATE}})
            with run.span("local", kind="model") as s:
                s.ollama({"error": PRIVATE})
            with run.span("call", kind="tool") as s:
                s.mcp(SimpleNamespace(isError=True, content=[PRIVATE]))
            with run.span("rpc", kind="tool") as s:
                s.mcp({"jsonrpc": "2.0", "error": {"message": PRIVATE}})
            with run.span("manual") as s:
                s.fail()
        data = run.export()
        self.assertEqual(data["status"], "error")
        self.assertTrue(all(s["status"] == "error" for s in data["spans"]))
        self.assertNotIn(PRIVATE, json.dumps(data))

    def test_reject_partial_or_ill_typed_usage_without_mutating(self) -> None:
        with observe("r", source="app") as run:
            with run.span("model", kind="model") as s:
                s.tokens(input_tokens=1, output_tokens=2)
                with self.assertRaises(ValueError):
                    s.openai({"usage": {"prompt_tokens": 12, "completion_tokens": True}})
                with self.assertRaises(ValueError):
                    s.anthropic({"usage": {"input_tokens": 7}})
                with self.assertRaises(ValueError):
                    s.ollama({"done": False, "eval_count": 1, "prompt_eval_count": 2})
                with self.assertRaises(ValueError):
                    s.langchain({"usage_metadata": {"input_tokens": 1, "output_tokens": "0"}})
                with self.assertRaises(ValueError):
                    s.mcp({"content": []})
            with run.span("tool", kind="tool") as s:
                for result in ({}, {"content": [], "isError": 0}, {"content": PRIVATE}):
                    with self.assertRaises(ValueError):
                        s.mcp(result)
        span = run.export()["spans"][0]
        self.assertEqual((span["input_tokens"], span["output_tokens"]), (1, 2))

    def test_otlp_explicit_status_and_envelope(self) -> None:
        def batch(*rows: object) -> object:
            return {"resourceSpans": [{"scopeSpans": [{"spans": list(rows)}]}]}

        first = dict(
            traceId="a" * 32,
            spanId="b" * 16,
            name=PRIVATE,
            attributes=[PRIVATE],
            startTimeUnixNano="1999900",
            endTimeUnixNano="3000000",
            status={"code": 1},
        )
        last = dict(
            first,
            spanId="c" * 16,
            startTimeUnixNano="1",
            endTimeUnixNano="8000000",
            status={"code": 2, "message": PRIVATE},
        )
        data = from_otlp(batch(first, last), run="session")
        from vitryc.commands.cli import main

        output = StringIO()
        with (
            patch("sys.argv", ["vitryc", "capture-otlp", "-", "--run", "session"]),
            patch("sys.stdin", StringIO(json.dumps(batch(first, last)))),
            patch("sys.stdout", output),
        ):
            self.assertEqual(main(), 0)
        self.assertEqual(json.loads(output.getvalue()), data)
        self.assertEqual((data["duration_ms"], data["status"]), (7, "error"))
        self.assertEqual([s["duration_ms"] for s in data["spans"]], [1, 7])
        for value in (PRIVATE, "a" * 32, "b" * 16):
            self.assertNotIn(value, json.dumps(data))
        for row in (
            first,
            None,
            dict(last, traceId="d" * 32),
            dict(last, spanId="0" * 16),
            dict(last, status={"code": 0}),
            dict(last, status={"code": True}),
            dict(last, endTimeUnixNano="0"),
            dict(last, startTimeUnixNano=1),
        ):
            with self.assertRaises(ValueError):
                from_otlp(batch(first, row), run="r")


PROJECT = "31217298-2577-41e3-adce-dbe6aea16409"
CASE = "19bd7602-31be-41e7-82cb-6061c16ab305"
BODY = json.dumps(GOOD, sort_keys=True, separators=(",", ":")).encode()
RECEIPT = {"id": CASE, "pin": sha256(BODY).hexdigest()}
URL = "http://localhost:8765/"


class SubmitChecks(unittest.TestCase):
    def setUp(self) -> None:
        # Exercise the stdlib HTTP client and response parser down to the socket boundary.
        stub = patch("socket.create_connection")
        self.addCleanup(stub.stop)
        self.connect: Mock = stub.start()
        self.sent = bytearray()
        self.connect.return_value.sendall.side_effect = self.sent.extend

    def respond(self, body: bytes, status: int = 200) -> None:
        header = (
            f"HTTP/1.1 {status} {PRIVATE}\r\nLocation: https://remote.invalid/\r\n"
            f"Content-Length: {len(body)}\r\n\r\n"
        ).encode()
        self.connect.return_value.makefile.return_value = BytesIO(header + body)

    def test_one_direct_post_canonical_pin_and_header_only_token(self) -> None:
        self.respond(json.dumps(RECEIPT).encode(), 201)
        with patch.dict("os.environ", HTTP_PROXY="http://proxy.invalid:8080"):
            result = submit(GOOD, base_url=URL, project=PROJECT, token=PRIVATE)
        self.assertEqual(result, RECEIPT)
        self.connect.assert_called_once()
        self.assertEqual(self.connect.call_args.args[0], ("127.0.0.1", 8765))
        headers, body = bytes(self.sent).split(b"\r\n\r\n")
        self.assertEqual(body, BODY)
        self.assertTrue(
            headers.startswith(f"POST /api/projects/{PROJECT}/captures HTTP/1.1\r\n".encode())
        )
        self.assertIn(f"Authorization: Bearer {PRIVATE}".encode(), headers.split(b"\r\n"))
        self.assertEqual(self.sent.count(PRIVATE.encode()), 1)

    def test_literal_loopback_origins(self) -> None:
        for url, address in (("http://127.0.0.1:8765", "127.0.0.1"), ("http://[::1]:8765", "::1")):
            self.respond(json.dumps(RECEIPT).encode())
            self.assertEqual(submit(GOOD, base_url=url, project=PROJECT, token=PRIVATE), RECEIPT)
            self.assertEqual(self.connect.call_args.args[0], (address, 8765))

    def test_invalid_arguments_never_connect(self) -> None:
        for url in (
            "https://localhost",
            "http://localhost.example",
            "http://127.0.0.1@remote",
            "http://localhost:0",
            "http://localhost:65536",
            "http://127.1",
            "//localhost",
            URL + "path",
            URL + "?q",
            URL + "#fragment",
            URL + "\n",
            "http://[::2]",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                submit(GOOD, base_url=url, project=PROJECT, token=PRIVATE)
        for token in ("", "a b", PRIVATE + "\nX: foo", "a\x00b", "é"):
            with self.assertRaises(ValueError) as caught:
                submit(GOOD, base_url=URL, project=PROJECT, token=token)
            self.assertNotIn(PRIVATE, str(caught.exception))
        with self.assertRaises(ValueError):
            submit(GOOD, base_url=URL, project=PROJECT + "/other", token=PRIVATE)
        with self.assertRaises(ValueError):
            submit({**GOOD, "secret": PRIVATE}, base_url=URL, project=PROJECT, token=PRIVATE)
        self.connect.assert_not_called()

    def test_no_redirect_retries_or_server_error_text(self) -> None:
        for status in (301, 307, 401, 409, 500):
            self.connect.reset_mock()
            self.respond(PRIVATE.encode(), status)
            with self.assertRaises(SubmissionError) as caught:
                submit(GOOD, base_url=URL, project=PROJECT, token=PRIVATE)
            self.assertEqual(caught.exception.status, status)
            self.assertNotIn(PRIVATE, str(caught.exception))
            self.connect.assert_called_once()
        self.connect.side_effect = OSError(PRIVATE)
        with self.assertRaises(SubmissionError) as caught:
            submit(GOOD, base_url=URL, project=PROJECT, token=PRIVATE)
        self.assertIsNone(caught.exception.__context__)
        self.assertNotIn(PRIVATE, str(caught.exception))

    def test_malformed_status_line_or_truncated_response(self) -> None:
        for wire in (
            PRIVATE.encode() + b"\r\n",
            b"HTTP/1.1 200 OK\r\nContent-Length: 2048\r\n\r\n" + json.dumps(RECEIPT).encode(),
        ):
            self.connect.return_value.makefile.return_value = BytesIO(wire)
            with self.assertRaises(SubmissionError) as caught:
                submit(GOOD, base_url=URL, project=PROJECT, token=PRIVATE)
            self.assertIsNone(caught.exception.__context__)
            self.assertNotIn(PRIVATE, str(caught.exception))

    def test_verify_exact_bounded_receipt(self) -> None:
        valid = json.dumps(RECEIPT).encode()
        for raw in (
            b"",
            PRIVATE.encode(),
            b"\xff",
            valid + b" " * 4096,
            b'{"id":"x",' + valid[1:],
            valid.replace(CASE.encode(), b"x"),
            valid.replace(RECEIPT["pin"].encode(), b"a" * 64),
            json.dumps({**RECEIPT, "extra": PRIVATE}).encode(),
        ):
            self.respond(raw)
            with self.assertRaises(SubmissionError) as caught:
                submit(GOOD, base_url=URL, project=PROJECT, token=PRIVATE)
            self.assertIsNone(caught.exception.__context__)
            self.assertIsNone(caught.exception.status)
            self.assertNotIn(PRIVATE, str(caught.exception))
