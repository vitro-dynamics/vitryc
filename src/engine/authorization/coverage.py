"""Signed, closed per-issuer prefixes for a single externally scoped decision."""

from copy import deepcopy
from pathlib import Path
import re
import time

from vitryc.adapters import _fields, _id, _int, document
from vitryc.authorization.attest import check_signature
from vitryc.journal import archive
from vitryc.rules import contracts, gate

FORMAT = "vitryc-source-v1"
LIMIT = 1_048_576


def _prefix(run, model, agent, signer, rows):
    return gate._digest([FORMAT, run, model, agent, signer, rows])


def _events(rows, agent, scope):
    events = []
    for seq, row in enumerate(rows, 1):
        _fields(row, "sequence", "event")
        event = row["event"]
        if (
            not isinstance(event, dict)
            or _int(row["sequence"]) != seq
            or event.get("agent") != agent
        ):
            raise ValueError("Unordered or misattributed source record")
        if _int(event.get("seen")) > scope["known"] or _int(event.get("at")) > scope["at"]:
            raise ValueError("Source record outside requested cut")
        events.append(event)

    return events


def _source(raw, signature, signers, agent, expected, scope, now, max_age):
    _fields(expected, "signer", "last", "previous")
    signer = _id(expected["signer"])
    last = _int(expected["last"])
    if last > 256 or not re.fullmatch("[A-Za-z0-9_.@+-]{1,120}", signer):
        raise ValueError("Invalid source identity or count")
    check_signature(raw, Path(signature), signers, signer, FORMAT)
    obj = document(raw.decode("utf-8"))
    _fields(obj, "format", "scope", "agent", "signer", "closed", "issued", "last", "records")
    if (
        obj["format"] != FORMAT
        or obj["agent"] != agent
        or obj["signer"] != signer
        or obj["closed"] is not True
        or _int(obj["last"]) != last
        or gate._digest(obj["scope"]) != gate._digest(scope)
    ):
        raise ValueError("Source closure or decision scope mismatch")
    issued = _int(obj["issued"])
    if not 0 <= now - issued <= max_age:
        raise ValueError("Expired or future source closure")
    rows = obj["records"]
    if not isinstance(rows, list) or len(rows) != last:
        raise ValueError("Incomplete source sequence")
    events = _events(rows, agent, scope)

    def pin(n):
        return _prefix(scope["run"], scope["model"], agent, signer, rows[:n])

    prior = expected["previous"]
    if prior is not None:
        _fields(prior, "last", "pin")
        n = _int(prior["last"])
        if n > last or pin(n) != prior["pin"]:
            raise ValueError("Source rollback or changed prior prefix")
    return events, dict(last=last, pin=pin(last)), issued


def _scope(request):
    _fields(request, "scope", "issuers")
    scope = request["scope"]
    _fields(scope, "contract", "pin", "run", "model", "at", "known", "challenge")
    for key in ("contract", "run", "model"):
        _id(scope[key])
    for key in ("at", "known"):
        _int(scope[key])
    if not re.fullmatch("[0-9a-f]{64}", _id(scope["challenge"])):
        raise ValueError("Require a fresh 32-byte challenge in hex")
    if gate.contract_pin(scope["contract"]) != scope["pin"]:
        raise ValueError("Unexpected contract pin")
    return scope


def decide(*, request, sources, allowed_signers, max_age, now=None):
    """Only the operator supplies request, signers, freshness policy and trusted time.

    sources maps each approved agent to (signed payload bytes, detached signature path).
    No implicit challenge tracking or persistence. Never accept a request from the agent.
    """
    archive.require_current()
    request = deepcopy(request)
    sources = deepcopy(sources)
    scope = _scope(request)
    wall_clock = now is None
    now = int(time.time()) if wall_clock else _int(now)
    _int(max_age)
    rules = contracts.get(scope["contract"])["requirements"]
    agents = {row["agent"] for row in rules.values()}
    if len(agents) > 16:
        raise ValueError("Maximum 16 signed sources")
    issuers = request["issuers"]
    _fields(issuers, *agents)
    _fields(sources, *agents)
    events = []
    heads = {}
    issued = {}
    identities = set()
    total = 0
    for agent in sorted(agents):
        pair = sources[agent]
        if not isinstance(pair, (tuple, list)) or len(pair) != 2 or type(pair[0]) is not bytes:
            raise ValueError("Expected source bytes and detached signature path")
        raw, signature = pair
        total += len(raw)
        if total > LIMIT:
            raise ValueError("Signed records exceed 1 MiB")
        batch, heads[agent], issued[agent] = _source(
            raw, signature, Path(allowed_signers), agent, issuers[agent], scope, now, max_age
        )
        signer = issuers[agent]["signer"]
        if signer in identities:
            raise ValueError("Use a distinct source principal per agent")
        identities.add(signer)
        for event in batch:
            if _id(event.get("id")) not in rules or rules[event["id"]]["agent"] != agent:
                raise ValueError("Agent cannot supply this event")
        events.extend(batch)
    if wall_clock:
        now = int(time.time())
        if any(not 0 <= now - t <= max_age for t in issued.values()):
            raise ValueError("Source expired during verification")
    receipt = gate.decide(
        dict(run=scope["run"], model=scope["model"], events=events),
        **{k: scope[k] for k in ("run", "contract", "pin", "at", "known")},
    )
    return dict(
        format="vitryc-signed-gate-v1",
        request_pin=gate._digest(request),
        checked_at=now,
        issued=issued,
        heads=heads,
        decision=receipt,
        status=receipt["status"],
        passed=receipt["passed"],
    )
