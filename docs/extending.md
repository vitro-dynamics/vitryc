# Writing Policies, Guarding Writes & Connecting Log Sinks

> Need the full technical reference (exact trust precedence, data types, field naming rules, and operator table)? See **[docs/policies.md](policies.md)**.

Vitryc separates **what an agent is allowed to do** from **how the agent thinks**. Policies are plain declarative rules (never executable code and never prompt text) evaluated in 3-valued fail-closed mode:

- **`clear`** — every rule passed on real, present facts.
- **`violation`** — at least one rule failed.
- **`unknown`** — at least one required fact was missing (Vitryc **never** guesses pass).

---

## 1. Progressive Policy Authoring (Simple Default → Power-Dev Overrides)

All levels compile into the exact same verified 3-valued policy kernel (`contract-v1`). Use integer units for numbers (cents, basis points, counts) and nonblank strings for identifiers.

### Level 1 — 1-Line Shorthand Dict or Starter Presets (90% of teams)

You don’t even need to import `Rule` or `Policy`. Pass a plain dict straight to `vitryc.wrap(...)`:

```python
import vitryc

agent = vitryc.wrap(
    agent,
    read=["get_*", "fetch_*"],
    write=["send_wire"],
    policy={
        "amount_cents": {"max": 500_000},        # <= $5,000
        "kyc_status": "verified",                # bare value = must equal
        "currency": ["USD", "EUR"],              # bare list  = allowlist
        "daily_wires": {"total_max": 1_000_000}, # cumulative sum cap
    },
)
```

Or start from a built-in domain preset and override just what differs:

```python
wire_policy = vitryc.policies.payments(max_amount_cents=1_000_000, currencies=["USD", "EUR", "GBP"])
deploy_policy = vitryc.policies.deploy(max_error_rate_bps=15)
iac_policy = vitryc.policies.iac(max_resources_changed=20, allow_destructive=False)
refund_policy = vitryc.policies.refund(max_daily_cents=100_000)
```

### Level 2 — Layer Overrides (`.override()` / `.drop()`) & Explicit `Rule.*`

Override one threshold for VIPs, staging, or a specific org without copy-pasting the base policy:

```python
vip_wire = wire_policy.override(amount_cents={"max": 2_500_000}, dual_approval="yes")
staging_deploy = deploy_policy.override(error_rate_bps={"max": 50}).drop("telemetry_scope")
```

Same API in TypeScript (`@vitryc/sdk`):

```ts
import { policies, policy, wrap } from "@vitryc/sdk";

const base = policy({ amount_cents: { max: 500_000 }, kyc_status: "verified", currency: ["USD", "EUR"] });
const vip = base.override({ amount_cents: { max: 2_500_000 }, dual_approval: "yes" });
const deployGuard = policies.deploy({ maxErrorRateBps: 15 });

const tools = wrap(rawVercelTools, {
  read: ["get_*"],
  write: ["send_wire", "promote_*"],
  policy: { send_wire: vip, "promote_*": deployGuard },
  enforce: { send_wire: "block", "promote_*": "alert" }, // per-tool override!
});
```

### Level 3 — Power-Dev Granularity (Custom Descriptions, Field-to-Field Rules, JSON Config, `facts=`)

Use explicit `Policy(Rule.*)` when you want custom human descriptions for 2 a.m. alerts, dynamic field-to-field comparisons (`le_field`, `eq_field`), custom `facts=lambda ...` extractors, or Git/DB-stored JSON via `Policy.from_dict(...)`:

```python
from vitryc import Policy, Rule

refund_policy = Policy(
    Rule.le("Refund within customer charge", "refund_cents", "charged_cents"),
    Rule.total_max("daily_refunds", 100_000, description="Daily refunds under $1,000"),
)

from_json = Policy.from_dict({
    "description": "Wire release guard",
    "rules": [
        ["Within $5k limit", "le", "amount_cents", "daily_limit"],
        ["Account verified", "eq", "kyc_status", "required_kyc"],
    ],
    "known": {"daily_limit": 500_000, "required_kyc": "verified"},
})
```

All 7 closed operators: `eq`, `ne`, `le`, `lt`, `sum_le`, `in`, `subset`.

---

## 2. Evaluate Directly or Attach to Any Agent in 1 Line

`Policy.evaluate(...)` automatically ignores extra unreferenced fields (such as raw PII from a tool response) unless you pass `strict=True`:

```python
wire_policy.evaluate({"amount_cents": 250_000, "kyc_status": "verified", "currency": "USD", "ssn": "ignored"})["status"]
# -> "clear"

wire_policy.evaluate({"amount_cents": 750_000, "kyc_status": "verified", "currency": "USD"})["status"]
# -> "violation"

wire_policy.evaluate({"amount_cents": 250_000})["status"]
# -> "unknown" (missing kyc_status & currency -> fail-closed!)
```

Attach the policy straight to your agent or tool list in **one line** with `vitryc.wrap(...)`:

```python
import vitryc

agent = vitryc.wrap(
    agent,
    read=["get_*", "fetch_*"],        # safe to reuse during forks
    write=["send_wire", "refund_*"],  # blocked in forks; policy-gated live
    policy=wire_policy,               # or {"send_wire": wire_policy, "refund_*": refund_policy}
    enforce="block",                  # "block" stops bad live writes; "alert" shadow-monitors only
    sinks=[
        vitryc.DatadogLogSink(api_key, only_alerts=True),
        vitryc.OtlpLogSink("https://otel.internal/v1/logs"),
    ],
)
```

How `vitryc.wrap` gathers facts and enforces policies before a write tool runs:
1. Merges facts in **strict trust order**: untrusted LLM write args `<` authoritative upstream `read` outputs `<` server-side `context=` (so a prompt-injected model cannot spoof facts already established by a read tool or your backend).
2. Strips every field not referenced by the policy before evaluation (zero PII leakage).
3. Enforces one of three modes (`enforce=`):
   - **`"block"`** (default): stops the live write (`0 live writes`), fires a sink alert, and raises `PolicyViolationError`.
   - **`"deny"`**: stops the live write (`0 live writes`), fires a sink alert, and returns a structured refusal dict (`{"blocked": True, "status": ..., "failed": [...], "reason": "..."}`) so multi-step LLM agent loops recover gracefully instead of crashing. Pass `on_deny=callback` to route denials into a Slack/HITL approval queue.
   - **`"alert"`**: records the violation and fires the alert without halting (ideal for Week 1 shadow rollouts).
4. Wire app-wide defaults once at startup with `vitryc.configure(store=..., sinks=[...], enforce="deny", context=...)` (or `createVitryc(...)` in TypeScript). Need custom field mapping? Pass `facts=lambda *a, **kw: {...}`.

---

## 3. Multi-Step Contracts (`vitryc.Contract`)

When an action requires multiple prior steps in order (e.g., Sanctions Screen → Treasury Limit → Wire Release), chain policies into a validated DAG:

```python
from vitryc import Contract, Policy, Rule

limit = Policy(Rule.total_max("wires", 500_000, description="Within daily wire limit"))
gate = Policy(Rule.must_equal("approved", "yes", description="Dual approval granted"))

wire_contract = (
    Contract("treasury-wire-v1", description="Approve wire within daily limit.")
    .policy("limit", limit)
    .policy("gate", gate)
    .step("screen", agent="Sanctions", policy="gate")
    .step("limit", agent="Treasury", policy="limit", requires=["screen"])
    .step("release", agent="WireOps", policy="gate", requires=["limit"])
    .target("release")
    .build()  # Validates operators, DAG reachability, and cycles immediately
)
```

---

## 4. Non-Blocking Log Sinks & External Trace Import

Vitryc is **not** a log warehouse. Keep Datadog, OpenTelemetry, or Langfuse for firehose storage; let Vitryc send alerts into them and pull a failing trace into Studio only when you need to fork and fix it.

- **Non-blocking by default:** `DatadogLogSink`, `OtlpLogSink`, `LangfuseSink`, and `HttpLogSink` enqueue onto a bounded background thread (`fail_open=True`) so a slow or down collector never stalls your live agent. Call `.flush()` before process exit or pass `fail_open=False` for strict synchronous delivery.
- **Pull a failing external trace into Studio:**

```python
from vitryc import ExecutionStore, import_trace_to_store

store = ExecutionStore(".vitryc/traces.sqlite3")
run = import_trace_to_store(store, otlp_or_langfuse_export, name="prod-incident-42")
```

---

## 5. Intervention Targets (Frontier vs. Open Weights)

Vitryc is explicit about what can be overridden on closed frontier APIs versus open-weight models:

| Target | Works On | Python Builder | What It Changes |
| :--- | :--- | :--- | :--- |
| **`tool`** | Frontier + Open Weights | `Intervention.tool("step", output=...)` | Replace a tool or retrieval output while reusing earlier steps |
| **`prompt`** | Frontier + Open Weights | `Intervention.prompt("step", system=..., context=...)` | Change system prompt or context on a frozen prefix |
| **`model`** | Frontier + Open Weights | `Intervention.model("step", provider="claude", model="claude-sonnet-4-6")` | Swap model/provider on the same trace |
| **`token`** | Frontier + Open Weights | `Intervention.token("step", max_tokens=256, temperature=0.0)` | Test sampling & token-budget settings |
| **`logit`** | **Open Weights only** | `Intervention.logit("step", token_id=412, delta=+2.4)` | Steer next-token logits during forward pass |
| **`activation`** | **Open Weights only** | `Intervention.activation("step", layers=(9, 12))` | Patch residual-stream activations |
| **`weight`** | **Open Weights only** | `Intervention.weight("step", adapter="lora-v2")` | Compare LoRA / fine-tune weights on the exact same prefix |

---

## 6. Run the Domain Examples (Docker-First)

Run everything inside Docker — no host Python virtualenv needed:

```sh
# Canary deploy replay + receipt verification
make py CMD="-m examples.domains.canary_replay --out /tmp/vitryc-canary"
make py CMD="-m examples.domains.canary_replay --check /tmp/vitryc-canary"

# All 10 regulated domain checks (Healthcare, Finance, DevOps, Legal, E-Commerce, Payments, Release, Logistics, Supply Chain, Governance)
make py CMD="-m examples.domains.run_all --jsonl /tmp/domain-events.jsonl"
```
