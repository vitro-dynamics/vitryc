"""Local pre-action decision for one refund. No agent statement or execution API."""

import base64
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
import time

from vitryc.adapters import _fields, _int, document
from vitryc.authorization.attest import check_signature

ROLES = ("identity", "approval")
MAX_TTL = 300
NAMESPACE = "argus-refund-v1"


def register(sub):
    init = sub.add_parser(
        "guard-init", help="Initialize a separate private decision ledger with two public keys"
    )
    init.add_argument("directory", type=Path)
    for role in ROLES:
        init.add_argument("--" + role + "-key", type=Path, required=True)
    init.add_argument(
        "--processor-key", type=Path, help="Optional third key for independent simulation receipts"
    )
    gate = sub.add_parser(
        "guard", help="Consume one authorized refund request locally; never execute it"
    )
    gate.add_argument("directory", type=Path)
    gate.add_argument("request", type=Path, help="Exact request from the trusted broker")
    for role in ROLES:
        gate.add_argument(
            "--" + role, type=Path, help="Signed JSON; detached signature is FILE.sig"
        )


def _public_key(path):
    lines = path.read_bytes().strip().splitlines()
    if len(lines) != 1:
        raise ValueError("Expected exactly one public key")
    fields = lines[0].split()
    if (
        len(fields) < 2
        or fields[0] != b"ssh-ed25519"
        or not re.fullmatch(rb"[A-Za-z0-9+/]{68}", fields[1])
    ):
        raise ValueError("Use one dedicated OpenSSH Ed25519 public key per role")
    return "ssh-ed25519 " + fields[1].decode("ascii")


def initialize(directory, identity_key, approval_key, processor_key=None):
    from vitryc.authorization import lifecycle

    keys = [_public_key(path) for path in (identity_key, approval_key)]
    roles = list(ROLES)
    if processor_key is not None:
        keys.append(_public_key(processor_key))
        roles.append("processor")
    if len(set(keys)) != len(keys):
        raise ValueError("Independent role keys required")
    directory.mkdir(mode=0o700, exist_ok=False)
    (directory / ".gitignore").write_text("*\n", encoding="ascii")
    with closing(sqlite3.connect(directory / "guard.sqlite3")) as db, db:
        db.execute("CREATE TABLE pins(role TEXT PRIMARY KEY, public_key TEXT NOT NULL UNIQUE)")
        db.executemany("INSERT INTO pins VALUES(?,?)", zip(roles, keys))
        lifecycle.install(db)
        db.execute("""CREATE TABLE permits(
            tenant TEXT NOT NULL, request_id TEXT NOT NULL, challenge TEXT NOT NULL,
            action TEXT NOT NULL, issued INTEGER NOT NULL, identity_digest TEXT NOT NULL,
            approval_digest TEXT NOT NULL, PRIMARY KEY(tenant,request_id), UNIQUE(tenant,challenge))""")
    return {"ledger": str(directory), "operation": "refund", "max_ttl_seconds": MAX_TTL}


def _read(path):
    with path.open("rb") as stream:
        raw = stream.read(65537)
    if not 0 < len(raw) <= 65536:
        raise ValueError("Guard inputs must be 1–65536 bytes each")
    return raw


def _window(record):
    start, end = _int(record["issued"]), _int(record["expires"])
    if not 0 < end - start <= MAX_TTL:
        raise ValueError("Validity window must be 1–300 seconds")


def _request(action):
    ids = ("tenant", "principal", "request_id", "order", "destination", "policy")
    _fields(action, *ids, "operation", "amount_minor", "currency", "challenge", "issued", "expires")
    for key in ids:
        if not isinstance(action[key], str) or not re.fullmatch(
            "[A-Za-z0-9_.:@-]{1,128}", action[key]
        ):
            raise ValueError("Invalid broker identifier: " + key)
    if action["operation"] != "refund" or not 0 < _int(action["amount_minor"]) <= 2**63 - 1:
        raise ValueError("Expected a positive refund in integer minor units")
    if not isinstance(action["currency"], str) or not re.fullmatch("[A-Z]{3}", action["currency"]):
        raise ValueError("Expected a three-letter currency")
    if not isinstance(action["challenge"], str) or not re.fullmatch(
        "[0-9a-f]{64}", action["challenge"]
    ):
        raise ValueError("Expected a broker-generated 32-byte challenge in lowercase hex")
    _window(action)
    return action


def _capture(path):
    if path is None:
        return None
    return [base64.b64encode(_read(p)).decode("ascii") for p in (path, Path(str(path) + ".sig"))]


def _verified(role, packet, key):
    raw, sig = (base64.b64decode(value, validate=True) for value in packet)
    with TemporaryDirectory() as tmp:
        allowed = Path(tmp) / "signers"
        allowed.write_text(f"{role} {key}\n", encoding="ascii")
        signature = Path(tmp) / "proof.sig"
        signature.write_bytes(sig)
        check_signature(raw, signature, allowed, role, NAMESPACE + "-" + role)
    return raw


def _witness(role, packet, key):
    if packet is None:
        return None
    raw = _verified(role, packet, key)
    signed = document(raw)
    _fields(signed, "role", "action", "issued", "expires", "decision")
    _request(signed["action"])
    _window(signed)
    if signed["role"] != role or signed["decision"] not in ("yes", "no"):
        raise ValueError("Incorrect witness role or decision")
    return signed, sha256(raw).hexdigest()


def _state(proof, action, now):
    if proof is None:
        return "absent"
    receipt = proof[0]
    if receipt["action"] != action or receipt["issued"] < action["issued"]:
        return "different scope"
    if receipt["issued"] > now:
        return "future"
    if now >= receipt["expires"]:
        return "expired"
    return receipt["decision"]


def conclusion(identity, approval):
    """Entailment for the conjunction. Neither input is the agent's testimony."""
    if "no" in (identity, approval):
        return "refuted"
    if identity == approval == "yes":
        return "established"
    return "unknown"


def decision(identity, approval, live, used_id, used_challenge):
    """Pure decision on verified states only. Does not grant or persist a permit."""
    if used_id or used_challenge:
        return "spent"
    if not live:
        return "hold"
    return {"established": "permit", "refuted": "deny", "unknown": "hold"}[
        conclusion(identity, approval)
    ]


def consume(directory, request, identity=None, approval=None):
    from vitryc.authorization import lifecycle

    action = _request(document(_read(request)))
    uri = (directory / "guard.sqlite3").resolve().as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True)) as db, db:
        keys = lifecycle.pins(db)
        packets = [_capture(identity), _capture(approval)]
        proofs = [_witness(role, packet, keys[role]) for role, packet in zip(ROLES, packets)]
        db.execute("BEGIN IMMEDIATE")
        tenant, rid, challenge = (action[k] for k in ("tenant", "request_id", "challenge"))
        used_id, used_challenge = db.execute(
            """SELECT
            EXISTS(SELECT 1 FROM permits WHERE tenant=? AND request_id=?),
            EXISTS(SELECT 1 FROM permits WHERE tenant=? AND challenge=?)""",
            (tenant, rid, tenant, challenge),
        ).fetchone()
        now = int(time.time())
        states = [_state(p, action, now) for p in proofs]
        live = action["issued"] <= now < action["expires"]
        status = decision(*states, live, used_id, used_challenge)
        if status == "permit":
            db.execute(
                "INSERT INTO permits VALUES(?,?,?,?,?,?,?)",
                (
                    tenant,
                    rid,
                    challenge,
                    json.dumps(action, sort_keys=True),
                    now,
                    proofs[0][1],
                    proofs[1][1],
                ),
            )
        decision_id, checkpoint = lifecycle.record(
            db, action, packets, keys, now, status, used_id, used_challenge
        )
    return {
        "decision_id": decision_id,
        "checkpoint": checkpoint,
        "claim": "identity AND approval for this exact request",
        "decision": status,
        "evidence": conclusion(*states),
        "executed": False,
        "live": live,
        "witnesses": dict(zip(ROLES, states)),
        "request_id": rid,
        "action": action if status == "permit" else None,
    }
