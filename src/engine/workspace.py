"""Explicit project configuration scoped to an SDK call, CLI invocation or HTTP request."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
import shutil
from typing import Optional


@dataclass(frozen=True)
class Workspace:
    contracts: dict
    database: Optional[Path]
    journal_enabled: bool = True


current = ContextVar("vitryc_workspace", default=Workspace({}, None))


@contextmanager
def new_project(directory):
    """Reserve a private directory; publish its entry point only after all other work."""
    root = Path(directory)
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    try:
        (root / ".gitignore").write_text("*\n", encoding="utf-8")
        yield root
        (root / ".contracts.pending").rename(root / "contracts.json")
    except BaseException:
        shutil.rmtree(root)
        raise


@contextmanager
def using(workspace):
    token = current.set(workspace)
    try:
        yield
    finally:
        current.reset(token)
