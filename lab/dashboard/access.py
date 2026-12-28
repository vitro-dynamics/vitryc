"""Opt-in local HTTP accounts. Never expose these credentials outside a trusted host."""

import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import stat

from vitryc.adapters import document

ROLES = ("viewer", "reviewer", "operator")


def create(directory, accounts):
    """Write passwords once to separate private files. Only digests go into the server file."""
    users = {}
    for account in accounts:
        name, _, role = account.partition(":")
        if not re.fullmatch("[a-zA-Z0-9_-]{1,48}", name) or role not in ROLES or name in users:
            raise ValueError("Use unique NAME:viewer, NAME:reviewer or NAME:operator entries")
        users[name] = {"role": role}
    if not users:
        raise ValueError("Specify at least one account")
    root = Path(directory)
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    (root / ".gitignore").write_text("*\n", encoding="utf-8")
    for name, row in users.items():
        password = secrets.token_urlsafe(32)
        with open(
            root / (name + ".password"),
            "x",
            encoding="utf-8",
            opener=lambda path, flags: os.open(path, flags, 0o600),
        ) as stream:
            stream.write(password + "\n")
        row["digest"] = sha256(password.encode()).hexdigest()
    (root / "accounts.json").write_text(json.dumps(users, indent=2), encoding="utf-8")
    return {"accounts": str(root / "accounts.json"), "users": list(users)}


def load(path):
    path = Path(path)
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError("Expected an accounts file")
    users = document(path.read_text(encoding="utf-8"))
    if not isinstance(users, dict) or not users:
        raise ValueError("Expected nonempty account registry")
    for name, row in users.items():
        if (
            not re.fullmatch("[a-zA-Z0-9_-]{1,48}", name)
            or not isinstance(row, dict)
            or row.get("role") not in ROLES
            or not isinstance(row.get("digest"), str)
            or not re.fullmatch("[0-9a-f]{64}", row["digest"])
        ):
            raise ValueError("Invalid account entry")
    return users


def authenticate(users, header):
    scheme, _, encoded = header.partition(" ")
    if scheme.lower() != "basic":
        return None
    try:
        name, _, password = base64.b64decode(encoded, validate=True).decode("ascii").partition(":")
    except ValueError:
        return None
    row = users.get(name)
    if row and secrets.compare_digest(row["digest"], sha256(password.encode()).hexdigest()):
        return name, row["role"]
    return None
