"""Read-only project invalidations. Never an access decision or write precondition."""

from __future__ import annotations

import os
from typing import Any
from uuid import UUID

import httpx

from .electric_proxy import electric_url
from .store import Forbidden, Store


class Unavailable(Exception):
    pass


def electric() -> httpx.Client | None:
    origin = electric_url()
    secret = os.getenv("VITRYC_ELECTRIC_SECRET")
    if not origin:
        if os.getenv("VITRYC_ELECTRIC_PORT") or secret:
            raise ValueError("Expected an Electric URL or valid local port")
        return None
    if not os.getenv("VITRYC_ELECTRIC_URL") and not secret:
        raise ValueError("Set both local Electric port and secret")
    return httpx.Client(
        base_url=origin,
        params={"secret": secret} if secret else {},
        timeout=3,
        follow_redirects=False,
        trust_env=False,
    )


def _events(client: httpx.Client, project: str) -> list[dict[str, Any]]:
    # Electric may separate the initial snapshot, tail updates and up-to-date marker.
    # Bound the work per poll; invalidations or a long backlog fall back to Postgres.
    columns = "project_id,revision"
    params = {
        "table": "studio_sync.revisions",
        "columns": columns,
        "queryable_columns": columns,
        "where": "project_id = $1",
        "params[1]": str(UUID(project)),
        "offset": "-1",
    }
    batch: list[dict[str, Any]] = []
    for _ in range(4):
        response = client.get("/v1/shape", params=params)
        response.raise_for_status()
        page = response.json()
        if not isinstance(page, list) or not page or len(batch) + len(page) > 512:
            raise Unavailable
        handle = response.headers.get("electric-handle")
        if "handle" in params and handle != params["handle"]:
            raise Unavailable
        batch.extend(page)
        if page[-1]["headers"].get("control") == "up-to-date":
            return batch
        offset = response.headers.get("electric-offset")
        if not handle or not offset or offset == params["offset"]:
            raise Unavailable
        params.update(handle=handle, offset=offset)
    raise Unavailable


def snapshot(client: httpx.Client, project: str) -> int:
    batch = _events(client, project)
    revision = None
    for n, event in enumerate(batch):
        headers = event["headers"]
        if "control" in headers:
            if "operation" in headers or "value" in event:
                raise Unavailable
            if headers["control"] == "snapshot-end":
                continue
            if headers["control"] == "up-to-date" and n == len(batch) - 1 and revision is not None:
                return revision
            raise Unavailable
        row = event["value"]
        if (
            headers.get("operation") not in ("insert", "update")
            or set(row) != {"project_id", "revision"}
            or row["project_id"] != project
        ):
            raise Unavailable
        value = str(row["revision"])
        if not value.isascii() or not value.isdecimal() or len(value) > 15:
            raise Unavailable
        if revision is not None and int(value) <= revision:
            raise Unavailable
        revision = int(value)
    raise Unavailable


def revision(store: Store, token: str, project: str, client: httpx.Client | None) -> dict[str, Any]:
    if client is not None:
        if not any(
            p["id"] == project and p["role"] != "writer" for p in store.me(token)["projects"]
        ):
            raise Forbidden
        try:
            number = snapshot(client, project)
        except (Unavailable, httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError):
            pass
        else:
            # Recheck after I/O: a project grant could have been withdrawn while waiting.
            if not any(
                p["id"] == project and p["role"] != "writer" for p in store.me(token)["projects"]
            ):
                raise Forbidden
            return {"revision": number}
    return store.revision(token, project)
