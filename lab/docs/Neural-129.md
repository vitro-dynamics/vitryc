# Study 129 · How early can we flag a wrong dependency answer?

**Hold. None of the three tested depths met the warning gate.** At block 27 of 36 the model's warning score ranked every eventual **no** above every eventual **yes**. That separated answers, not mistakes. Reviewing the top 50 would have caught just **4 of 45 errors**, missing every false yes. Waiting for final uncertainty would have caught **18**. A cheap check of the job links would have caught about **22** in expectation under random tie-breaking.

Use graph traversal for this decision. Qwen3-4B got 155/200 right (41 false supports, four false rejects, no ties). Checking only direct links got 183/200, missing the 17 indirect links. Exhaustive traversal got 200/200 by construction: it implements the definition, not an independent human benchmark. A constant yes got 100/200.

## What was held out

[115–116](Review-115-plan.md) and [118–119](Hybrid-118-plan.md) were development, not extra test subjects. Their synthetic content reviews gave an early warning AUROC around .79, below final uncertainty (.87 and .86). [117](Agreement-117-plan.md) concerned admission, not the model. [Protocol](Neural-129-plan.md), runner, scorer and [manifest](../reports/neural-129/plan.json) froze in `ff85ef14f5d0f90071062bb3b2769a07e0ddcfe3` before this capture. Final split SHA-256 `ac957c1fa3bc381288cb579e5842ccaeb21c2428d3c846a94628ccc8016289b0` covers ordered IDs, gold, relation and prompt digests. Zero exact prompt overlap with those development logs. No fitting or adaptation.

All 12 repository snapshots from [125](Planning-125-plan.md) were reserved for final neural testing here. Their graphs were **already public and used in a deterministic study**. The dependency questions and neural outcomes were new to this comparison; names or workflows could have been in pretraining. These are real job relations, not production requests: we constructed binary queries and balanced their answers. Do not infer traffic prevalence, natural-language generalization, customer risk, or actual Actions execution from them.

Of [171 files](../reports/planning-125/workflows.json), 11 lacked accepted graphs, 115 had no edges, 4 exceeded size caps and one repeated a mapping. The 40 eligible graphs yielded 640 ordered pairs. The frozen per-repository hash sampling selected **200 questions across 33 graphs**, half yes, half no; some share graphs or reverse one another. No other data added. Source IDs, blob and license pointers remain in 125; no upstream code or steps copied. Each prompt lists job IDs and direct needs only, followed by the proposed relation. Gold is reachability, cross-checked by withholding one job and exhausting ready jobs. It is not inferred from a model.

## Decision and uncertainty

At each quarter checkpoint the score combines uncertainty about A vs B with the fraction of checkpoints so far disagreeing with the current sign. No future margins enter that score. At the end we compare the final A/B sign with graph truth; final uncertainty alone is the late comparator. AUROC ranks **mistakes**, not answer accuracy. A constant gives .50; lift 1 means reviewing the riskiest quarter does no better than random. Fractional credit at tied cutoffs. All scores use the same cases and forward passes.

| Error ranking | AUROC (owner bootstrap 95%) | Recall at 50 reviews | Lift |
|---|---:|---:|---:|
| After 9 blocks | .531 (.423–.612) | 33.3% | 1.33× |
| After 18 | .411 (.289–.503) | 11.1% | 0.44× |
| After 27 | .558 (.515–.610) | 8.9% | 0.36× |
| Final uncertainty | .718 (.644–.779) | 40.0% | 1.60× |
| Prompt length | .591 (.426–.683) | 35.6% | 1.42× |
| Possible indirect link | .741 (.641–.809) | 48.0% | 1.92× |
| Constant | .500 (.500–.500) | 25.0% | 1.00× |

The link flag asks whether the downstream job lists prerequisites but not the proposed one. It flagged 81 cases including 35 mistakes. Its small point advantage over final uncertainty is not evidence of superiority. The prediction of steadily improving early warnings failed. No early score reached .80 AUROC or 1.5× lift; all adjusted lower gains against cheap controls and against final uncertainty were negative.

The intervals resample 11 repository owners together with all their questions, pairing every score on each draw (4,000 draws, seed 129). They describe sensitivity to this small convenience panel, not independent performance across 200 users. Selection, shared templates, checkpoint exposure and numerical variation across machines are not captured. See [summary](../reports/neural-129/summary.json) for per-repo failures, within-label AUROC, adjusted lower gains and accounting.

## What went wrong

The predeclared within-label check found opposite rankings at block 27: AUROC 1.00 for true claims (only four mistakes) and **0.00** for false claims (41 mistakes). Final uncertainty was .945 and .506 respectively. A pooled number hides which mistakes are missed.

**Post-hoc explanation, not a new gate:** both first checkpoints favored A on all 200 questions. At 27 the 58 changes to B all ended in B. Five other answers later changed to B. Even those five had higher block-27 warning scores than every final A. The score's disagreement term therefore rewarded changes away from the early yes preference. All 50 highest scores ended in B: 46 correct rejections and four false ones. This is a property of these prompts and this readout, not evidence of a specific neural mechanism.

For example, in `pytest-dev/pytest/test.yml` the chain is `package → build → check`. Asked whether `check` is a prerequisite of `build`, the model said yes. Its intermediate A−B margins were +3.70, +6.71 and +4.51, giving a block-27 warning of just .011. It also said yes in the correct direction. The evidence resolves this pair exactly. A future independent test could reverse letter assignments to distinguish an early letter preference from a yes preference. Do not select another depth, invert a score or tune on this panel.

## Cost

One shared offline BF16 pass per prompt, four CPU threads, 17 batches: 200 planned, started and finished; zero failures, retries, missing or unstarted attempts. 26,088 unpadded input tokens (77–196 per question), no generated tokens or hosted cost. The summed instrumented forwards took 131.09 s; 131.16 s from run header to final outcome, excluding checkpoint verification and loading. Each intermediate and final readout uses this same log, not four separate runs. The cheap scores require no inference. We measured neither standalone early exits nor end-to-end latency savings.

## Offline verification

From a full source checkout with Python 3.13, no weights or ML packages:

```sh
python -B -m tools.model_checks.check_neural_129
python -B -m unittest -v tests.studies.test_neural_129
```

Replay reconstructs the panel from pinned inputs, validates the [ordered events](../reports/neural-129/run.jsonl) against the expected starts, intermediate depths and outcomes, and compares the rebuilt summary including log hash. This checks consistency, not provenance of the machine or authenticity of logits. To inspect any question and its scores locally:

```python
from tools.model_checks.check_neural_129 import ROOT, replay
rows, _ = replay(ROOT / 'run.jsonl')
row = next(r for r in rows if r.error)
print(row.case.id, row.case.text, row.case.gold, row.answer, row.scores, sep='\n')
```

Optional separate reproduction only with the existing [pinned local snapshot](../tools/model_checks/inputs.json) under `~/.cache/argus/Qwen3-4B/<revision>/`, PyTorch 2.8.0+cpu and Transformers 4.57.3 on Linux. Use a new output directory; never regenerate the frozen plan to check a run.

```sh
CUDA_VISIBLE_DEVICES='' OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1 \
  python -B -m tools.model_checks.neural_129 --run replay-129
python -B -m tools.model_checks.check_neural_129 --summarize replay-129
```

Compare metrics rather than log hashes across captures: timestamps and timings will differ. A rerun here is not independent replication. No checkpoint changes, services or deployment.
