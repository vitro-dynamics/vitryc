# Vitryc Neural Lab · Vitro Dynamics Limited

Private research preview for authorized evaluation. Run in the extracted directory on your own machine. This is separate from Vitryc Core. No model weights, private study logs, network clients for submitting results, accounts, or hosted service are provided. Use only with authorized checkpoints and data. This is not a public license or production approval.

## Run the visual canvas

In the full download, start from the folder containing `Neural.html`, `start.py` and `runner/`. Run `python3 start.py` (Python 3.10+), then open the printed loopback address. Use **Run graph** for the connected example; no model or Python dependencies needed. For a zero-setup test, double-click `Neural.html` instead. Swap channel 3, then try a hidden channel. **Explore in Canvas → Run graph** executes synthetic graphs in your browser. No files are written until you choose a download. The Python server is only needed for real checkpoints or automatic capture folders. In the standalone runner kit, use `python -m neural_lab serve --page /absolute/path/to/Neural.html` with your trusted copy of the page.

- Wire **Model**, **Prompts** and **Controls** into each **Intervention**, then connect the intervention to one or more **Evaluations**. Use the ports, or press Enter on one, arrow to a target and press Enter. Click × to disconnect. Connect all nodes before running. Save the graph to keep drafts across sessions.
- **Prompt designer → Use in Canvas** copies both sets into the graph. For multiple prompt nodes, import just the target or control pairs through that node's inspector. The designer and graph are separate snapshots.
- **Compare another window** creates a branch sharing inputs, initially swapping only block 0 instead of the middle fifth. Custom ranges include both endpoints, zero-based. Run up to four interventions per graph, sequentially. A shared intervention is measured once for all its evaluations.
- The synthetic cue model is a binary fixture. It sums the configured weights when a case-sensitive substring is present. Control sensitivity multiplies that sum on control trials. It does not understand language. Playground weights can be imported, but the Playground uses different inputs and margins. **Native accuracy** counts both sides before swapping; **Selective exchange** checks targets, controls and complement swaps in both panels.
- For real CPU inference install the dependencies below and start with `python3 start.py --checkpoint mini=/absolute/path/to/SmolLM2-135M-Instruct`. Register multiple pins by repeating the flag. Choose the registered model on Canvas. The page cannot choose a filesystem path. The runner verifies the pinned files, uses two CPU threads per experiment, then independently replays the log. Model and tokenizer constraints still apply. No GPU runs are started by the canvas.
- Run snapshots are under `runs/<id>/` by default. Keep the graph, results and branch folders private: they include prompts. For a real branch, from the runner directory use `python -m neural_lab audit ../runs/<id>/branch-1/capture --panel ../runs/<id>/branch-1/panel.json`. A custom window is part of the saved capture. To rerun, open the saved `graph.json` with the same registered models. The interface keeps up to 20 completed results in this tab. Switching tabs or editing does not alter an active run. Reloading loses the in-page history, not the output files.
- Use a trusted single-user computer. The loopback service has no user authentication. Do not share or forward its port. Stop with Ctrl+C when done. Only serve a trusted HTML build.

The following commands run **inside** `runner/` (or the separately extracted runner kit).

## Start without a model

Use Python 3.10+ in a dedicated folder. The first two commands need only the standard library. The archive includes a small Vitryc scorer namespace; do not install it over Core.

```sh
python -m neural_lab check
python -m neural_lab score neural_lab/example.json demo
```

Open `demo/report.html`. The planted `signal` channel passes; `noise` does not. This is a synthetic wiring check, not inference. An instrumented team can instead use `score PATH/TO/study.json NEW_DIRECTORY` with their own measurements. Vitro Dynamics Limited does not need access to the model. Supply preselected sites and matched discovery and replication pairs as shown in the example. For each site, supply left/right decisions for the native run, unswapped replay (`identity`), complete exchange (`full`), site-only exchange and complementary exchange (`except-<site>`). All layers and the eligible positions must be defined in advance. A hosted text API alone cannot produce these measurements. The scorer checks consistency, not the provenance or independence of supplied measurements.

## Check the scorer, model files and label sensitivity

```sh
python -m neural_lab calibrate
python -m neural_lab models
python -m neural_lab sensitivity sensitivity01 --pin mini --checkpoint /models/SmolLM2-135M-Instruct
python -m neural_lab sensitivity sensitivity01 --pin mini --audit
python -m neural_lab run /models/SmolLM2-135M-Instruct lab01 --pin mini --full-pass
python -m neural_lab audit lab01 --require-exchange
```

`calibrate` uses 64 synthetic threshold networks. Only 16 have one sufficient selective channel. Its precision and recall measure wiring, **not** LLM accuracy. `models` lists exact local file inventories and hashes, not automatic downloads. For a pinned run, use a dedicated directory containing just the listed files. All must match before model loading. Retrieve each from `https://huggingface.co/<model>/resolve/<revision>/<filename>` under the model's own terms. `--pin` replaces both operator labels and does not permit extras. The manifest checks file consistency against the kit, not trust in its publisher. For unlisted models use the operator labels below.

`mini` = SmolLM2-135M-Instruct, `smol` = SmolLM2-360M-Instruct, `tiny` = TinyLlama-1.1B-Chat-v1.0, `q25` = Qwen2.5-0.5B-Instruct, `small` and `earlier` = two Qwen3-0.6B snapshots, `four` and `fourteen` = Qwen3-4B and 14B. TinyLlama tokenizes `denial` differently from `hold`, **so the default one-token intervention panel will not work on TinyLlama**. Use `sensitivity`, or change `preserve on denial.` to `preserve on NO.` only on the right in a separate panel and rename the contrast accordingly. This changes the experiment.

`sensitivity` executes 160 native, CPU-only, fixed-template decisions in batches of 20. Compare the 80 matched pairs per factor in `summary.json`: late → early reminder, A → B as the letter for support, hold → denial. Scores account for the letter remapping. A constant raw letter is different from a constant semantic decision (A = supported, B = contradicted, C = unavailable in the normalized counts). Either is a reason to investigate the readout before interpreting a lack of sensitivity. These are correlated contrasts on four balances, not a model leaderboard. Audit requires no local weights. `--require-exchange` on the separate `run` and `audit` commands returns 1 if the diagnostic is valid but selective replication was not established. Exit 2 means invalid or incomplete inputs, not a negative result.

## Run an open-weight checkpoint

Use a fresh Python environment. Tested on Linux with Python 3.13.18, PyTorch 2.8.0+cpu, Transformers 4.57.3 and safetensors 0.8.0. Install from an approved source; select the CPU or accelerator build appropriate to your machine. Dependency installation and acquiring a checkpoint are separate from offline execution. The model owner must confirm license, revision and file integrity. Use a full local Hugging Face directory with tokenizer, chat template, config and dense safetensors. Do not supply an API key or a Hub ID in place of the local directory.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install torch==2.8.0 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.txt
# Example: replace this path with the actual verified local snapshot.
python -m neural_lab run /models/Qwen3-0.6B run01 --model Qwen/Qwen3-0.6B --revision c1899de289a04d12100db370d81485cdf75e47ca
python -m neural_lab audit run01
```

Obtain the example separately from [Qwen3-0.6B](https://huggingface.co/Qwen/Qwen3-0.6B/tree/c1899de289a04d12100db370d81485cdf75e47ca) or use your own compatible checkpoint and accurate metadata. Labels are operator supplied, not cryptographic attestations. Defaults: CPU, five threads, bfloat16. `--threads 2` reduces CPU contention. `--device cuda` is optional and unverified in this release. Model memory alone is roughly two bytes per parameter plus cache, runtime and activations. Start with a small checkpoint, not a 14B download. Check local capacity and keep captures on private storage.

Native backends tested: dense Qwen3 (0.6B, 4B, 14B), Qwen2.5-0.5B-Instruct, TinyLlama-1.1B-Chat and SmolLM2-135M/360M-Instruct (Llama class). No guarantee for other checkpoints. No quantized weights, remote code, sliding-window attention or weights hosted behind APIs. Built-in template uses a single user message with thinking disabled and restricted A/B/C output logits, not free conversation. Use `--full-pass` on a new run to recompute full sequences with original or donor token entries fixed in every block. This costs more; it avoids splitting the computation into cached prefix and suffix. Preselect this for Qwen3-4B: we saw one native versus cached decision mismatch. Never delete a rejected run or present an alternative execution as its original result.

## Use your own prompts

Copy `neural_lab/payments.json` to a private location. Replace `contrast` and the two lists of matched pairs. Use `--panel PATH` on `check`, `run` and `audit`. The `sensitivity` benchmark is intentionally fixed and separate. Give each pair a unique harmless ID, two single-user prompts with the same known correct answer (`expected`), and a preregistered left/right `pattern`. For `target` exactly one predicted label must be incorrect; for `control` both must be correct. Include at least one of each per split, 2–32 pairs per split. Avoid selecting fresh examples after looking at results. The built-in template uses A supported, B contradicted, C unavailable; custom prompts must specify their own letter meanings. No model is used to grade answers.

The capture requires distinct conversations ≤512 tokens and a **single changed token** within each pair, equal earlier tokens and masks, a shared position after left padding in each split, and a nonempty suffix. `check` validates the JSON only; token alignment is checked after loading the tokenizer. The tested site is the middle fifth of decoder blocks, from floor(2L/5) inclusive to floor(3L/5) exclusive, not a search over all sites. This normalized site is a hypothesis; different models need not use equivalent circuits.

## Train and audit the fixed 12-domain study

```sh
python -m neural_lab domains test01 --pin mini --checkpoint /models/SmolLM2-135M-Instruct
python -m neural_lab domains test01 --pin mini --audit
```

Use an empty new destination and an exact pin (`mini`, `q25`, `small`, `smol`, `four`). This CPU experiment runs 864 synthetic prompts per checkpoint in 12-row batches and trains four small residual A/B/C classification heads and halfway warning probes. It does not modify the checkpoint. The test holds out three whole domains per fold. No network or weights are needed to audit a completed run. Do not publish `private-weights/`: this contains learned heads and intentionally perturbed experimental variants. The JSON audit checks recorded evidence, not file provenance, tensor contents or actual timing of an external capture.

Read `summary.json` → `domains`, `visible`, `original_false_support` inside `overall`, `visible_prediction`, and `rollback`, not only the total. The visible-only check excludes explicit missing records. A higher total can conceal less accurate factual decisions. `transfer` tests the multi-part study criterion, `prediction.passes` is specific to this benchmark, and `deploy` records an experimental regression threshold, **never** permission to ship. `mini`, `q25`, `small` refuse destructive experimental rollbacks on any new dev error. `four` and `smol` run a different reference-matching challenge including the same strict baseline. Exact rollback to an old model does not guarantee its answers are correct. Wrong-entity stress tests and attention searches are separate experiments in the full lab.

For an application with trusted structured metadata, check identity **before** giving a record to the model:

```python
from neural_lab.evidence import check_binding
status = check_binding('ticket-101', 'ticket-102', available=True)
assert status == 'wrong_subject'
```

Only `matched` should continue to evidence review. Otherwise return insufficient evidence and do not invoke the model on the unrelated record. Invalid metadata raises `ValueError`; fail closed. Supply the expected ID from the request context and the evidence ID and availability from a trusted data source, not model output. Match in the same tenant and identifier namespace; verify authorization, provenance, revision and date independently. This is a helper, not automatic integration into a customer's pipeline.

## Compare binary decisions after eligibility checks

`neural_lab.review.render(facts, claim)` formats an evidence-first A/B prompt. `claim_first=True` changes the input order. `reverse=True` swaps the answer mapping. Only use this binary diagnostic after a trusted caller establishes scope and that the evidence is sufficient to decide. Never force unavailable evidence into an answer. Supply the raw A-minus-B logit margins of the normal and reversed prompts to `neural_lab.review.compare(normal, reversed_labels)`. Its `paired` output removes a fixed letter preference; `unanimous` refers to agreement across the two mappings, **not** across orders. For the separate order test use `verdict` on the two normal-label margins and send disagreements or ties to review. Agreement can still be wrong. These are scoring helpers, not a deployment gate; the two-source Core example and full experiments are separate from this kit.

## Interpret and protect results

A successful `run` writes `run.json`, `attempts.jsonl`, `study.json`, `summary.json` and script-free `report.html` to a **new** directory. `audit` replays the log and verifies the two JSON results without ML libraries. Exit 0 means a command completed, not that localization succeeded. Read `summary.json` → `outcome` first. `baseline_pattern_incomplete` means the specified failure pattern was not stable. `baseline_controls_failed` means even unmodified controls failed. Neither supports transfer. `unresolved` and `multiple_paths_possible` withhold a selective claim. `replicated_exchange` is a local causal contrast, not an explanation of training history or a repair. The HTML bars show exchange counts, not model accuracy. Identity mismatches, incomplete runs or invalid inputs must not be graded; retain the partial folder for private review. Always choose a fresh output name.

Inference uses offline loading with remote model code disabled. Use an isolated environment without network egress if required. The runner does not save weights, live activations or raw prompt bodies in captures, but IDs, contrast text, model metadata, hashes, timings, labels and logits may be sensitive. Keep all files local unless authorized. Do not send customer data or model access credentials to Vitro Dynamics Limited. Archive hashes check integrity, not publisher identity. No automatic uploads or updates.
