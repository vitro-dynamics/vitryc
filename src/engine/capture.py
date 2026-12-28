"""Opt-in, metadata-only observation. Only submit() performs I/O, to local Studio."""

from __future__ import annotations

from collections.abc import Mapping
from contextlib import closing, contextmanager
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
import json
import re
from time import perf_counter_ns
from typing import Iterator, Literal, Optional, TypedDict, cast

Kind = Literal["model", "tool", "step"]
Status = Literal["ok", "error"]


class CapturedSpan(TypedDict):
    name: str
    kind: Kind
    status: Status
    duration_ms: int
    input_tokens: Optional[int]
    output_tokens: Optional[int]


class Capture(TypedDict):
    format: Literal["vitryc-capture-1"]
    run: str
    source: str
    status: Status
    duration_ms: int
    spans: list[CapturedSpan]


class Receipt(TypedDict):
    id: str
    pin: str


_MAX_MS = 86_400_000
_MAX_SPANS = 256
_MAX_TOKENS = 1_000_000_000
_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,95}")
_UUID = re.compile(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}")
_LOCAL = re.compile(r"http://(127\.0\.0\.1|localhost|\[::1\])(?::([1-9][0-9]{0,4}))?/?")


def _label(value: object) -> str:
    if type(value) is not str or not _LABEL.fullmatch(value):
        raise ValueError("Expected a capture label of 1–96 safe ASCII characters")
    return value


def _kind(value: object) -> Kind:
    if type(value) is not str or value not in ("model", "tool", "step"):
        raise ValueError("Invalid span kind")
    return cast(Kind, value)


def _status(value: object) -> Status:
    if type(value) is not str or value not in ("ok", "error"):
        raise ValueError("Invalid capture status")
    return cast(Status, value)


def _integer(value: object, maximum: int) -> int:
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError("Expected a bounded nonnegative integer")
    return value


def _tokens(value: object) -> Optional[int]:
    return None if value is None else _integer(value, _MAX_TOKENS)


def _fields(value: object, *expected: str) -> dict[str, object]:
    if type(value) is not dict or len(value) != len(expected):
        raise ValueError("Invalid object shape")
    obj = value.copy()
    if any(type(k) is not str for k in obj) or obj.keys() != set(expected):
        raise ValueError("Unexpected or missing field")
    return obj


def _span(value: object) -> CapturedSpan:
    s = _fields(value, "name", "kind", "status", "duration_ms", "input_tokens", "output_tokens")
    return CapturedSpan(
        name=_label(s["name"]),
        kind=_kind(s["kind"]),
        status=_status(s["status"]),
        duration_ms=_integer(s["duration_ms"], _MAX_MS),
        input_tokens=_tokens(s["input_tokens"]),
        output_tokens=_tokens(s["output_tokens"]),
    )


def validate(obj: object) -> Capture:
    """Validate a decoded JSON object and return a detached copy. Never filter extra keys."""
    data = _fields(obj, "format", "run", "source", "status", "duration_ms", "spans")
    if type(data["format"]) is not str or data["format"] != "vitryc-capture-1":
        raise ValueError("Unsupported capture format")
    raw = data["spans"]
    if type(raw) is not list or not 1 <= len(raw) <= _MAX_SPANS:
        raise ValueError("Expected 1–256 spans")
    spans = [_span(s) for s in raw]
    status = _status(data["status"])
    if status == "ok" and any(s["status"] == "error" for s in spans):
        raise ValueError("A failed span requires an error run")
    return Capture(
        format="vitryc-capture-1",
        run=_label(data["run"]),
        source=_label(data["source"]),
        status=status,
        duration_ms=_integer(data["duration_ms"], _MAX_MS),
        spans=spans,
    )


def _capture(
    run: str, source: str, duration: int, spans: list[CapturedSpan], *, failed: bool = False
) -> Capture:
    failed = failed or any(s["status"] == "error" for s in spans)
    return validate(
        Capture(
            format="vitryc-capture-1",
            run=run,
            source=source,
            status="error" if failed else "ok",
            duration_ms=duration,
            spans=spans,
        )
    )


def _field(obj: object, key: str, default: object = None) -> object:
    # Look up only named metadata on a trusted SDK object or decoded provider response.
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


class Span:
    """One attempt. Attach optional usage or a terminal provider result inside the span."""

    def __init__(self, name: str, kind: Kind) -> None:
        self._record = CapturedSpan(
            name=_label(name),
            kind=_kind(kind),
            status="ok",
            duration_ms=0,
            input_tokens=None,
            output_tokens=None,
        )
        self._closed = False

    def _check(self, kind: Optional[Kind] = None) -> None:
        if self._closed:
            raise RuntimeError("Span has ended")
        if kind is not None and self._record["kind"] != kind:
            raise ValueError("Wrong span kind for provider result")

    def fail(self) -> None:
        """Mark a failure returned as data, or caught inside the span."""
        self._check()
        self._record["status"] = "error"

    def tokens(self, *, input_tokens: Optional[int], output_tokens: Optional[int]) -> None:
        self._check()
        before, after = _tokens(input_tokens), _tokens(output_tokens)
        self._record["input_tokens"] = before
        self._record["output_tokens"] = after

    def _usage(self, usage: object, before: str, after: str) -> None:
        incoming = _integer(_field(usage, before), _MAX_TOKENS)
        outgoing = _integer(_field(usage, after), _MAX_TOKENS)
        self._record["input_tokens"] = incoming
        self._record["output_tokens"] = outgoing

    def openai(self, response: object) -> None:
        """OpenAI-compatible Chat Completions or Responses final result."""
        self._check("model")
        status = _field(response, "status", "completed")
        if _field(response, "error") is not None or status in ("failed", "cancelled", "incomplete"):
            self.fail()
            return
        if status != "completed":
            raise ValueError("Expected a terminal OpenAI response")
        usage = _field(response, "usage")
        if _field(usage, "prompt_tokens") is not None:
            self._usage(usage, "prompt_tokens", "completion_tokens")
        else:
            self._usage(usage, "input_tokens", "output_tokens")

    def anthropic(self, message: object) -> None:
        """Anthropic Messages result; counts exclude separate cache categories."""
        self._check("model")
        if _field(message, "error") is not None:
            self.fail()
            return
        self._usage(_field(message, "usage"), "input_tokens", "output_tokens")

    def ollama(self, response: object) -> None:
        """Ollama final generate/chat result, not an intermediate streaming chunk."""
        self._check("model")
        if _field(response, "error") is not None:
            self.fail()
            return
        if _field(response, "done") is not True:
            raise ValueError("Expected a final Ollama response")
        self._usage(response, "prompt_eval_count", "eval_count")

    def langchain(self, message: object) -> None:
        """LangChain AIMessage with standard usage_metadata."""
        self._check("model")
        self._usage(_field(message, "usage_metadata"), "input_tokens", "output_tokens")

    def mcp(self, result: object) -> None:
        """MCP CallToolResult, or its JSON-RPC response envelope. Never read content items."""
        self._check("tool")
        if _field(result, "jsonrpc") == "2.0":
            if _field(result, "error") is not None:
                self.fail()
                return
            result = _field(result, "result")
        failed = _field(result, "isError", False)
        if type(failed) is not bool or not isinstance(_field(result, "content"), list):
            raise ValueError("Expected an MCP CallToolResult")
        if failed:
            self.fail()


class Run:
    """A single local observation, with spans ordered by entry (not completion)."""

    def __init__(self, run: str, source: str) -> None:
        self._run = _label(run)
        self._source = _label(source)
        self._spans: list[Span] = []
        self._failed = False
        self._duration: Optional[int] = None

    @contextmanager
    def span(self, name: str, *, kind: Kind = "step") -> Iterator[Span]:
        if self._duration is not None:
            raise RuntimeError("Run has ended")
        if len(self._spans) >= _MAX_SPANS:
            raise ValueError("At most 256 spans per run")
        span = Span(name, kind)
        start = perf_counter_ns()
        self._spans.append(span)
        try:
            yield span
        except BaseException:
            span.fail()
            raise
        finally:
            span._record["duration_ms"] = (perf_counter_ns() - start) // 1_000_000
            span._closed = True

    def export(self) -> Capture:
        """Return a fresh, validated document only after the outer context has closed."""
        if self._duration is None or any(not s._closed for s in self._spans):
            raise RuntimeError("Finish the run and all spans before exporting")
        return _capture(
            self._run,
            self._source,
            self._duration,
            [s._record for s in self._spans],
            failed=self._failed,
        )


@contextmanager
def observe(run: str, *, source: str) -> Iterator[Run]:
    """Time a block without saving, submitting, or swallowing host exceptions."""
    observation = Run(run, source)
    start = perf_counter_ns()
    try:
        yield observation
    except BaseException:
        observation._failed = True
        raise
    finally:
        # Defer validation to export: even empty/overlong runs must preserve host errors.
        observation._duration = (perf_counter_ns() - start) // 1_000_000


def _children(obj: object, key: str) -> Iterator[dict[str, object]]:
    rows = obj.get(key) if type(obj) is dict else None
    if type(rows) is not list:
        raise ValueError("Expected an OTLP array")
    for row in rows:
        if type(row) is not dict:
            raise ValueError("Expected an OTLP object")
        yield row


def _identifier(value: object, size: int) -> str:
    if (
        type(value) is not str
        or len(value) != size
        or not re.fullmatch(r"[0-9a-fA-F]+", value)
        or not int(value, 16)
    ):
        raise ValueError("Invalid OTLP ID")
    return value.lower()


def _nanos(value: object) -> int:
    if type(value) is not str or not re.fullmatch(r"[0-9]{1,20}", value):
        raise ValueError("Expected decimal OTLP nanoseconds")
    return _integer(int(value), 2**64 - 1)


def from_otlp(obj: object, *, run: str, source: str = "otlp") -> Capture:
    """Convert one OTLP/JSON trace with explicit OK/ERROR statuses. Discard names and IDs."""
    trace: Optional[str] = None
    seen: set[str] = set()
    spans: list[CapturedSpan] = []
    earliest, latest = 2**64, 0
    rows = (
        span
        for resource in _children(obj, "resourceSpans")
        for scope in _children(resource, "scopeSpans")
        for span in _children(scope, "spans")
    )
    for row in rows:
        trace_id = _identifier(row.get("traceId"), 32)
        key = _identifier(row.get("spanId"), 16)
        if (trace is not None and trace_id != trace) or key in seen or len(seen) >= _MAX_SPANS:
            raise ValueError("Expected one trace with at most 256 unique spans")
        trace = trace_id
        seen.add(key)
        start, end = _nanos(row.get("startTimeUnixNano")), _nanos(row.get("endTimeUnixNano"))
        status = row.get("status")
        code = status.get("code") if type(status) is dict else None
        if end < start or type(code) is not int or code not in (1, 2):
            raise ValueError("Expected ordered timestamps and explicit OTLP OK or ERROR")
        earliest, latest = min(earliest, start), max(latest, end)
        spans.append(
            CapturedSpan(
                name=f"span-{len(seen)}",
                kind="step",
                status="error" if code == 2 else "ok",
                duration_ms=(end - start) // 1_000_000,
                input_tokens=None,
                output_tokens=None,
            )
        )
    return _capture(run, source, (latest - earliest) // 1_000_000, spans)


class SubmissionError(Exception):
    """No verified Studio receipt. Never include server text, headers or request data."""

    def __init__(self, status: Optional[int] = None) -> None:
        self.status = status
        super().__init__("No valid Studio receipt" if status is None else f"Studio HTTP {status}")


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate receipt key")
    return obj


def submit(capture: Mapping[str, object], *, base_url: str, project: str, token: str) -> Receipt:
    """POST once directly to loopback. Check Studio's receipt against the exact sent bytes."""
    local = _LOCAL.fullmatch(base_url) if type(base_url) is str else None
    if not local or int(local[2] or 80) > 65535:
        raise ValueError("Expected an HTTP loopback origin")
    if type(project) is not str or not _UUID.fullmatch(project):
        raise ValueError("Expected a project UUID")
    if type(token) is not str or not re.fullmatch(r"[!-~]{1,4096}", token):
        raise ValueError("Expected a local bearer token")
    body = json.dumps(
        validate(capture),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()
    # A literal IP even for localhost: no resolver, proxy, cookies or redirects.
    host = "::1" if local[1] == "[::1]" else "127.0.0.1"
    try:
        with closing(HTTPConnection(host, int(local[2] or 80), timeout=5)) as conn:
            conn.set_debuglevel(0)
            conn.request(
                "POST",
                f"/api/projects/{project.lower()}/captures",
                body,
                {
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "Connection": "close",
                },
            )
            with conn.getresponse() as response:
                if not 200 <= response.status < 300:
                    raise SubmissionError(response.status)
                length = response.length
                raw = response.read(4097)
                if length is not None and len(raw) != length:
                    raise SubmissionError()
        if len(raw) <= 4096:
            result = _fields(
                json.loads(raw.decode("utf-8"), object_pairs_hook=_unique), "id", "pin"
            )
            case, pin = result["id"], result["pin"]
            expected = sha256(body).hexdigest()
            if type(case) is str and _UUID.fullmatch(case) and pin == expected:
                return Receipt(id=case, pin=expected)
    except (OSError, HTTPException, ValueError, RecursionError):
        # Do not chain exceptions containing untrusted server text or request headers.
        pass
    raise SubmissionError()
