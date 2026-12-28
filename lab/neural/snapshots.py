"""Offline, read-only verification of an allowlisted checkpoint directory."""

from hashlib import sha256
from pathlib import Path

from .protocol import read, digest


def catalog():
    root = Path(__file__).resolve().parent
    if not (root / "inputs.json").exists():
        root = root.parent / "tools" / "model_checks"
    return {**read(root / "inputs.json"), **read(root / "open-98.json")}


def verify(path, key):
    record = catalog()[key]
    files = record["files"]
    if set(p.name for p in path.iterdir()) != set(files):
        raise ValueError(
            "Snapshot file list mismatch. Use a dedicated directory containing exactly the listed files."
        )
    for name, expected in files.items():
        h = sha256()
        with (path / name).open("rb") as stream:
            for data in iter(lambda: stream.read(1024 * 1024), b""):
                h.update(data)
        if h.hexdigest() != expected:
            raise ValueError("Snapshot digest mismatch: " + name)
    return dict(key=key, manifest_sha256=digest(record))
