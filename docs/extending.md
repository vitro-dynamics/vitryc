# Extending Vitryc: Business Rules, Evidence & Intervention Targets

Vitryc is designed so engineers can extend **rules**, **evidence sources**, and **intervention targets** cleanly without touching core engine internals.

---

## 1. Defining & Extending Business Rules

Business rules are **pure declarative checks** compiled into Vitryc's 3-valued fail-closed kernel (`clear`, `violation`, `unknown`). Agents can never submit or override policy code.

### Python (`vitryc.Contract`, `Policy`, `Rule`)

```python
from vitryc import Contract, Policy, Rule

limit = Policy(
    Rule.sum_le("Total refunds stay within original charge", "refunds", "charged"),
    known={"charged": 10000},
)
approval = Policy(
    Rule.eq("Manager approved refund", "passed", "required"),
    known={"required": "yes"},
)

refund_contract = (
    Contract("custom-refund-v1", description="Verify refund within charge with manager approval.")
    .policy("limit", limit)
    .policy("approval", approval)
    .step("request", agent="Support", policy="approval")
    .step("ledger", agent="Accounting", policy="limit", requires=["request"])
    .step("settle", agent="Processor", policy="approval", requires=["ledger"])
    .target("settle")
    .build()  # Validates operators, DAG reachability, and cycles immediately
)
```

Supported closed operators (all formally verified over 709,344 Boolean gate cases):
`Rule.eq`, `Rule.ne`, `Rule.le`, `Rule.lt`, `Rule.sum_le`, `Rule.member_of` (`in`), `Rule.subset`.

### Missing Facts Stay Explicitly `unknown`
```python
limit.evaluate({"refunds": [4000, 2000]})["status"]  # "clear"
limit.evaluate({"refunds": [7000, 5000]})["status"]  # "violation"
limit.evaluate({})["status"]                         # "unknown" (never guesses pass!)
```

---

## 2. What Can You Target in an Intervention?

Vitryc is **explicit and honest** about what you can intervene on depending on whether you are running a **closed frontier API** or an **open-weight checkpoint**:

| Target | Works On | Python Builder | What It Changes |
| :--- | :--- | :--- | :--- |
| **`tool`** | Frontier + Open Weights | `Intervention.tool("step", output=...)` | Replace a tool or retrieval output while replaying earlier steps in 0 ms |
| **`prompt`** | Frontier + Open Weights | `Intervention.prompt("step", system=..., context=...)` | Change system prompt or message context on a frozen prefix |
| **`model`** | Frontier + Open Weights | `Intervention.model("step", provider="claude", model="claude-sonnet-4-6")` | Swap model/provider cleanly (e.g. Claude ↔ OpenAI ↔ Gemini ↔ Qwen) |
| **`token`** | Frontier + Open Weights | `Intervention.token("step", max_tokens=256, temperature=0.0)` | Test sampling & token-budget constraints |
| **`logit`** | **Open Weights only** (`src/neural/`) | `Intervention.logit("step", token_id=412, delta=+2.4)` | Steer next-token logits during forward pass |
| **`activation`** | **Open Weights only** (`src/neural/`) | `Intervention.activation("step", layers=(9, 12))` | Patch residual-stream activations across transformer layers |
| **`weight`** | **Open Weights only** (`src/neural/`) | `Intervention.weight("step", adapter="lora-v2")` | Compare LoRA / fine-tune weight deltas on the exact same frozen prefix |

Attempting a `logit`, `activation`, or `weight` intervention on a closed frontier provider (`claude`, `openai`, `gemini`) raises an explicit error in Python (`validate_for_provider`) and a **compile-time type error** in TypeScript (`@vitryc/sdk`).

---

## 3. All 10 Built-In Domain Playbooks

Run all 10 high-risk domain blueprints end-to-end (with 0 live writes and optional JSONL log sink output):

```sh
python -B -m examples.domains.run_all
```

Covered domains ([examples/domains/catalog.py](../examples/domains/catalog.py)):
1. **Healthcare** (`clinical-triage`) · 2. **Finance** (`treasury-wire`) · 3. **DevOps** (`cloud-deploy`) · 4. **Legal** (`contract-compliance`) · 5. **E-Commerce** (`refund-dispute`) · 6. **Payments** (`payment-review`) · 7. **Software Release** (`publish-gate`) · 8. **Logistics** (`cold-chain`) · 9. **Supply Chain** (`warehouse-dispatch`) · 10. **Governance** (`report-scope`).
