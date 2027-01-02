"""Simple 4-verb demo: guard tools, record a run, replay what-ifs, and check for hidden flaws.

Works without live API keys using stubbed Google Gemini and xAI Grok clients
so you can run it locally right away:

    python -B -m examples.unified_audit_frontier
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import vitryc


class _StubGeminiClient:
    """Drop-in shape matching ``google.genai.Client`` for offline runs."""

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

    # Wrap your LLM clients in place (native SDK return objects stay intact)
    gemini = vitryc.instrument(_StubGeminiClient(), provider="gemini", model="gemini-2.5-pro")
    grok = vitryc.instrument(_StubGrokClient(), provider="grok", model="grok-4")

    # 1. Wrap the functions your agent calls with plain-dict rules (no factories needed)
    rules = {"amount_cents": {"max": 50_000}, "kyc_status": "verified"}

    def fetch_wire(wire_id: str) -> dict[str, Any]:
        return {"wire_id": wire_id, "amount_cents": 25_000, "kyc_status": "verified", "locale": "en-US"}

    def send_wire(payload: dict[str, Any]) -> dict[str, Any]:
        live_wires.append(payload)
        return {"sent": True, "wire_id": payload["wire_id"]}

    tools = vitryc.guard(
        {"fetch_wire": fetch_wire, "send_wire": send_wire},
        read=["fetch_*"],
        write=["send_*"],
        rules=rules,
        on_fail="block",
    )

    def agent() -> str:
        wire = tools["fetch_wire"]("W-42")
        if not wire or "amount_cents" not in wire or "kyc_status" not in wire:
            return "hold"
        g = gemini.models.generate_content(contents=json.dumps(wire, sort_keys=True))
        x = grok.chat.completions.create(
            messages=[{"role": "user", "content": f"confirm {wire['kyc_status']} {g['text']}"}]
        )
        decision = x["choices"][0]["message"]["content"]
        if decision == "approve":
            try:
                tools["send_wire"](wire)
            except vitryc.SideEffectBlocked:
                return "approve:write_locked"
        return decision

    # 2. Record one run (no ExecutionStore boilerplate required)
    with vitryc.record("frontier-wire-review") as run:
        run.result = agent()

    assert len(live_wires) == 1
    writes_before_check = len(live_wires)

    # 3. Ask "what if KYC had been pending?" at 0 live writes
    what_if = vitryc.replay(
        run,
        agent,
        from_step="fetch_wire",
        change={"fetch_wire": {"wire_id": "W-42", "amount_cents": 25_000, "kyc_status": "pending", "locale": "en-US"}},
    )
    assert what_if.decision == "hold"

    # 4. Run plain-English check (under the hood: Stage 1->2 attribution, Walsh/Banzhaf pairs, ToolRobustBench)
    report = vitryc.check(
        run,
        agent,
        rules=rules,
        check_pairs=True,
        fault_test=True,
    )
    assert len(live_wires) == writes_before_check, "Check and replay must execute 0 live writes"
    return {
        "providers": [s.model for s in run.run.spans if s.kind == "model"],
        "what_if_pending_kyc": what_if.decision,
        "summary": report["summary"],
        "audit_live_writes": len(live_wires) - writes_before_check,
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
