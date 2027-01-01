# Vitryc Product Semantics & Mathematical Mapping

Every capability in Vitryc follows a strict three-layer convention:

1. **Product Language (UI, CLI, PR Checks, Video):** Plain English describing what happened and what is guaranteed. Never leak solver, proof, or internal runtime jargon into user-facing alerts.
2. **Implementation Primitive (SDK & Engine):** Exact, typed Python and TypeScript APIs developers call in code.
3. **Bounded Mathematical Initiative (Formal Verification):** The explicit formal model and automated verifier that backs the product guarantee—along with its documented boundary.

---

## Canonical Mapping Table

| Product Capability (Plain English) | Implementation Primitive | Bounded Mathematical Initiative | Verifier |
| :--- | :--- | :--- | :--- |
| **Write Lock** — *"Write blocked: `<tool>` did not run live. Safe replay is active (0 real side effects)."* | `tool(effect="write")` / `defineTool({ effect: "write" })`, `allow_side_effects=False` (`SideEffectBlocked`) | **Monotonic Guard Invariant:** Effective write permission is the conjunction across all enclosing traces and nested forks; inner scopes can never escalate permissions. | [verify_integrity.py](../src/engine/sdk/verify_integrity.py) (Z3) + [test_fork_guard.py](../src/engine/sdk/test_fork_guard.py) |
| **Safe Replay & Fork** — Reuse matching recorded calls, change one input or model, and re-run from that point. | `vitryc.trace()`, `vitryc.fork_run()` / `trace()`, `fork()` | **Call-Forest Partition & Subtree Sequence Conservation:** Every step executes on exactly one mutually exclusive branch (`replay ⊕ override ⊕ block ⊕ live`) and preserves subtree step numbering. | [verify_replay_math.py](../src/engine/sdk/verify_replay_math.py) (111,552 forks + 7 defect mutations) |
| **Root-Cause Isolation** — Prove which step caused a bad decision with Baseline, No-Op Check, and Proposed Fix in both orders. | `vitryc.causal_bisect()` | **Counterbalanced Sham-Controlled Differential Design:** Paired forward and reverse `control / sham / edit` trials isolate causal effect from prompt-order or model variance. | [test_localization.py](../src/engine/sdk/test_localization.py) + [ci_dogfood.py](../examples/ci_dogfood.py) |
| **Point-in-Time Evidence** — Separate what happened from when the system learned about it (Decision Time vs. Late Correction Time). | `vitryc.review_claim()`, `EvidenceAdapter(at, seen)` | **Two-Clock Bitemporal Semantics:** For any query `(at, known)`, select the latest revision satisfying `event_time ≤ at ∧ observed_time ≤ known` without rewriting history. | [verify_policy_numeric.py](../src/engine/rules/verify_policy_numeric.py) (15,000 two-clock truth-table cases) |
| **Fail-Closed Verdict** — Three explicit outcomes (`Verified`, `Failed`, `Unverified — Missing Evidence`); missing facts never pass silently. | `evaluate_order()`, `rules/gate.py` | **3-Valued Fail-Closed Policy Kernel:** Correlation-aware bit-parallel evaluation over Kleene three-valued logic (`clear`, `violation`, `unknown`). | [verify_policy_numeric.py](../src/engine/rules/verify_policy_numeric.py) (709,344 Boolean gate cases + 58,428 DAG cases) |
| **Tamper-Evident Receipt** — Recompute the recorded comparison without a provider call. | `vitryc.review.receipt`, `vitryc review-claim` | **Content-Addressed Canonical Hash & Two-Key Ed25519 Signature Chain:** Deterministic canonical JSON digest paired with independent Ed25519 corroboration. | [test_receipt.py](../src/engine/sdk/test_receipt.py) |
| **Provider-Typed Instrumentation** — Pick a provider (`claude`, `openai`, `gemini`, `huggingface`, `qwen`) and get strict model autocomplete while preserving native SDK objects. | `vitryc.instrument(client, provider=..., model=...)` / `instrument({ provider, model, client })` / `vitrycMiddleware()` | **Structure-Preserving Decorator Wrapper:** Wraps provider inference boundaries in-place without mutating return schemas, propagating overrides into live parameters. | [test_providers.py](../src/engine/integrations/test_providers.py) + [sdk.test.ts](../src/sdk/src/sdk.test.ts) |
| **Neural-Layer Intervention (Open Weights)** — Apply the same controlled intervention discipline to weights, token logits, and residual activations. | `src/neural/` (`verify_neural`) | **Controlled Activation & Logit Patching:** Explicit sham/control/edit patching on open-weight forward passes; never fabricated for closed frontier APIs. | `src/neural/test_*.py` |

---

## Writing Rules for UI Alerts, PR Comments, and Docs

- **Alerts & Toasts:** Always state **(1) what was stopped or decided**, **(2) why**, and **(3) the measurable impact** in plain English.
  - Good: `Write blocked: deploy_release did not run live. Safe replay is active (0 real side effects).`
  - Bad: `DEPLOY_RELEASE(WRITE) BLOCKED · bounded child process · monotonic guard`
- **Timeline / Evidence Cuts:** Describe each discrete snapshot by what was known at that business moment (`Before review arrived`, `When build matched`, `After late correction`), with the exact timestamp (`T21`, `T25`, `T30`) as secondary metadata.
- **Root-Cause Checks:** Show `Baseline (unchanged)`, `No-op check (same value)`, and `Proposed fix` in user-facing tables; keep `control / sham / edit` in JSON schemas and mathematical docs.

---

## Research Foundations & Acknowledgements

Vitryc builds on decades of formal verification research and recent 2026 empirical work on counterfactual agent auditing and attribution. We are deeply grateful to the researchers and institutions advancing open, rigorous evaluation for autonomous AI systems:

- **Rana Muhammad Usman (2026)** — [*Counterfactual Evidence Audits Predict LLM-Agent Susceptibility to Ranked Context*](https://arxiv.org/abs/2606.00914) (`arXiv:2606.00914`). Inspired `vitryc.mirrored_evidence_audit()`, `vitryc.ranked_context_audit()` / `rankedContextAudit()`, and the Studio `Why & Audit` ranked-context susceptibility panel separating composition flips from order bias.
- **Zhou et al. (2026, Arizona State University, USC & Adobe Research)** — [*Counterfactual Trace Auditing of LLM Agent Skills*](https://arxiv.org/abs/2605.11946) (`arXiv:2605.11946`). Inspired Vitryc's goal-directed phase segmentation (`retrieve` / `reason` / `act` / `verify`), Needleman-Wunsch sequence-aligned diffing (`compare_runs` / `compareRuns`), and Behavioral Shift Patterns (`silent_path_divergence`, `trajectory_shape_shift`, `surface_anchoring`, `off_task_write`, `excess_planning`, `token_bloat`, `recovery_verified`).
- **Chen Qian, Peng Wang, Dongrui Liu et al. (2026, Shanghai AI Lab, Renmin University & NUS)** — [*The Why Behind the Action: Unveiling Internal Drivers via Agentic Attribution*](https://arxiv.org/abs/2601.15075) (`arXiv:2601.15075`). Informed Vitryc's policy-aware two-stage Component → Field/Document/Sentence attribution (`vitryc.attribute_action()` / `attributeAction()`, `vitryc.audit()`, and Studio's `Why & Audit` tab) for explaining *why* an agent acted even on passing (`clear`) runs with zero runtime errors.
- **Hyunwoo Yoo & Gail Rosen (2026, Drexel University)** — *Counterfactual Auditing of Cross-Cultural Variation in LLM-Generated Medical Advice* (StereACuLT @ ACL 2026). Informed `vitryc.invariance_audit()` / `invarianceAudit()` and out-of-policy nuisance-attribute invariance swaps across repeated write-locked trials alongside Vitryc's Model Matrix and domain policy packs.
- **Foundational Logic & Temporal Semantics:** Stephen Cole Kleene (*Introduction to Metamathematics*, 1952 — strong three-valued logic $K_3$) and Richard T. Snodgrass & Ilsoo Ahn (*A Taxonomy of Time in Databases*, SIGMOD 1985 — two-clock bitemporal semantics).
