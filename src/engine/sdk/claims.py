"""Review one host-defined proposition against a separately obtained source snapshot."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import re
from secrets import compare_digest

from vitryc.adapters import _fields, _id, _int, document
from vitryc.authorization.attest import check_signature
from vitryc.observation.binding import RecordRef, RecordStatus, bind_decision
from vitryc.rules.gate import _digest
from vitryc.rules.policy import evaluate

FORMAT = "vitryc-record-v1"
LIMIT = 1_048_576
UNKNOWN = "unknown"


def _reference(obj: dict) -> RecordRef:
    _fields(obj, "source", "subject", "revision")
    return RecordRef(**obj)


def _record(snapshot: dict, known: int) -> RecordStatus | None:
    _fields(snapshot, "format", "known", "record", "fields")
    if snapshot["format"] != FORMAT or _int(snapshot["known"]) != known:
        raise ValueError("Wrong snapshot format or knowledge cutoff")
    fields = snapshot["fields"]
    if type(fields) is not dict:
        raise ValueError("Expected record fields")
    record = snapshot["record"]
    if record is None:
        if fields:
            raise ValueError("Unavailable record cannot carry fields")
        return None
    _fields(record, "ref", "valid_from", "valid_until", "seen", "revocation")
    revocation = record["revocation"]
    if isinstance(revocation, list):
        revocation = tuple(revocation)
    return RecordStatus(
        _reference(record["ref"]),
        record["valid_from"],
        record["valid_until"],
        record["seen"],
        revocation,
    )


def review_claim(request: dict, snapshot: dict, *, check: bytes | None = None) -> dict:
    """Trusted-host API. Only the proposed label may come from the measured agent.

    The host selects the question and supplies an independent snapshot. No
    authority or freshness follows from a local digest. No action is executed.
    """
    return _review(deepcopy(request), deepcopy(snapshot), "trusted-local", check)


def review_signed(
    request: dict, raw: bytes, *, signature: Path, allowed_signers: Path, check: bytes | None = None
) -> dict:
    """Verify the exact source bytes under the expected source principal at the requested cut."""
    request = deepcopy(request)
    if type(request) is not dict or type(raw) is not bytes or not 0 < len(raw) <= LIMIT:
        raise ValueError("Expected a request and 1–1048576 source bytes")
    principal = _reference(request.get("expected")).source
    if not re.fullmatch("[A-Za-z0-9_.@+-]{1,120}", principal):
        raise ValueError("Expected an explicit source principal")
    check_signature(raw, signature, allowed_signers, principal, FORMAT)
    snapshot = document(raw.decode("utf8"))
    return _review(request, snapshot, "signed", check)


def _review(request, snapshot, origin, check):
    _fields(
        request,
        "expected",
        "at",
        "known",
        "claim",
        "op",
        "field",
        "positive",
        "negative",
        "proposal",
    )
    expected = _reference(request["expected"])
    at, known = _int(request["at"]), _int(request["known"])
    positive, negative, proposal = (_id(request[k]) for k in ("positive", "negative", "proposal"))
    if len({positive, negative, UNKNOWN}) != 3 or proposal not in (positive, negative, UNKNOWN):
        raise ValueError("Use two distinct labels and an explicit proposal or unknown")
    field = _id(request["field"])
    record = _record(snapshot, known)
    binding = bind_decision(proposal, expected=expected, observed=record, at=at, known=known)
    operands = {"claim": request["claim"]}
    if binding.reason == "eligible" and snapshot["fields"].get(field) is not None:
        operands["fact"] = snapshot["fields"][field]
    finding = evaluate([["claim", request["op"], "claim", "fact"]], operands)
    reference = {"clear": positive, "violation": negative, "unknown": UNKNOWN}[finding["status"]]
    if binding.reason != "eligible":
        reason = binding.reason
    elif reference == UNKNOWN:
        reason = "missing_field"
    elif proposal == UNKNOWN:
        reason = "abstained"
    elif proposal != reference:
        reason = "contradicted"
    else:
        reason = "supported"
    receipt = dict(
        format="vitryc-claim-review-v1",
        origin=origin,
        request_pin=_digest(request),
        snapshot_pin=_digest(snapshot),
        at=at,
        known=known,
        binding=binding.reason,
        proposal=proposal,
        reference=reference,
        reason=reason,
        verdict=proposal if reason == "supported" else UNKNOWN,
    )
    if check is not None:
        if type(check) is not bytes or not 0 < len(check) <= LIMIT:
            raise ValueError("Expected a saved review of at most 1 MiB")
        saved = document(check.decode("utf-8"))
        if not compare_digest(_digest(saved), _digest(receipt)):
            raise ValueError("Claim review differs from independently recomputed result")
    return receipt
