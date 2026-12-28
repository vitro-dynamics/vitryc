"""Read-only, pinned decision boundary for developer-defined contracts."""

from hashlib import sha256
import json
from typing import Literal, TypedDict

from vitryc.adapters import _fields, _id, _int
from vitryc.rules import contracts

EXIT = {"clear": 0, "violation": 1, "unknown": 3}


class Receipt(TypedDict):
    """Stable, compact gate output. A digest is not an authority signature."""

    format: Literal["vitryc-gate-v1"]
    contract: str
    pin: str
    run: str
    at: int
    known: int
    trace_pin: str
    trace_pinned: bool
    status: Literal["clear", "violation", "unknown"]
    evidence_state: Literal["complete", "incomplete", "inconsistent"]
    passed: bool


def _digest(value):
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    )
    return sha256(encoded.encode("ascii")).hexdigest()


def contract_pin(contract):
    """Pin the selected ID, engine version and full contract, not the whole registry."""
    return _digest(["contract-v1", contract, contracts.get(contract)])


def decide(trace, *, contract, pin, run, at, known, trace_pin=None) -> Receipt:
    """No event bodies in the result. Input must already come from a trusted source."""
    if contract_pin(contract) != pin:
        raise ValueError("Contract pin mismatch; review the installed definition")
    _id(run)
    _fields(trace, "run", "model", "events")
    if trace["run"] != run:
        raise ValueError("Unexpected evidence run")
    finding = contracts.claim(trace, contract, _int(at), _int(known))
    digest = _digest(trace)
    if trace_pin is not None and trace_pin != digest:
        raise ValueError("Trace pin mismatch")
    status = finding["status"]
    return dict(
        format="vitryc-gate-v1",
        contract=contract,
        pin=pin,
        run=run,
        at=at,
        known=known,
        trace_pin=digest,
        trace_pinned=trace_pin is not None,
        status=status,
        evidence_state=finding["evidence_state"],
        passed=status == "clear",
    )
