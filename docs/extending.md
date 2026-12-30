# Writing Policies, Guarding Writes & Connecting Log Sinks

Vitryc separates **what an agent is allowed to do** from **how the agent thinks**. Policies are plain declarative rules (never executable code and never prompt text) evaluated in 3-valued fail-closed mode:

- **`clear`** — every rule passed on real, present facts.
- **`violation`** — at least one rule failed.
- **`unknown`** — at least one required fact was missing (Vitryc **never** guesses pass).

---

## 1. Three Simple Ways to Write a Policy

All three compile to the exact same verified policy kernel (`contract-v1`). Use integer units for numbers (cents, basis points, counts) and nonblank strings for identifiers.

### Option A — Inline rules (simplest, zero boilerplate)

```python
from vitryc import Policy, Rule

wire_policy = Policy(
    Rule.max("amount_cents", 500_000),              # <= $5,000
    Rule.must_equal("kyc_status", "verified"),      # KYC passed
    Rule.allowed("currency", ["USD", "EUR"]),       # allowlist
)
```

TypeScript (`@vitryc/sdk`):

```ts
import { Rule, definePolicy } from "@vitryc/sdk";

const wirePolicy = definePolicy([
  Rule.max("amount_cents", 500_000),
  Rule.mustEqual("kyc_status", "verified"),
  Rule.allowed("currency", ["USD", "EUR"]),
]);
```

Available inline helpers: `Rule.max`, `Rule.min`, `Rule.must_equal` (`mustEqual`), `Rule.must_not_equal` (`mustNotEqual`), `Rule.allowed`, `Rule.total_max` (`totalMax`).

### Option B — Compare two live facts (or named thresholds in `known`)

Use this when the threshold itself comes from another tool call (like a customer's tier limit) or when you want named constants:

```python
from vitryc import Policy, Rule

refund_policy = Policy(
    Rule.le("Refund within customer charge", "refund_cents", "charged_cents"),
    Rule.total_at_most("Daily refunds under cap", "daily_refunds", "daily_cap"),
    known={"daily_cap": 100_000},
)
```

All 7 closed operators: `eq` (`equals`), `ne` (`not_equals`), `le` (`at_most` / `at_least`), `lt` (`below` / `above`), `sum_le` (`total_at_most`), `in` (`member_of` / `one_of`), `subset` (`all_within`).

### Option C — Plain JSON / dict policy (config-driven)

Store rules in Git, Postgres, or a feature flag and load them directly:

```python
from vitryc import Policy

wire_policy = Policy.from_dict({
    "description": "Wire release guard",
    "rules": [
        ["Within $5k limit", "le", "amount_cents", "daily_limit"],
        ["Account verified", "eq", "kyc_status", "required_kyc"],
    ],
    "known": {"daily_limit": 500_000, "required_kyc": "verified"},
})
```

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

How `vitryc.wrap` gathers facts before a write tool runs:
1. Automatically merges outputs from upstream `read` spans in the current trace (dicts, dataclasses, Pydantic models, or JSON strings) with the write tool's arguments.
2. Strips every field not referenced by the policy before evaluation.
3. On `violation` or `unknown`:
   - `enforce="block"` raises `PolicyViolationError` **before** the live write runs and fires an alert to your log sinks.
   - `enforce="alert"` logs the violation and fires the alert without halting (ideal for Week 1 shadow rollouts).
4. Need custom field mapping? Pass `facts=lambda *a, **kw: {...}`.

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
