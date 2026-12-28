"""Append runtime commitments to the active project as ordinary history graphs."""

from vitryc.journal import archive, history
from vitryc.observation import runtime
from vitryc.adapters import _id, _int


def _policy(*fields, tool=False):
    known = {"absent": "not-recorded"}
    rules = [[f"Recorded {key}", "ne", key, "absent"] for key in ("checkpoint", *fields)]
    if tool:
        known["success"] = "ok"
        rules.append(["Tool reported success", "eq", "status", "success"])
    return dict(known=known, rules=rules)


def _row(key, agent, policy, at, seen, checkpoint, **facts):
    return dict(
        id=key,
        agent=agent,
        policy=policy,
        at=at,
        seen=seen,
        requires=[],
        links=[],
        facts=dict(checkpoint=checkpoint, **facts),
    )


def _graph(trace):
    # Each prefix carries its own checkpoint. Nothing in the header changes on append.
    head = runtime._seed(trace["run"])
    rows = [_row("start", "runtime", "start", 0, 0, head)]
    calls = {}
    for step, event in enumerate(trace["events"], 1):
        head = runtime._link(head, event)
        kind, digest = event["kind"], event["digest"]
        if kind in ("call", "result"):
            key = "call:" + event["id"]
            if kind == "call":
                calls[key] = step, digest
            # A result revises only facts and visibility, never the original call time.
            at, args = calls[key]
            row = _row(key, event["tool"], "tool", at, step, head, args_sha256=args)
            if kind == "result":
                row["facts"].update(result_sha256=digest, status="ok" if event["ok"] else "error")
        else:
            key = f"neural:{step}" if kind == "neural" else "response"
            row = _row(key, kind, "commitment", step, step, head, digest=digest)
        rows.append(row)
    return dict(
        run=trace["run"],
        engine="dag-v1",
        model=runtime.FORMAT,
        policies={
            "start": _policy(),
            "tool": _policy("args_sha256", "result_sha256", tool=True),
            "commitment": _policy("digest"),
        },
        events=rows,
    )


def project(trace):
    """Return a detached graph of reported technical outcomes, not external effects."""
    runtime.replay(trace)
    return history.validate(_graph(trace))


def save(trace, *, expected_version):
    """Compare and append the full export, using version zero for a new run."""
    _int(expected_version)
    return archive.save(project(trace), expected_version=expected_version)


def _event(row):
    facts = row["facts"]
    if row["policy"] != "tool":
        return dict(kind=row["agent"], digest=facts["digest"])
    call = dict(id=row["id"].removeprefix("call:"), tool=row["agent"])
    if "status" in facts:
        ok = facts["status"] == "ok"
        return dict(kind="result", **call, digest=facts["result_sha256"], ok=ok)
    return dict(kind="call", **call, digest=facts["args_sha256"])


def load(run, version, *, checkpoint=None):
    """Recover an exact export and optionally check an independently retained pin."""
    if not 1 <= _int(version) <= 2**63 - 1:
        raise ValueError("Expected a positive journal version in SQLite range")
    doc = archive.load(_id(run), version)
    return recover(doc, checkpoint=checkpoint)


def recover(doc, *, checkpoint=None):
    """Validate runtime-specific invariants after generic graph validation."""
    run = doc["run"]
    rows = doc["events"]
    if doc["engine"] != "dag-v1" or doc["model"] != runtime.FORMAT:
        raise ValueError("Expected a runtime journal graph")
    try:
        trace = dict(
            format=runtime.FORMAT,
            run=run,
            events=[_event(row) for row in rows[1:]],
            checkpoint=rows[-1]["facts"]["checkpoint"],
        )
    except KeyError as exc:
        raise ValueError("Missing runtime journal fact") from exc
    runtime.replay(trace, checkpoint=checkpoint)
    # Replay alone cannot detect changes to clocks, policies, edges or earlier checkpoints.
    if _graph(trace) != doc:
        raise ValueError("Inconsistent runtime journal projection")
    return trace
