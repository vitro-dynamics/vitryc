"""Vitryc host observation. No dispatch by name, credentials, policy or model imports."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
from threading import RLock
from typing import Callable, Optional, TypeVar

from vitryc.types import Document, Observation

from vitryc.adapters import _fields, _id, _int, document

_Result = TypeVar("_Result")
FORMAT = "argus-runtime-v1"
MAX_EVENTS = 256
MAX_BYTES = 65536


def _name(value):
    if len(_id(value)) > 128:
        raise ValueError("Run, call and tool IDs must fit 128 characters")
    return value


def _digest(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value):
        raise ValueError("Expected a SHA-256 digest")
    return value


def _json(value):
    # No implicit integer-to-string key conversion, tuples or NaN/inf.
    def check(v):
        if type(v) is dict:
            for k, x in v.items():
                if type(k) is not str:
                    raise ValueError("Expected JSON string keys")
                check(x)
        elif type(v) is list:
            for x in v:
                check(x)
        elif v is not None and type(v) not in (bool, str, int, float):
            raise ValueError("Expected JSON data")

    check(value)
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def fingerprint(value):
    raw = _json(value)
    if len(raw) > MAX_BYTES:
        raise ValueError("Use a tool payload of at most 64 KiB")
    return sha256(raw).hexdigest()


def _seed(run):
    return fingerprint([FORMAT, _name(run)])


def _link(previous, event):
    return fingerprint([previous, event])


def _validate(event):
    if not isinstance(event, dict):
        raise ValueError("Expected a runtime event")
    kind = event.get("kind")
    keys = ["kind", "digest"]
    if kind in ("call", "result"):
        keys += ["id", "tool"]
        _name(event.get("id"))
        _name(event.get("tool"))
        if kind == "result":
            keys.append("ok")
            if type(event.get("ok")) is not bool:
                raise ValueError("Expected Boolean tool status")
    elif kind not in ("response", "neural"):
        raise ValueError("Unknown runtime event")
    _fields(event, *keys)
    _digest(event["digest"])


def _summary(run, step, calls, pending, failed, response, neural, checkpoint):
    return dict(
        run=run,
        step=step,
        calls=calls,
        pending=sorted(pending),
        succeeded=calls - len(pending) - failed,
        failed=failed,
        response_sha256=response,
        neural_reports=neural,
        checkpoint=checkpoint,
    )


class Observer:
    """One ordered stream per host run. Only commitments are kept, never raw tool data."""

    def __init__(self, run: str) -> None:
        self._run = _name(run)
        self._head = _seed(run)
        self._events: list[Document] = []
        self._seen: set[str] = set()
        self._pending: dict[str, str] = {}
        self._reserved: set[str] = set()
        self._failed = self._neural = 0
        self._response: Optional[str] = None
        self._lock = RLock()

    def state(self) -> Observation:
        with self._lock:
            return _summary(
                self._run,
                len(self._events),
                len(self._seen),
                self._pending,
                self._failed,
                self._response,
                self._neural,
                self._head,
            )

    def _append(self, event):
        _validate(event)
        with self._lock:
            if self._response is not None or len(self._events) + len(self._reserved) >= MAX_EVENTS:
                raise ValueError("Runtime observation closed or full")
            head = _link(self._head, event)
            kind = event["kind"]
            if kind == "call":
                if event["id"] in self._seen:
                    raise ValueError("Use a unique ID for each attempt")
                self._seen.add(event["id"])
                self._pending[event["id"]] = event["tool"]
            elif kind == "result":
                if event["id"] in self._reserved or self._pending.get(event["id"]) != event["tool"]:
                    raise ValueError("No matching pending call for this tool")
                del self._pending[event["id"]]
                self._failed += not event["ok"]
            elif kind == "response":
                if self._reserved:
                    raise ValueError("Wait for active callbacks before finishing")
                self._response = event["digest"]
            else:
                self._neural += 1
            self._events.append(event)
            self._head = head
            return self.state()

    def call(self, call_id: str, tool: str, args: Document) -> Observation:
        if type(args) is not dict:
            raise ValueError("Tool arguments must be a JSON object")
        return self._append(dict(kind="call", id=call_id, tool=tool, digest=fingerprint(args)))

    def result(self, call_id: str, tool: str, result: object, ok: bool = True) -> Observation:
        return self._append(
            dict(kind="result", id=call_id, tool=tool, ok=ok, digest=fingerprint(result))
        )

    def neural(self, report: Document) -> Observation:
        if type(report) is not dict:
            raise ValueError("Expected a local diagnostic report")
        return self._append(dict(kind="neural", digest=fingerprint(report)))

    def finish(self, raw: bytes) -> Observation:
        if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
            raise ValueError("Expected 1–65536 response bytes")
        return self._append(dict(kind="response", digest=sha256(raw).hexdigest()))

    def invoke(
        self, call_id: str, tool: str, args: Document, callback: Callable[..., _Result]
    ) -> _Result:
        """Synchronous host callback, never selected by the trace. No automatic retry."""
        with self._lock:
            if len(self._events) + len(self._reserved) > MAX_EVENTS - 2:
                raise ValueError("No room for a complete tool call")
            # Snapshot plain JSON so caller mutation cannot change the dispatched arguments.
            if type(args) is not dict:
                raise ValueError("Tool arguments must be a JSON object")
            args = deepcopy(args)
            self.call(call_id, tool, args)
            self._reserved.add(call_id)
        # Do not hold the observer lock during third-party code. Reserve the
        # return slot first; two concurrent callbacks may finish in either order.
        try:
            result = callback(**args)
        except BaseException:
            with self._lock:
                self._reserved.remove(call_id)
                self.result(call_id, tool, None, ok=False)
            raise
        with self._lock:
            self._reserved.remove(call_id)
            self.result(call_id, tool, result)
        return result

    def export(self) -> Document:
        with self._lock:
            return dict(
                format=FORMAT, run=self._run, events=deepcopy(self._events), checkpoint=self._head
            )

    @classmethod
    def resume(cls, trace: Document, *, checkpoint: str) -> "Observer":
        _digest(checkpoint)
        trace = deepcopy(trace)
        replay(trace, checkpoint=checkpoint)
        observer = cls(trace["run"])
        for event in trace["events"]:
            observer._append(event.copy())
        return observer


def replay(
    trace: Document, *, checkpoint: Optional[str] = None, step: Optional[int] = None
) -> Observation:
    """Independent batch grouping. All positions are receipt order, not timestamps."""
    _fields(trace, "format", "run", "events", "checkpoint")
    rows = trace["events"]
    if trace["format"] != FORMAT or not isinstance(rows, list) or len(rows) > MAX_EVENTS:
        raise ValueError("Invalid Vitryc trace")
    count = len(rows) if step is None else _int(step)
    if count > len(rows):
        raise ValueError("Unknown observation step")
    head = _seed(trace["run"])
    calls: dict[str, tuple[int, Document]] = {}
    results: dict[str, tuple[int, Document]] = {}
    response = None
    neural = 0
    for i, event in enumerate(rows[:count]):
        _validate(event)
        head = _link(head, event)
        kind = event["kind"]
        if kind in ("call", "result"):
            group = calls if kind == "call" else results
            if event["id"] in group:
                raise ValueError("Repeated call or result ID")
            group[event["id"]] = (i, event)
        elif kind == "response":
            if i != count - 1:
                raise ValueError("Response must be last")
            response = event["digest"]
        else:
            neural += 1
    for k, (i, r) in results.items():
        if k not in calls or i <= calls[k][0] or calls[k][1]["tool"] != r["tool"]:
            raise ValueError("Unmatched, early or misattributed tool result")
    if count == len(rows) and head != trace["checkpoint"]:
        raise ValueError("Trace does not match its checkpoint")
    if checkpoint is not None and head != _digest(checkpoint):
        raise ValueError("External checkpoint mismatch")
    failed = sum(not r["ok"] for _, r in results.values())
    return _summary(
        trace["run"],
        count,
        len(calls),
        calls.keys() - results.keys(),
        failed,
        response,
        neural,
        head,
    )


def verify_neural(trace: Document, reports: list[Document], *, checkpoint: str) -> Observation:
    """Check separately retained diagnostics in observation order, not their truth."""
    _digest(checkpoint)
    state = replay(trace, checkpoint=checkpoint)
    if not isinstance(reports, list) or not reports or len(reports) != state["neural_reports"]:
        raise ValueError("Expected one report for every neural event")
    expected = [e["digest"] for e in trace["events"] if e["kind"] == "neural"]
    for report, digest in zip(reports, expected):
        if not isinstance(report, dict) or fingerprint(report) != digest:
            raise ValueError("Neural report does not match this trace")
    return state


def register(sub):
    cmd = sub.add_parser("trace", help="Replay one Vitryc tool trace without invoking tools")
    cmd.add_argument("file", type=Path)
    cmd.add_argument("--checkpoint", help="Independent checkpoint for the selected prefix")
    cmd.add_argument("--step", type=int, help="Read just this many events")
    cmd.add_argument(
        "--neural-report",
        action="append",
        type=Path,
        help="Check retained reports in order against a separately pinned full trace",
    )


def read(path):
    with path.open("rb") as stream:
        data = stream.read(1048577)
    if len(data) > 1048576:
        raise ValueError("Runtime trace exceeds 1 MiB")
    return document(data)
