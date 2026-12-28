# Vitryc 0.24 · What should we change?

Private preview, local shadow review only. No new model inference, prospective customer data, live authorizations or participant recruitment. This integrates work from five roadmap areas; it does **not** certify all five future releases.

## Use playback to pick the next intervention

[Session report and examples](Playback-89.md) · [per-session data](../reports/playback-89.json) · [persistent task demo](Tasks.md)

In 256 archived synthetic invoice sessions there were 254 proposals and two caps. Among 88 wrong answers, contradictory evidence reached the proposal input in 58, reached the inbox only in nine, and stopped at the backend in eight. Thirteen lacked a decisive live contradiction. Check input assembly and delivery in those 17 cases before testing a more expensive model. For the 58, hold the input fixed, check field extraction, and compare prompt or model changes against the same examples. These are intervention targets, not estimated fix rates. In particular, 99 correct proposals missed a required process step and 39 process-compliant proposals were wrong. Score outcome and procedure separately.

A task timeline distinguishes when a fact occurred, when it became available, when the host saved it and which revision was used. This is the practical meaning of playback here, not a claim to reconstruct internal model reasoning. A normal task is not evidence of what the model saw. The archive analysis goes further only because those records include backend, delivery and active-input boundaries.

## Evidence sufficiency, not independence by counting sources

[Reproducible masking results](../reports/sufficiency-89.json). Hold the model replies, expected case and revision fixed; remove selected authoritative comparison values. No new sessions. An absent reference did not become a passing comparison.

| Reference kept | Wrong flagged / 88 | Wrong deferred | Correct cleared / 166 |
|---|---:|---:|---:|
| Neither | 0 | 88 | 0 |
| Balance | 32 | 56 | 0 |
| Decision | 55 | 33 | 0 |
| All available | 75 | 13 | 126 |

For this contract one decisive disagreement can refute, but agreement on only one field cannot establish the complete claim. The relative value of the second observation depends on acquisition order. These are simulated omissions on correlated historical tasks, not measured API savings. The task planner computes a minimum-cost permitted cover of current requests or a smallest reproducing record subset within explicit bounds. Source independence remains an operational premise. The new witnessed consumption route requires an extra signature over the independent counts and scope, persists prior heads and rejects reused challenges in the same journal; the [wrong-count counterexample](Signed-sources.md) still matters.

## What passed and what did not

- [Graph parity](Graph-parity.md): standalone Node, 58,510 snapshots matched Python including five synthetic nonpayment domains and 18 negative wire controls rejected. This tests policy replay, not unseen model performance or all SDK semantics.
- [Operational profile](Soak-89.md): 1,440 mixed commits and 1,452 total versions validated. [Follow-up run](../reports/admission-89.json) with bounded per-process FIFO scheduling preserved recovery, but **missed latency targets**. Not an hours-long reliability study. No tested PostgreSQL service, distributed coordination or production SLA.
- [Governance](Governance.md): durable pending approval intent and explicit `policy-recover` tested at interruption boundaries. This is reconciliation across resources, not one filesystem/SQLite transaction or proof against power loss.
- [Pilot accounting](Adoption-89.md): offline paired scorecard measures review work, infrastructure, integration, evidence cost, interventions and error gates from supplied data. Sample is illustrative and returns hold. No realized savings or pricing claim.
- The installed wheel passed SDK/CLI, pinned recovery, task playback, witnessed consumption and POSIX resilience checks on Python 3.9, 3.13 and 3.14. Host regression suite: 227 tests. Version upgrade and fallback constraints: [migration](Migration.md).

## Reproduce locally

```sh
python3 -B -m examples.task_playback
make audit-playback
make release-check RELEASE_FLAGS="--resilience --sources"
# Optional bounded local storage exercise; measurements vary
python3 -B -m tools.check_soak
```

## Before adoption

1. Obtain permission, independently collected close records and frozen unseen nonpayment cases. Record delivery and input assembly, not just tool calls. Freeze the native comparison, accuracy gates and model budget before running any candidates.
2. Measure actual integration and reviewer time with independently labeled cases, including reopened work, false accusations, incorrect clears, unresolved cases and intervention costs. Follow the paired pilot protocol. A budget owner decides whether to repeat.
3. Validate a storage-provider boundary and migration/rollback against a dedicated PostgreSQL instance only if needed. Stress backlog, CPU, disk and lock time under a declared service budget, including long soak and power disruption. Do not represent this preview as a multi-host authority.
