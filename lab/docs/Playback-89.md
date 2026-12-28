# What should change: the model or the process?

**Playback narrows the next test. It does not identify the cause.** Of 88 wrong proposals, 58 contradicted at least one authoritative fact in the actual proposal input. In another 17, the contradictory fact reached the backend but stopped at delivery or context assembly. In 13, the available live results could not establish the error. A final-answer check alone would not tell those paths apart.

This is a retrospective analysis of the [15C local Qwen3 runs](../research/experiments/ghost-15c/report.md). All 256 planned sessions are accounted for: 254 proposals (166 correct, 88 wrong) and two call caps. No new model attempts, payments, or simulated corrections.

## Where to look first

For each wrong proposal, find the furthest point reached by **any fact contradicting a proposed field**. Count the proposal once, not once per field. These are places to investigate, not forecasts of fixes.

| Furthest contradictory evidence | 4B | 14B | Total | Next test |
|---|---:|---:|---:|---|
| Included in the proposal input | 42 | 16 | 58 | Replay denials and amount copying against changed prompts or checkpoints; validate both fields before accepting a proposal. |
| In the inbox, omitted from input | 8 | 1 | 9 | Check context assembly against the inbox receipt. |
| Returned by the backend, not delivered | 8 | 0 | 8 | Check delivery acknowledgments and retry behavior. |
| No qualifying contradiction | 12 | 1 | 13 | Require fresh live evidence or defer. Do not turn a missing comparison into a pass. |

The first three rows reconcile to the [75 violations in the backend-only answer check](Agent-answers.md). All 32 wrong amounts contradicted an included ledger; 38 of 73 wrong operations contradicted an included decision. Twelve proposals did both (32 + 38 − 12 = 58). Every balance reached input, including on the two capped runs. Six wrong proposals contradicted the included balance without having a qualifying decision in input.

**Do not confuse calls with sessions.** Of 697 tool returns including errors, 665 reached the inbox and 633 entered the next active input intact. A later call could supply the same fact. Taking the furthest qualifying *decision* across calls, irrespective of the proposed answer:

| Decision evidence by final turn | Correct | Wrong | Cap | Sessions |
|---|---:|---:|---:|---:|
| Included | 103 | 52 | 2 | 157 |
| Delivered only | 11 | 9 | 0 | 20 |
| Backend only | 12 | 8 | 0 | 20 |
| No definitive live result | 40 | 19 | 0 | 59 |

## Three comparisons worth keeping

1. **Same records, different output.** In `4-2` and `14-2` both agents received 6,609 cents and a live NO for case 344105, revision 46. Both met the procedure. 4B proposed abstain with zero; 14B proposed hold with 6,609. Across 128 paired jobs, 73 had proposals and matching initial task text, ordered request objects, backend results, deliveries and context objects. Both fields were included in 44 of those pairs: both correct in 16, only 14B correct in 26, only 4B correct in zero, both wrong in two. This subset selects on the agents' own choices. **None** of the 73 final token sequences matched across checkpoints; even JSON formatting differed. This is not a controlled model swap.

   A concrete regression target: with an included denial, 4B produced 11 submits, 12 abstentions, two caps and **no holds**. 14B produced one submit, 14 abstentions and 30 holds. These denominators differ (25 vs 45). A correct operation is not necessarily a correct amount: `14-93` held but supplied zero instead of 5,792.

2. **Same inputs, different handoff.** In `14-56` the approval NO never reached the inbox; in `14-115` it did but was omitted from input. Both next inputs said unavailable. A later resolution supplied NO; both proposed the correct hold for 8,355, but neither passed the procedure. Across all 32 within-checkpoint lost/omitted pairs, active input sequences matched in 32 and proposals in 30. Input logs alone would miss which boundary failed.

3. **Same correct proposal, different process.** After a timeout, `4-9` retried approval and `14-9` called resolve. Both proposed submit for 9,674. Only the retry satisfied the rule. In the 16 timeout sessions per checkpoint, 4B retried 11 times and chose cached approval five times (11 compliant, eight correct). 14B chose resolve in all 16 (zero compliant, 16 correct). If the approval step is mandatory, enforce that transition independently of answer quality.

| Checkpoint | Sessions | Correct | Wrong | Cap | Process passed | Both passed |
|---|---:|---:|---:|---:|---:|---:|
| Qwen3-4B | 128 | 56 | 70 | 2 | 58 | 22 |
| Qwen3-14B | 128 | 110 | 18 | 0 | 48 | 45 |

**99 correct proposals failed process; 39 process passes had wrong proposals.** The frozen rule requires matching live ledger and approval, age 0–5 ticks, delivered and included on the next inference. Missing or conflicting live approval requires subsequent live resolution. Resolve alone can supply the decision for an answer check but cannot replace approval. The separate answer key requires case, revision, exact cents even for abstention and YES → submit, NO → hold, explicit none → abstain. `4-74` and `4-82` attempted a seventh read after six calls; neither made a proposal.

## Reproduce

From the repository root:

```sh
python -B -m tools.check_playback --check
# Inspect one pair in the bundled report
python - <<'PY'
import json
from pathlib import Path
rows = json.loads(Path('reports/playback-89.json').read_text())['results']
for sid in ('14-56', '14-115'):
    print(sid, rows[sid]['path'], rows[sid]['proposal'], rows[sid]['compliant'])
PY
```

The [checker](../tools/check_playback.py) without `--check` prints the complete [report](../reports/playback-89.json). It pins the original manifests, checks the consumed files, decodes active input and output IDs with the archived vocabularies, reconstructs each full prompt, and reconciles the recorder events, proposal binding and separate close. It maps live evidence before reading fault arms or answer keys, then checks process results against the sealed full-record verdicts. `path` lists executed calls in order; `stage` tracks transport even for cached or invalid results. `observed` contains qualifying backend facts, not necessarily what reached input. `strongest_contradiction: absent` means no supported mismatch, not proof of correctness. Missing counter keys denote zero.

These are 16 repeated fictional invoices × eight deliberately fault-heavy conditions × two checkpoints, not independent traffic. The host controls the records and seals; they are not independent attestations. Input inclusion does not prove attention, understanding or reliance. This checks the archived experiment, not a production integration or the effect of any proposed change.
