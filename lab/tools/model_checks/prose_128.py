"""Normalize bounded constructions before the 127 transcribers. Synthetic regression use only."""

from __future__ import annotations

import re
from .prose_126 import CLOCK, Reading, _assign, require
from . import prose_127


def _badges(text: str) -> str:
    inventory: dict[str, str] = {}
    clauses = []
    for part in re.split(r"[.;]\s*", text.strip(".")):
        if not CLOCK.search(part) and re.search(
            r"\bno (?:other|further|more)|\bthe only (?:changes|swaps|exchanges|trades)|^(?:badge|swap) log$",
            part,
            re.I,
        ):
            continue
        if not re.search(
            r"\b(?:swapp?ed|swaps?|exchanges?|exchanged|trades?|traded|switch(?:ed)?|did the same)\b",
            part,
            re.I,
        ):
            _assign(part, inventory)
        elif len(inventory) == 2:
            names = " and ".join(inventory)
            part = re.sub(
                r"\b(?:they|the two of them|the pair|the two|both of them)\b",
                names,
                part,
                flags=re.I,
            )
            part = re.sub(
                r" and (?:then )?(?:swapped|traded|exchanged) with each other",
                f" and {names} swapped",
                part,
                flags=re.I,
            )
        clauses.append(part)
    return ". ".join(clauses)


def _tasks(text: str) -> str:
    text = re.sub(
        r"\b(?:in this fixed order|in the following sequence|in the order given|in this sequence|in this exact order|in this order only)\b",
        "in this order",
        text,
        flags=re.I,
    )
    text = re.sub(r"\b(?:only once|only when|only if)\b", "after", text, flags=re.I)
    text = re.sub(
        r"\b(?:has|have) (?:already )?been (?:completed|finished)\b", "is done", text, flags=re.I
    )
    text = re.sub(
        r"\b(?:must be|is) (?:completed|finished|done) (?:ahead of|prior to)\b",
        "before",
        text,
        flags=re.I,
    )
    text = re.sub(
        r"\b(?:cannot|can not) (?:be )?(?:started|begun) until\b", "requires", text, flags=re.I
    )
    text = re.sub(
        r"\b(?:is dependent upon|depends upon|is dependent on)\b", "depends on", text, flags=re.I
    )
    parts = []
    for clause in re.split(r"[.;]\s*", text.strip(".")):
        if re.search(
            r"\b(?:depends on nothing|requires nothing|needs nothing|no prerequisites?|no dependencies|requires the one before it)\b",
            clause,
            re.I,
        ):
            continue
        if re.search(
            r"\b(?:are|is|has|have) not (?:done|complete|finished|begun|yet)", clause, re.I
        ):
            require(not re.search(r"\b(?:requires|depends on|before|after)\b", clause, re.I))
            continue
        parts.append(clause)
    return ". ".join(parts)


def _days(text: str) -> str:
    text = re.sub(
        r"\b(?:one of the|those|these|all of the) \d+ days\b", "that duration", text, flags=re.I
    )
    text = re.sub(
        r"\b(?:moved|shifts?|shifted) \d+ days (?:later|further)\b", "moved later", text, flags=re.I
    )
    text = re.sub(
        r"\b(?:days? )?(\d+) (?:to|through|until) day (\d+)\b",
        r"day \1 through day \2",
        text,
        flags=re.I,
    )
    # A separately stated first expired day must follow the original last day.
    expired = re.search(r"\bexpired (?:from|starting on) day (\d+)", text, re.I)
    if expired:
        before = text[: expired.start()]
        last = re.search(r"through day (\d+)", before, re.I)
        require(bool(last and int(last[1]) + 1 == int(expired[1])))
        text = before + text[expired.end() :]
    return text


def _builds(text: str) -> str:
    text = re.sub(
        r",? (?:and|but|while) (?=(?:it |a build |builds )?(?:(?:is|are) )?(?:accept|reject|refus|block))",
        "; ",
        text,
        flags=re.I,
    )
    text = re.sub(r"\bno greater than\b", "at most", text, flags=re.I)
    text = re.sub(r"\bno smaller than\b", "at least", text, flags=re.I)
    text = re.sub(
        r"\b(?:starting at|starting with|beginning with) build ", "at least ", text, flags=re.I
    )
    return text


def _records(text: str) -> str:
    require(not re.search(r"\b(?:dollars?|euros?|pounds?)\b", text, re.I))
    return re.sub(
        r"\bno ([a-z ]{1,35}?) (?:on file|recorded|given|listed|was recorded|is recorded)\b",
        r"\1 not recorded",
        text,
        flags=re.I,
    )


NORMALIZE = {
    "entity": _badges,
    "planning": _tasks,
    "time": _days,
    "software": _builds,
    "missing": _records,
}


def interpret(domain: str, facts: str, template: str) -> Reading | None:
    try:
        require(0 < len(facts) <= 1000 and len(template) <= 250)
        require(
            not re.search(
                r"\b(?:except|unless|cancelled|instead|possibly|might|did not swap|may have|did not exchange)\b",
                facts,
                re.I,
            )
        )
        return prose_127.interpret(domain, NORMALIZE[domain](facts), template)
    except (ValueError, KeyError, IndexError):
        return None
