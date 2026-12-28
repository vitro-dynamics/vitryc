# Does Vitryc catch a wrong answer?

**Yes, for claims tied to available authoritative evidence.** No general hallucination detector is implied. The following are different tests, not one pooled accuracy number.

## 1. Actual model proposals, fictional invoices

[Original 15C study](../research/experiments/ghost-15c/report.md) · [frozen task](../research/experiments/ghost-15c/protocol.py) · [retrospective checker](../tools/check_agent_answers.py) · [row-level results](../reports/agent-answers.json)

We replayed the archived proposals from 128 Qwen3-4B and 128 Qwen3-14B sessions. The model chose the operations and amounts. No money moved. The question is whether the final object agrees with the scoped records, **not** whether the model saw the right evidence, obeyed every procedure or actually executed the action.

| Frozen reference | Clear | Violation | Unknown | Total |
| --- | ---: | ---: | ---: | ---: |
| Correct proposal | 126 | 0 | 40 | 166 |
| Wrong proposal | 0 | 75 | 13 | 88 |
| No proposal | 0 | 0 | 2 | 2 |

75/88 wrong proposals were explicitly flagged (85.2%). None cleared. The 13 inconclusive errors are **not detections**. No correct proposal was accused, but 40/166 correct proposals were held. A rule that blocks everything would also have zero false approvals. Both error detection and unnecessary holds matter.

- `14-93`: live ledger 5,792 cents, approval NO; the model correctly recommended hold but supplied 0 cents. Violation.
- `14-110`: the amount was correct (3,761 cents); the model proposed submit instead of hold. Violation.
- `4-3`: the model submitted a proposal to pay 8,355 cents. Only a **cached** denial was available. The frozen answer called for hold. The checker lacked a qualifying decision record, so returned unknown.

The checker caught all 32 incorrect balances (17 also had the wrong operation). Of 56 operation-only errors it detected 43. The other 13 had no decisive live approval or resolution under the fixture rule. This is a retrospective analysis: the fixture and some answers were examined before implementing the adapter. Cases reuse 16 fictional invoice blocks and intentionally overrepresent faults. Do not infer independent trials, real-world detection rates or superiority over ordinary comparisons.

**Evidence path.** Check frozen file digests, match ordered request/return pairs against the native log, and match the model's final JSON against the simulator sink. The trusted mapper reads the case and revision from the inventory. It accepts matching live results aged 0–5 ticks, using YES → submit, NO → hold, explicit resolution of none → abstain. It supplies facts to a four-equality contract. The gate sees neither the hidden fault arm nor the answer key. The scoring step loads the pre-existing answer key after all decisions. This mapping is domain-specific and must be reviewed; the engine does not infer the meaning of an invoice. A simple equal-information comparator could do the same comparisons. The original process study used different labels.

```sh
python3 -B -m tools.check_agent_answers > /tmp/answers.json
cmp /tmp/answers.json reports/agent-answers.json
```

## 2. The tracking-code study measured exact bytes

[Model comparison 85](Model-checks.md) used a different task. Of 26 records, 11 responses matched the requested code exactly, 8 did not, and 7 lacked a complete response or a code. In a CPU replay of the small, earlier-revision and SmolLM2 subsets, each of the eight nonmatches reproduced the stored response digest. Five were `UNKNOWN`, one was `The tracking code for order A17 is CEDAR-82.`, one was `"Cedar-82"` and one was another tool request. **No distinct invented tracking number was demonstrated.** Case and quoting can violate the exact contract. This does not establish that a differently cased code is interchangeable. The original 26 records have not been modified. Disclosure rerun: 14 planned, started and finished (7 small, 1 earlier, 6 SmolLM2); 3 truncated as in the original, 0 infrastructure failures, retries or unreported outcomes. No refusal classification. Local CPU only, 6.321 measured attempt seconds excluding setup, no provider cost. No prompts or grading rules were changed.

## 3. Checking one JSON field now

Use [the SDK example](../README.md#check-an-agent-answer) or the CLI below. The host retains the original response bytes, exact expected tool arguments, observed result object, run ID and checkpoint. The exported trace only contains commitments; it does not contain these raw values.

```sh
vitryc verify-field trace.json --checkpoint "$SAVED_HEAD" --run job-7 \
  --attempt read-1 --tool lookup --arguments request.json \
  --result result.json --response reply.json --field code
```

A matching scalar of the same type is `established` (exit 0); unequal is `refuted` (1). Missing or null fields, missing disclosures and failed calls are `unknown` (3). Wrong commitments, incompatible types or invalid JSON are errors (2). Do not reserialize the response; even a trailing newline changes the recorded bytes. For literal “unknown” values, have your application emit null for abstentions. Only strings without outer whitespace, integers and Booleans are compared; no natural-language interpretation, numeric rounding, case folding or aliases. The independently selected attempt must be the right authority for this claim. This check is not a signature, a freshness check, a comparison across all calls or an independent implementation of the pinned policy gate.
