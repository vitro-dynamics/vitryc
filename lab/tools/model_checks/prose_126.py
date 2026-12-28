"""Experimental single-query transcribers for clean synthetic English. Not a source of authority."""

from __future__ import annotations

from dataclasses import dataclass
import re
from collections.abc import Iterable
from typing import TypeVar, cast

from vitryc import review

T = TypeVar("T")


def require(condition: bool) -> None:
    if not condition:
        raise ValueError("Unsupported or ambiguous evidence")


def one(values: Iterable[T]) -> T:
    (item,) = values
    return item


def digits(text: str) -> int:
    return int(one(re.findall(r"\b\d+\b", text)))


@dataclass(frozen=True)
class Reading:
    value: str
    basis: str


def software(text: str, query: str) -> Reading:
    build = digits(query)
    # Translate the side of a boundary; complement a rejection, including equality.
    sides = {
        "ge": r"at least|starting (?:at|with|from)|no (?:lower|less|earlier|older) than|at or (?:above|after)|not below|minimum(?: supported)?(?: build)?(?: is)?",
        "le": r"at most|up to and including|no (?:higher|more|later|newer|greater) than|at or (?:below|before)|up to(?: and including)?|through|maximum(?: supported)?(?: build)?(?: is)?",
        "gt": r"above|over|greater than|higher than|newer than|more than|later than|after|beyond|exceed(?:s|ing)?",
        "lt": r"below|under|less than|lower than|older than|earlier than|before|fewer than",
    }
    rules: set[tuple[str, int]] = set()
    for clause in re.split(r"[.;]|,? (?:but|though|otherwise|while) ", text.lower()):
        for direction, pattern in sides.items():
            for m in re.finditer(rf"\b(?:{pattern}) (?:build )?(\d+)\b", clause):
                if direction in ("gt", "lt") and re.search(
                    r"(?:at or|no|not) $", clause[: m.start()]
                ):
                    continue
                rules.add((_polarity(direction, clause), int(m[1])))
        for m in re.finditer(
            r"\b(\d+) (?:or|and) (higher|lower|above|below|newer|older|later|earlier|up|down|more|less|greater|under|over)\b",
            clause,
        ):
            direction = (
                "le"
                if m[2] in ("lower", "below", "older", "earlier", "down", "less", "under")
                else "ge"
            )
            rules.add((_polarity(direction, clause), int(m[1])))
    op, limit = one(rules)
    require(op in ("ge", "le", "gt", "lt"))
    allowed = review.build_allowed(build, bound=cast(review.Bound, op), limit=limit)
    return Reading("accepted" if allowed else "rejected", f"{build} {op} {limit}")


def _polarity(direction: str, clause: str) -> str:
    if re.search(
        r"\b(reject\w*|refus\w*|fail\w*|block\w*|denied|disallow\w*|unsupported|turns away|does not|not (?:accepted|allowed|supported)|cannot)\b",
        clause,
    ):
        return {"ge": "lt", "le": "gt", "gt": "le", "lt": "ge"}[direction]
    require(
        bool(
            re.search(
                r"accept|admit|support|allow|work|pass|instal|run|eligible|require|load|valid|permitted|minimum|maximum",
                clause,
            )
        )
    )
    return direction


def window(text: str, query: str) -> Reading:
    day = digits(query)
    extra: list[int] = []
    periods: list[int] = []
    text = re.sub(r"\bdays? (\d+) (?:through|to) (\d+)\b", r"day \1 through day \2", text.lower())
    for m in re.finditer(
        r"\b(\d+)[ -](?:(extra|additional|more|consecutive|calendar|full) )?days?\b", text
    ):
        prefix = text[: m.start()].split(".")[-1]
        suffix = text[m.end() :].split(".")[0]
        extended = (
            m[2] in ("extra", "additional", "more")
            or re.search(r"extend|extension|add(?:s|ed)?\b|prolong|renew", prefix)
            or re.match(r" (?:extension|are added|were added|is added|longer)", suffix)
        )
        (extra if extended else periods).append(int(m[1]))
    days = list(dict.fromkeys(map(int, re.findall(r"\bday (\d+)\b", text))))
    start = days[0]
    extension = one(extra) if extra else 0
    duration = one(periods) if periods else None
    end = None if periods else one(days[1:])
    require(
        len(days) == (1 if periods else 2)
        or (duration is not None and days == [start, start + duration - 1])
    )
    ok = review.valid_on(day, start=start, duration=duration, through=end, extension=extension)
    return Reading(
        "valid" if ok else "expired",
        f"day {day}; first {start}, through {end}, duration {duration}, extension {extension}",
    )


# A relation has an orientation independent of the order in which clauses are listed.
AFTER = r"(?:requires?|needs?|depends? on|must follow|follows|comes after|waits for|(?:can |may )?(?:only )?(?:start|begin|run|happen|proceed)?\s*(?:only )?after|cannot (?:start|begin) until)"
BEFORE = r"(?:must (?:be )?(?:done |complete[d]? |finish(?:ed)? |end |come |happen |run |precede )?before|(?:has to |needs to |must )?(?:be )?(?:finished|completed|done|finish|end|comes?) before|before|precedes|is (?:a )?prerequisite (?:for|of)|is required (?:by|for|before)|must precede)"
EDGE = re.compile(rf"\b(\w+)\s+(?:({BEFORE})|{AFTER}) (?:step |task )?(\w+)\b", re.I)


def planning(text: str, query: str) -> Reading:
    graph: dict[str, set[str]] = {}
    progress = []
    for clause in re.split(r"[.;]\s*", text.strip(".")):
        clause = re.sub(r"^(Before|After) (\w+), (\w+)", r"\3 \1 \2", clause)
        edges = list(EDGE.finditer(clause))
        if not edges:
            progress.append(clause)
        for m in edges:
            first, last = (m[1], m[3]) if m[2] else (m[3], m[1])
            graph.setdefault(first, set())
            graph.setdefault(last, set()).add(first)
    done: set[str] = set()
    for clause in progress:
        require(
            bool(
                re.search(
                    r"\b(done|finished|complete[d]?|nothing|none|started|over|yet)\b", clause, re.I
                )
            )
        )
        present = {s for s in graph if re.search(rf"\b{s}\b", clause)}
        if re.search(r"\b(nothing|no|none)\b", clause, re.I):
            require(not present)
        else:
            require(bool(present))
        done.update(present)
    ready = one(review.ready_steps(graph, completed=done))
    return Reading(
        ready,
        f"edges: {sorted((p, t) for t, ps in graph.items() for p in ps)}; done: {sorted(done)}",
    )


CLOCK = re.compile(r"\b(\d{1,2}):(\d{2})\b")


def clock(text: str) -> int:
    h, m = one(CLOCK.findall(text))
    require(int(h) < 24 and int(m) < 60)
    return 60 * int(h) + int(m)


def entity(text: str, query: str) -> Reading:
    cutoff = clock(query)
    inventory: dict[str, str] = {}
    transfers: list[tuple[int, str, str]] = []
    for clause in re.split(r"[.;]\s*", text.strip(".")):
        if re.search(
            r"\b(?:swapped|exchanged|traded|swap|trade|exchange|switch(?:ed)?)\b", clause, re.I
        ):
            names = re.findall(r"\b(?:" + "|".join(inventory) + r")\b", clause)
            left, right = names
            transfers.append((clock(clause), left, right))
        else:
            if CLOCK.search(clause):
                require(clock(clause) <= cutoff)
            _assign(clause, inventory)
    owner = one(re.findall(r"\b(?:" + "|".join(inventory) + r")\b", query))
    require(bool(transfers) and len({t for t, _, _ in transfers}) == len(transfers))
    swaps = [(i, left, right) for i, (_, left, right) in enumerate(sorted(transfers), 1)]
    count = sum(t <= cutoff for t, _, _ in transfers)
    badge = one(
        b
        for b in inventory.values()
        if review.verify_custody(inventory, swaps, count, owner, b, participants=list(inventory))
    )
    return Reading(badge, f"{owner}, {count} of {len(swaps)} swaps through cutoff")


def _assign(clause: str, inventory: dict[str, str]) -> None:
    clause = CLOCK.sub("", clause)
    code = r"(?:[A-Z]+-?)?\d+[A-Z]*\b"
    person = r"[A-Z][a-z]+"
    pairs = re.findall(rf"\b({person})\b(?:[a-z ,:'’\-]+?)({code})", clause)
    reverse = re.findall(
        rf"\b({code})(?: to | belongs to | was with | with | for | went to | was assigned to | is held by |: )({person})\b",
        clause,
    )
    if reverse:
        pairs = [(name, badge) for badge, name in reverse]
    require(bool(pairs) and len(pairs) == len(re.findall(rf"\b{code}", clause)))
    for name, badge in pairs:
        require(name not in inventory)
        inventory[name] = badge


VALUE = r"\b(?:\d+ cents?|not (?:recorded|listed|provided|supplied|given|reported|entered|shown|stated|available)|blank|missing|unknown|unrecorded|absent|unspecified|empty|omitted|unlisted|not entered|not supplied|no entry)\b"


def missing(text: str, query: str) -> Reading:
    # Find the named record using its repeated type and identifier, not the nearest amount.
    text = text.casefold()
    query = query.casefold().replace("’", "'")
    keys = set(
        re.findall(r"\b([a-z]+) ([a-z0-9-]+)\b(?=\'s|,| in cents| is | was | has |:|\?)", query)
    )
    keys.update(re.findall(r"\b(?:for|on|of|from|in) (?:the )?([a-z]+) ([a-z0-9-]+)\b", query))
    keys.update(re.findall(r"\b([a-z]+) ([a-z0-9-]*\d[a-z0-9-]*|[a-z])\b", query))
    kind, identifier = one(
        (a, b)
        for a, b in keys
        if a + " " + b in text
        and len(set(re.findall(rf"\b{a} ([a-z0-9-]+)\b", text))) > 1
        and a not in {"the", "in", "for", "on", "of", "a"}
    )
    record = f"{kind} {identifier}"
    tokens = re.findall(r"[a-z]+", query.replace(record, ""))
    ignore = set(
        "in cents is was what how many did does record records for from of on the a an s has had have to as listed recorded value amount paid show at by".split()
    )
    terms = [t for t in tokens if t not in ignore and re.search(rf"\b{t}\b", text)]
    require(bool(terms))
    field = " ".join(terms)
    key = rf"\b{kind} (?!ledger\b|records?\b|list\b)[a-z0-9-]+\b"
    values: dict[tuple[str, str], int | None] = {}
    for sentence in text.strip(".").split("."):
        for subject, part in _parts(sentence, key):
            if subject != record or not re.search(rf"\b{field}\b", part):
                continue
            literal = one(re.findall(VALUE, part))
            value = int(literal.split()[0]) if literal[0].isdigit() else None
            require((record, field) not in values)
            values[record, field] = value
    answer = values[record, field]
    require(review.verify_cents(values, subject=record, field=field, claimed=answer) is True)
    return Reading("not recorded" if answer is None else str(answer), f"{record}: {field}")


def _parts(sentence: str, key: str) -> Iterable[tuple[str, str]]:
    subject = ""
    shared = ""
    for part in re.split(
        r";|\b(?:and|but|while)\b|, (?=[^,]+(?:cents|recorded|blank|missing))", sentence
    ):
        records = re.findall(key, part)
        if records:
            subject = one(records)
        if not re.search(VALUE, part):
            continue
        # Parallel syntax: 'fee is X for A and Y for B'.
        if records and re.search(rf"(?:{VALUE}) for {key}", part):
            prefix = re.split(VALUE, part)[0].strip()
            if prefix:
                shared = prefix
            else:
                part = shared + " " + part
        yield subject, part


READERS = {
    "planning": planning,
    "time": window,
    "entity": entity,
    "software": software,
    "missing": missing,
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
