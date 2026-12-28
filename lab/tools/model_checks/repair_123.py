"""Study 123. Four bounded, proposal-blind transcriptions. Research only."""

from __future__ import annotations

import json
import operator
import re
from collections.abc import Callable
from graphlib import TopologicalSorter
from typing import Any

EXAMPLES = {
    "planning": """Return {"pairs":[[left,relation,right],...],"done":[...]} with the exact names in the SAME ORDER as mentioned in each dependency. Use relation "needs" if left requires or waits for right (including "after"); use "before" if left is a prerequisite for right. Never reverse a pair. Include all dependencies, even completed ones. No sorting.
Pack needs wash first. Dry must be done before wash. Dry is finished.
{"pairs":[["Pack","needs","wash"],["Dry","before","wash"]],"done":["Dry"]}""",
    "software": """Return {"test":operator,"limit":integer,"build":integer} for the ACCEPTED builds. test must be one of ">", ">=", "<", "<=" applied to build on the left, limit on the right. Do not evaluate it. Exclude the boundary for strictly older/newer; include it for at least, at most, through.
Versions after 42 do not work. 42 works. Is version 41 supported?
{"test":"<=","limit":42,"build":41}""",
    "time": """Return {"start":number,"through":number or null,"length":number or null,"extra":number or null,"query":number}. Copy exactly one of through (explicit end day BEFORE extension) or length (stated duration); put null in the other field. Do NO arithmetic. Extra is only extension days or null.
Opens on day 5 for 4 days, counting day 5. Check day 9.
{"start":5,"through":null,"length":4,"extra":null,"query":9}
Day 11 through day 19 then extended 3 days. Check day 20.
{"start":11,"through":19,"length":null,"extra":3,"query":20}""",
    "missing": """Return {"value":integer or null}. Transcribe ONLY the exact requested field. Do not substitute related or older identifiers. Use JSON null if the field is blank, absent or unknown. Omit units; do not convert.
Shipment value: 105 cents. Insured value: blank. What is the insured value?
{"value":null}
List price missing; paid 12 cents. What was paid in cents?
{"value":12}""",
}
OPS: dict[str, Callable[[int, int], bool]] = {
    ">": operator.gt,
    "<": operator.lt,
    ">=": operator.ge,
    "<=": operator.le,
}


def prompt(domain: str, facts: str, template: str) -> str:
    return f"Transcribe a record. Output only one compact JSON object. Never decide the claim. Copy names and numbers.\n{EXAMPLES[domain]}\nEvidence: {facts}\nQuestion: {template.format('____')}\nJSON:"


def require(ok: bool) -> None:
    if not ok:
        raise ValueError("Unsupported ledger")


def obj(items: list[tuple[str, object]]) -> dict[str, object]:
    require(len(items) == len(dict(items)))
    return dict(items)


def number(x: object, text: str) -> int:
    if type(x) is not int or not 0 <= x < 10**10:
        raise ValueError("Expected nonnegative integer")
    require(re.search(rf"(?<![\w.+-]){x}(?!\w|[.,]\d)", text) is not None)
    return x


def name(x: object, text: str) -> str:
    if not isinstance(x, str) or not re.fullmatch("[a-zA-Z][a-zA-Z0-9_-]{0,40}", x):
        raise ValueError("Expected name")
    require(re.search(rf"(?<!\w){re.escape(x)}(?!\w)", text, re.I) is not None)
    return x.casefold()


def next_step(x: dict[str, Any], facts: str) -> str:
    require(
        set(x) == {"pairs", "done"} and isinstance(x["pairs"], list) and isinstance(x["done"], list)
    )
    prereq: dict[str, set[str]] = {}
    for row in x["pairs"]:
        require(isinstance(row, list) and len(row) == 3 and row[1] in ("needs", "before"))
        left, right = name(row[0], facts), name(row[2], facts)
        first, last = (left, right) if row[1] == "before" else (right, left)
        prereq.setdefault(first, set())
        prereq.setdefault(last, set()).add(first)
    TopologicalSorter(prereq).prepare()
    done = {name(d, facts) for d in x["done"]}
    require(done <= prereq.keys() and all(prereq[k] <= done for k in done))
    ready = [k for k, v in prereq.items() if k not in done and v <= done]
    require(len(ready) == 1)
    return ready[0]


def read_value(domain: str, x: dict[str, Any], facts: str, template: str) -> str:
    if domain == "planning":
        return next_step(x, facts)
    if domain == "software":
        require(set(x) == {"test", "limit", "build"})
        ok = OPS[x["test"]](number(x["build"], template), number(x["limit"], facts))
        return "accepted" if ok else "rejected"
    if domain == "missing":
        require(set(x) == {"value"})
        v = x["value"]
        if v is None:
            return "not recorded"
        if isinstance(v, str) and "cents" in template.lower() and re.fullmatch(r"\d+ cents", v):
            v = int(v.split()[0])
        return str(number(v, facts))
    require(domain == "time" and set(x) == {"start", "through", "length", "extra", "query"})
    require((x["through"] is None) != (x["length"] is None))
    start = number(x["start"], facts)
    end = (
        number(x["through"], facts)
        if x["length"] is None
        else start + number(x["length"], facts) - 1
    )
    require(start <= end)
    extra = 0 if x["extra"] is None else number(x["extra"], facts)
    day = number(x["query"], template)
    require(day >= start)
    return "valid" if day <= end + extra else "expired"


def evaluate(domain: str, facts: str, template: str, text: str) -> str | None:
    try:
        record = json.loads(text, object_pairs_hook=obj)
        require(isinstance(record, dict))
        return read_value(domain, record, facts, template)
    except (KeyError, ValueError, TypeError, RecursionError):
        return None
