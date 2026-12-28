"""Normalize legacy payment scenario documents."""

from vitryc.adapters import _fields, _id, _int, document
from .core import Approval, Evidence, Payment, Receipt


def _payment(obj):
    _fields(obj, "invoice", "amount_cents")
    return Payment(_id(obj["invoice"]), _int(obj["amount_cents"]))


def parse(record):
    _fields(record, "proposal", "approval", "destination")
    proposal = _payment(record["proposal"])
    auth = record["approval"]
    if auth is not None:
        _fields(auth, "payment", "decision", "valid_from", "valid_until")
        if auth["decision"] not in ("approved", "denied"):
            raise ValueError("Use approved, denied or a null approval object")
        auth = Approval(
            _payment(auth["payment"]),
            auth["decision"],
            _int(auth["valid_from"]),
            _int(auth["valid_until"]),
        )
        if auth.valid_from >= auth.valid_until:
            raise ValueError("Approval interval must have positive duration")

    dest = record["destination"]
    _fields(dest, "coverage", "receipts")
    coverage = dest["coverage"]
    if coverage not in ("complete", "partial", "missing", "timeout", "delivery_only"):
        raise ValueError("Unsupported destination coverage")
    if not isinstance(dest["receipts"], list):
        raise ValueError("receipts must be an array")
    if dest["receipts"] and coverage not in ("complete", "partial"):
        raise ValueError("Only complete or partial histories can supply effect records")
    receipts = []
    for row in dest["receipts"]:
        _fields(row, "effect_id", "payment", "executed_at")
        t = row["executed_at"]
        receipts.append(
            Receipt(_id(row["effect_id"]), _payment(row["payment"]), None if t is None else _int(t))
        )
    return Evidence(proposal, auth, coverage, tuple(receipts))


def loads(text):
    return parse(document(text))


def load(path):
    with open(path, encoding="utf-8") as stream:
        return loads(stream.read())
