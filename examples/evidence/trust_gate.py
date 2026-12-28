"""Disposable local exercise. No live refund, credentials, or independent witnesses."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from vitryc.authorization import guard
from vitryc.authorization.lifecycle_demo import action, make_key, statement


def demo():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        identity, approval = (make_key(root, role) for role in guard.ROLES)
        directory = root / "broker"
        guard.initialize(directory, identity.with_suffix(".pub"), approval.with_suffix(".pub"))
        request = action(int(time.time()))
        path = root / "request.json"
        path.write_text(json.dumps(request), encoding="utf-8")
        witness = statement(identity, "identity", request)
        grant = statement(approval, "approval", request)
        for label, proof in [
            ("No independent approval", None),
            ("Both witnesses", grant),
            ("Already spent", grant),
        ]:
            result = guard.consume(directory, path, witness, proof)
            print(
                label,
                ":",
                result["evidence"],
                "→",
                result["decision"],
                "(executed:",
                result["executed"],
                ")",
            )


if __name__ == "__main__":
    demo()
