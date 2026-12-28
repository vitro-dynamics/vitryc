"""Disposable local exercise. No live refund, credentials, or independent witnesses."""

import json
from pathlib import Path
import secrets
import subprocess
from tempfile import TemporaryDirectory
import time

from vitryc.authorization import guard, lifecycle


def make_key(root, role):
    key = root / role
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    return key


def action(now, challenge=None):
    return dict(
        tenant="demo-store",
        principal="refund-worker",
        operation="refund",
        request_id="r-42",
        order="order-100",
        destination="original-charge-9",
        amount_minor=3000,
        currency="USD",
        policy="refund-v1",
        challenge=challenge or secrets.token_hex(32),
        issued=now,
        expires=now + 120,
    )


def statement(key, role, request, decision="yes", **changes):
    payload = dict(
        role=role,
        action=request,
        decision=decision,
        issued=request["issued"],
        expires=request["expires"],
    )
    payload.update(changes)
    return sign(key, role, payload)


def sign(key, role, payload):
    path = key.parent / (role + "-" + secrets.token_hex(8) + ".json")
    path.write_text(json.dumps(payload), encoding="utf-8")
    subprocess.run(
        [
            "ssh-keygen",
            "-q",
            "-Y",
            "sign",
            "-f",
            str(key),
            "-n",
            guard.NAMESPACE + "-" + role,
            str(path),
        ],
        check=True,
    )
    return path


def observation(key, kind, request, did, revision=1, **values):
    return sign(
        key,
        kind,
        dict(
            action=request,
            kind=kind,
            decision_id=did,
            revision=revision,
            observed_at=int(time.time()),
            **values,
        ),
    )


def create(directory):
    """Exercise the real signed path using three disposable local test keys."""
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        ident, approval, processor = (make_key(root, role) for role in (*guard.ROLES, "processor"))
        guard.initialize(
            directory, *(key.with_suffix(".pub") for key in (ident, approval, processor))
        )
        request = action(int(time.time()))
        path = root / "request.json"
        path.write_text(json.dumps(request), encoding="utf-8")
        witness = statement(ident, "identity", request)
        grant = statement(approval, "approval", request)
        held = guard.consume(directory, path, witness)
        permit = guard.consume(directory, path, witness, grant)
        did = permit["decision_id"]
        lifecycle.simulate(directory, did)
        receipt = observation(
            processor, "outcome", request, did, outcome="success", effect_id="processor-22"
        )
        lifecycle.observe(directory, did, receipt)
        correction = observation(approval, "correction", request, did, approval="no")
        lifecycle.observe(directory, did, correction)
        result = lifecycle.playback(directory, did)
        return dict(
            simulation_only=True,
            held_id=held["decision_id"],
            decision_id=did,
            checkpoint=result["checkpoint"],
            findings=[f["status"] for f in result["frames"]],
        )


def preview():
    """Browser fixture: show playback without touching the guard store or signing keys."""
    start = 1798320000
    request = action(start, "ab" * 32)
    events = [
        dict(kind="decision", at=start, identity="yes", approval="yes"),
        dict(kind="execution", at=start + 2),
        dict(
            kind="outcome",
            at=start + 5,
            observed_at=start + 4,
            revision=1,
            outcome="success",
            effect_id="processor-22",
        ),
        dict(kind="correction", at=start + 30, observed_at=start + 28, revision=1, approval="no"),
    ]
    return lifecycle.render(
        "42" * 16,
        dict(action=request, contract=lifecycle.CONTRACT, decision="permit", at=start),
        events,
        None,
    )
