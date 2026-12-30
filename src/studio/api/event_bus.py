"""In-process event-driven pub/sub bus for real-time Studio Server-Sent Events (SSE).

Replaces client polling: mutations in Studio (captures, playbacks, reviews,
forks, experiments, membership changes) publish immediately to project-scoped
subscriber queues so connected browsers receive push updates over SSE.
"""

from __future__ import annotations

import queue
import threading
from typing import Any


class ProjectEventBus:
    """Thread-safe project-scoped pub/sub bus with graceful shutdown."""

    def __init__(self, *, max_queue: int = 64) -> None:
        self._lock = threading.Lock()
        self._subscribers: dict[str, set[queue.Queue[dict[str, Any] | None]]] = {}
        self._closed = False
        self._max_queue = max_queue

    def subscribe(self, project: str) -> queue.Queue[dict[str, Any] | None]:
        q: queue.Queue[dict[str, Any] | None] = queue.Queue(maxsize=self._max_queue)
        with self._lock:
            if self._closed:
                q.put_nowait(None)
                return q
            self._subscribers.setdefault(project, set()).add(q)
        return q

    def unsubscribe(self, project: str, q: queue.Queue[dict[str, Any] | None]) -> None:
        with self._lock:
            bucket = self._subscribers.get(project)
            if bucket is not None:
                bucket.discard(q)
                if not bucket:
                    self._subscribers.pop(project, None)

    def publish(self, project: str, event: str, data: dict[str, Any]) -> None:
        message = {"event": event, "data": data}
        with self._lock:
            if self._closed:
                return
            targets = list(self._subscribers.get(project, ()))
        for q in targets:
            try:
                q.put_nowait(message)
            except queue.Full:
                try:
                    q.get_nowait()
                except queue.Empty:
                    pass
                try:
                    q.put_nowait(message)
                except queue.Full:
                    pass

    def close(self) -> None:
        with self._lock:
            self._closed = True
            all_queues = [q for bucket in self._subscribers.values() for q in bucket]
            self._subscribers.clear()
        for q in all_queues:
            try:
                q.put_nowait(None)
            except queue.Full:
                try:
                    q.get_nowait()
                except queue.Empty:
                    pass
                try:
                    q.put_nowait(None)
                except queue.Full:
                    pass
