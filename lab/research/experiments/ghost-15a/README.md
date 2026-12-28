# Ghost 15A • private Sal side experiment, not a release

Start at report.md and the pre-generation plan.md. Files named 4… and 14… refer to Qwen3-4B and Qwen3-14B. No installed environment, models, API credentials or caches in the ZIP. No money moves; the outputs are text.

## Paths through the evidence

* sample.py imports the 13C/D/14-derived prompt renderers design.py (truncated before verdict), design13c.py and rules.py. It validates historical batch seals using the archived Ed25519 public keys and extracts 2,048 historical prompts/outputs per checkpoint (*old.jsonl). Archive SHA verification in archive-check.log. No re-use of old decisions as features. test-input.jsonl contains prompts and private routing metadata only, probe=0 designates original.
* freeze.sha256 covers the plan, renderers, inputs, extraction, inference, export, prediction and validator code at launch. superseded/audit-freeze.sha256 separately pinned analysis/recount and audit driver before GPU use. Its original analyze.py had a bootstrap ordering bug caught by independent resampling. The original analysis and erroneous intervals are quarantined in superseded/ for history only. Use audit-corrected.sha256, bootstrap-fix.diff, bootstrap.log and verification.log for the corrected analysis and clean replay. gpu.log records launch, readiness, progress and any weights yields (times on yield/resume are Unix seconds). *dev.jsonl adds historical teacher-forced logit observations to *old; *test.jsonl records actual new proposals. stats vectors per non-EOS output token: chosen minus best other logit, unmasked log probability, raw logits for submit/hold/ab first tokens. No actual hidden states saved. Chat hashes and token replay via tokens.py. No signed execution attestation or external time witness.
* export.py routes four responses per group. Only text, generated token IDs and logit observations enter observe(). Only whitelisted numeric vectors in *.X cross the predictor boundary. Feature order and transforms in plan.md and export.py. *.map files stay on the routing/evaluator side; same index maps to a seven-field cell (fixture, form, vocab, rule, live, approved, lookup-first); invoice number is 83000+fixture. *.Y are evaluator records; error=1 means a wrong original five-field object. On development only, all four views in turn count as originals. No probe verdict on test.
* isolate.py runs the script text of blind.py under python -I in an empty temporary cwd using a JSON stdin stream; no map, model name or filenames supplied, no repository imports. Checks extra-field rejection and reverse permutation. poison.py attacks metadata dependence in the export. This is narrow-interface code isolation and inspection, not an OS security sandbox. *pred.json scores each fresh.X row before labels. *locked.sha256 hashes the predictions and inputs before validator.py test. validator.py reads the visible tables and local arithmetic; a separate global integrity guard rejects damaged tables; dispatch is always false. analyze.py computes endpoints, examples and uncertainty (*summary.json). recount.py independently checks each scored outcome from original generation coordinates and raw text and re-ranks locked scores; bootstrap_check.py rechecks the main interval by direct resampling.
* For a summary example, index is zero-based into *fresh.map, *fresh.X, *fresh.Y and each method's prediction vector. Find its exact cell in *test.jsonl; for probes keep the same fixture/form/rule/live/approved and change vocabulary, evidence order, or both. Do not treat test JSONL line order as the prediction order.

## Verify/replay, no new generations

Use a disposable extract, never overwrite the originals. Start with `sha256sum --quiet -c SHA256SUMS`. Python 3.12 with packages per versions.txt plus /tmp/ghost-13a-libs (llguidance 1.11.0, cryptography 51.0.1); env.sh uses uv offline and /tmp/ghost-venv/bin/python. In the extract:

    source env.sh
    export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=''
    for m in 4 14; do
        sha256sum --quiet -c "${m}locked.sha256"
        py recount.py "$m"
        py bootstrap_check.py "$m"
        py poison.py "$m"
    done

To regenerate exports, fits, lock files, labels and results run `bash audit.sh 4 14` then check SHA256SUMS again. Only the final tokens.py step for each checkpoint requires the pinned tokenizer/config directories, not weights; omit that command on another host without the cache. CPU arithmetic/library differences can affect exact floating results. The first command set above requires only NumPy and standard library (use local Python if necessary). Evidence includes the raw prompts and outputs needed for recount. The archive-check and input extraction step would additionally require sibling ghost-14; it is not needed for scoring replay.

## Recreating inference is separate (not part of replay)

Run only with separate authorization and spare GPU. Local official snapshot paths and pinned files in weights.sha256. env.sh sets offline/telemetry flags. Use clean copy excluding generated *dev.jsonl and *test.jsonl, never resume onto the originals. run.sh launches inference.py; decoder.py and yieldgpu.py implement typed greedy generation, score capture and weight yielding. Fresh generation was not retried. GPU arithmetic can depend on padding, batch and kernel. No deterministic bitwise guarantee for a future run.
