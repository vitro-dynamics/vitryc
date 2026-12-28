"""Operator-witnessed signed checks, consumed exactly once per local project lineage."""

from copy import deepcopy
import json
from pathlib import Path
import re
import time

from vitryc import workspace
from vitryc.adapters import _fields, _id, _int, document
from vitryc.authorization import coverage
from vitryc.authorization.attest import check_signature
from vitryc.journal import archive
from vitryc.rules import gate

NAMESPACE = "vitryc-close-v1"
CONTENT = "vitryc-close-content-v1"
SCHEMA = """CREATE TABLE IF NOT EXISTS consumed_checks(
 challenge TEXT PRIMARY KEY NOT NULL, run TEXT NOT NULL, version INTEGER NOT NULL,
 record TEXT NOT NULL, UNIQUE(run,version))"""


def canonical(request):
    return json.dumps(
        request, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":")
    ).encode("ascii")


def _continuation(previous, request):
    scope = request["scope"]
    prior = previous["request"]["scope"]
    if any(prior[k] != scope[k] for k in ("run", "contract", "pin", "model")) or any(
        prior[k] > scope[k] for k in ("at", "known")
    ):
        raise ValueError("Run scope changed or clock moved backwards")
    if {a: i["previous"] for a, i in request["issuers"].items()} != previous["receipt"]["heads"]:
        raise ValueError("Use the last consumed source heads")


def _validate(challenge, run, version, raw):
    data = document(raw)
    request = data["request"]
    receipt = data["receipt"]
    if (
        data["version"] != version
        or request["scope"]["challenge"] != challenge
        or request["scope"]["run"] != run
        or gate._digest(request) != receipt["request_pin"]
        or receipt["decision"]["run"] != run
        or data["pin"] != gate._digest([NAMESPACE, version, data["witness"], request, receipt])
    ):
        raise ValueError("Inconsistent signed decision journal")
    return data


def lookup(run, *, version=None):
    """Retrieve an audit record, never a new authorization or a fresh source check."""
    _id(run)
    if workspace.current.get().database is None:
        raise ValueError("Use a named project")
    if version is not None and (type(version) is not int or not 1 <= version <= 2**63 - 1):
        raise ValueError("Use a positive decision version")
    with archive._connection() as db:
        archive.require_current()
        if (
            db is None
            or not db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='consumed_checks'"
            ).fetchone()
        ):
            raise ValueError("Unknown signed decision")
        row = db.execute(
            "SELECT challenge,run,version,record FROM consumed_checks WHERE run=? AND (? IS NULL OR version=?) ORDER BY version DESC LIMIT 1",
            (run, version, version),
        ).fetchone()
        if row is None:
            raise ValueError("Unknown signed decision")
        try:
            return dict(historical=True, record=_validate(*row))
        except (KeyError, TypeError, IndexError) as exc:
            raise ValueError("Malformed signed decision") from exc


def check(db):
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='consumed_checks'"
    ).fetchone():
        return 0
    prior = None
    count = 0
    for row in db.execute(
        "SELECT challenge,run,version,record FROM consumed_checks ORDER BY run,version"
    ):
        data = _validate(*row)
        same = prior and prior["request"]["scope"]["run"] == row[1]
        if row[2] != (prior["version"] + 1 if same else 1):
            raise ValueError("Signed decision version gap")
        if same:
            _check_profile(prior, data["receipt"])
            _continuation(prior, data["request"])
        prior = data
        count += 1
    return count


def close_payload(request, streams):
    """Witness-side only: derive commitments from separately collected ordered events."""
    scope = request["scope"]
    _fields(streams, *request["issuers"])
    heads = {}
    for agent, issuer in request["issuers"].items():
        events = streams[agent]
        if not isinstance(events, list) or len(events) != _int(issuer["last"]) or len(events) > 256:
            raise ValueError("Independent stream count mismatch")
        records = [dict(sequence=i, event=event) for i, event in enumerate(events, 1)]
        coverage._events(records, agent, scope)
        pin = coverage._prefix(scope["run"], scope["model"], agent, issuer["signer"], records)
        heads[agent] = dict(last=len(records), pin=pin)
    return canonical([request, heads])


def consume(
    *, request, sources, allowed_signers, max_age, witness, witness_signature, match_contents=False
):
    if workspace.current.get().database is None:
        raise ValueError("Use a named project for challenge consumption")
    request = deepcopy(request)
    if not re.fullmatch("[A-Za-z0-9_.@+-]{1,120}", _id(witness)):
        raise ValueError("Invalid independent principal")
    payload = canonical(request)
    if len(payload) > coverage.LIMIT:
        raise ValueError("Request exceeds 1 MiB")
    if type(match_contents) is not bool:
        raise ValueError("Choose a boolean witness mode")
    receipt = coverage.decide(
        request=request, sources=sources, allowed_signers=allowed_signers, max_age=max_age
    )
    namespace = CONTENT if match_contents else NAMESPACE
    if match_contents:
        payload = canonical([request, receipt["heads"]])
    check_signature(payload, Path(witness_signature), Path(allowed_signers), witness, namespace)
    if match_contents:
        receipt["witness_profile"] = CONTENT
    if any(issuer["signer"] == witness for issuer in request["issuers"].values()):
        raise ValueError("Separate the close witness from event sources")
    return _spend(request, receipt, witness, max_age)


def _check_profile(last, receipt):
    if (
        last["receipt"].get("witness_profile") == CONTENT
        and receipt.get("witness_profile") != CONTENT
    ):
        raise ValueError("Cannot downgrade a content-witnessed run")


def _spend(request, receipt, witness, max_age):
    scope = request["scope"]
    run = scope["run"]
    with archive._connection(write=True) as db:
        db.execute("BEGIN IMMEDIATE")
        archive.require_current()
        db.execute(SCHEMA)
        if db.execute(
            "SELECT 1 FROM consumed_checks WHERE challenge=?", (scope["challenge"],)
        ).fetchone():
            raise ValueError("Challenge already consumed")
        previous = db.execute(
            "SELECT challenge,run,version,record FROM consumed_checks WHERE run=? ORDER BY version DESC LIMIT 1",
            (run,),
        ).fetchone()
        if previous:
            last = _validate(*previous)
            _check_profile(last, receipt)
            _continuation(last, request)
        version = previous[2] + 1 if previous else 1
        now = int(time.time())
        if any(not 0 <= now - issued <= max_age for issued in receipt["issued"].values()):
            raise ValueError("Expired while acquiring commit lock")
        pin = gate._digest([NAMESPACE, version, witness, request, receipt])
        data = dict(version=version, witness=witness, request=request, receipt=receipt, pin=pin)
        db.execute(
            "INSERT INTO consumed_checks VALUES(?,?,?,?)",
            (scope["challenge"], run, version, canonical(data).decode("ascii")),
        )
    return {**receipt, "consumed": True, "version": version, "record_pin": pin, "witness": witness}
