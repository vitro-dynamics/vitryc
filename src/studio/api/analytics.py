"""Project overview aggregations using pure Python (no DuckDB dependency)."""

from collections import Counter
from typing import Any


def report(snapshot: dict[str, Any]) -> dict[str, Any]:
    fields = ("kind", "status", "disposition", "source")
    items = snapshot["items"]
    result: dict[str, Any] = {
        "format": "vitryc-project-1",
        "revision": snapshot["revision"],
        "total": len(items),
    }
    for key in fields:
        counts = Counter(item[key] for item in items)
        result[key] = {k: counts[k] for k in sorted(counts)}
    queue = Counter(
        (item["kind"], item["status"], item["disposition"])
        for item in items
        if item["disposition"] != "resolved"
    )
    result["review_queue"] = [
        {"kind": kind, "status": status, "disposition": disposition, "count": count}
        for (kind, status, disposition), count in sorted(queue.items())
    ]
    return result
