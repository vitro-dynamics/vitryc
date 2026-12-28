"""Typed, read-only report review. Findings are not authorizations.

The host authenticates the request and both source slots, selects the domain,
and supplies the reviewed contract pin and observation times. There is no I/O
or inference here except through the supplied client and optional checker.
"""

from datetime import date
from typing import Literal, Mapping, Optional, Protocol, TypedDict, Union

from .content import Answer, Domain, check
from .custody import Swap, verify_custody
from .structured import Bound, build_allowed, ready_steps, valid_on, verify_cents
from ..sdk import Vitryc
from ..types import Status

__all__ = [
    "CONTRACT",
    "Request",
    "Report",
    "Evidence",
    "Domain",
    "Answer",
    "Checker",
    "ScopeHold",
    "RuleResult",
    "ModelInput",
    "ModelResult",
    "ManualResult",
    "Preparation",
    "ReviewResult",
    "corroborate",
    "check",
    "prepare",
    "review",
    "Swap",
    "verify_custody",
    "Bound",
    "build_allowed",
    "ready_steps",
    "valid_on",
    "verify_cents",
]

CONTRACT = "report-scope-v1"
_JOIN = ("customer", "account", "document", "revision", "date", "unit")
_FIELDS = (*_JOIN, "lifecycle", "content")


class Request(TypedDict):
    customer: str
    account: str
    document: str
    revision: int
    date: str
    unit: str


class Report(TypedDict, total=False):
    """A partial observation. Omit missing fields; never fill from the other slot."""

    customer: str
    account: str
    document: str
    revision: int
    date: str
    unit: str
    lifecycle: str
    content: str


class Evidence(TypedDict):
    status: Status
    conflicts: list[str]
    missing: list[str]
    content: Optional[str]


class ScopeHold(TypedDict):
    path: Literal["scope"]
    finding: Literal["withhold"]
    status: Status
    conflicts: list[str]
    missing: list[str]


class RuleResult(TypedDict):
    path: Literal["rule"]
    finding: Answer


class ModelInput(TypedDict):
    path: Literal["model"]
    facts: str
    claim: str


class ModelResult(TypedDict):
    path: Literal["model"]
    finding: Answer


class ManualResult(TypedDict):
    path: Literal["manual"]
    finding: Literal["review"]


Preparation = Union[ScopeHold, RuleResult, ModelInput]
ReviewResult = Union[ScopeHold, RuleResult, ModelResult, ManualResult]


class Checker(Protocol):
    """Return A for support, B for contradiction, review for abstention."""

    def __call__(self, facts: str, claim: str, /, *, claim_first: bool) -> Answer: ...


def _text(value: object, field: str, limit: int) -> str:
    if type(value) is not str or not 0 < len(value) <= limit or value != value.strip():
        raise ValueError(f"Invalid {field}")
    allowed = "\r\n\t" if field in ("content", "claim") else ""
    if any(not c.isprintable() and c not in allowed for c in value):
        raise ValueError(f"Invalid {field}")
    return value


def _observations(
    record: Optional[Mapping[str, object]], fields: tuple[str, ...]
) -> dict[str, Union[str, int]]:
    if record is None:
        return {}
    if type(record) is not dict:
        raise ValueError("Expected structured evidence")
    values: dict[str, Union[str, int]] = {}
    for field in fields:
        if field not in record:
            continue
        value = record[field]
        if field == "revision":
            if type(value) is not int or not 0 <= value <= 2**63 - 1:
                raise ValueError("Invalid revision")
            values[field] = value
        else:
            values[field] = _text(value, field, 65536 if field == "content" else 256)
    return values


def corroborate(
    client: Vitryc,
    request: Request,
    registry: Optional[Report],
    archive: Optional[Report],
    *,
    run: str,
    pin: str,
    at: int,
    known: int,
) -> Evidence:
    """Return text only on complete, current agreement and a passing pinned gate.

    at and known describe the host's combined snapshot, not per-source freshness.
    Missing source slots are None. Malformed inputs raise ValueError; withhold.
    """
    target = _observations(request, _JOIN)
    if len(target) != len(_JOIN):
        raise ValueError("Incomplete request")
    day = str(target["date"])
    try:
        if date.fromisoformat(day).isoformat() != day:
            raise ValueError
    except ValueError:
        raise ValueError("Expected request date YYYY-MM-DD") from None
    if type(pin) is not str:
        raise ValueError("Expected contract pin")
    _text(run, "run", 256)
    left = _observations(registry, _FIELDS)
    right = _observations(archive, _FIELDS)
    conflicts = sorted(k for k in left.keys() & right.keys() if left[k] != right[k])
    missing = sorted(k for k in _FIELDS if k not in left or k not in right)
    agreed = {k: left[k] for k in _FIELDS if k not in missing and k not in conflicts}
    # Never put the report body, source declarations or arbitrary extras in the gate trace.
    content = agreed.pop("content", None)
    facts = {"requested_" + k: v for k, v in target.items()}
    facts.update(agreed)
    if conflicts:
        facts["sources"] = "conflicting"
    elif not missing:
        facts.update(sources="consistent", coverage="complete")
    event = dict(
        id="scope", agent="Report intake", policy="eligible-v1", at=at, seen=known, facts=facts
    )
    trace = dict(run=run, model="report-intake", events=[event])
    decision = client.gate(trace, contract=CONTRACT, pin=pin, run=run, at=at, known=known)
    if decision["passed"]:
        # A locally weakened contract with the same name must not widen this API.
        if (
            conflicts
            or missing
            or not isinstance(content, str)
            or agreed.get("lifecycle") != "current"
            or any(agreed.get(k) != target[k] for k in _JOIN)
        ):
            raise ValueError("Contract admitted ineligible evidence")
    else:
        content = None
    return Evidence(
        status=decision["status"], conflicts=conflicts, missing=missing, content=content
    )


def prepare(
    client: Vitryc,
    request: Request,
    registry: Optional[Report],
    archive: Optional[Report],
    *,
    run: str,
    pin: str,
    at: int,
    known: int,
    domain: Domain,
    claim: str,
) -> Preparation:
    """No checker call. Only the model route contains the eligible facts and claim."""
    if type(request) is not dict:
        raise ValueError("Expected request")
    snapshot = request.copy()
    evidence = corroborate(
        client, snapshot, registry, archive, run=run, pin=pin, at=at, known=known
    )
    text = evidence["content"]
    if text is None:
        return ScopeHold(
            path="scope",
            finding="withhold",
            status=evidence["status"],
            conflicts=evidence["conflicts"],
            missing=evidence["missing"],
        )
    _text(claim, "claim", 4096)
    answer = check(domain, text, claim)
    if answer is not None:
        return RuleResult(path="rule", finding=answer)
    return ModelInput(path="model", facts=f"File {snapshot['document']}. {text}", claim=claim)


def review(
    client: Vitryc,
    request: Request,
    registry: Optional[Report],
    archive: Optional[Report],
    *,
    run: str,
    pin: str,
    at: int,
    known: int,
    domain: Domain,
    claim: str,
    checker: Optional[Checker] = None,
) -> ReviewResult:
    """Return a text-free finding. Checker exceptions propagate; never fail open."""
    result = prepare(
        client,
        request,
        registry,
        archive,
        run=run,
        pin=pin,
        at=at,
        known=known,
        domain=domain,
        claim=claim,
    )
    if result["path"] != "model":
        return result
    if checker is None:
        return ManualResult(path="manual", finding="review")
    first = checker(result["facts"], result["claim"], claim_first=False)
    second = checker(result["facts"], result["claim"], claim_first=True)
    if type(first) is str and type(second) is str and first in ("A", "B") and first == second:
        return ModelResult(path="model", finding=first)
    return ModelResult(path="model", finding="review")
