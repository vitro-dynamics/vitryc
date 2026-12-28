"""Server-side Electric HTTP initial sync for one already authorized stream."""

import re
from dataclasses import dataclass
from uuid import UUID

import httpx

from . import MAX_OBSERVATIONS, MAX_VERSIONS

_COLUMNS = "project_id,stream_id,version,event_count"


@dataclass(frozen=True, order=True)
class Version:
    version: int
    event_count: int


def _number(value: object) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"0|[1-9][0-9]{0,2}", value):
        raise ValueError("Invalid Electric integer")
    return int(value)


def _append_page(
    messages: list[object], rows: list[Version], project_id: UUID, stream_id: UUID
) -> bool:
    for index, message in enumerate(messages):
        if not isinstance(message, dict) or not isinstance(message.get("headers"), dict):
            raise TypeError("Invalid Electric envelope")
        headers = message["headers"]
        if (
            headers.get("control") == "snapshot-end"
            and "value" not in message
            and "operation" not in headers
        ):
            continue  # Ends the initial query, not the log. Real servers always send it.
        if "control" in headers:
            if (
                headers["control"] != "up-to-date"
                or index != len(messages) - 1
                or "operation" in headers
                or "value" in message
            ):
                raise ValueError("Incomplete or invalidated shape; restart snapshot")
            rows.sort()
            last = -1
            for n, row in enumerate(rows, 1):
                if row.version != n or not last < row.event_count <= MAX_OBSERVATIONS:
                    raise ValueError("Non-contiguous runtime history")
                last = row.event_count
            return True
        value = message.get("value")
        if (
            headers.get("operation") != "insert"
            or not isinstance(value, dict)
            or set(value) != set(_COLUMNS.split(","))
            or value["project_id"] != str(project_id)
            or value["stream_id"] != str(stream_id)
            or len(rows) >= MAX_VERSIONS
        ):
            raise ValueError("Unexpected or out-of-scope Electric row")
        rows.append(Version(_number(value["version"]), _number(value["event_count"])))
    return False


def snapshot(client: httpx.Client, project_id: UUID, stream_id: UUID) -> tuple[Version, ...]:
    """Fail closed on invalidation or partial logs. Never use this for write preconditions."""
    return _snapshot(client, project_id, stream_id, "vitryc_sync.runtime_versions")


def review_versions(client: httpx.Client, project_id: UUID, stream_id: UUID) -> tuple[int, ...]:
    """Advisory version notifications only; read the actual notes from the private host."""
    entries = _snapshot(client, project_id, stream_id, "vitryc_sync.review_versions")
    if any(row.event_count != row.version for row in entries):
        raise ValueError("Review version/count mismatch")
    return tuple(row.version for row in entries)


def _snapshot(
    client: httpx.Client, project_id: UUID, stream_id: UUID, table: str
) -> tuple[Version, ...]:
    if not isinstance(project_id, UUID) or not isinstance(stream_id, UUID):
        raise TypeError("Expected UUIDs for the authorized scope")
    params = {
        "table": table,
        "columns": _COLUMNS,
        "queryable_columns": _COLUMNS,
        "where": "project_id = $1 AND stream_id = $2",
        "params[1]": str(project_id),
        "params[2]": str(stream_id),
        "offset": "-1",
    }
    rows: list[Version] = []
    # At most one insert per version, plus snapshot-end and up-to-date control pages.
    for _ in range(MAX_VERSIONS + 2):
        response = client.get("/v1/shape", params=params, follow_redirects=False)
        response.raise_for_status()
        messages = response.json()
        if not isinstance(messages, list) or not messages:
            raise ValueError("Missing Electric shape log")
        handle = response.headers.get("electric-handle")
        if "handle" in params and handle != params["handle"]:
            raise ValueError("Shape changed; restart snapshot")
        if _append_page(messages, rows, project_id, stream_id):
            return tuple(rows)
        offset = response.headers.get("electric-offset")
        if not handle or not offset or offset == params["offset"]:
            raise ValueError("Missing Electric continuation")
        params.update(handle=handle, offset=offset)
    raise ValueError("Too many shape pages")
