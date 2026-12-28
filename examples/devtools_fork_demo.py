"""End-to-end Vitryc Agent DevTools demo: Capture → Fork & Replay → Guardrail → Diff.

Run:
    .venv/bin/python -m examples.devtools_fork_demo
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import vitryc
from vitryc.integrations.providers import instrument_openai


class _DemoModelClient:
    """Offline drop-in OpenAI-compatible stub so the demo runs without API keys."""

    def __init__(self) -> None:
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, *, model: str, messages: list[dict], **kwargs):
        self.calls += 1
        joined = " ".join(str(m.get("content", "")) for m in messages)
        allow = "5000" in joined
        return {
            "id": f"chatcmpl-demo-{self.calls}",
            "model": model,
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "approved" if allow else "rejected",
                    }
                }
            ],
            "usage": {
                "prompt_tokens": 3810 if allow else 4280,
                "completion_tokens": 36,
            },
        }


def run_demo(db_path: str | Path = ".vitryc/traces.sqlite3") -> dict:
    store = vitryc.start(db_path)
    llm = instrument_openai(_DemoModelClient())
    db_hits = 0
    refund_writes = 0

    @vitryc.tool(kind="tool", effect="read")
    def db_lookup(order_id: str) -> dict:
        nonlocal db_hits
        db_hits += 1
        return {"order_id": order_id, "paid_cents": 4200, "processor_state": "confirmed"}

    @vitryc.tool(kind="retrieval", effect="read")
    def retrieve_policy(topic: str) -> dict:
        return {"excerpt": "Reject automated refunds above 2000 cents."}

    @vitryc.tool(kind="tool", effect="write")
    def issue_refund(order_id: str, amount_cents: int) -> dict:
        nonlocal refund_writes
        refund_writes += 1
        return {"refund_id": "rf_live_1", "order_id": order_id, "amount_cents": amount_cents}

    def agent() -> str:
        order = db_lookup("S17")
        doc = retrieve_policy("refunds")
        resp = llm.chat.completions.create(
            model="gpt-4.1-mini",
            messages=[
                {"role": "system", "content": doc["excerpt"]},
                {"role": "user", "content": f"Evaluate refund for order {order['order_id']} ({order['paid_cents']}c)"},
            ],
        )
        decision = resp["choices"][0]["message"]["content"]
        session = vitryc.current_session()
        if session is not None:
            session.attach_evidence(
                "clear" if decision == "approved" else "violation",
                {"policy": "payment-review-v1", "decision": decision},
            )
        if decision == "approved":
            issue_refund("S17", order["paid_cents"])
        return decision

    with vitryc.trace("refund-agent-demo", store=store) as orig:
        orig.set_decision(agent())

    # Fork from retrieve_policy:
    # - db_lookup is replayed from cassette (db_hits stays 1)
    # - retrieve_policy output is overridden with the updated $50 policy
    # - issue_refund (effect="write") is blocked by default so no real money moves!
    fork_blocked = vitryc.fork_run(
        store,
        orig.run.id,
        from_span="retrieve_policy",
        agent_fn=agent,
        overrides={
            "retrieve_policy": {
                "output": {"excerpt": "Approve automated refunds up to 5000 cents when confirmed."}
            }
        },
    )

    # Fork again with a safe mock override for issue_refund to verify the complete flow
    fork_verified = vitryc.fork_run(
        store,
        orig.run.id,
        from_span="retrieve_policy",
        agent_fn=agent,
        overrides={
            "retrieve_policy": {
                "output": {"excerpt": "Approve automated refunds up to 5000 cents when confirmed."}
            },
            "issue_refund": {
                "output": {"refund_id": "rf_mock_dryrun", "order_id": "S17", "amount_cents": 4200}
            },
        },
    )

    diff = vitryc.compare_runs(orig.run, fork_verified)
    return {
        "db_hits": db_hits,
        "refund_writes": refund_writes,
        "original_decision": orig.run.decision,
        "blocked_fork_status": fork_blocked.status,
        "verified_fork_decision": fork_verified.decision,
        "comparison": diff["summary"],
        "replayed_steps": diff["replayed_steps"],
        "diverged_steps": diff["diverged_steps"],
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
