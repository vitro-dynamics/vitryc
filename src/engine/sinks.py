"""Zero-dependency structured log sinks for Vitryc traces, forks, and verification events.

Works out of the box with ``vitryc.trace(..., on_event=sink)`` and
``vitryc.fork_run(..., on_event=sink)`` to stream canonical JSON lines to stdout,
files, Electric Durable Streams, or HTTP log collectors (Datadog, Vector, Loki,
FluentBit, CloudWatch, Splunk, OTLP-JSON).
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import threading
import time
from typing import Any, Callable, TextIO
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from uuid import uuid4

EVENT_SCHEMA = "vitryc-event-v1"
_ALERT_STATUSES = frozenset({"violation", "contradicted", "blocked", "error"})


def is_alert_event(event: dict[str, Any]) -> bool:
    """Return True when an event signals a policy violation, blocked write, or runtime error."""
    ev_type = str(event.get("type") or event.get("event") or "").lower()
    status = str(event.get("status") or event.get("evidence_status") or "").lower()
    return (
        status in _ALERT_STATUSES
        or "blocked" in ev_type
        or "violation" in ev_type
        or "error" in ev_type
        or bool(event.get("error"))
    )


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


def _validate_http_url(url: str, name: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"{name} requires an http:// or https:// URL")
    return url


def _post_json(
    url: str,
    payload: Any,
    *,
    headers: dict[str, str],
    timeout: float,
    fail_open: bool,
) -> None:
    body = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    req = Request(url, data=body, headers=headers, method="POST")
    try:
        with urlopen(req, timeout=timeout):
            pass
    except Exception:
        if not fail_open:
            raise


class JsonlSink:
    """Thread-safe newline-delimited JSON (JSONL) sink for stdout, streams, or files."""

    def __init__(
        self,
        target: str | Path | TextIO | None = None,
        *,
        service: str = "vitryc",
        flush: bool = True,
        only_alerts: bool = False,
    ) -> None:
        self._service = service
        self._flush = flush
        self._only_alerts = only_alerts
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
        if self._only_alerts and not is_alert_event(event):
            return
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
        only_alerts: bool = False,
    ) -> None:
        self.url = _validate_http_url(url, "HttpLogSink")
        self._headers = {"Content-Type": "application/json", **(headers or {})}
        self._service = service
        self._timeout = timeout
        self._fail_open = fail_open
        self._only_alerts = only_alerts

    def __call__(self, event: dict[str, Any]) -> None:
        if self._only_alerts and not is_alert_event(event):
            return
        _post_json(
            self.url,
            format_event(event, service=self._service),
            headers=self._headers,
            timeout=self._timeout,
            fail_open=self._fail_open,
        )


class OtlpLogSink:
    """Export Vitryc runtime/verdict events directly to any OpenTelemetry OTLP/JSON HTTP collector."""

    def __init__(
        self,
        endpoint: str,
        *,
        headers: dict[str, str] | None = None,
        service: str = "vitryc",
        timeout: float = 3.0,
        fail_open: bool = True,
        only_alerts: bool = False,
    ) -> None:
        self.url = _validate_http_url(endpoint, "OtlpLogSink")
        self._headers = {"Content-Type": "application/json", **(headers or {})}
        self._service = service
        self._timeout = timeout
        self._fail_open = fail_open
        self._only_alerts = only_alerts

    def format_otlp(self, event: dict[str, Any]) -> dict[str, Any]:
        now_ns = str(time.time_ns())
        alert = is_alert_event(event)
        attrs = [
            {"key": "vitryc.event", "value": {"stringValue": str(event.get("type") or "vitryc.event")}},
            {"key": "vitryc.run_id", "value": {"stringValue": str(event.get("run_id") or "")}},
        ]
        for field in ("status", "evidence_status", "span", "name", "effect"):
            if event.get(field) is not None:
                attrs.append({"key": f"vitryc.{field}", "value": {"stringValue": str(event[field])}})
        return {
            "resourceLogs": [
                {
                    "resource": {
                        "attributes": [
                            {"key": "service.name", "value": {"stringValue": self._service}},
                        ]
                    },
                    "scopeLogs": [
                        {
                            "scope": {"name": "vitryc", "version": "1"},
                            "logRecords": [
                                {
                                    "timeUnixNano": now_ns,
                                    "severityNumber": 17 if alert else 9,
                                    "severityText": "ERROR" if alert else "INFO",
                                    "body": {
                                        "stringValue": json.dumps(event, sort_keys=True, default=str)
                                    },
                                    "attributes": attrs,
                                }
                            ],
                        }
                    ],
                }
            ]
        }

    def __call__(self, event: dict[str, Any]) -> None:
        if self._only_alerts and not is_alert_event(event):
            return
        _post_json(
            self.url,
            self.format_otlp(event),
            headers=self._headers,
            timeout=self._timeout,
            fail_open=self._fail_open,
        )


class DatadogLogSink:
    """Export Vitryc events & alerts to Datadog HTTP Log Intake v2 (without storing logs in Vitryc)."""

    def __init__(
        self,
        api_key: str,
        *,
        site: str = "datadoghq.com",
        endpoint: str | None = None,
        service: str = "vitryc",
        tags: list[str] | None = None,
        timeout: float = 3.0,
        fail_open: bool = True,
        only_alerts: bool = False,
    ) -> None:
        if not api_key.strip():
            raise ValueError("DatadogLogSink requires a non-empty api_key")
        url = endpoint or f"https://http-intake.logs.{site}/api/v2/logs"
        self.url = _validate_http_url(url, "DatadogLogSink")
        self._headers = {
            "Content-Type": "application/json",
            "DD-API-KEY": api_key,
        }
        self._service = service
        self._tags = ",".join(tags or ["env:production", "source:vitryc"])
        self._timeout = timeout
        self._fail_open = fail_open
        self._only_alerts = only_alerts

    def format_datadog(self, event: dict[str, Any]) -> list[dict[str, Any]]:
        alert = is_alert_event(event)
        return [
            {
                "ddsource": "vitryc",
                "ddtags": self._tags,
                "service": self._service,
                "status": "error" if alert else "info",
                "message": str(event.get("type") or "vitryc.event"),
                "vitryc": format_event(event, service=self._service),
            }
        ]

    def __call__(self, event: dict[str, Any]) -> None:
        if self._only_alerts and not is_alert_event(event):
            return
        _post_json(
            self.url,
            self.format_datadog(event),
            headers=self._headers,
            timeout=self._timeout,
            fail_open=self._fail_open,
        )


class LangfuseSink:
    """Push Vitryc events & deterministic verdicts to an existing Langfuse server (Ingestion API)."""

    def __init__(
        self,
        public_key: str,
        secret_key: str,
        *,
        host: str = "https://cloud.langfuse.com",
        timeout: float = 3.0,
        fail_open: bool = True,
        only_alerts: bool = False,
    ) -> None:
        if not public_key.strip() or not secret_key.strip():
            raise ValueError("LangfuseSink requires public_key and secret_key")
        base = host.rstrip("/")
        self.url = _validate_http_url(f"{base}/api/public/ingestion", "LangfuseSink")
        creds = base64.b64encode(f"{public_key}:{secret_key}".encode("utf-8")).decode("ascii")
        self._headers = {
            "Content-Type": "application/json",
            "Authorization": f"Basic {creds}",
        }
        self._timeout = timeout
        self._fail_open = fail_open
        self._only_alerts = only_alerts

    def format_langfuse(self, event: dict[str, Any]) -> dict[str, Any]:
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        trace_id = str(event.get("run_id") or uuid4().hex)
        return {
            "batch": [
                {
                    "id": uuid4().hex,
                    "type": "event-create",
                    "timestamp": ts,
                    "body": {
                        "id": uuid4().hex,
                        "traceId": trace_id,
                        "name": str(event.get("type") or "vitryc.event"),
                        "level": "ERROR" if is_alert_event(event) else "DEFAULT",
                        "metadata": event,
                    },
                }
            ]
        }

    def __call__(self, event: dict[str, Any]) -> None:
        if self._only_alerts and not is_alert_event(event):
            return
        _post_json(
            self.url,
            self.format_langfuse(event),
            headers=self._headers,
            timeout=self._timeout,
            fail_open=self._fail_open,
        )


def import_trace_to_store(
    store: Any,
    payload: dict[str, Any],
    *,
    name: str | None = None,
) -> Any:
    """Import an external trace export (OTLP `resourceSpans` or Langfuse observations) into Vitryc.

    Lets teams keep their existing log sink (Datadog / Langfuse / OTel) for firehose storage
    and pull a single failing production trace into Vitryc Studio to inspect, fork, and fix.
    """
    from vitryc.execution_models import RunRecord, SpanRecord

    now = datetime.now(timezone.utc).isoformat()
    run_id = uuid4().hex
    spans: list[SpanRecord] = []

    if isinstance(payload.get("resourceSpans"), list):
        seq = 0
        trace_label = name or "otel-import"
        for resource in payload["resourceSpans"]:
            for scope in resource.get("scopeSpans", []):
                for raw_span in scope.get("spans", []):
                    attrs = {
                        a.get("key"): next(iter((a.get("value") or {}).values()), None)
                        for a in raw_span.get("attributes", [])
                        if isinstance(a, dict)
                    }
                    status_code = (raw_span.get("status") or {}).get("code", 0)
                    spans.append(
                        SpanRecord(
                            id=str(raw_span.get("spanId") or uuid4().hex),
                            run_id=run_id,
                            seq=seq,
                            name=str(raw_span.get("name") or f"span-{seq}"),
                            kind=str(attrs.get("vitryc.kind") or "tool"),
                            effect=str(attrs.get("vitryc.effect") or "unknown"),
                            status="error" if status_code == 2 else "ok",
                            model=attrs.get("gen_ai.request.model") or attrs.get("vitryc.model"),
                            input=attrs.get("input"),
                            output=attrs.get("output"),
                            created_at=now,
                        )
                    )
                    seq += 1
        run = RunRecord(
            id=run_id,
            name=trace_label,
            mode="recorded",
            status="error" if any(s.status == "error" for s in spans) else "ok",
            metadata={"imported_from": "otlp"},
            started_at=now,
            finished_at=now,
            spans=spans,
        )
        store.save_run(run)
        return run

    if isinstance(payload.get("observations"), list):
        obs = payload["observations"]
        for seq, item in enumerate(obs):
            kind = "model" if str(item.get("type", "")).upper() == "GENERATION" else "tool"
            spans.append(
                SpanRecord(
                    id=str(item.get("id") or uuid4().hex),
                    run_id=run_id,
                    seq=seq,
                    name=str(item.get("name") or f"step-{seq}"),
                    kind=kind,
                    effect=str((item.get("metadata") or {}).get("effect") or "unknown"),
                    status="error" if str(item.get("level", "")).upper() == "ERROR" else "ok",
                    model=item.get("model"),
                    input=item.get("input"),
                    output=item.get("output"),
                    created_at=now,
                )
            )
        run = RunRecord(
            id=run_id,
            name=name or str(payload.get("name") or "langfuse-import"),
            mode="recorded",
            status="error" if any(s.status == "error" for s in spans) else "ok",
            decision=payload.get("output"),
            metadata={"imported_from": "langfuse", "external_trace_id": payload.get("id")},
            started_at=now,
            finished_at=now,
            spans=spans,
        )
        store.save_run(run)
        return run

    raise ValueError("Expected an OTLP 'resourceSpans' or Langfuse 'observations' trace export")


class MultiSink:
    """Fan out Vitryc events to multiple sinks (JSONL, Durable Streams, OTLP, Datadog, Langfuse)."""

    def __init__(self, *sinks: Callable[[dict[str, Any]], Any]) -> None:
        self._sinks = list(sinks)

    def __call__(self, event: dict[str, Any]) -> None:
        for sink in self._sinks:
            sink(event)
