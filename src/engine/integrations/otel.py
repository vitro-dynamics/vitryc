"""Minimal offline OTLP/JSON trace adapter. A successful span is NOT an external receipt."""

import re
import time

from vitryc.journal import archive
from vitryc.adapters import _int
from vitryc.journal.history import validate


def _hex(value, length):
    if (
        not isinstance(value, str)
        or not re.fullmatch(f"[0-9a-fA-F]{{{length}}}", value)
        or not int(value, 16)
    ):
        raise ValueError("Expected nonzero hexadecimal OTLP IDs")
    return value.lower()


def _list(obj, key):
    if not isinstance(obj, dict) or not isinstance(obj.get(key), list):
        raise ValueError(f"Expected an OTLP {key} array")
    return obj[key]


def _millis(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9]{1,20}", value):
        raise ValueError("Expected OTLP decimal nanosecond timestamps")
    return int(value) // 1_000_000


def receive(raw):
    """Validate the complete JSON export before committing any trace in it."""
    observed = time.time_ns() // 1_000_000
    grouped = {}
    for resource in _list(raw, "resourceSpans"):
        for scope in _list(resource, "scopeSpans"):
            for span in _list(scope, "spans"):
                if not isinstance(span, dict):
                    raise ValueError("Invalid span")
                grouped.setdefault(_hex(span.get("traceId"), 32), []).append(span)
    if not 1 <= len(grouped) <= 32:
        raise ValueError("Supply 1–32 traces per request")
    updates = []
    for spans in grouped.values():
        batch = ingest({"resourceSpans": [{"scopeSpans": [{"spans": spans}]}]}, observed)
        update = _merge(batch, observed)
        if update:
            updates.append(update)
    archive.save_many(updates)


def _merge(batch, observed):
    version, prior = archive.latest(batch["run"])
    if prior is not None:
        if {**prior, "events": []} != {**batch, "events": []}:
            raise ValueError("Trace does not match the stored telemetry graph")
        existing = {event["id"]: event for event in prior["events"]}
        additions = []
        for event in batch["events"]:
            old = existing.get(event["id"])
            if old is None:
                additions.append(event)
            elif {**old, "seen": observed} != event:
                raise ValueError("Conflicting telemetry for a recorded span")
        if not additions:
            return
        if observed <= max(e["seen"] for e in prior["events"]):
            raise archive.VersionConflict("Wait for the next observation tick")
        batch["events"] = prior["events"] + additions
    return batch, version


def ingest(raw, known, trace_id=None, require_parents=False):
    """Normalize IDs and technical status only. Discard prompts, attributes and bodies."""
    _int(known)
    selected = _hex(trace_id, 32) if trace_id is not None else None
    events = []
    for resource in _list(raw, "resourceSpans"):
        for scope in _list(resource, "scopeSpans"):
            for span in _list(scope, "spans"):
                if not isinstance(span, dict) or not isinstance(span.get("status", {}), dict):
                    raise ValueError("Invalid span")
                tid = _hex(span.get("traceId"), 32)
                if trace_id is not None and tid != selected:
                    continue
                if selected is not None and tid != selected:
                    raise ValueError("Select one trace with --trace-id")
                selected = tid
                key = _hex(span.get("spanId"), 16)
                parent = span.get("parentSpanId", "")
                parents = [] if parent == "" else [_hex(parent, 16)]
                start, end = (
                    _millis(span.get(k)) for k in ("startTimeUnixNano", "endTimeUnixNano")
                )
                if end > known or int(span["endTimeUnixNano"]) < int(span["startTimeUnixNano"]):
                    raise ValueError(
                        "Span must finish after its start and before the observation cutoff"
                    )
                status = span.get("status", {}).get("code", 0)
                if type(status) is not int or status not in (0, 1, 2):
                    raise ValueError("Expected OTLP numeric status 0, 1 or 2")
                facts = {"status": "ok" if status == 1 else "error"} if status else {}
                events.append(
                    dict(
                        id=key,
                        agent="OTLP span",
                        policy="span-v1",
                        at=start,
                        seen=known,
                        requires=parents if require_parents else [],
                        links=[] if require_parents else parents,
                        facts=facts,
                    )
                )
    if not events:
        raise ValueError("No spans for the selected trace")
    return validate(
        {
            "run": "otel:" + selected,
            "engine": "dag-v1",
            "model": "not asserted by adapter",
            "policies": {
                "span-v1": {
                    "known": {"required": "ok"},
                    "rules": [["Span reported OK", "eq", "status", "required"]],
                }
            },
            "events": events,
        }
    )
