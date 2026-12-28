"""Independent fingerprint comparison. Standard library only; no project imports.

Usage: python -I check_journal.py PROJECT TRUSTED_JOURNAL_PIN
This checks equality with a retained state, not the validity of its decisions.
"""

import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3


def unique(pairs):
    result = dict(pairs)
    if len(pairs) != len(result):
        raise ValueError("Duplicate registry key")
    return result


def records(project):
    db = project / "history.sqlite3"
    registry = json.loads(
        (project / "contracts.json").read_text(encoding="utf-8"), object_pairs_hook=unique
    )
    try:
        db.stat()
    except FileNotFoundError:
        if db.is_symlink():
            raise
        yield ["vitryc-journal-v1", registry, False]
        return
    yield ["vitryc-journal-v1", registry, True]
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("BEGIN")
        query = "SELECT name FROM sqlite_master WHERE type='table' AND name=?"
        for table, label, columns, order in (
            ("history", "history", "run,version,saved,document", "1,2"),
            ("reviews", "review", "id,run,version,reviewer,disposition,note,created", "1"),
            ("policy_approvals", "approval", "contract,sha256,operator,approved_utc", "1"),
            ("task_events", "task", "task,version,request,recorded,body", "1,2"),
            ("consumed_checks", "consumed", "challenge,run,version,record", "2,3"),
        ):
            if table != "history" and not conn.execute(query, (table,)).fetchone():
                continue
            for fields in conn.execute(f"SELECT {columns} FROM {table} ORDER BY {order}"):
                yield [label, *fields]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("pin")
    args = parser.parse_args()
    if not re.fullmatch("[0-9a-f]{64}", args.pin):
        parser.error("Expected a lowercase SHA-256 pin")
    digest = hashlib.sha256()
    encoder = json.JSONEncoder(
        ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":")
    )
    try:
        for row in records(args.project.resolve()):
            digest.update(encoder.encode(row).encode("ascii"))
            digest.update(b"\n")
    except (OSError, ValueError, TypeError, sqlite3.Error, RecursionError):
        parser.error("Cannot read journal state")
    match = digest.hexdigest() == args.pin
    print(json.dumps({"match": match}))
    return 0 if match else 1


if __name__ == "__main__":
    raise SystemExit(main())
