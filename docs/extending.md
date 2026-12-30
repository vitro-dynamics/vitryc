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
| **`tool`** | Frontier + Open Weights | `Intervention.tool("step", output=...)` | Replace a tool or retrieval output while reusing matching earlier calls |
| **`prompt`** | Frontier + Open Weights | `Intervention.prompt("step", system=..., context=...)` | Change system prompt or message context on a frozen prefix |
| **`model`** | Frontier + Open Weights | `Intervention.model("step", provider="claude", model="claude-sonnet-4-6")` | Swap model/provider cleanly (e.g. Claude ↔ OpenAI ↔ Gemini ↔ Qwen) |
| **`token`** | Frontier + Open Weights | `Intervention.token("step", max_tokens=256, temperature=0.0)` | Test sampling & token-budget constraints |
| **`logit`** | **Open Weights only** (`src/neural/`) | `Intervention.logit("step", token_id=412, delta=+2.4)` | Steer next-token logits during forward pass |
| **`activation`** | **Open Weights only** (`src/neural/`) | `Intervention.activation("step", layers=(9, 12))` | Patch residual-stream activations across transformer layers |
| **`weight`** | **Open Weights only** (`src/neural/`) | `Intervention.weight("step", adapter="lora-v2")` | Compare LoRA / fine-tune weight deltas on the exact same frozen prefix |

Attempting a `logit`, `activation`, or `weight` intervention on a closed frontier provider (`claude`, `openai`, `gemini`) raises an explicit error in Python (`validate_for_provider`) and a **compile-time type error** in TypeScript (`@vitryc/sdk`).

---

## 3. Would global telemetry have changed the rollout?

From an installed checkout, choose a **new** output directory:

```sh
python -B -m examples.domains.canary_replay --out .vitryc/canary
python -B -m examples.domains.canary_replay --check .vitryc/canary
```

The scripted agent promotes `checkout-api:sha-9a81f` on a regional reading of 2 basis points (limit: 10). The original calls a mock once. The unchanged fork attempts `promote_traffic` and records a blocked write. Replacing only the health read with a global 47 bps changes the label to `rollback_canary` with **no write span**. Nothing is deployed or rolled back.

| Proposed decision | At T100 | Reviewed at T105 | No record | Wrong window |
| --- | --- | --- | --- | --- |
| `promote_100` | `not_seen` | `contradicted` | `unavailable` | `wrong_revision` |
| `rollback_canary` | `not_seen` | `supported` | `unavailable` | `wrong_revision` |

The global observation for `slo-window-9` was first seen at T102. Both decisions are **unknown** at T100; the later comparison is hindsight. Missing and mismatched records also stay unknown. A useful regression test for a production gate would require an eligible global window before promoting, rather than treating a regional reading as sufficient.

- `events.jsonl` contains execution events. `traces.sqlite3` stores all three linked runs, their spans, and the post-run reviews. `evidence_status` summarizes the **later** review.
- `review.json` pairs each run ID with its questions, snapshots and receipts. `--check` recomputes the receipts and checks them against the fixture and stored runs without rerunning the agent. A matching pin does not authenticate an invented `trusted-local` source.
- [Canary](../examples/domains/cloud_deploy.py), [wire](../examples/domains/treasury_wire.py), [contract](../examples/domains/contract_compliance.py), and [triage](../examples/domains/clinical_triage.py) expose `run_playbook(store)`. Each compares the same subject and revision across branches. These are scripted illustrations, not live integrations or professional guidance. Isolated forks guard wrapped tools, not arbitrary code.

## 4. Ten variations on a policy check

```sh
python -B -m examples.domains.run_all --jsonl .vitryc/domain-events.jsonl
```

This separate catalog runs **one pattern**, not the four scenarios above. Each original holds invalid input (`violation`). A fork with passing input (`clear`) reaches a blocked mock write. A second fork with missing input (`unknown`) holds for review and reports the missing fields. The JSONL sink appends events for all three runs, linked by `parent_run_id`; the temporary execution store is discarded.

`Policy.evaluate` checks supplied facts, not whether those facts are true. Source names are examples only (`evidence_review: not_performed`); there is no independent support verdict. The catalog uses `unsafe_in_process=True` for local closures. Neither this mode nor process isolation is a sandbox.

Covered domains ([examples/domains/catalog.py](../examples/domains/catalog.py)):
1. **Healthcare** (`clinical-triage`) · 2. **Finance** (`treasury-wire`) · 3. **DevOps** (`cloud-deploy`) · 4. **Legal** (`contract-compliance`) · 5. **E-Commerce** (`refund-dispute`) · 6. **Payments** (`payment-review`) · 7. **Software Release** (`publish-gate`) · 8. **Logistics** (`cold-chain`) · 9. **Supply Chain** (`warehouse-dispatch`) · 10. **Governance** (`report-scope`).
