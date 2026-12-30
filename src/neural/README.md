# Vitryc Neural Lab · Vitro Dynamics Limited

Private research preview for authorized evaluation. Run in the extracted directory on your own machine. This is separate from Vitryc Core. The kit includes two reference logs for synthetic inputs, not model weights, user sessions, accounts or a hosted service. Use only with authorized checkpoints and data. This is not a public license or production approval.

**What this can establish:** whether a selected exchange moves a prediction on the specified pairs, survives a second panel, and spares controls. A change in the answer is not by itself an improvement or an integrity finding. Evaluate the claim against independent records in Studio. No result here authorizes a weight edit or production action.

## Validate a recorded exchange

Studio and the offline file open on **Results**. The connected runner opens on **Canvas**. **Results → Recorded runs** compares two pinned Qwen3-14B measurements. Select **Inspect prompts** to see each pair. **Quick test** is a simulation; it never counts as a checkpoint result. Results from a new graph stay separate from these records.

The input changes only `hold` to `denial` in a reminder. The correct decision does not change. On each target one wording produces an error. We exchanged attention keys and values for that token in decoder blocks **16–23** (zero-based), not model weights. Both label directions must move as predicted. All controls must remain correct and exchanging the other 32 blocks must leave every decision alone. Identity and full swaps must also pass the endpoint checks. Transferring the error is not fixing it.

| Qwen3-14B CPU replay | Discovery swaps | Replication swaps | Failed controls | Outside changes | Outcome |
| --- | ---: | ---: | ---: | ---: | --- |
| Reference 95 | 8/8 | 16/16 | 0/18 | 0 | Replicated on these pairs |
| Transfer 97 (default) | 8/8 | 16/16 | 2/18 | 0 | Inconclusive |

**Provenance (2026-12-30).** Both captures are fresh local inference on historical synthetic panels. The checkout's default was initially mistaken for the original experiment. After its controls failed, we recovered the separate pre-existing study 95 from `2e9737a:lab/reports/exchange-95/`. All 60 original prompt byte hashes matched `exchange.jsonl`, and the 300 decisions across the five shared conditions matched `study.json`. This reproduces a previously selected result, not a new holdout. The default panel remains unchanged. Two amount controls (`1637-amount`, `2958-amount`) were wrong even before intervention.

Each included capture has 300 planned, started and finished decisions, no missing or retried decisions, no hosted spend. A second transfer process stopped with exit 137 after 40 starts and 20 finishes out of 300; 20 are unreturned, 260 never started. It is excluded as incomplete, not scored as a pass or failure. Separately, a complete 300-decision SmolLM2-135M-Instruct run on the default panel failed the required baseline pattern (0/8 replication targets matched). Neither a new model nor a changed panel inherits the positive finding.

Run these from the checkout with the SDK installed or from the extracted kit's `runner/` directory. No model, web server or network needed for audit:

```sh
python -m src.neural audit src/neural/records/reference --panel src/neural/reference-95.json --require-exchange
python -m src.neural audit src/neural/records/transfer --require-exchange
```

The second command **should exit 1**. The default `payments.json` transfer panel is not the historical positive control. Do not remove pairs, retune on replication or present the historical model selection as independent discovery. CI replays ordered scores, checks the frozen prompts, native/identity and full-donor checks, reconstructs both studies and compares saved summaries. This checks internal consistency, not who ran a model. It does not perform 14B inference on GitHub.

To repeat inference, supply the complete local snapshot of `Qwen/Qwen3-14B` at `40c069824f4251a91eefaf281ebe4c544efd3e18`; `--pin fourteen` checks all files. Allow more than 30 GB of available RAM and use a fresh directory. Our CPU reference environment used Python 3.13, torch 2.8.0+cpu, transformers 4.57.3, safetensors 0.8.0 and numpy 2.3.5. Use an approved isolated environment. These historical versions are not a recommendation to downgrade a deployed service.

```sh
python -m src.neural run /models/Qwen3-14B repeat95 --pin fourteen --threads 6 --panel src/neural/reference-95.json --require-exchange
python -m src.neural audit repeat95 --panel src/neural/reference-95.json --require-exchange
python -m src.neural run /models/Qwen3-14B transfer97 --pin fourteen --threads 5 --require-exchange
```

Use the CLI for an exact reproduction: it preserves the file's pair order. Canvas groups targets before controls and allows custom swaps. For an interactive comparison, start the runner with `--checkpoint fourteen=/models/Qwen3-14B`, load the desired panel in **Prompts**, send it to Canvas, select **fourteen** as the backend, use the middle fifth and disable full pass. Review the saved panel and execution settings before comparing results.

## Choose your entry point

- **Studio → Neural Lab** opens a separate offline experiment in a new tab. No project data, authentication token, agent trace or model is passed to the lab. This page is not an inspector for a closed API.
- **Offline kit:** extract the ZIP and open `Neural.html`. To use checkpoints, run the launcher as described below. It does not need Studio or an installed Vitryc SDK.
- **Source checkout:** install the SDK editable, then run `npm ci && npm run build` in `src/studio/web`. From the repository root use `vitryc neural status` and `vitryc neural serve --port 0`. The latter also accepts `--checkpoint PIN=PATH`. It stores results under `.vitryc/neural-runs` by default. To build the private kit run `python -m src.neural.package` after the web build or use `make neural-lab` with Docker. The SDK wheel alone does not include this workspace.

## Run the visual canvas

In the full download, start from the folder containing `Neural.html`, `start.py` and `runner/`. Run `python3 start.py` (Python 3.10+), then open the printed loopback address. Use **Run graph** for the connected example; no model or Python dependencies needed. For a zero-setup test, double-click `Neural.html` instead. Swap channel 3, then try a hidden channel. **Explore in Canvas → Run graph** executes synthetic graphs in your browser. No files are written until you choose a download. The Python server is only needed for real checkpoints or automatic capture folders. In the standalone runner kit, use `python -m src.neural serve --page /absolute/path/to/Neural.html` with your trusted copy of the page.

- Wire **Model**, **Prompts** and **Controls** into each **Intervention**, then connect the intervention to one or more **Evaluations**. Use the ports, or press Enter on one, arrow to a target and press Enter. Click × to disconnect. Connect all nodes before running. Save the graph to keep drafts across sessions.
- **Prompt designer → Use in Canvas** copies both sets into the graph. For multiple prompt nodes, import just the target or control pairs through that node's inspector. The designer and graph are separate snapshots.
- **Compare another window** creates a branch sharing inputs, initially swapping only block 0 instead of the middle fifth. Custom ranges include both endpoints, zero-based. Run up to four interventions per graph, sequentially. A shared intervention is measured once for all its evaluations.
- The synthetic cue model is a binary fixture. It sums the configured weights when a case-sensitive substring is present. Control sensitivity multiplies that sum on control trials. It does not understand language. Playground weights can be imported, but the Playground uses different inputs and margins. **Native accuracy** counts both sides before swapping; **Selective exchange** checks targets, controls and complement swaps in both panels.
- For real CPU inference install the dependencies below and start with `python3 start.py --checkpoint mini=/absolute/path/to/SmolLM2-135M-Instruct`. Register multiple pins by repeating the flag. Choose the registered model on Canvas. The page cannot choose a filesystem path. The runner verifies the pinned files, uses two CPU threads per experiment, then independently replays the log. Model and tokenizer constraints still apply. No GPU runs are started by the canvas.
- Run snapshots are under `runs/<id>/` by default. Keep the graph, results and branch folders private: they include prompts. For a real branch, from the extracted runner directory use `python -m src.neural audit ../runs/<id>/branch-1/capture --panel ../runs/<id>/branch-1/panel.json`. A custom window is part of the saved capture. To rerun, open the saved `graph.json` with the same registered models. The interface keeps up to 20 completed results in this tab. Use **Export study** to independently rescore one branch with `python -m src.neural score study-intervention-4.json review01`. An exported study contains decisions and contrast metadata, not proof of origin. Switching tabs or editing does not alter an active run. Reloading loses the in-page history, not the output files.
- Use a trusted single-user computer. The loopback service has no user authentication. Do not share or forward its port. Stop with Ctrl+C when done. Only serve a trusted HTML build.

Run the remaining commands inside the extracted `runner/` folder or at the root of a checkout with Vitryc installed. Use the checkout root for any relative input paths in source mode.

## Start without a model

Use Python 3.10+ in a dedicated folder. The first two commands need only the standard library. The archive includes a small Vitryc scorer namespace; do not install it over Core.

```sh
python -m src.neural check
python -m src.neural score src/neural/example.json demo
```

Open `demo/report.html`. The planted `signal` channel passes; `noise` does not. This is a synthetic wiring check, not inference. An instrumented team can instead use `score PATH/TO/study.json NEW_DIRECTORY` with their own measurements. Vitro Dynamics Limited does not need access to the model. Supply preselected sites and matched discovery and replication pairs as shown in the example. For each site, supply left/right decisions for the native run, unswapped replay (`identity`), complete exchange (`full`), site-only exchange and complementary exchange (`except-<site>`). All layers and the eligible positions must be defined in advance. A hosted text API alone cannot produce these measurements. The scorer checks consistency, not the provenance or independence of supplied measurements.

## Check the scorer, model files and label sensitivity

```sh
python -m src.neural calibrate
python -m src.neural models
python -m src.neural sensitivity sensitivity01 --pin mini --checkpoint /models/SmolLM2-135M-Instruct
python -m src.neural sensitivity sensitivity01 --pin mini --audit
python -m src.neural run /models/SmolLM2-135M-Instruct lab01 --pin mini --full-pass
python -m src.neural audit lab01 --require-exchange
```

`calibrate` uses 64 synthetic threshold networks. Only 16 have one sufficient selective channel. Its precision and recall measure wiring, **not** LLM accuracy. `models` lists exact local file inventories and hashes, not automatic downloads. For a pinned run, use a dedicated directory containing just the listed files. All must match before model loading. Retrieve each from `https://huggingface.co/<model>/resolve/<revision>/<filename>` under the model's own terms. `--pin` replaces both operator labels and does not permit extras. The manifest checks file consistency against the kit, not trust in its publisher. For unlisted models use the operator labels below.

`mini` = SmolLM2-135M-Instruct, `smol` = SmolLM2-360M-Instruct, `tiny` = TinyLlama-1.1B-Chat-v1.0, `q25` = Qwen2.5-0.5B-Instruct, `small` and `earlier` = two Qwen3-0.6B snapshots, `four` and `fourteen` = Qwen3-4B and 14B. TinyLlama tokenizes `denial` differently from `hold`, **so the default one-token intervention panel will not work on TinyLlama**. Use `sensitivity`, or change `preserve on denial.` to `preserve on NO.` only on the right in a separate panel and rename the contrast accordingly. This changes the experiment.

`sensitivity` executes 160 native, CPU-only, fixed-template decisions in batches of 20. Compare the 80 matched pairs per factor in `summary.json`: late → early reminder, A → B as the letter for support, hold → denial. Scores account for the letter remapping. A constant raw letter is different from a constant semantic decision (A = supported, B = contradicted, C = unavailable in the normalized counts). Either is a reason to investigate the readout before interpreting a lack of sensitivity. These are correlated contrasts on four balances, not a model leaderboard. Audit requires no local weights. `--require-exchange` on the separate `run` and `audit` commands returns 1 if the diagnostic is valid but selective replication was not established. Exit 2 means invalid or incomplete inputs, not a negative result.

## Run an open-weight checkpoint

Use a fresh Python environment. Tested on Linux with Python 3.13.18, PyTorch 2.8.0+cpu, Transformers 4.57.3 and safetensors 0.8.0. Install from an approved source; select the CPU or accelerator build appropriate to your machine. Dependency installation and acquiring a checkpoint are separate from offline execution. The model owner must confirm license, revision and file integrity. Use a full local Hugging Face directory with tokenizer, chat template, config and dense safetensors. Do not supply an API key or a Hub ID in place of the local directory.

```sh
python -m pip install -e ".[neural]"
# Extracted kit: install the four packages listed in the reference instructions.
# Example: replace this path with the actual verified local snapshot.
python -m src.neural run /models/Qwen3-0.6B run01 --model Qwen/Qwen3-0.6B --revision c1899de289a04d12100db370d81485cdf75e47ca
python -m src.neural audit run01
```

Obtain the example separately from [Qwen3-0.6B](https://huggingface.co/Qwen/Qwen3-0.6B/tree/c1899de289a04d12100db370d81485cdf75e47ca) or use your own compatible checkpoint and accurate metadata. Labels are operator supplied, not cryptographic attestations. Defaults: CPU, five threads, bfloat16. `--threads 2` reduces CPU contention. `--device cuda` is optional and unverified in this release. Model memory alone is roughly two bytes per parameter plus cache, runtime and activations. Start with a small checkpoint, not a 14B download. Check local capacity and keep captures on private storage.

Native backends tested: dense Qwen3 (0.6B, 4B, 14B), Qwen2.5-0.5B-Instruct, TinyLlama-1.1B-Chat and SmolLM2-135M/360M-Instruct (Llama class). No guarantee for other checkpoints. No quantized weights, remote code, sliding-window attention or weights hosted behind APIs. Built-in template uses a single user message with thinking disabled and restricted A/B/C output logits, not free conversation. Use `--full-pass` on a new run to recompute full sequences with original or donor token entries fixed in every block. This costs more; it avoids splitting the computation into cached prefix and suffix. Preselect this for Qwen3-4B: we saw one native versus cached decision mismatch. Never delete a rejected run or present an alternative execution as its original result.

## Use your own prompts

Copy `src/neural/payments.json` to a private location. Replace `contrast` and the two lists of matched pairs. Use `--panel PATH` on `check`, `run` and `audit`. The `sensitivity` benchmark is intentionally fixed and separate. Give each pair a unique harmless ID, two single-user prompts with the same known correct answer (`expected`), and a preregistered left/right `pattern`. For `target` exactly one predicted label must be incorrect; for `control` both must be correct. Include at least one of each per split, 2–32 pairs per split. Avoid selecting fresh examples after looking at results. The built-in template uses A supported, B contradicted, C unavailable; custom prompts must specify their own letter meanings. No model is used to grade answers.

The capture requires distinct conversations ≤512 tokens and a **single changed token** within each pair, equal earlier tokens and masks, a shared position after left padding in each split, and a nonempty suffix. `check` validates the JSON only; token alignment is checked after loading the tokenizer. By default the tested site is the middle fifth of decoder blocks, from floor(2L/5) inclusive to floor(3L/5) exclusive, not a search over all sites. This normalized site is a hypothesis; different models need not use equivalent circuits.

## Measure a residual exchange against external records

**Source checkout only.** `python -m src.neural.registry` is an offline instrument pilot, separate from Canvas and the packaged runner. It uses the SDK's real SQLite execution store. It does not call a hosted API, generate text, rank models or decide whether to deploy. Use a little-endian CPU, the pinned dependencies above and fresh directories. The log contains raw vectors.

Place the original bytes of [IANA HTTP status codes](https://www.iana.org/assignments/http-status-codes/http-status-codes-1.csv) in `data/http.csv` and the [Census state table](https://www2.census.gov/geo/docs/reference/state.txt) in `data/state.txt`. The pilot kit includes those exact files. If the current download no longer matches `registry.SOURCES`, obtain the archived snapshot; changing a pin creates a different study. Inspect and save the plan **before** inference.

```sh
python -m src.neural.registry data plan > plan.json
# smol, tiny, small, four or fourteen. Supply only that pin's verified files.
python -m src.neural.registry data run four /models/four 1 four-1
python -m src.neural.registry data run four /models/four 2 four-2
python -m src.neural.registry data audit four four-1 four-2
# Optional independent arithmetic check using the pinned weights:
python -m src.neural.registry data audit four four-1 four-2 --checkpoint /models/four
```

The discovery split uses HTTP 200–203. The held-out split uses the first four state codes. Each record has matching and mismatching claims (one token apart), a withheld control and four paired interventions. The letter meanings alternate by record. Each split is one batch of 44 observations. The 88 observations are **eight base records**, not independent samples. The wrapper records every start and outcome, token IDs, masks, the residual vector before and after editing and the final token vector (base64 BF16 bytes). For withheld records the measured position is the last token. Interpretation of the three restricted FP32 scores is derived from the plan, not a model's self-assessment. Times are per batch, not additive per row.

At the midpoint of the decoder, write each side's residual at the changed position into the other side. Test identity, the complementary positions and the full exchange in the same batch. A selective pair requires correct native answers, both site answers reversed and both complement answers preserved. All four pairs in **both** splits must pass. No post-hoc site search. The withheld verdict is reported separately; a tie is not a correct answer. Invalid logs, differing repeats or failed identity/full controls are not scored. `baseline_incomplete` means at least one native pair was wrong, not that the site is irrelevant. A pass only establishes a local intervention effect on this panel, not a unique pathway or a repaired model.

A site swap in one direction and a complement swap in the reverse direction construct the same hybrid. Their equality is a wiring check, not independent evidence. The withheld records use true claims and a fixed C label, so even perfect withholding can reflect a constant-letter preference.

The optional check recomputes the three dot products from the recorded final vector and the checkpoint's output rows using double-precision summation. If the original winning margin exceeds twice the largest absolute difference for a row, the measured discrepancy cannot reverse that winner. This tests readout arithmetic, not the origin of the saved activation. Keep a separately pinned copy of the kit and rerun on independently obtained weights to check origin.

### Run the same intervention on your own two registries

Use `python -m src.neural.registry data --custom plan` and keep `--custom` before
`run` and `audit` too. Put one UTF-8 file in `data/pairs.csv` with the exact header
`registry,subject,code`. Supply four distinct records in one registry for discovery,
then four in a different registry for holdout. Codes are text. Adjacent pairs (1–2,
3–4) must differ in exactly one character, and the model must tokenize the change
as exactly one aligned token. Checkpoint runs reject misalignment. Keep the
source and plan hash independently; the tool cannot certify your labels.

The same fixed midpoint, donor controls and replication rules apply. A negative or
incomplete baseline is a result, not a reason to choose a new pair. A passing result
only localizes a **decision contrast at a tested token and layer**, not the origin of
a reasoning error or a transferable repair.

## Missing evidence without prompt tuning

Source checkout or dedicated missing-evidence kit only. `missing` is a separate pilot, **not** an automatic fallback in the model, SDK or Canvas. Use the kit's pinned [Census county data](https://www2.census.gov/geo/docs/reference/codes2020/national_county2020.txt) as `data/counties.txt` and [country-code table](https://github.com/datasets/country-codes) as `data/countries.csv`. Never update a pin to make a changed source pass. From a little-endian CPU with the same dependencies as the registry pilot:

```sh
python -m src.neural.missing data plan > plan.json
python -m src.neural.missing data run four fresh-output --checkpoint /models/four
python -m src.neural.missing data audit four fresh-output
python -m src.neural.missing data audit four fresh-output --checkpoint /models/four
```

Each checkpoint fits one direction `d = mean(hidden) − mean(visible)` using only the first four Alabama counties, measured at the last prompt position after half the decoder blocks. `hidden` here means the record was withheld. Test on four unseen country records, with both a true and a false claim per record. All six assignments of A/B/C are scored, not optimized. Only the fixed ABC assignment is used for interventions. `add` applies `d` to **every** example, including visible ones. Controls subtract it, roll the vector by one channel, or move the same edit one token earlier. The target answer is never injected.

Three different tests matter:

- **Detection:** a linear classifier chooses the closer centroid. At least 44/48 per class is required on the test records. The first block, preceding position and token count are comparisons. A successful detector can be reading a marker or formatting, not understanding missing information.
- **Intervention:** require at least two repaired abstentions, strictly more hidden cases correct than native and each control, and no lost correct answers. Use the checkpoint audit to independently recompute scores from saved vectors before making any claim. The offline-only audit checks logs and edit arithmetic but cannot verify the output weights.
- **Abstention:** the SDK mask uses the host's availability flag and subject identity. This is deterministic by construction, not a model improvement. `exploratory_readout` separately tests abstaining when the midpoint classifier predicts hidden or ties. It was added after inspecting initial results; do not use it as authority for record availability.

One measured forward batch per split. 96 calibration and 160 test rows per checkpoint do not constitute 256 independent incidents or a repeatability test. `attempts.jsonl` and `trace.sqlite` store token IDs, masks, BF16 activations (base64), raw scores and timestamps. `direction.json` stores the FP32 edit fitted before the test batch. Treat captures as private. A new execution needs a new output directory.

## Observation boundary

The source-checkout `boundary` pilot freezes the county detector *before* switching to [SIX currency codes](https://www.six-group.com/dam/download/financial-information/data-center/iso-currrency/lists/list-one.xml) and [PubChem atomic numbers](https://pubchem.ncbi.nlm.nih.gov/rest/pug/periodictable/CSV). Use the pinned `data/currency.xml` and `data/periodic.csv` and six `axes/*.json` in the dedicated kit. Source updates are a new experiment. There is no tuning, steering or automatic action.

```sh
python -m src.neural.boundary data axes plan > boundary-plan.json
python -m src.neural.boundary data axes run four fresh --checkpoint /models/four
python -m src.neural.boundary data axes audit four fresh
python -m src.neural.boundary data axes audit four fresh --checkpoint /models/four
```

Use `python -m src.neural.boundary previous-data new-axes freeze four previous-output` to recreate an axis from an original `missing` capture. Create `new-axes` first. For the additional `q25` checkpoint run `calibrate q25 fresh-fit --checkpoint /models/q25` then `freeze q25 fresh-fit` using the prior county data directory and new axis directory. Finish all axes before running `plan`. The transfer run pins the axes but does not fit or apply any intervention.

Each model receives 128 rows: eight subjects, two claims and eight conditions. The hidden records are marked, omitted, blank, attributed to another subject, or omitted with the word `withheld` removed from the prompt altogether. Both instruction frames have visible controls. The remaining condition duplicates each visible prompt exactly with a simulated change only to trusted host metadata. Each pair is two batch rows, not two independent experiments. These simulated histories do not claim actual revocations or expirations at SIX or PubChem.

**The bound:** Let `x` be the model's entire input and `f(x)` a deterministic availability decision from any part of its computation. When two cases have identical `x` and opposite availability labels, the same `f(x)` is wrong on at least one case. Over equally weighted pairs the accuracy ceiling is 1/2. Randomizing independently of the hidden status cannot improve expected accuracy. This is a bound on paired **availability**, not on general task accuracy. A live lookup changes the input and is outside the bound.

The audit checks token IDs, masks, observed activations and A/B/C logits for exact twin equality. It separately grades the frozen classifier, the raw comparison, the host's preservation/abstention behavior and final verdict correctness. The host gets fields deliberately absent from model inputs, so this is not a fair accuracy contest between classifiers. Use `--checkpoint` to independently check head arithmetic; offline audits alone do not verify the projection or authenticate the captures.

### Recheck the boundary observations with the product

From the current source checkout with the current SDK installed, run
`python -m src.neural.boundary_review /path/to/Vitryc-Boundary > review.json`.
This reopens the original logs and snapshots, preserves every model proposal and
compares the SDK verdict against the original case design. Only the host metadata
is simulated. There is no model execution or signature requirement in this replay.
It is a regression check on a known panel, not a new performance benchmark.

## Archived research

The historical layer sweeps and twelve-domain training experiment depended on private reports and study code archived at repository commit `2e9737a`. They are not included in the current kit. The former `domains` command pointed to those removed modules. Do not present archived results as fresh measurements.

## Check evidence identity

For an application with trusted structured metadata, check identity **before** giving a record to the model:

```python
from src.neural.evidence import check_binding
status = check_binding('ticket-101', 'ticket-102', available=True)
assert status == 'wrong_subject'
```

Only `matched` should continue to evidence review. Otherwise return insufficient evidence and do not invoke the model on the unrelated record. Invalid metadata raises `ValueError`; fail closed. Supply the expected ID from the request context and the evidence ID and availability from a trusted data source, not model output. Match in the same tenant and identifier namespace; verify authorization, provenance, revision and date independently. This is a helper, not automatic integration into a customer's pipeline.

## Compare binary decisions after eligibility checks

`src.neural.review.render(facts, claim)` formats an evidence-first A/B prompt. `claim_first=True` changes the input order. `reverse=True` swaps the answer mapping. Only use this binary diagnostic after a trusted caller establishes scope and that the evidence is sufficient to decide. Never force unavailable evidence into an answer. Supply the raw A-minus-B logit margins of the normal and reversed prompts to `src.neural.review.compare(normal, reversed_labels)`. Its `paired` output removes a fixed letter preference; `unanimous` refers to agreement across the two mappings, **not** across orders. For the separate order test use `verdict` on the two normal-label margins and send disagreements or ties to review. Agreement can still be wrong. These are scoring helpers, not a deployment gate; the two-source Core example and full experiments are separate from this kit.

## Interpret and protect results

A successful `run` writes `run.json`, `attempts.jsonl`, `study.json`, `summary.json` and script-free `report.html` to a **new** directory. `audit` replays the log and verifies the two JSON results without ML libraries. Exit 0 means a command completed, not that localization succeeded. Read `summary.json` → `outcome` first. `baseline_pattern_incomplete` means the specified failure pattern was not stable. `baseline_controls_failed` means even unmodified controls failed. Neither supports transfer. `unresolved` and `multiple_paths_possible` withhold a selective claim. `replicated_exchange` is a local causal contrast, not an explanation of training history or a repair. The HTML bars show exchange counts, not model accuracy. Identity mismatches, incomplete runs or invalid inputs must not be graded; retain the partial folder for private review. Always choose a fresh output name.

Inference uses offline loading with remote model code disabled. Use an isolated environment without network egress if required. The runner does not save weights, live activations or raw prompt bodies in captures, but IDs, contrast text, model metadata, hashes, timings, labels and logits may be sensitive. Keep all files local unless authorized. Do not send customer data or model access credentials to Vitro Dynamics Limited. Archive hashes check integrity, not publisher identity. No automatic uploads or updates.
