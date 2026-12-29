# Consolidated Research Findings (Studies 1–129)

This document distills the pre-product research program (formerly **Argus**, Studies 1–129, archived in commit `2e9737a`) into actionable engineering and product lessons.

---

**Negative result · static review.** On 800 archived τ²-bench airline conversations,
the static evidence check and a plain Python implementation agreed on all 894
changes. Of 288 bad conversations involving a write, 84 were cleared. Agreement
between implementations is not task accuracy, and this was not a test of controlled
re-execution. Reproduction: unmerged research snapshot `b7ddcce:lab/second_use/`.

## 1. What Held Up (Validated Foundations)

- **Execution success != claim support (Study 21):** An agent can output a 100% syntactically correct proposal and receive HTTP 200 responses while still violating invariants (e.g., duplicate charges vs. redelivery). Separating *execution telemetry* from *external evidence* is a real epistemic boundary.
- **Soundness of the bounded bitemporal & policy kernel (Studies 83–86):**
  - Correlation-aware three-valued policy evaluation (`clear` / `violation` / `unknown`): **0 unsound verdicts, 0 avoidable unknowns, 0 unnecessary field requests** across **709,344** 1–2 gate Boolean formulas.
  - Two-clock (`at` event time vs. `seen` knowledge time) contract replay: **0 disagreements** across **15,000** cold-chain truth-table cases (both event orders) and **58,428** four-node graph gate cases.
  - Integer-order checking: **0 unsound verdicts** across **7,960** cases (676 conservative deferrals on multi-hop transitivity).
  - Runtime call-conservation (`|C_t| = |P_t| + |S_t| + |F_t|`): machine-checked inductively with Z3.
- **Structured deterministic checks beat small LLMs on exact state tracking (Studies 121, 125, 129):**
  - Custody swap replay: deterministic ledger **48/48** vs. Qwen3-4B **29/48**.
  - Workflow DAG reachability: graph traversal **200/200** vs. Qwen3-4B **155/200**.

---

## 2. What Failed Its Own Predeclared Gates (Do Not Resurrect Without New Evidence)

1. **Selling rule-evaluation accuracy over SQL (Studies 21, 124, 126):**
   - Plain DuckDB/SQLite queries matched Vitryc **72/72** (Study 124) and **60/60** (Study 126) on identical structured inputs, and made the exact same errors on corrupted source data.
   - **Lesson:** Do not sell Vitryc as "a smarter rules engine than SQL." Differentiate on developer debugging workflow (**Inspect → Fork & Replay → Diff → Verify**).
2. **Adaptive minimum-cost lookup planning (Studies 22E, 22G, 32–33, 65, 68):**
   - Repeatedly tied or lost to simple static checklists (`86/93` ties in Study 68; missed the 10% read-savings gate on real `psf/requests` CI runs at 3.16% in Study 65; cost up to 33.37% more under shifted assumptions).
   - **Lesson:** Drop adaptive lookup planning from the product surface.
3. **Causal KV-cache patching, residual transfer adapters, and early-warning probes (Studies 94–110, 115–118, 129):**
   - Cross-model KV-swap transfer failed (`0/8` on SmolLM2/Qwen3-0.6B; broke wrong-amount controls on Qwen3-14B; `0/36` cross-domain).
   - Residual adapters learned absence-marker shortcuts (`0/48` on wrong-ticket records in Study 110).
   - Early-exit warning probes achieved AUROC `0.38–0.56` on visible-only / reachability errors (worse than final-token uncertainty and trivial link checks).
   - **Lesson:** Keep `lab/neural/` as an optional research sandbox for open-weight experimentation, never as a core reliability claim.
4. **Heuristic prose-to-ledger extraction (Studies 120, 123, 126–128):**
   - Failed blind transfer on unseen panels (`16/60`, `28/60`, `42/60` before LLM fallback).

---

## 3. Commercial & Product-Direction Lessons

- **Retail refunds is too narrow as a standalone product identity:** The prior market analysis found a small enterprise cohort (~440 US firms) with high break-even case volume (~700+ monthly investigations) and no real customer data tested yet. Refunds remain a strong **demo/example**, not the product category.
- **Pivoted thesis — Vitryc: DevTools for AI Agents:**
  - **Inspect** full agent executions (prompts, context, tools, tokens, latency, errors) as an interactive graph.
  - **Fork & Replay** from any step with deterministic upstream replay and side-effect guards.
  - **Compare** original vs. experimental runs side-by-side.
  - **Verify** agent claims against bitemporal external evidence.
  - **Sync & stream** via [electric.ax](https://electric.ax/) (Durable Streams + Postgres Sync / TanStack DB + PGlite/SQLite local fallback).
- **Standing validation rule:** Measure real developer debugging speed, reproducibility, and repeat voluntary usage on real broken agent runs before investing in heavy enterprise plumbing.
