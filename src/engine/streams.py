"""Minimal zero-dependency Electric Durable Streams HTTP client.

Implements the append-only, offset-resumable HTTP stream contract from
https://electric.ax/ so instrumented agents can stream spans live to a
Durable Streams endpoint (or fall back silently to local SQLite).
"""

from __future__ import annotations

import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


class DurableStreamClient:
    """Publish and read resumable JSON event streams over HTTP."""

    def __init__(
        self,
        base_url: str,
        *,
        token: str | None = None,
        timeout: float = 5.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        headers: dict[str, str] = {"Accept": "application/json"}
        if content_type:
            headers["Content-Type"] = content_type
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def stream_url(self, stream_id: str) -> str:
        return f"{self.base_url}/v1/stream/{quote(stream_id, safe='')}"

    def create(self, stream_id: str) -> bool:
        req = Request(
            self.stream_url(stream_id),
            method="PUT",
            headers=self._headers("application/json"),
            data=b"",
        )
        try:
            with urlopen(req, timeout=self.timeout) as resp:
                return resp.status in (200, 201, 204, 409)
        except HTTPError as exc:
            if exc.code == 409:
                return True
            raise

    def append(self, stream_id: str, event: dict[str, Any]) -> str | None:
        payload = json.dumps(event, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        req = Request(
            self.stream_url(stream_id),
            method="POST",
            headers=self._headers("application/json"),
            data=payload,
        )
        with urlopen(req, timeout=self.timeout) as resp:
            return resp.headers.get("Stream-Next-Offset")

    def read(self, stream_id: str, *, offset: str = "-1") -> tuple[list[dict[str, Any]], str | None]:
        query = urlencode({"offset": offset})
        req = Request(
            f"{self.stream_url(stream_id)}?{query}",
            method="GET",
            headers=self._headers(),
        )
        with urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8").strip()
            next_offset = resp.headers.get("Stream-Next-Offset")
        if not raw:
            return [], next_offset
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return parsed, next_offset
        return [parsed], next_offset

    def publisher(self, stream_id: str, *, fail_open: bool = True):
        """Return an ``on_event`` callback suitable for ``vitryc.trace(..., on_event=...)``."""
        created = False

        def emit(event: dict[str, Any]) -> None:
            nonlocal created
            try:
                if not created:
                    self.create(stream_id)
                    created = True
                self.append(stream_id, event)
            except (HTTPError, URLError, OSError):
                if not fail_open:
                    raise

        return emit
