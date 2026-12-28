"""DevTools execution seeding and interactive Fork & Replay handler for Studio."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from vitryc.execution import (
    ExecutionStore,
    RunRecord,
    SpanRecord,
    compare_runs,
    fork_run,
    tool,
    trace,
)


def seed_devtools_runs(store: ExecutionStore) -> tuple[str, str]:
    """Seed one realistic Refund Investigation run and one Forked Experiment if empty."""
    existing = store.list_runs(limit=1)
    if existing:
        runs = store.list_runs(limit=10)
        return runs[-1]["id"], runs[0]["id"]

    @tool(kind="tool", effect="read")
    def db_lookup(order_id: str) -> dict[str, Any]:
        return {
            "order_id": order_id,
            "customer": "acct_8942",
            "paid_cents": 4200,
            "processor_state": "confirmed",
        }

    @tool(kind="retrieval", effect="read")
    def retrieve_policy(topic: str) -> dict[str, Any]:
        return {
            "source": "refund-policy-v2.md",
            "excerpt": "Reject automated refunds above 2000 cents unless processor settlement is verified.",
        }

    @tool(kind="model", effect="read")
    def model_decide(context: dict[str, Any], model: str = "claude-sonnet-4-6") -> dict[str, Any]:
        excerpt = str(context.get("excerpt", ""))
        allow = "5000" in excerpt or "approved_override" in excerpt
        return {
            "decision": "approved" if allow else "rejected",
            "rationale": (
                "Refund ($42.00) is within updated $50.00 threshold with confirmed settlement."
                if allow
                else "Refund ($42.00) exceeds legacy $20.00 ceiling in retrieved policy."
            ),
            "usage": {"input_tokens": 3810 if allow else 4280, "output_tokens": 42},
        }

    @tool(kind="tool", effect="write")
    def issue_refund(order_id: str, amount_cents: int) -> dict[str, Any]:
        return {"refund_id": "rf_demo_001", "order_id": order_id, "amount_cents": amount_cents}

    def run_agent() -> dict[str, Any]:
        order = db_lookup("S17")
        doc = retrieve_policy("refunds")
        reply = model_decide(context={**order, **doc}, model="claude-sonnet-4-6")
        if reply["decision"] == "approved":
            issue_refund("S17", order["paid_cents"])
        return reply

    with trace("refund-investigation-agent", store=store) as orig:
        reply = run_agent()
        orig.set_decision(reply["decision"])
        orig.attach_evidence(
            "violation",
            {
                "claim": "Refund rejected due to stale $20 limit",
                "policy_rule": "payment-review-v1 (ceiling: 5000 cents)",
            },
        )

    forked = fork_run(
        store,
        orig.run.id,
        from_span="retrieve_policy",
        agent_fn=run_agent,
        overrides={
            "retrieve_policy": {
                "output": {
                    "source": "refund-policy-v3.md",
                    "excerpt": "Approve automated refunds up to 5000 cents when processor state is confirmed.",
                }
            },
            "issue_refund": {
                "output": {"refund_id": "mock_rf_dryrun", "order_id": "S17", "amount_cents": 4200}
            },
        },
    )
    forked.decision = "approved"
    forked.evidence_status = "clear"
    forked.evidence = {
        "claim": "Refund approved under updated $50.00 policy",
        "policy_rule": "payment-review-v1 (ceiling: 5000 cents)",
        "side_effect_guard": "issue_refund mocked safely during fork",
    }
    store.save_run(forked)
    return orig.run.id, forked.id


def fork_stored_run(
    store: ExecutionStore,
    run_id: str,
    body: dict[str, Any],
) -> dict[str, Any]:
    """Create a deterministic offline branch from any stored run in Studio."""
    source = store.get_run(run_id)
    if source is None:
        raise KeyError(f"Run not found: {run_id}")
    from_span = body.get("from_span")
    if isinstance(from_span, int):
        fork_seq = from_span
    elif isinstance(from_span, str):
        matches = [s.seq for s in source.spans if s.id == from_span or s.name == from_span]
        if not matches:
            raise ValueError(f"Unknown span: {from_span}")
        fork_seq = matches[0]
    else:
        raise ValueError("from_span must be a span id, name, or sequence index")

    overrides = body.get("overrides")
    if not isinstance(overrides, dict):
        raise ValueError("overrides must be a JSON object")
    allow_side_effects = bool(body.get("allow_side_effects", False))

    now = datetime.now(timezone.utc).isoformat()
    fork_id = uuid4().hex
    new_spans: list[SpanRecord] = []
    blocked = False

    for span in source.spans:
        if span.seq < fork_seq:
            new_spans.append(
                SpanRecord(
                    id=uuid4().hex,
                    run_id=fork_id,
                    seq=span.seq,
                    parent_id=span.parent_id,
                    name=span.name,
                    kind=span.kind,
                    effect=span.effect,
                    status="replayed",
                    model=span.model,
                    input=span.input,
                    output=span.output,
                    context=span.context,
                    input_tokens=span.input_tokens,
                    output_tokens=span.output_tokens,
                    latency_ms=0.0,
                    replayed_from_span_id=span.id,
                    overridden=False,
                    created_at=now,
                )
            )
            continue

        override = overrides.get(span.name) or (overrides if span.seq == fork_seq else None)
        has_override = isinstance(override, dict) and bool(override)
        if span.effect in ("write", "external") and not allow_side_effects and not (
            has_override and "output" in override
        ):
            blocked = True
            new_spans.append(
                SpanRecord(
                    id=uuid4().hex,
                    run_id=fork_id,
                    seq=span.seq,
                    parent_id=span.parent_id,
                    name=span.name,
                    kind=span.kind,
                    effect=span.effect,
                    status="blocked",
                    model=span.model,
                    input=span.input,
                    output=None,
                    context=span.context,
                    error=f"Blocked live {span.effect} tool '{span.name}' during forked replay",
                    overridden=has_override,
                    created_at=now,
                )
            )
            break

        new_spans.append(
            SpanRecord(
                id=uuid4().hex,
                run_id=fork_id,
                seq=span.seq,
                parent_id=span.parent_id,
                name=span.name,
                kind=span.kind,
                effect=span.effect,
                status="ok",
                model=override.get("model", span.model) if has_override else span.model,
                input=override.get("input", span.input) if has_override else span.input,
                output=override.get("output", span.output) if has_override else span.output,
                context=override.get("context", span.context) if has_override else span.context,
                input_tokens=int(override.get("input_tokens", span.input_tokens))
                if has_override
                else span.input_tokens,
                output_tokens=int(override.get("output_tokens", span.output_tokens))
                if has_override
                else span.output_tokens,
                latency_ms=span.latency_ms,
                overridden=has_override,
                created_at=now,
            )
        )

    forked = RunRecord(
        id=fork_id,
        name=body.get("name") or f"{source.name} (fork)",
        status="blocked" if blocked else "ok",
        parent_run_id=source.id,
        forked_from_span_id=source.spans[fork_seq].id if fork_seq < len(source.spans) else None,
        overrides=overrides,
        evidence_status=body.get("evidence_status", source.evidence_status),
        evidence=body.get("evidence", source.evidence),
        metadata={**source.metadata, "forked_via": "studio"},
        started_at=now,
        finished_at=now,
        latency_ms=sum(s.latency_ms for s in new_spans),
        input_tokens=sum(s.input_tokens for s in new_spans),
        output_tokens=sum(s.output_tokens for s in new_spans),
        decision=body.get("decision", source.decision),
        spans=new_spans,
    )
    store.save_run(forked)
    return {"run": forked.to_dict(), "comparison": compare_runs(source, forked)}
