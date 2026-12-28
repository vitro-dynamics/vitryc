# Studio 126 · Neural investigation

Open `Neural.html` locally. The model views inspect **archived scores**, not live inference or a diagnosis of a customer trace. The known-cause view uses a separate deterministic calibration. No network, weights, model runtime, server or database is needed to explore the file. The Vitryc logo returns to `Studio.html` when the files are together.

## Trace an error in both directions

1. **Layer sweep** opens [study 101](Intervals-101-plan.md), Qwen3-14B. Row 17, column 21 selects decoder blocks 17–21 inclusive, indexed from zero. The recipient says “preserve on denial”; the donor says “preserve on hold”. The experiment exchanged the attention keys and values at that token in those blocks, leaving the recipient text and weights unchanged. The rule says YES means submit. Holding 2,502 cents is contradicted (B). The selected swap turned B into A, incorrectly supporting the proposal. **Reverse direction** shows the correction. Neither direction is a proposed fix.
2. Compare 18–21 (7/8 target directions switched) with 17–21 and 18–22 (both 8/8). **Replication** shows the three intervals actually retested on fresh amounts. Dashes are missing experiments, not zeros. The two shortest discovery ties replicated; that does not identify a unique circuit. No search outside contiguous intervals in 16–23 is implied.
3. **Run comparison** opens [study 97](Transfer-97.md) on 1,637 cents. The proposal asks for **1,638**. The 14B window transfers the wrong answer here too. The four flagged control directions represent **two** affected amount pairs: 1,637 and 2,958. Retain them as regression cases; enforce approval and exact amount independently. Compare the same recipient across checkpoints. Each uses its own depth-relative window. These deliberately selected examples are not a model ranking.
4. **Inspect 4B identity drift** selects `5746-amount/right`. Even without an intervention, replay changed B to A. The entire cached run is invalid for localization; its scores remain visible for debugging. Select 4B **full** to compare the separate 97b execution on the same case. It passed identity but did not reproduce the full target pattern. No run established selective transfer across the study.

The decision is the unique maximum of three logits, **not** generated text. The displayed margin is the expected letter’s score minus its strongest alternative, not a probability. Target exchanges count decisions that changed to the opposite prompt’s identity answer, not necessarily correct answers. Regression and correction compare native and selected decisions against the task label. Control errors count control directions wrong in either of those two conditions. Outside flips compare swapping all other blocks to identity. The archived verification also checks that a full swap reproduces donor identity scores. Missing complements are not evidence of inactivity. If a filter has no matches after a site change, the view returns to All.

## Known causes are a different test

**Known causes** reruns only the [study 102](Calibration-102-plan.md) scorer fixture at build time. Inspect the seeded threshold examples in [calibration.py](../neural_lab/calibration.py), not language-model captures. The scorer found the expected channel on all 16 selective trials and made no selective call on the other 48. In **Collateral**, a channel can transfer the error but fail controls. In **Distributed**, no single channel suffices. In **Clean**, there is no target pattern to localize. The expectation in the table is the set of *selective* channels, not all nonzero connections. This checks the logic on designed examples, not real-model attribution accuracy, training history or a safe edit.

## Reproduce and export

From the full source checkout with Python 3.13 and `tsc` on PATH, choose a new output path:

```sh
python -B -m showcase.neural.build Neural.html
python -B -m tools.model_checks.check_intervals
python -B -m tools.model_checks.check_transfer
python -B -m neural_lab calibrate
```

The build runs both archive audits and checks the results against the saved summaries before embedding prompts and raw log scores. **Prompt, log and replay** shows the model revision, source path, log SHA-256, attempt ID and prompt hash convention. **Export JSON** includes the whole selected panel, even when filtered, plus matching IDs, selected assessment and advice. The comparison view adds the selected case across all six runs. The calibration export instead contains a one-based trial number, both panels’ per-channel counts, expected and selected sets and aggregate results. No export is signed. Keep private; the hashes aid reproduction, not proof of authorship or provenance.

To check the default export against its underlying [log](../reports/intervals-101/intervals.jsonl), save it as `selection.json` and run this from the checkout. For other captures, use the corresponding fixed archive file and `assessment.id`; for an invalid execution the compared condition is identity.

```python
import hashlib, json
from pathlib import Path

view = json.loads(Path('selection.json').read_bytes())
raw = Path('reports/intervals-101/intervals.jsonl').read_bytes()
assert hashlib.sha256(raw).hexdigest() == view['sha256']
case = view['assessment']
for event in map(json.loads, raw.splitlines()):
    if event['kind'] == 'finish' and event['id'] == case['id']:
        scores = event['logits']
        assert scores == view['panel']['rows'][view['caseId']]['scores'][case['comparedCondition']]
        print(event['id'], 'ABC'[scores.index(max(scores))])
        break
else:
    raise ValueError('Missing attempt')
```

Expected: `discovery/b17-21/2502-target-denial A`. For the offline UI smoke check run `node showcase/neural/smoke.mjs Neural.html` with `happy-dom` resolvable or supply an absolute path to its `lib/index.js` as a final argument. Tested with Node 26 and Happy DOM 21.0.4. It executes the trusted build’s inline JavaScript and intercepts downloads; this does not test browser download permissions. Never run it on untrusted HTML.
