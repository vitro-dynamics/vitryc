# Vitryc Policy Technical Reference

This guide explains **exactly how policies are evaluated at runtime**, how to **name fields cleanly**, what **types and operators** are supported, and how to **write and test a custom policy from scratch**.

---

## 1. Use Your Type System First (Zero Typos, Full IDE Autocomplete)

Instead of guessing field strings by hand, bind your policy directly to the **TypeScript interface** or **Python `TypedDict` / `@dataclass`** your app already uses:

### TypeScript (`policy<TFacts>({ ... })`)

```ts
import { policy } from "@vitryc/sdk";

interface WireFacts {
  amount_cents: number;
  daily_cap: number;
  kyc_status: "verified" | "pending" | "rejected";
  currency: "USD" | "EUR" | "GBP";
  daily_wires: number[];
}

const wirePolicy = policy<WireFacts>({
  amount_cents: { max: 500_000, leField: "daily_cap" }, // numeric ops only; leField autocompletes numeric keys
  kyc_status: "verified",                                // autocompletes "verified" | "pending" | "rejected"
  currency: ["USD", "EUR"],                              // autocompletes "USD" | "EUR" | "GBP"
  daily_wires: { totalMax: 1_000_000 },                  // totalMax only allowed on number[]
});

// .override() and .drop() stay 100% typed to WireFacts too!
const vip = wirePolicy.override({ amount_cents: { max: 2_500_000 } }).drop("currency");
```

### Python (`vitryc.policy_for(Schema, ...)`)

```python
from typing import Literal, TypedDict
import vitryc

class WireFacts(TypedDict):
    amount_cents: int
    daily_cap: int
    kyc_status: Literal["verified", "pending", "rejected"]
    currency: Literal["USD", "EUR", "GBP"]
    daily_wires: list[int]

# Validates every field name, Literal value, and operator type immediately at startup!
wire_policy = vitryc.policy_for(
    WireFacts,
    amount_cents={"max": 500_000, "le_field": "daily_cap"},
    kyc_status="verified",
    currency=["USD", "EUR"],
    daily_wires={"total_max": 1_000_000},
)
# Typos (`kyc_stauts=...`), bad Literals (`kyc_status="verifed"`), or type mismatches
# (`amount_cents="500000"`) fail fast immediately — including on `.override()` and `.drop()`.
```

---

## 2. Exact Runtime Execution Model (What Runs & In What Order)

When you wrap a tool with `vitryc.wrap(..., policy=..., enforce=...)`, Vitryc intercepts **every non-`read` tool call** (`write`, `external`, `unknown`) **before the tool executes**:

```
1. Upstream READ tools run       -> outputs recorded as read spans in the active trace
2. Agent invokes WRITE tool      -> Vitryc pauses BEFORE the write function executes
3. Fact dictionary is assembled  -> merged in strict trust order (lowest -> highest):
     Layer 1 (lowest trust):   Write tool arguments (dicts, dataclasses, Pydantic models, kwargs)
     Layer 2 (authoritative):  Upstream READ span outputs in the same trace (overwrites Layer 1)
     Layer 3 (highest trust):  Server-side `context=` dict/callable (overwrites Layers 1 & 2)
4. Scope & 3-Valued Evaluation   -> strips unreferenced keys (PII safe), evaluates every rule
5. Enforcement (`enforce=`)      -> "block" (raise), "deny" (return refusal dict), or "alert" (shadow)
```

### Concrete Example of Step 3 (Fact Assembly)

Suppose your trace ran:
1. `get_account("acct_7")` (`effect="read"`) returned:
   ```json
   { "account_id": "acct_7", "kyc_status": "pending", "daily_wires": [100000, 150000], "email": "alice@co.com" }
   ```
2. Server-side `context=lambda: {"actor_role": "analyst", "environment": "production"}`
3. Agent calls `send_wire(amount_cents=200000, currency="USD", kyc_status="verified")` *(note the LLM attempting to spoof `kyc_status`!)*

Vitryc merges Layers 1 → 2 → 3:
```json
{
  "amount_cents": 200000,
  "currency": "USD",
  "account_id": "acct_7",
  "kyc_status": "pending",
  "daily_wires": [100000, 150000],
  "email": "alice@co.com",
  "actor_role": "analyst",
  "environment": "production"
}
```
Notice two critical things:
- **`kyc_status` stayed `"pending"`** because Layer 2 (authoritative `read` span) overwrote Layer 1 (untrusted LLM write argument).
- Before evaluating your policy, Vitryc **drops** every key not referenced by a rule (`account_id`, `email`, `environment`) so unreferenced PII never enters policy evidence.

---

## 2. Three-Valued Evaluation (`clear` / `violation` / `unknown`)

Every policy evaluates every rule and returns **one** of three statuses:

| Status | Exact Condition | Does the write execute? |
| :--- | :--- | :--- |
| **`clear`** | **All** rules evaluated to `True` on present, well-typed facts. | **Yes** |
| **`violation`** | **At least one** rule evaluated to `False` (takes precedence over `unknown`). | **No** *(unless `enforce="alert"`)* |
| **`unknown`** | Zero rules failed, **but** at least one referenced field was missing from the merged fact dict. | **No** *(fail-closed; never guesses pass)* |

> **Why `violation` dominates `unknown`:** If `amount_cents` is `900_000` (exceeding `500_000`) and `kyc_status` is missing, Vitryc immediately reports `violation` — we already know the action is illegal regardless of what `kyc_status` turns out to be.

---

## 3. Data Types (Strict by Design)

Vitryc’s policy kernel (`src/engine/rules/policy.py`) accepts **only four value types**:

| Kernel Type | Valid Values | Rejected Values (and why) |
| :--- | :--- | :--- |
| **`number`** | Nonnegative integers: `0`, `10`, `500_000` | Floats (`12.50` — IEEE-754 drift), negatives (`-1`), booleans (`True`/`False` — in Python `bool` subclasses `int`) |
| **`identifier`** | Nonblank trimmed strings: `"verified"`, `"USD"`, `"yes"`, `"no"`, `"sha-9a81f"` | Empty string `""`, leading/trailing spaces `" USD "` |
| **`amounts`** | Homogeneous list of nonnegative ints: `[100_000, 150_000]` or `[]` | Mixed types `[100, "200"]`, floats `[10.5]` |
| **`identifiers`** | Homogeneous list of nonblank strings: `["USD", "EUR"]` or `[]` | Mixed types, empty strings `[""]` |

---

## 4. Field Naming Rules & Tricks

Follow these 4 naming conventions and your policies will stay bug-free as your codebase grows:

1. **Put the unit in every numeric field name:**
   - Good: `amount_cents`, `refund_cents`, `error_rate_bps`, `p99_latency_ms`, `storage_mb`, `replica_count`
   - Bad: `amount`, `error_rate`, `limit` *(easy to mix dollars vs cents or `%` vs `bps`)*
2. **Use explicit status strings instead of booleans:**
   - Good: `kyc_status: "verified" | "pending"`, `backup_verified: "yes" | "no"`, `destructive_diff: "none" | "delete"`
   - Bad: `is_verified: True` *(booleans are rejected by the kernel)*
3. **Prefix status/ID fields by domain to prevent read-span collisions:**
   - Bad: `get_kyc()` returns `{"status": "verified"}` and `get_order()` returns `{"status": "open"}` → the second read overwrites `"status"`!
   - Good: `kyc_status`, `order_status`, `ci_status`, `deploy_sha`, `registry_latest_sha`.
4. **Use `facts=` when wrapping legacy/nested third-party APIs:**
   If an external SDK returns nested JSON like `{"customer": {"kyc": {"state": "verified"}}, "charge": {"total": 4200}}`, don't rewrite the API — pass a 1-line `facts=` mapper:
   ```python
   send_wire = vitryc.wrap(
       send_wire,
       effect="write",
       policy=wire_policy,
       facts=lambda req: {
           "amount_cents": req["charge"]["total"],
           "kyc_status": req["customer"]["kyc"]["state"],
       },
   )
   ```

---

## 5. Complete Operator & Shorthand Reference

All shorthand syntax compiles directly into the 7 verified operators in `src/engine/rules/policy.py`:

| Shorthand (`policy={...}`) | Explicit `Rule.*` | Kernel Op | Operand Types | Passes When |
| :--- | :--- | :---: | :--- | :--- |
| `"kyc_status": "verified"` | `Rule.must_equal("kyc_status", "verified")` | `eq` | scalar == scalar (same type) | Exact match |
| `"country": {"not": "NK"}` | `Rule.must_not_equal("country", "NK")` | `ne` | scalar != scalar (same type) | Values differ |
| `"amount_cents": {"max": 500_000}` | `Rule.max("amount_cents", 500_000)` | `le` | `number <= number` | At or below ceiling |
| `"replicas": {"min": 2}` | `Rule.min("replicas", 2)` | `le` | `number <= number` | At or above floor |
| `"error_rate_bps": {"lt": 10}` | `Rule.lt(..., "error_rate_bps", "cap")` | `lt` | `number < number` | Strictly below cap |
| `"daily_wires": {"total_max": 1_000_000}` | `Rule.total_max("daily_wires", 1_000_000)` | `sum_le` | `sum(amounts) <= number` | Cumulative sum `<=` cap |
| `"currency": ["USD", "EUR"]` | `Rule.allowed("currency", ["USD", "EUR"])` | `in` | `identifier in identifiers` | Value in allowlist |
| `"scopes": {"subset_of": ["read", "write"]}` | `Rule.subset(..., "scopes", "allowed")` | `subset` | `identifiers <= identifiers` | Every item allowed |
| `"refund_cents": {"le_field": "charged_cents"}` | `Rule.le("...", "refund_cents", "charged_cents")` | `le` | `number <= number` | Dynamic live comparison |
| `"deploy_sha": {"eq_field": "registry_sha"}` | `Rule.eq("...", "deploy_sha", "registry_sha")` | `eq` | scalar == scalar | Dynamic live equality |

*(Combine multiple constraints on one field in one dict: `"amount_cents": {"min": 100, "max": 500_000, "description": "Wire between $1 and $5,000"}`.)*

---

## 6. Step-by-Step: Writing a Custom Policy From Scratch

**Goal:** Guard an AI support agent's `issue_credit` tool so it can only credit verified accounts, never more than $50 per credit, never more than $200/day cumulative, and only in `USD` or `EUR`.

### Step 1 — Identify the write tool and where each fact comes from

| Fact key | Type | Comes from | Trust layer |
| :--- | :--- | :--- | :--- |
| `credit_cents` | `int` | `issue_credit(credit_cents=...)` arg | Layer 1 (write arg) |
| `currency` | `str` | `issue_credit(currency=...)` arg | Layer 1 (write arg) |
| `account_status` | `str` | `get_customer()` return dict | Layer 2 (read span) |
| `daily_credits_cents` | `list[int]` | `get_daily_credits()` return dict | Layer 2 (read span) |
| `environment` | `str` | Server-side `context=` | Layer 3 (trusted context) |

### Step 2 — Write the policy

```python
import vitryc

credit_policy = vitryc.policy(
    credit_cents={"min": 1, "max": 5_000, "description": "Credit between $0.01 and $50"},
    daily_credits_cents={"total_max": 20_000, "description": "Daily credits <= $200"},
    account_status="active",
    currency=["USD", "EUR"],
    environment=["staging", "production"],
)
```

### Step 3 — Unit-test all 3 outcomes (`clear`, `violation`, `unknown`) in 3 lines

```python
base = {
    "credit_cents": 2_500,
    "daily_credits_cents": [5_000, 3_000],
    "account_status": "active",
    "currency": "USD",
    "environment": "production",
}
assert credit_policy.evaluate(base)["status"] == "clear"
assert credit_policy.evaluate({**base, "credit_cents": 9_999})["status"] == "violation"
assert credit_policy.evaluate({"credit_cents": 2_500})["status"] == "unknown"
```

### Step 4 — Attach in 1 line (start with `"alert"`, then flip to `"deny"` or `"block"`)

```python
tools = vitryc.wrap(
    {"get_customer": get_customer, "get_daily_credits": get_daily_credits, "issue_credit": issue_credit},
    read=["get_*"],
    write=["issue_*"],
    policy=credit_policy,
    enforce="deny",  # returns structured refusal to LLM instead of crashing the loop
    context=lambda: {"environment": "production"},
)
```

### Step 5 — Compose, extend, and audit with the same policy (Python & TypeScript)

Every policy supports `.extend(...)` (and `base | extra` in Python) plus direct integration with `vitryc.audit()` / `audit()` so the exact same rules govern runtime enforcement **and** counterfactual auditing (0 live writes):

```python
# Python: compose policies cleanly and run a unified write-locked audit
vip_credit_policy = credit_policy.extend(
    credit_cents={"min": 1, "max": 25_000, "description": "VIP credit up to $250"},
    daily_credits_cents={"total_max": 100_000},
)
strict_policy = vip_credit_policy | {"country": {"not": "NK"}}

report = vitryc.audit(
    run,
    store=store,
    agent=my_agent,
    policy=strict_policy,
    interactions=True,      # Grabisch et al. (2000) degree-2 Walsh/Banzhaf pairs (catches redundant backups)
    tool_robustness=True,   # ToolRobustBench stage-wise fault injection (catches cascade failures)
    invariance={"span_id": "get_customer", "field_key": "locale", "variants": {"fr": "fr-FR", "ja": "ja-JP"}},
)
assert report["ci_pass"]
```

```ts
// TypeScript (@vitryc/sdk): identical policy.extend() + audit() API
import { audit, policy } from "@vitryc/sdk";

const strictPolicy = wirePolicy.extend({ amount_cents: { max: 2_500_000 } });
const report = await audit(run, {
  agent: (handle) => runAgent(handle),
  policy: strictPolicy,
  interactions: true,
  toolRobustness: true,
  invariance: { step: "fetch_wire", fieldKey: "locale", variants: { fr: "fr-FR", ja: "ja-JP" }, repeats: 2 },
});
if (!report.ciPass) throw new Error("Counterfactual audit failed");
```

When `policy=` is attached to `audit()`:
- **Stage 1 → Stage 2 attribution** highlights policy-referenced fields (`policy_relevant: true`) even on passing (`clear`) runs — and `interactions=True` catches redundant backup pairs that leave-one-out misses.
- **Tool fault injection (`tool_robustness=True`)** drops required policy fields, injects empty payloads, and simulates schema drift to verify your agent fails closed instead of blindly executing writes.
- **Invariance presets** automatically choose fields *outside* `policy.referenced_fields()` as non-causal attributes that decisions must stay invariant to.
