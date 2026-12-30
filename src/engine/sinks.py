"""Zero-dependency structured log sinks for Vitryc traces, forks, and verification events.

Works out of the box with ``vitryc.trace(..., on_event=sink)`` and
``vitryc.fork_run(..., on_event=sink)`` to stream canonical JSON lines to stdout,
files, Electric Durable Streams, or HTTP log collectors (Datadog, Vector, Loki,
FluentBit, CloudWatch, Splunk, OTLP-JSON).
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import threading
from typing import Any, Callable, TextIO
from urllib.parse import urlparse
from urllib.request import Request, urlopen

EVENT_SCHEMA = "vitryc-event-v1"


def format_event(event: dict[str, Any], *, service: str = "vitryc") -> dict[str, Any]:
    """Wrap a raw Vitryc runtime event in a stable structured log envelope."""
    return {
        "schema": EVENT_SCHEMA,
        "service": service,
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
        "event": str(event.get("type") or event.get("event") or "vitryc.event"),
        "run_id": event.get("run_id"),
        "payload": event,
    }


class JsonlSink:
    """Thread-safe newline-delimited JSON (JSONL) sink for stdout, streams, or files."""

    def __init__(
        self,
        target: str | Path | TextIO | None = None,
        *,
        service: str = "vitryc",
        flush: bool = True,
    ) -> None:
        self._service = service
        self._flush = flush
        self._lock = threading.Lock()
        self._path: Path | None = None
        self._stream: TextIO | None = None
        if target is None:
            self._stream = sys.stdout
        elif isinstance(target, (str, Path)):
            self._path = Path(target)
            self._path.parent.mkdir(parents=True, exist_ok=True)
        else:
            self._stream = target

    def __call__(self, event: dict[str, Any]) -> None:
        line = json.dumps(
            format_event(event, service=self._service),
            sort_keys=True,
            default=str,
            separators=(",", ":"),
        )
        with self._lock:
            if self._path is not None:
                with self._path.open("a", encoding="utf-8") as handle:
                    handle.write(line + "\n")
            elif self._stream is not None:
                self._stream.write(line + "\n")
                if self._flush:
                    self._stream.flush()


class HttpLogSink:
    """Minimal stdlib HTTP JSON log sink for log collectors and webhooks.

    Defaults to ``fail_open=True`` so transient collector outages never abort an
    instrumented agent run.
    """

    def __init__(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        service: str = "vitryc",
        timeout: float = 3.0,
        fail_open: bool = True,
    ) -> None:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("HttpLogSink requires an http:// or https:// URL")
        self.url = url
        self._headers = {"Content-Type": "application/json", **(headers or {})}
        self._service = service
        self._timeout = timeout
        self._fail_open = fail_open

    def __call__(self, event: dict[str, Any]) -> None:
        body = json.dumps(
            format_event(event, service=self._service),
            sort_keys=True,
            default=str,
        ).encode("utf-8")
        req = Request(self.url, data=body, headers=self._headers, method="POST")
        try:
            with urlopen(req, timeout=self._timeout):
                pass
        except Exception:
            if not self._fail_open:
                raise


class MultiSink:
    """Fan out Vitryc events to multiple sinks (JSONL, Durable Streams, HTTP, callbacks)."""

    def __init__(self, *sinks: Callable[[dict[str, Any]], Any]) -> None:
        self._sinks = list(sinks)

    def __call__(self, event: dict[str, Any]) -> None:
        for sink in self._sinks:
            sink(event)
