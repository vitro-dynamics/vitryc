"""Decisions on authenticated structured data. Never parse prose or infer missing records."""

from graphlib import TopologicalSorter
from typing import AbstractSet, Literal, Mapping, Optional

Bound = Literal["gt", "ge", "lt", "le"]


def _uint(n: int) -> int:
    if type(n) is not int or n < 0:
        raise ValueError("Expected a nonnegative integer")
    return n


def _key(name: str) -> str:
    if type(name) is not str or not name or name.strip() != name or not name.isprintable():
        raise ValueError("Expected a nonempty, unpadded identifier")
    return name


def verify_cents(
    records: Mapping[tuple[str, str], Optional[int]],
    *,
    subject: str,
    field: str,
    claimed: Optional[int],
) -> Optional[bool]:
    """True/False for an exact recorded comparison, None for an absent key.

    A key explicitly mapped to None means the source recorded the value as
    missing. Use claimed=None only to check that explicit missingness. Host
    must pin the currency, scale, revision and scope before calling.
    """
    key = (_key(subject), _key(field))
    if claimed is not None:
        _uint(claimed)
    if key not in records:
        return None
    observed = records[key]
    if observed is not None:
        _uint(observed)
    return observed == claimed


def build_allowed(build: int, *, bound: Bound, limit: int) -> bool:
    """Apply one unambiguous acceptance boundary, not a rejection condition."""
    _uint(build)
    _uint(limit)
    if type(bound) is not str or bound not in ("ge", "gt", "le", "lt"):
        raise ValueError("Unknown build boundary")
    if build == limit:
        return bound in ("ge", "le")
    return (build > limit) == (bound in ("ge", "gt"))


def valid_on(
    day: int,
    *,
    start: int,
    through: Optional[int] = None,
    duration: Optional[int] = None,
    extension: int = 0,
) -> bool:
    """Inclusive integer days. Specify either an original last day or a duration."""
    _uint(day)
    _uint(start)
    _uint(extension)
    if (duration is None) == (through is None):
        raise ValueError("Supply one end condition")
    if duration is not None:
        through = start + _uint(duration) - 1
    if through is None or _uint(through) < start:
        raise ValueError("Empty or reversed window")
    return start <= day <= through + extension


def ready_steps(
    prerequisites: Mapping[str, AbstractSet[str]], *, completed: AbstractSet[str]
) -> tuple[str, ...]:
    """All ready steps, sorted for presentation, never an implicit first choice.

    Each key is a task; its value lists predecessors, including the empty set
    for a root. Require a complete DAG and a consistent completion snapshot.
    """
    if not prerequisites or not isinstance(completed, (set, frozenset)):
        raise ValueError("Expected the full graph and completed set")
    graph: dict[str, frozenset[str]] = {}
    for step, dependencies in prerequisites.items():
        if not isinstance(dependencies, (set, frozenset)):
            raise ValueError("Expected a set of prerequisite IDs")
        graph[_key(step)] = frozenset(_key(item) for item in dependencies)
    done = frozenset(_key(s) for s in completed)
    if not done <= graph.keys() or any(not deps <= graph.keys() for deps in graph.values()):
        raise ValueError("Unknown task")
    TopologicalSorter(graph).prepare()
    if any(not graph[step] <= done for step in done):
        raise ValueError("Completed task lacks completed prerequisites")
    return tuple(sorted(step for step, deps in graph.items() if step not in done and deps <= done))
