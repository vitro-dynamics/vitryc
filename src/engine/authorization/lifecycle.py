"""Trust decision records in the guard's transaction. Playback never consumes permits."""

import base64
from contextlib import closing, contextmanager
from hashlib import sha256
import json
from pathlib import Path
import re
import secrets
import sqlite3
import time

from vitryc.journal import archive
from vitryc.authorization import guard
from vitryc.adapters import _fields, _id, _int, document

CONTRACT = "refund-guard-v1"
MAX_STEPS = 32


def register(sub):
    for name, help_text in (
        ("playback", "List decisions, or verify and replay one decision without reissuing it"),
        (
            "simulate",
            "Record one simulated execution from a still-live permit; no external effects",
        ),
        ("observe", "Append a signed processor outcome or approval correction"),
        ("trust-demo", "Create a new disposable signed refund scenario for local playback"),
    ):
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("directory", type=Path)
        if name == "playback":
            cmd.add_argument("decision_id", nargs="?")
            cmd.add_argument("--step", type=int, help="Include only this many observations")
            cmd.add_argument(
                "--checkpoint", help="Expected previously retained digest at the selected step"
            )
            cmd.add_argument(
                "--publish",
                action="store_true",
                help="Copy the derived graph into the named review project",
            )
        elif name != "trust-demo":
            cmd.add_argument("decision_id")
        if name == "observe":
            cmd.add_argument("file", type=Path, help="Signed JSON; detached signature is FILE.sig")


def command(args):
    if args.action == "trust-demo":
        from vitryc.authorization.lifecycle_demo import create

        return create(args.directory)
    if args.action == "simulate":
        return simulate(args.directory, args.decision_id)
    if args.action == "observe":
        return observe(args.directory, args.decision_id, args.file)
    if args.decision_id is None:
        if args.publish or args.step is not None or args.checkpoint is not None:
            raise ValueError("Choose a decision ID first")
        return catalog(args.directory)
    result = playback(args.directory, args.decision_id, args.step, args.checkpoint)
    if args.publish:
        if not args.project:
            raise ValueError("Publishing requires a named --project")
        result["saved"] = publish(result)
    return result


def install(db):
    # Called inside the permit transaction for ledgers initialized with 0.12.
    db.execute("""CREATE TABLE IF NOT EXISTS trust_steps(
        decision_id TEXT NOT NULL,step INTEGER NOT NULL,body TEXT NOT NULL,digest TEXT NOT NULL,
        PRIMARY KEY(decision_id,step))""")
    for op in ("UPDATE", "DELETE"):
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS trust_no_{op} BEFORE {op} ON trust_steps
              BEGIN SELECT RAISE(ABORT,'Trust steps are append-only'); END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS trust_no_replace BEFORE INSERT ON trust_steps
        WHEN EXISTS(SELECT 1 FROM trust_steps WHERE decision_id=NEW.decision_id AND step=NEW.step)
        BEGIN SELECT RAISE(ABORT,'Trust steps are append-only'); END""")


def pins(db):
    keys = dict(db.execute("SELECT role,public_key FROM pins"))
    if set(keys) not in (set(guard.ROLES), set(guard.ROLES) | {"processor"}) or len(
        set(keys.values())
    ) != len(keys):
        raise ValueError("Expected distinct configured role keys")
    return keys


@contextmanager
def _connection(directory, write=False):
    uri = (Path(directory) / "guard.sqlite3").resolve().as_uri()
    with closing(sqlite3.connect(uri + ("?mode=rw" if write else "?mode=ro"), uri=True)) as db, db:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='trust_steps'"
        ).fetchone():
            raise ValueError("No decision records. Legacy permits are not replayable.")
        yield db


def _digest(did, step, previous, body):
    return sha256(f"{did}:{step}:{previous}:{body}".encode()).hexdigest()


def _append(db, did, step, previous, event):
    if step > MAX_STEPS:
        raise ValueError("Decision journal limit reached")
    body = json.dumps(event, sort_keys=True, separators=(",", ":"))
    digest = _digest(did, step, previous, body)
    db.execute("INSERT INTO trust_steps VALUES(?,?,?,?)", (did, step, body, digest))
    return digest


def record(db, action, packets, keys, now, status, used_id, used_challenge):
    install(db)
    if pins(db) != keys:
        raise ValueError("Authority configuration changed")
    did = secrets.token_hex(16)
    root = dict(
        contract=CONTRACT,
        action=action,
        packets=packets,
        keys=keys,
        at=now,
        decision=status,
        used_id=bool(used_id),
        used_challenge=bool(used_challenge),
    )
    return did, _append(db, did, 1, "", root)


def _rows(db, did, step=None, checkpoint=None):
    if not isinstance(did, str) or not re.fullmatch("[a-f0-9]{32}", did):
        raise ValueError("Invalid decision ID")
    limit = MAX_STEPS if step is None else _int(step)
    if not 1 <= limit <= MAX_STEPS:
        raise ValueError("Invalid step")
    rows = []
    previous = ""
    for n, body, digest in db.execute(
        "SELECT step,body,digest FROM trust_steps WHERE decision_id=? AND step<=? ORDER BY step",
        (did, limit),
    ):
        if n != len(rows) + 1 or digest != _digest(did, n, previous, body):
            raise ValueError("Decision journal integrity check failed")
        rows.append(document(body))
        previous = digest
    if not rows or (step is not None and step != len(rows)):
        raise ValueError("Unknown decision or step")
    if checkpoint is not None and checkpoint != previous:
        raise ValueError("Checkpoint mismatch")
    return rows, previous


def _signed_event(root, did, entry, prior):
    kind = entry["kind"]
    role = "processor" if kind == "outcome" else "approval"
    if kind not in ("outcome", "correction") or role not in root["keys"]:
        raise ValueError("Unsupported observation or missing processor pin")
    # The two observation purposes have distinct namespaces from pre-action approval.
    proof = document(guard._verified(kind, entry["packet"], root["keys"][role]))
    fields = ("decision_id", "kind", "action", "observed_at", "revision")
    _fields(proof, *fields, *(["outcome", "effect_id"] if kind == "outcome" else ["approval"]))
    if (
        proof["kind"] != kind
        or proof["decision_id"] != did
        or guard._request(proof["action"]) != root["action"]
    ):
        raise ValueError("Observation does not match this decision and action")
    earlier = [r for r in prior if r["kind"] == kind]
    if _int(proof["revision"]) != len(earlier) + 1:
        raise ValueError("Expected the next signed revision")
    seen = _int(proof["observed_at"])
    lower = earlier[-1]["observed_at"] if earlier else root["at"]
    if not lower <= seen <= entry["at"]:
        raise ValueError("Invalid observation time")
    event = dict(kind=kind, at=entry["at"], observed_at=seen, revision=proof["revision"])
    if kind == "correction":
        if earlier or proof["approval"] != "no":
            raise ValueError("Expected a single negative correction")
        event["approval"] = "no"
    else:
        executed = next((r for r in prior if r["kind"] == "execution"), None)
        if not executed or seen < executed["at"] or proof["outcome"] not in ("success", "failure"):
            raise ValueError("Expected outcome after simulated execution")
        effect = _id(proof["effect_id"])
        if len(effect) > 128 or (earlier and earlier[0]["effect_id"] != effect):
            raise ValueError("Expected the same single processor effect")
        event.update(outcome=proof["outcome"], effect_id=effect)
    return event


def _execution(root, proofs, prior, now):
    if len(prior) != 1 or root["decision"] != "permit":
        raise ValueError("No pending execution for this decision")
    action = root["action"]
    if not root["at"] <= now < action["expires"] or any(
        guard._state(p, action, now) != "yes" for p in proofs
    ):
        raise ValueError("Authorization not live at execution")
    return dict(kind="execution", at=now)


def _verify(db, did, rows):
    root = rows[0]
    if (
        root["contract"] != CONTRACT
        or pins(db) != root["keys"]
        or len(root["packets"]) != len(guard.ROLES)
    ):
        raise ValueError("Unrecognized contract or changed trust configuration")
    action = guard._request(root["action"])
    at = _int(root["at"])
    proofs = [
        guard._witness(role, packet, root["keys"][role])
        for role, packet in zip(guard.ROLES, root["packets"])
    ]
    states = [guard._state(p, action, at) for p in proofs]
    status = guard.decision(
        *states, action["issued"] <= at < action["expires"], root["used_id"], root["used_challenge"]
    )
    if status != root["decision"]:
        raise ValueError("Decision did not reproduce")
    if status == "permit":
        permit = db.execute(
            "SELECT action,issued,identity_digest,approval_digest FROM permits WHERE tenant=? AND request_id=? AND challenge=?",
            (action["tenant"], action["request_id"], action["challenge"]),
        ).fetchone()
        if permit != (json.dumps(action, sort_keys=True), at, proofs[0][1], proofs[1][1]):
            raise ValueError("Original permit not found")
    elif status == "spent":
        for column, field in (("request_id", "used_id"), ("challenge", "used_challenge")):
            if (
                root[field]
                and not db.execute(
                    f"SELECT 1 FROM permits WHERE tenant=? AND {column}=?",
                    (action["tenant"], action[column]),
                ).fetchone()
            ):
                raise ValueError("Original prior use not found")
    if status != "permit" and len(rows) > 1:
        raise ValueError("No permit for observations")
    events = [dict(kind="decision", at=at, identity=states[0], approval=states[1])]
    for entry in rows[1:]:
        if entry["at"] < events[-1]["at"]:
            raise ValueError("Guard clock moved backwards")
        if entry["kind"] == "execution":
            if guard._request(entry["action"]) != action:
                raise ValueError("Execution scope differs from permit")
            event = _execution(root, proofs, events, entry["at"])
        else:
            event = _signed_event(root, did, entry, events)
        events.append(event)
    return events, proofs


def _advance(directory, did, packet=None):
    with _connection(directory, True) as db:
        rows, previous = _rows(db, did)
        root = rows[0]
        events, proofs = _verify(db, did, rows)
        if root["decision"] != "permit":
            raise ValueError("Decision was not permitted")
        now = int(time.time())
        if now < events[-1]["at"]:
            raise ValueError("Guard clock moved backwards")
        if packet is None:
            event = _execution(root, proofs, events, now)
            # The only effect is the local append, committed under the same write lock.
            entry = {**event, "action": root["action"]}
        else:
            obj = document(base64.b64decode(packet[0], validate=True))
            if not isinstance(obj, dict):
                raise ValueError("Expected signed observation object")
            entry = dict(at=now, kind=obj.get("kind"), packet=packet)
            event = _signed_event(root, did, entry, events)
        step = len(rows) + 1
        if (
            step == MAX_STEPS
            and event["kind"] == "outcome"
            and not any(e["kind"] == "correction" for e in events)
        ):
            raise ValueError("Last step reserved for an approval correction")
        checkpoint = _append(db, did, step, previous, entry)
    return dict(
        decision_id=did, step=step, checkpoint=checkpoint, event=event, simulation_only=True
    )


def simulate(directory, decision_id):
    return _advance(directory, decision_id)


def observe(directory, decision_id, path):
    if path is None:
        raise ValueError("Signed observation required")
    return _advance(directory, decision_id, guard._capture(path))


def catalog(directory):
    if directory is None:
        from vitryc.authorization.lifecycle_demo import preview

        r = preview()
        return {
            "source": "demo",
            "items": [
                dict(
                    decision_id=r["decision_id"],
                    decision=r["decision"],
                    decided_at=r["decided_at"],
                    request_id=r["request"]["request_id"],
                )
            ],
        }
    with _connection(directory) as db:
        items = []
        for did, body in db.execute(
            "SELECT decision_id,body FROM trust_steps WHERE step=1 ORDER BY rowid DESC LIMIT 100"
        ):
            r = document(body)
            items.append(
                dict(
                    decision_id=did,
                    decision=r["decision"],
                    decided_at=r["at"],
                    request_id=r["action"]["request_id"],
                )
            )
        return {"source": "ledger", "items": items}


def playback(directory, decision_id, step=None, checkpoint=None):
    if directory is None:
        from vitryc.authorization.lifecycle_demo import preview

        result = preview()
        if decision_id != result["decision_id"] or step is not None or checkpoint is not None:
            raise ValueError("Unknown demo selection")
        return result
    with _connection(directory) as db:
        rows, digest = _rows(db, decision_id, step, checkpoint)
        events, proofs = _verify(db, decision_id, rows)
    root = rows[0]
    view = render(decision_id, root, events, digest)
    view["basis"] = {
        "live": root["action"]["issued"] <= root["at"] < root["action"]["expires"],
        "used_id": root["used_id"],
        "used_challenge": root["used_challenge"],
        "signed_inputs": {
            role: {"sha256": proof[1], "issued": proof[0]["issued"], "expires": proof[0]["expires"]}
            for role, proof in zip(guard.ROLES, proofs)
            if proof is not None
        },
    }
    return view


def render(did, root, events, digest):
    from vitryc.authorization.trust_history import project

    normalized = [
        {k: v for k, v in row.items() if k not in ("observed_at", "revision")} for row in events
    ]
    return dict(
        decision_id=did,
        simulation_only=True,
        source="ledger" if digest else "demo",
        contract=root["contract"],
        request=root["action"],
        decision=root["decision"],
        decided_at=root["at"],
        witnesses={k: events[0][k] for k in guard.ROLES},
        reproduced=bool(digest),
        checkpoint=digest,
        observations=events,
        **project(did, root["decision"], normalized),
    )


def publish(result):
    """One-way projection into the operator's review journal, never into the guard."""
    graph = result["graph"]
    version, prior = archive.latest(graph["run"])
    if prior and graph["events"][: len(prior["events"])] != prior["events"]:
        raise ValueError("Review journal is ahead or different")
    return archive.save(graph, expected_version=version)
