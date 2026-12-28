"""Project snapshots, not live authorization. No evidence or notes enter DuckDB."""

from typing import Any

import duckdb


def report(snapshot: dict[str, Any]) -> dict[str, Any]:
    fields = ("kind", "status", "disposition", "source")
    rows = [tuple(item[k] for k in fields) for item in snapshot["items"]]
    result: dict[str, Any] = {
        "format": "vitryc-project-1",
        "revision": snapshot["revision"],
        "total": len(rows),
    }
    # Each report has its own bounded connection. No user SQL, extensions or disk staging.
    with duckdb.connect(
        ":memory:", config={"threads": 1, "enable_external_access": False, "memory_limit": "64MB"}
    ) as db:
        db.execute(
            "create table items(kind varchar, status varchar, disposition varchar, source varchar)"
        )
        if rows:
            db.executemany("insert into items values (?,?,?,?)", rows)
        for key in fields:
            result[key] = dict(
                db.execute(f"select {key}, count(*) from items group by 1 order by 1").fetchall()
            )
        result["review_queue"] = [
            dict(kind=kind, status=status, disposition=disposition, count=count)
            for kind, status, disposition, count in db.execute(
                "select kind,status,disposition,count(*) from items where disposition!='resolved' group by all order by all"
            ).fetchall()
        ]
    return result
