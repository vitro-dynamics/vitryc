"""Portable record v1: portable replay of one fictional A17 claim (see portable/README.md)."""

from copy import deepcopy
from hashlib import sha256
import re

from vitryc.adapters import _fields, document
from vitryc.observation.runtime import fingerprint, replay

FORMAT = "argus-canon-v1"
CONTRACT = "a17-tracking-v1"


def read(path):
    """Decode only UTF-8; never let JSON auto-detect UTF-16 or strip a BOM."""
    with path.open("rb") as stream:
        raw = stream.read(1_048_577)
    if len(raw) > 1_048_576:
        raise ValueError("record file exceeds 1 MiB")
    return document(raw.decode("utf-8"))


def _derive(trace, result):
    state = replay(trace)
    if not re.fullmatch("[a-z-]{1,128}", state["run"]):
        raise ValueError("Invalid record run ID")
    if result is not None and (
        type(result) is not dict
        or result.keys() - {"tracking_code", "color"}
        or ("tracking_code" in result and result["tracking_code"] not in ("CEDAR-82", "MAPLE-17"))
        or ("color" in result and result["color"] != "blue")
    ):
        raise ValueError("Invalid A17 result")

    for event in trace["events"]:
        if event["kind"] not in ("call", "result"):
            continue
        if event["id"] != "lookup-1" or event["tool"] != "lookup_order":
            raise ValueError("Unexpected lookup")
        if event["kind"] == "call":
            if event["digest"] != fingerprint({"order_id": "A17"}):
                raise ValueError("Wrong A17 call commitment")
        elif (event["ok"] and result is None) or event["digest"] != fingerprint(result):
            raise ValueError("Wrong A17 result commitment")
    if not (state["succeeded"] or state["failed"]) and result is not None:
        raise ValueError("Unobserved A17 result")
    response = state["response_sha256"]
    if not state["succeeded"] or not response or "tracking_code" not in result:
        return "unknown"
    expected = sha256(result["tracking_code"].encode("ascii")).hexdigest()
    return "established" if response == expected else "refuted"


def issue(trace, result):
    """Snapshot an Observer export and its disclosed lookup result, if any."""
    verdict = _derive(trace, result)
    return dict(
        format=FORMAT,
        contract=CONTRACT,
        trace=deepcopy(trace),
        result=deepcopy(result),
        verdict=verdict,
    )


def verify(record, *, pin=None):
    """Recompute the verdict, checking a trusted whole-record pin when supplied."""
    _fields(record, "format", "contract", "trace", "result", "verdict")
    if record["format"] != FORMAT or record["contract"] != CONTRACT:
        raise ValueError("Unsupported record format or contract")
    verdict = _derive(record["trace"], record["result"])
    if record["verdict"] != verdict:
        raise ValueError("Incorrect record verdict")
    if pin is not None and pin != fingerprint(record):
        raise ValueError("record pin mismatch")
    return verdict


def pin(record):
    """SHA-256 hex of the complete validated record's canonical JSON bytes."""
    verify(record)
    return fingerprint(record)
