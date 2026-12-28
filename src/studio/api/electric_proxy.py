"""Authenticated proxy for Electric Postgres Sync Shapes (https://electric.ax/).

Enforces server-side table allowlisting and project-scoped ``where`` clauses so
browser clients (e.g. TanStack DB) never talk directly to the private Electric
origin or choose arbitrary tables/filters.
"""

from __future__ import annotations

import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import UUID

ALLOWED_TABLES: dict[str, str] = {
    "revisions": "studio_sync.revisions",
    "runs": "vitryc_sync.runs",
    "spans": "vitryc_sync.spans",
}

ALLOWED_QUERY_PARAMS = ("offset", "handle", "live", "cursor")


def electric_url() -> str | None:
    url = os.getenv("VITRYC_ELECTRIC_URL")
    if url:
        return url.rstrip("/")
    port = os.getenv("VITRYC_ELECTRIC_PORT")
    if port and port.isascii() and port.isdecimal() and 0 < int(port) < 65536:
        return f"http://127.0.0.1:{int(port)}"
    return None


def proxy_shape(
    table_key: str,
    project_id: str,
    client_params: dict[str, str],
    *,
    base_url: str | None = None,
    secret: str | None = None,
    timeout: float = 25.0,
) -> tuple[int, bytes, dict[str, str]]:
    """Forward a project-scoped Electric Shape request and return (status, body, headers)."""
    table = ALLOWED_TABLES.get(table_key)
    if table is None:
        raise ValueError(f"Unsupported shape table: {table_key}")
    origin = (base_url or electric_url() or "").rstrip("/")
    if not origin:
        raise RuntimeError("Electric Sync is not configured (set VITRYC_ELECTRIC_URL)")
    canonical_project = str(UUID(project_id))

    params: dict[str, str] = {
        "table": table,
        "where": "project_id = $1",
        "params[1]": canonical_project,
        "offset": client_params.get("offset", "-1"),
    }
    for key in ALLOWED_QUERY_PARAMS:
        if key in client_params and client_params[key]:
            params[key] = client_params[key]
    effective_secret = secret if secret is not None else os.getenv("VITRYC_ELECTRIC_SECRET")
    if effective_secret:
        params["secret"] = effective_secret

    req = Request(
        f"{origin}/v1/shape?{urlencode(params)}",
        method="GET",
        headers={"Accept": "application/json"},
    )
    try:
        with urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            forward_headers = {
                k: v
                for k, v in resp.headers.items()
                if k.lower().startswith("electric-")
            }
            return resp.status, body, forward_headers
    except HTTPError as exc:
        body = exc.read()
        forward_headers = {
            k: v
            for k, v in exc.headers.items()
            if k.lower().startswith("electric-")
        }
        return exc.code, body, forward_headers
    except URLError as exc:
        raise RuntimeError(f"Electric origin unreachable: {exc.reason}") from exc


def status() -> dict[str, Any]:
    origin = electric_url()
    return {
        "enabled": origin is not None,
        "origin": origin,
        "tables": sorted(ALLOWED_TABLES.keys()),
    }
