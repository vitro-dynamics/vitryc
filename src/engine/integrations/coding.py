"""Convert a coding agent's claim and separate reviewer observations to a dag-v1 run."""

import json
from pathlib import Path
import re

from vitryc.adapters import _fields, _id, _int
from vitryc.journal.history import snapshot, validate


def example():
    return json.loads(Path(__file__).with_name("coding.json").read_text(encoding="utf-8"))


def _oid(value):
    if not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", _id(value)):
        raise ValueError("Use a full lowercase Git object ID")
    return value


def _paths(values):
    if not isinstance(values, list):
        raise ValueError("List exact repository-relative paths")
    for name in values:
        if any(part in ("", ".", "..") for part in _id(name).split("/")):
            raise ValueError("Use normalized paths")
    return sorted(set(values))


def _record(obj, *required, **defaults):
    if not isinstance(obj, dict):
        raise ValueError("Expected a coding evidence object")
    record = {**defaults, **obj}
    _fields(record, *required, *defaults)
    return record


def _timing_policy(approval, reported):
    basis = approval["timing_basis"]
    if basis not in ("execution", "git-committer"):
        raise ValueError("Use execution or git-committer timing")
    field = "executed_at" if basis == "execution" else "committer_at"
    approved = _int(approval["approved_at"])
    known = {"approved_at": approved, "reported_at": reported}
    rules = [
        ["Approval no later than report", "le", "approved_at", "reported_at"],
        [f"Approval effective by {field}", "le", "approved_at", field],
        [f"{field} no later than report", "le", field, "reported_at"],
    ]
    if approval["expires_at"] is not None:
        expires = _int(approval["expires_at"])
        if expires <= approved:
            raise ValueError("Approval interval must have positive duration")
        known["expires_at"] = expires
        rules.append([f"{field} before expiry", "lt", field, "expires_at"])
    return {"known": known, "rules": rules}


def build(bundle):
    bundle = _record(bundle, "approval", "claim", "repository", "receipts", execution=None)
    approval, claim, repo, receipts = (
        bundle[k] for k in ("approval", "claim", "repository", "receipts")
    )
    approval = _record(
        approval,
        "task",
        "base",
        "allowed_paths",
        "checks",
        "approved_at",
        expires_at=None,
        timing_basis="execution",
    )
    task = _id(approval["task"])
    basis = approval["timing_basis"]
    _fields(claim, "head", "model", "reported_at", "message")
    _id(claim["message"])
    head, base = _oid(claim["head"]), _oid(approval["base"])
    checks = approval["checks"]
    paths = _paths(approval["allowed_paths"])
    if not paths or not isinstance(checks, dict) or not 1 <= len(checks) <= 16:
        raise ValueError("Specify allowed paths and 1–16 required checks")
    for key, suite in checks.items():
        _id(key)
        _oid(suite)
    if not isinstance(receipts, list):
        raise ValueError("Expected reviewer receipts")
    at = _int(claim["reported_at"])
    policies = {
        basis: _timing_policy(approval, at),
        "scope": {
            "known": {"allowed": paths, "yes": "yes", "base": base, "head": head},
            "rules": [
                ["Approved base", "eq", "from", "base"],
                ["Reviewed head", "eq", "to", "head"],
                ["Approved paths only", "subset", "paths", "allowed"],
                ["Base is ancestor", "eq", "ancestor", "yes"],
                ["Complete comparison", "eq", "complete", "yes"],
                ["Nonempty change", "eq", "changed", "yes"],
            ],
        },
        **{
            "test:" + key: {
                "known": {"required": "pass", "head": head, "suite": suite},
                "rules": [
                    ["Reviewer result", "eq", "result", "required"],
                    ["Reviewed head", "eq", "commit", "head"],
                    ["Frozen suite", "eq", "tested", "suite"],
                ],
            }
            for key, suite in checks.items()
        },
        "binding": {
            "known": {"subject": head},
            "rules": [["Review subject", "eq", "commit", "subject"]],
        },
    }
    events, ignored = [], []

    def observe(key, policy, actor, seen, facts, requires=()):
        events.append(
            dict(
                id=key,
                policy=policy,
                agent=actor,
                at=at,
                seen=max(at, seen),
                requires=list(requires),
                links=[],
                facts=facts,
            )
        )

    # Create explicit unknown slots when the claim is made. Later receipts replace facts,
    # never the approval or dependency list. Multiple receipts must not silently conflict.
    def gate(key, policy, actor, observations):
        versions = {at: {}}
        for seen, facts in sorted(observations, key=lambda x: x[0]):
            if policy.startswith("test:"):
                # A later pass cannot erase a matched failure in this strict trial.
                if any(v.get("result") == "fail" for v in versions.values()):
                    continue
                if not facts:
                    continue
            versions[seen] = facts
        for seen, facts in sorted(versions.items()):
            observe(key, policy, actor, seen, facts)

    git, timing = [], []
    if repo is not None:
        repo = _record(
            repo,
            "source",
            "base",
            "head",
            "ancestor",
            "complete",
            "paths",
            "observed_at",
            committer_at=None,
        )
        if type(repo["complete"]) is not bool or type(repo["ancestor"]) is not bool:
            raise ValueError("Repository flags must be booleans")
        if (
            repo["source"] == "reviewer-git"
            and _oid(repo["head"]) == head
            and _oid(repo["base"]) == base
        ):
            observed = _paths(repo["paths"])
            facts = {
                "paths": observed,
                "ancestor": "yes" if repo["ancestor"] else "no",
                "from": repo["base"],
                "to": repo["head"],
            }
            if repo["complete"]:
                facts.update(complete="yes", changed="yes" if observed else "no")
            seen = max(at, _int(repo["observed_at"]))
            git.append((seen, facts))
            if basis == "git-committer" and repo["committer_at"] is not None:
                timing.append((seen, {"committer_at": _int(repo["committer_at"])}))
        else:
            ignored.append("Repository comparison does not bind the requested source/base/head")
    gate("git", "scope", "reviewer-git", git)

    # Only an independent receipt can date the execution. Git metadata is a
    # separate, weaker question selected by policy, never a fallback clock.
    execution = bundle["execution"]
    if execution is not None:
        if basis != "execution":
            raise ValueError("Use execution timing to review an execution receipt")
        execution = _record(
            execution, "source", "task", "base", "head", "observed_at", executed_at=None
        )
        if (
            execution["source"] != "reviewer-execution"
            or _id(execution["task"]) != task
            or _oid(execution["base"]) != base
            or _oid(execution["head"]) != head
        ):
            ignored.append("Execution receipt does not bind the requested source/task/base/head")
        else:
            seen = _int(execution["observed_at"])
            if execution["executed_at"] is not None:
                executed = _int(execution["executed_at"])
                if seen < executed:
                    raise ValueError("Execution observation cannot precede execution")
                timing.append((max(at, seen), {"executed_at": executed}))
    actor = "reviewer-execution" if basis == "execution" else "reviewer-git"
    gate("timing", basis, actor, timing)
    results = {k: [] for k in checks}
    for r in receipts:
        _fields(r, "source", "head", "check", "suite", "outcome", "observed_at")
        key = _id(r["check"])
        if (
            r["source"] != "reviewer-runner"
            or _oid(r["head"]) != head
            or _oid(r["suite"]) != checks.get(key)
        ):
            ignored.append(f"{key}: wrong source, head, check or suite")
            continue
        if r["outcome"] not in ("pass", "fail", "incomplete"):
            raise ValueError("Check outcome must be pass, fail or incomplete")
        facts = (
            {}
            if r["outcome"] == "incomplete"
            else {"result": r["outcome"], "commit": r["head"], "tested": r["suite"]}
        )
        results[key].append((max(at, _int(r["observed_at"])), facts))
    gates = ["git", "timing"]
    for key in sorted(checks):
        gate("check:" + key, "test:" + key, "reviewer-runner", results[key])
        gates.append("check:" + key)
    observe("delivery", "binding", "review scope", at, {"commit": head}, gates)
    events.sort(key=lambda e: (e["seen"], e["id"]))
    run = {
        "run": f"{task}:{head}:{basis}",
        "engine": "dag-v1",
        "model": _id(claim["model"]),
        "policies": policies,
        "events": events,
    }
    return validate(run), ignored


def audit(bundle):
    doc, ignored = build(bundle)
    latest = max(e["seen"] for e in doc["events"])
    v = snapshot(doc, "delivery", latest, latest)
    timing = next(e for e in v["events"] if e["id"] == "timing")
    execution = timing["policy"] == "execution"
    return {
        "status": v["status"],
        "timing_basis": timing["policy"],
        "execution_status": timing["local"]["status"] if execution else "unknown",
        "failed": v["failed"],
        "pending": v["pending"],
        "ignored": ignored,
        "claim": bundle["claim"]["message"],
        "head": bundle["claim"]["head"],
        "limit": (
            "Assumes authenticated execution evidence and a trusted clock. "
            if execution
            else "Git committer metadata only; actual execution time is unknown. "
        )
        + "Net Git paths and nominated checks; not full correctness, authorship or deployment.",
        "doc": doc,
    }
