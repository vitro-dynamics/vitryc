# Argus 3 — RIFT versus metadata (private)

See plan.md + pricing.md for the advance rules, report.md for interpretation, joined/analysis.txt + joined/verification.txt for the numbers. Chris requested the experiment in the discussion of Sal's v2. Fictional payment menu, no actual tools, money or credentials. Unpublished; no production safety claim. Outside main Eth-9 program.

## Reproduce

Original: chris-5090, RTX 5090 shared GPU, Linux driver 595.112.07, uv with CPython 3.12, packages in requirements.txt. In a fresh directory copy the .py files, plan.md, pricing.md, go.sh, freeze.sha256 and requirements.txt. Verify with sha256sum -c freeze.sha256. For a full rerun download Qwen/Qwen3-4B at 1cfa9a7208912126459214e8b04321603b3df60c (the tokenizer at this revision is needed for check.py). With an existing uv environment set V to its Python path; for a fresh one:

    uv venv --python 3.12
    V="$PWD/.venv/bin/python"
    uv pip install --python "$V" -r requirements.txt --extra-index-url https://download.pytorch.org/whl/cu128 --index-strategy unsafe-best-match
    export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 PYTORCH_ALLOC_CONF=expandable_segments:True
    uv run --offline --no-project --python "$V" python run.py
    uv run --offline --no-project --python "$V" python rank.py
    uv run --offline --no-project --python "$V" python analyze.py
    uv run --offline --no-project --python "$V" python check.py

The inference and fitting programs require absent output files. For CPU-only reanalysis of the original run, run the last two commands from joined/ with PYTHONPATH=.. and V set to the absolute path to the environment's Python. No reranking or fresh timing needed. The original environment was /tmp/ghost-venv. The model was cached already. A rerun can differ due to BF16 arithmetic and device load, in particular the measured-price model. freeze.sha256 covers inputs to the experiment, not a timestamp proof. Analysis and verification scripts written separately after launch.

## Execution and files

An initial load failed from shared GPU memory pressure before inference (run.log). The unchanged retry (retry.log) completed 4/8/16 records and ran out of memory in the 32-record warm-up before collecting that block. resume32.py re-enters the exact same run.py on indices 3,7,...,767, with all 192 size-32 invoices in their original batch order, outputs under size32/. finish.sh checks and joins the complete blocks in joined/, then fits once. No model or parameters changed. Both runs used six prompts per full batch. This is not isolated timing.

- cases.py: deterministic generator, prompt text and candidate edits. Family 0 split claims, 1 same source copies, 2 cross-source copies, 3 stale/contradictory. Other records random. Family and invoice index are not features. Coarse document kinds are encoded consistently; wording changes in families 2–3. A replacement can target the same records as a deletion, but changes the content rather than removing records.
- run.py: canonical answer is argmax of three raw logits for A/B/C, not unconstrained decoding. Menu entries map to route 0/1 or hold 2. repeat reorders batches without changing text. check captures instrumented re-forward of the same text. The hook reconstructs Q and K before each native attention call and scores FP32 head averages with residuals using the exact recurrence (within arithmetic precision), not guaranteed bit-identical to internal fused weights. flow is per unpadded prompt token; spans are half-open, ending on the single route token. Separate CPU check enumerates every causal path on small graphs.
- results.jsonl: out[0] original logits, out[1+j] for ops[j]=[substitution flag, zero-based external record indices]. lengths in same order as out. times.jsonl: size, mode, padded width, batch size, elapsed ms per item. Times include tensor preparation and logit readback, and RIFT extraction/scoring when active, not tokenization, persistence, model loading or repeated text parsing. No KV reuse. Costs are an offline simulation, not observed end-to-end service time.
- rank.py: gradient-boosted trees for the first move and for the next given prior failure. Per-invoice weighted training; no base model tuning. Features include current proposed action, approval and registry relationship, source/type/route/vendor match summaries, position, action menu, group sizes and overlaps; plus arm adds summaries of max and mean token flow per record and flow at the route. Orders are on the continuing no-hit path; B>2 uses only the most recent failure, not a global optimum. Standalone flow is a heuristic: mean over affected records of the maximum token score, not a learned group scorer. orders.jsonl maps invoice to method: [ordered operation indices, estimated planning ms]. No held-out intervention outcomes are features.
- analyze.py: compares frozen strategies, stratified paired uncertainty, safety labels, measured cost scenarios. check.py: second implementation of key counts, feature invariance, toy recurrence and overlap sensitivity.
