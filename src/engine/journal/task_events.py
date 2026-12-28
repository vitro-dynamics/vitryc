"""SQLite task records: encoding, transition validation and full journal checks."""

import json
from itertools import groupby

from vitryc.adapters import _fields, _id, _int, document
from vitryc.journal import history
from vitryc.rules import contracts, gate


SCHEMA = """CREATE TABLE IF NOT EXISTS task_events(
    task TEXT NOT NULL, version INTEGER NOT NULL, request TEXT NOT NULL,
    recorded INTEGER NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY(task,version), UNIQUE(task,request))"""


def _key(value):
    if len(_id(value)) > 128:
        raise ValueError("Task identifiers must fit 128 characters")
    return value


def _encode(body):
    data = json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False)
    if len(data) > 65536:
        raise ValueError("Task entries must fit 64 KiB")
    return data


def _exists(db):
    return (
        db is not None
        and db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='task_events'"
        ).fetchone()
    )


def _trace(spec, events):
    return dict(run=spec["id"], model=spec["model"], events=events)


def _valid_spec(spec, task):
    if spec.get("id") != task:
        raise ValueError("Task key mismatch")
    _fields(spec, "kind", "id", "contract", "model", "at", "pin")
    _key(spec["id"])
    _int(spec["at"])
    _key(spec["model"])
    if spec["kind"] != "create" or gate.contract_pin(_id(spec["contract"])) != spec["pin"]:
        raise ValueError("Task policy changed; use the original registry or a new task")


def _observation(data, spec):
    _fields(data, "kind", "event", "known", "expires", "cost", "exposure")
    event = data["event"]
    if (
        not isinstance(event, dict)
        or _int(event.get("seen")) != data["known"]
        or _int(event.get("at")) > spec["at"]
    ):
        raise ValueError("Event outside task scope")
    if data["expires"] is not None and _int(data["expires"]) <= data["known"]:
        raise ValueError("Expiry must follow observation")
    _int(data["cost"])
    _int(data["exposure"])
    return event


def _validate(task, rows):
    if not rows or len(rows) > 259:
        raise ValueError("Unknown or oversized task")
    spec = rows[0]["data"]
    _valid_spec(spec, task)
    claimed = False
    closed = False
    latest = 0
    events = []
    for i, row in enumerate(rows, 1):
        _key(row["request"])
        _int(row["recorded"])
        if row["version"] != i or closed:
            raise ValueError("Invalid task transition")
        if i == 1:
            continue
        data = row["data"]
        kind = data.get("kind")
        if kind == "claim" and not claimed:
            _fields(data, "kind", "actor", "assertion", "known")
            _key(data["actor"])
            if data["assertion"] not in ("clear", "violation"):
                raise ValueError("Assert clear or violation")
            claimed = True
        elif kind == "observe" and claimed:
            events.append(_observation(data, spec))
        elif kind == "escalate" and claimed:
            _fields(data, "kind", "known", "reason")
            _id(data["reason"])
            closed = True
        else:
            raise ValueError("Expected one claim followed by observations or final escalation")
        if _int(data["known"]) < latest:
            raise ValueError("Do not backdate task knowledge")
        latest = data["known"]
    history.validate(contracts.bind(_trace(spec, events), spec["contract"]))


def _decode(record):
    version, request, recorded, raw = record
    data = document(raw)
    if not isinstance(data, dict) or _encode(data) != raw:
        raise ValueError("Malformed task entry")
    return dict(version=version, request=request, recorded=recorded, data=data)


def _rows(db, task):
    if not _exists(db):
        return []
    return [
        _decode(row)
        for row in db.execute(
            "SELECT version,request,recorded,body FROM task_events WHERE task=? ORDER BY version LIMIT 260",
            (task,),
        )
    ]


def check(db):
    if not _exists(db):
        return 0
    count = 0
    records = db.execute(
        "SELECT task,version,request,recorded,body FROM task_events ORDER BY task,version"
    )
    for task, group in groupby(records, key=lambda x: x[0]):
        _validate(task, [_decode(row[1:]) for row in group])
        count += 1
    return count
