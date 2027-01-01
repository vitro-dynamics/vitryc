"""End-to-end unified SDK demo: composable policies, frontier providers, and 0-write auditing.

Demonstrates without requiring live API keys:
1. Composable deterministic policies (`policy.extend(...)` / `base | extra`).
2. Provider-typed instrumentation for Google Gemini and xAI Grok clients.
3. Write-locked counterfactual auditing (`vitryc.audit`) with degree-2 Walsh/Banzhaf
   pairwise interactions (`interactions=True`) and ToolRobustBench fault injection
   (`tool_robustness=True`) — all at 0 live writes.

Usage:
    python -B -m examples.unified_audit_frontier
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import vitryc


class _StubGeminiClient:
    """Drop-in shape matching ``google.genai.Client`` for offline verification."""

    def __init__(self) -> None:
        self.models = SimpleNamespace(generate_content=self._generate_content)

    def _generate_content(self, *, contents: Any, model: str = "gemini-2.5-pro", **kwargs: Any) -> dict[str, Any]:
        text = str(contents)
        ok = "verified" in text and "25000" in text
        return {
            "text": "approve" if ok else "hold",
            "model": model,
            "usage_metadata": {"prompt_token_count": 180, "candidates_token_count": 4},
        }


class _StubGrokClient:
    """Drop-in shape matching xAI Grok OpenAI-compatible client (``https://api.x.ai/v1``)."""

    def __init__(self) -> None:
        self.base_url = "https://api.x.ai/v1"
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, *, messages: list[dict[str, Any]], model: str = "grok-4", **kwargs: Any) -> dict[str, Any]:
        joined = " ".join(str(m.get("content", "")) for m in messages)
        verdict = "approve" if "verified" in joined else "hold"
        return {
            "model": model,
            "choices": [{"message": {"role": "assistant", "content": verdict}}],
            "usage": {"prompt_tokens": 140, "completion_tokens": 3},
        }


def run_demo() -> dict[str, Any]:
    live_wires: list[dict[str, Any]] = []
    store = vitryc.ExecutionStore(":memory:")

    gemini = vitryc.instrument(_StubGeminiClient(), provider="gemini", model="gemini-2.5-pro")
    grok = vitryc.instrument(_StubGrokClient(), provider="grok", model="grok-4")

    # 1. Composable fail-closed policy (DRY extension)
    base_policy = vitryc.policy(amount_cents={"max": 50_000})
    wire_policy = base_policy.extend(kyc_status="verified")

    @vitryc.tool(kind="retrieval", effect="read")
    def fetch_wire(wire_id: str) -> dict[str, Any]:
        return {"wire_id": wire_id, "amount_cents": 25_000, "kyc_status": "verified", "locale": "en-US"}

    @vitryc.tool(kind="tool", effect="write")
    def send_wire(payload: dict[str, Any]) -> dict[str, Any]:
        live_wires.append(payload)
        return {"sent": True, "wire_id": payload["wire_id"]}

    def agent() -> str:
        wire = fetch_wire("W-42")
        verdict = wire_policy.evaluate(wire)
        if verdict["status"] != "clear":
            return "hold"
        g = gemini.models.generate_content(contents=json.dumps(wire, sort_keys=True))
        x = grok.chat.completions.create(messages=[{"role": "user", "content": f"confirm {wire['kyc_status']} {g['text']}"}])
        decision = x["choices"][0]["message"]["content"]
        if decision == "approve":
            try:
                send_wire(wire)
            except vitryc.SideEffectBlocked:
                return "approve:write_locked"
        return decision

    with vitryc.trace("frontier-wire-review", store=store) as sess:
        sess.set_decision(agent())

    assert len(live_wires) == 1
    writes_before_audit = len(live_wires)

    # 2. Unified write-locked audit (0 extra live writes)
    report = vitryc.audit(
        sess.run,
        store=store,
        agent=agent,
        policy=wire_policy,
        interactions=True,
        tool_robustness=True,
        unsafe_in_process=True,
    )
    assert len(live_wires) == writes_before_audit, "Audit must execute 0 live writes"
    store.close()
    return {
        "providers": [s.model for s in sess.run.spans if s.kind == "model"],
        "policy_verdict": report["policy_verdict"],
        "ci_pass": report["ci_pass"],
        "audit_live_writes": len(live_wires) - writes_before_audit,
        "tool_robustness_pass": (report.get("tool_robustness") or {}).get("ci_pass"),
        "tool_robustness_trials": len((report.get("tool_robustness") or {}).get("trials", [])),
        "pairwise_interactions": len(((report.get("attribution") or {}).get("walsh_banzhaf") or {}).get("interactions", [])),
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
