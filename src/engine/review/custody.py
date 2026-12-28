"""Verify structured badge custody at a sequence cutoff, not a free-text narrative."""

from typing import Optional, Union

Swap = tuple[int, str, str]


def _id(value: object) -> bool:
    return type(value) is str and bool(value) and value.isprintable() and value.strip() == value


def _inventory(initial: dict[str, str], participants: Union[list[str], tuple[str, ...]]) -> bool:
    return (
        type(initial) is dict
        and all(map(_id, initial))
        and bool(initial)
        and type(participants) in (list, tuple)
        and all(map(_id, participants))
        and len(participants) == len(initial)
        and set(participants) == initial.keys()
        and all(map(_id, initial.values()))
        and len(set(initial.values())) == len(initial)
    )


def _event(value: object, expected: int) -> Optional[Swap]:
    if (type(value) is not list and type(value) is not tuple) or len(value) != 3:
        return None
    seq, left, right = value
    if type(seq) is not int or seq != expected:
        return None
    if not _id(left) or not _id(right) or left == right:
        return None
    return seq, left, right


def verify_custody(
    initial: dict[str, str],
    swaps: Union[list[Swap], tuple[Swap, ...]],
    through: int,
    person: str,
    badge: str,
    *,
    participants: Union[list[str], tuple[str, ...]],
) -> Optional[bool]:
    """Use externally authenticated participants, initial inventory and cutoff.

    Swaps are ordered triples (sequence, left, right). None means insufficient or
    inconsistent evidence. False means an actual contradiction, not missing data.
    """
    if not _inventory(initial, participants) or type(swaps) not in (list, tuple):
        return None
    if type(through) is not int or not 0 <= through <= len(swaps):
        return None
    if not _id(person) or person not in initial or not _id(badge):
        return None
    held = initial.copy()
    for expected, event in enumerate(swaps, 1):
        parsed = _event(event, expected)
        if parsed is None:
            return None
        seq, left, right = parsed
        if left not in held or right not in held:
            return None
        if seq <= through:
            held[left], held[right] = held[right], held[left]
    return held[person] == badge
