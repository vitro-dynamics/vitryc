"""Revised, bounded English transcription for offline testing only. Never authorizes an action."""

from __future__ import annotations

import re
from collections.abc import Iterable
from vitryc import review
from . import prose_126 as first
from .prose_126 import Reading, one, require


def software(text: str, query: str) -> Reading:
    # A separate consequent ('rejects everything else') does not negate the first rule.
    rule = re.sub(
        r"\b(?:and|,|but) (?:it )?(?:accepts?|rejects?|blocks?|refuses?) (?:all |the )?(?:other\w*|rest|everything else)\b",
        "",
        text,
        flags=re.I,
    )
    rule = re.sub(r"\b(?:number|version) (?=\d)", "", rule, flags=re.I)
    rule = re.sub(
        r"\b(?:from|starting with) (?:build )?(\d+) (?:onwards?|up)\b",
        r"at least \1",
        rule,
        flags=re.I,
    )
    rule = re.sub(
        r"\b(?:at|equal to) or (higher|lower) than\b",
        lambda m: "at least" if m[1] == "higher" else "at most",
        rule,
    )
    rule = re.sub(
        r"\b(\d+) (?:is the )?(minimum|lowest|first|oldest|maximum|highest|last|latest)\b",
        lambda m: ("minimum " if m[2] in ("minimum", "lowest", "first", "oldest") else "maximum ")
        + m[1],
        rule,
    )
    rule = re.sub(
        r"\b(?:minimum|lowest|first|oldest) (?:accepted |permitted |allowed |eligible |supported )?build (?:number )?is ",
        "minimum ",
        rule,
        flags=re.I,
    )
    rule = re.sub(
        r"\b(?:maximum|highest|last|latest) (?:accepted |permitted |allowed |eligible |supported )?build (?:number )?is ",
        "maximum ",
        rule,
        flags=re.I,
    )
    rule = re.sub(
        r"\b(?:those|all builds|anything|builds) (?:else|outside this range|otherwise|not meeting this requirement) (?:are|is) rejected",
        "",
        rule,
        flags=re.I,
    )
    return first.software(rule, query)


def window(text: str, query: str) -> Reading:
    words = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
    text = re.sub(r"\b(" + "|".join(words) + r")\b", lambda m: str(words.index(m[1])), text.lower())
    text = re.sub(
        r"\b(\d+) (?:extra |additional )?days? (?:are |were |is )?(?:tacked on|added|granted as an extension)",
        r"extension adds \1 days",
        text,
    )
    text = re.sub(r"\b(\d+)[ -]day (?:renewal|extension)", r"extension adds \1 days", text)
    text = re.sub(r"of those \d+ days", "of that period", text)
    return first.window(text, query)


def _swaps(clause: str, people: str) -> Iterable[tuple[int, str, str]]:
    times = list(first.CLOCK.finditer(clause))
    require(bool(times))
    leading = not re.search(people, clause[: times[0].start()])
    actor = None
    for n, m in enumerate(times):
        if leading:
            part = clause[m.end() : times[n + 1].start() if n + 1 < len(times) else None]
        else:
            part = clause[times[n - 1].end() if n else 0 : m.start()]
        names = re.findall(people, part)
        if len(names) == 1 and actor and "with" in part:
            names.insert(0, actor)
        actor, other = names
        yield first.clock(m[0]), actor, other


def entity(text: str, query: str) -> Reading:
    cutoff = first.clock(query)
    inventory: dict[str, str] = {}
    events: list[tuple[int, str, str]] = []
    for clause in re.split(r"[.;]\s*", text.strip(".")):
        if re.search(
            r"\b(swapp?ed|swaps?|exchanges?|exchanged|trades?|traded|switch(?:ed)?|did the same)\b",
            clause,
            re.I,
        ):
            require(bool(inventory))
            events.extend(_swaps(clause, r"\b(?:" + "|".join(inventory) + r")\b"))
        else:
            if first.CLOCK.search(clause):
                require(first.clock(clause) <= cutoff)
            first._assign(clause, inventory)
    owner = one(re.findall(r"\b(?:" + "|".join(inventory) + r")\b", query))
    require(bool(events) and len(set(t for t, _, _ in events)) == len(events))
    swaps = [(i, a, b) for i, (_, a, b) in enumerate(sorted(events), 1)]
    count = sum(t <= cutoff for t, _, _ in events)
    value = one(
        b
        for b in inventory.values()
        if review.verify_custody(inventory, swaps, count, owner, b, participants=list(inventory))
    )
    return Reading(value, f"{owner}, {count} of {len(swaps)} swaps at cutoff")


# Distinguish dependency assertions, an ordered list and the completion snapshot.
ORDER = r"\b(?:in (?:this|the following|that) order|in sequence|depends on completion of the one immediately before|in the order (?:shown|listed))\b"


def _relations(text: str) -> list[tuple[str, str]]:
    text = re.sub(
        r"\b(?:must |has to )?wait(?:s)? for |\b(?:can |may )?(?:start|begin|run) (?:only )?(?:once|when) ",
        "requires ",
        text,
        flags=re.I,
    )
    text = re.sub(
        r"\b(?:cannot|can\'t|may not) (?:start|begin|run) (?:before|until) ",
        "requires ",
        text,
        flags=re.I,
    )
    text = re.sub(
        r"\b(?:has to |must )?(?:be )?(?:finished|complete[d]?|done|finish|end) (?:first )?before ",
        "before ",
        text,
        flags=re.I,
    )
    text = re.sub(
        r"\b(?:before|after) (\w+), (\w+) (?:can|must|may) ",
        lambda m: f"{m[2]} {m[0].split()[0]} {m[1]} ",
        text,
        flags=re.I,
    )
    text = re.sub(
        r"\b(?:depends on|requires|needs) (?:the )?(?:completion of |completed |a completed )",
        "requires ",
        text,
        flags=re.I,
    )
    text = re.sub(
        r"\b(?:has to|must) (?:come|happen|take place|run|be done|be completed) after ",
        "after ",
        text,
        flags=re.I,
    )
    return [(m[1], m[3]) if m[2] else (m[3], m[1]) for m in first.EDGE.finditer(text)]


def planning(text: str, query: str) -> Reading:
    graph: dict[str, set[str]] = {}
    progress = []
    relations: list[tuple[str, str]] = []
    for clause in re.split(r"[.;]\s*", text.strip(".")):
        if (
            re.search(ORDER, text, re.I)
            and ("," in clause or ":" in clause)
            and not re.search(r"\b(?:finished|done|are complete[d]?)\b", clause)
        ):
            names = re.findall(
                r"\b[A-Z][a-zA-Z]*\b",
                re.sub(r"^(?:The|A|In|For|First) ", "", clause.split(":")[-1]),
            )
            if len(names) > 1:
                relations.extend(zip(names, names[1:]))
                continue
        if re.search(ORDER, clause, re.I):
            continue
        edges = _relations(clause)
        if edges:
            relations.extend(edges)
        else:
            progress.append(clause)
    for parent, task in relations:
        graph.setdefault(parent, set())
        graph.setdefault(task, set()).add(parent)
    done: set[str] = set()
    for clause in progress:
        if (
            re.search(
                r"\b(not (?:begun|started|done|complete[d]?)|no prerequisites|start immediately|unstarted|not yet)\b",
                clause,
                re.I,
            )
            and " and " not in clause
        ):
            continue
        if re.search(r"\b(done|finished|complete[d]?|over)\b", clause, re.I) and not re.match(
            r"(?:No |None |Nothing )", clause, re.I
        ):
            done.update(s for s in graph if re.search(rf"\b{s}\b", clause))
    ready = one(review.ready_steps(graph, completed=done))
    return Reading(ready, f"edges: {relations}; done: {sorted(done)}")


MISSING = r"\b(?:not (?:recorded|listed|provided|supplied|given|reported|entered|shown|stated|available|specified|filled in|set)|blank|missing|unknown|unrecorded|absent|unspecified|empty|omits?|omitted|unlisted|no (?:\w+ )?entry|none|unfilled)\b"
STOP = set(
    "in cents is was what how many did does record records for from of on the a an s has had have to as listed recorded value amount paid show at by row column field charge cost line entry be given shown stated number".split()
)


def _label(query: str, text: str) -> str:
    # Numbers / letter codes are stronger anchors than description words.
    candidates: list[str] = re.findall(r"\b(?:[A-Za-z]*\d+[A-Za-z]*|[A-Z])\b", query)
    if candidates:
        return one(candidates).casefold()
    candidates = [
        k.casefold()
        for k in re.findall(r"\b([A-Z][a-z]+)(?:'s)?\b", query)
        if k.lower() not in STOP and re.search(rf"\b{k.lower()}\b", text)
    ]
    if candidates:
        return one(candidates)
    labels: list[str] = re.findall(r"\b(?:for|on|in|of) the (\w+) \w+", query.lower())
    return one(labels)


def _row(label: str, text: str) -> str:
    marker = rf"\b{re.escape(label)}\b"
    sentences = [s for s in re.split(r"[.]\s*", text) if re.search(marker, s)]
    return one(sentences)


def missing(text: str, query: str) -> Reading:
    direct = first.interpret("missing", text, query)
    if direct and "dollars" not in text.lower():
        return direct
    text = text.casefold().replace("’", "'")
    require("cents" in text and "dollars" not in text)
    label = _label(query, text)
    row = _row(label, text)
    tokens = set(re.findall(r"[a-z]+", query.casefold())) - STOP - {label}
    # Ignore the repeated record type, not an absent field: field words can live in another row.
    tokens = {
        t
        for t in tokens
        if re.search(rf"\b{t}\b", text)
        and not re.search(rf"\b{t} {label}\b|\b{label} {t}\b", query.casefold())
    }
    parts = re.split(r";|\b(?:but|and)\b|, ", row)
    found = [part for part in parts if any(re.search(rf"\b{t}\b", part) for t in tokens)]
    if not found:
        require("only" in row and bool(tokens))
        value = None
    else:
        part = one(found)
        amounts = re.findall(r"\b\d+\b", re.sub(rf"\b{label}\b", "", part))
        if re.search(MISSING, part):
            require(not amounts)
            value = None
        else:
            value = int(one(amounts))
    field = " ".join(sorted(tokens))
    require(
        review.verify_cents({(label, field): value}, subject=label, field=field, claimed=value)
        is True
    )
    return Reading("not recorded" if value is None else str(value), f"{label}: {field}")


READERS = {
    "entity": entity,
    "planning": planning,
    "time": window,
    "missing": missing,
    "software": software,
}


def interpret(domain: str, facts: str, template: str) -> Reading | None:
    try:
        require(template.count("{}") == 1 and 0 < len(facts) <= 1000 and len(template) <= 250)
        require(
            not re.search(r"\b(?:except|unless|cancelled|instead|possibly|might)\b", facts, re.I)
        )
        return READERS[domain](facts, template)
    except (ValueError, KeyError, IndexError):
        return None
