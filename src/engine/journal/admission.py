"""Bound in-process contention on short SQLite history reads and appends.

This is scheduling, not a database lock. SQLite still arbitrates other processes.
Long scans, snapshots and independent operator commands deliberately stay outside.
"""

from collections import deque
from contextlib import contextmanager
import os
from threading import Condition


def _reset():
    global _ready, _queues, _live
    _ready = Condition()
    _live = set()
    _queues = {}


_reset()
if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_reset)


@contextmanager
def concurrent_reads(path):
    """A WAL owner keeps a connection open. The writer FIFO remains active."""
    key = path.resolve()
    with _ready:
        if key in _live:
            raise ValueError("Only one concurrent journal owner per project")
        _live.add(key)
    try:
        yield
    finally:
        with _ready:
            _live.remove(key)


@contextmanager
def read_turn(path):
    with _ready:
        live = path.resolve() in _live
    if live:
        yield
    else:
        with turn(path):
            yield


@contextmanager
def turn(path, *, capacity=32, timeout=5):
    key = path.resolve()
    token = object()
    with _ready:
        line = _queues.setdefault(key, deque())
        if len(line) >= capacity:
            raise BlockingIOError("Local journal queue full; apply backpressure")
        line.append(token)
    try:
        with _ready:
            if not _ready.wait_for(lambda: line[0] is token, timeout=timeout):
                raise TimeoutError("Local journal admission timed out")
        yield
    finally:
        with _ready:
            line.remove(token)
            if not line:
                del _queues[key]
            _ready.notify_all()
