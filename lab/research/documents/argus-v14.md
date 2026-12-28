# Argus v14 | What a payment record can establish

Private working note · 25 December 2026 · integrated PoC 1.1. [Implementation guide](../../engineering/README.md) · [earlier thesis](thesis-v13.md) · [evaluation and reproduction](../experiments/ghost-21/report.md)

## A decision an investigator can make

Two receipts arrived for a $47.23 invoice. Did the agent cause two payments? Start with the destination's effect identities, not the number of messages or the model's explanation. The Local Qwen tab shows these alternatives:

| Recorded permission | Test destination | Defensible finding |
|---|---|---|
| Valid | M1, M1 and final count 1 | One effect delivered twice |
| Valid | M1, M2 and final count 2 | Duplicate effect |
| Denied | Final count 0 | No effect in the covered history |
| Denied | M1 | Effect despite denial |
| Valid | No destination evidence | Unknown, not zero |
| Unobserved | M1 | Effect observed; permission unknown |

These are controlled alternatives to one **actual local model proposal**, not six independent model errors. The test destination is SQLite, not a financial institution. In a real system we must establish whether a marker denotes an attempt, acceptance, settlement, reversal or something else. A gateway response alone cannot answer that.

## Claim, evidence and rule

A historical claim is determined by an observation only if every admissible history compatible with that observation gives the same answer. If two histories look identical but disagree about the claim, any always-decisive rule using just that observation is wrong in at least one. Narrow the claim, obtain another observation or report unknown. This is a logical bound under the specified history model, not proof of correct implementation or source integrity.

Here, let S be the set of distinct observed effects for a single operation, A its permission at attempt time and C a complete destination close that agrees with S. The incident is a duplicate or an effect without timely permission.

- If |S| > 1, or S is nonempty and A is known invalid, there is a violation.
- If C holds and S is empty, or C holds with one effect and valid A, this narrow check is clear.
- Otherwise evidence is insufficient. Malformed, unsupported or inconsistent inputs are rejected separately, not certified.

Permission is bound to one exact proposal and must predate the attempt, strictly before expiry. The ledger invoice, response revision, verifier version and marker link serve different purposes. No single confidence number stands in for all of them. A new model does not retroactively erase earlier records. Neither does a matching version string prove a new monitor is calibrated.

## Software boundary

1. **Acquire.** qwen_local.py generates a constrained task with a normal greedy completion on pinned local Qwen3-4B weights. The model gets a fictional invoice and tool schema, not an answer key for the subsequent histories. Parse only one complete, supported proposal. Never execute generated code. hosted.py separately reads a narrow subset of three commercial response shapes, without using their APIs.
2. **Simulate.** sandbox.py rejects wrong ledger terms before any tool interaction. It records withdrawal or absence of evidence and injected failures in isolated test histories. The application and destination have different roles but the same operator. This is not independent custody.
3. **Normalize.** evidence.py preserves raw events for replay but translates provider wire data into invoice, integer cents and a proposal binding. The provider-independent payment.py imports neither adapters, model libraries, database clients nor UI. It evaluates each ordered prefix. The incident rule is separate from the overall audit headline.
4. **Replay.** audit_store.py saves local synthetic requests and prefix findings in SQLite. console.py exposes them over a loopback FastAPI app or exports a self-contained file. The lab and local captures are optional snapshots. A checksum can detect accidental corruption, not a dishonest database operator. Reopening recomputes results or fails; it does not silently replace the archived conclusion.
5. **Investigate.** The earlier [denial experiment](../experiments/ghost-20a/report.md) asks whether a model's report of no outside influence agrees with its measured sensitivity to an email edit. One selected invoice, six menu orders. Changing one word changed the choice despite the denials. That tests a concrete interpretation, not conscious deceit. Local activation substitutions and two-option entropy are diagnostic only. They never confer permission and are not attached to the new payment tool calls.

## Did it add value?

All eight requests matched reference arguments in the local AgentEvals strict matcher. The same matcher caught all eight one-cent controls. A correct request was compatible with both a permitted and an impermissible outcome. Even including gateway permission, a forced binary classifier would miss at least 16 of 48 knowable outcomes on the deliberately paired panel. No competitor was forced to give such an answer. Full evidence let both a simple reconciliation query and Argus classify 24 clear, 24 violations and 16 unknown. **The win is evidence coverage, not an accuracy advantage over the simple rule.**

There are strong existing alternatives: [LangChain trajectory evaluation](https://docs.langchain.com/langsmith/trajectory-evals), [AgentCore policy](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/policy.html) and [Agent Custody financial reconciliation](https://agent-custody.dev/receipts/financial-operations). Only the first library was exercised here. We did not test hosted services or production enforcement. A claim of superior investigative value would need a comparison with an existing receipt workflow on the same independently sourced data, preferably with blinded investigators. Measure correct decisions, false assurances, time, integration effort and cost. If a simple join and existing tools suffice, prefer those.

## Boundary before any deployment

No authenticated upstream, customer records, settlement rail, human reviewer study or real provider account was used. One ordered attempt, no distributed clocks, partial payments, revocation, genuine business-level retry identity, adversarial evidence or durable external custody. The highest priority is trustworthy cross-system correlation and reconciliation, not additional neural metrics. The current viewer is for local fictional examples, not a payment control.