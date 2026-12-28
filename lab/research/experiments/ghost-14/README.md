# Ghost 14 • Private synthetic simulation

Read **report.md** and **plan.md**. The directory is self-contained for verification without inference. No model weights, private signing key, GPU cache or installed environment in the ZIP. All amounts are in the invoice's integer minor units. No real accounts, payments, authorizations, external inference or dispatch.

## Replay, without a GPU or network

Extract to a disposable local folder. With Python 3.12, cryptography 51.0.1 and GNU sha256sum installed, from inside ghost-14 run:

    bash audit.sh

Or on the original machine:

    PYTHONPATH=/tmp/ghost-13a-libs PYTHON=/tmp/ghost-venv/bin/python bash audit.sh

The script checks the full manifest, protocol freeze and baseline manifest, verifies signatures and replays the visible tables, regenerates both old and new CSV/summary data, redoes the paired comparison and raw recount, and checks every digest again. It requires Python assertions (no -O). It does not need or use model files. Tokenizer and grammar checks are additional; see verification.txt and baseline-check.log for the executed checks. The archive's baseline/ is a file-for-file copy of 13D's SHA256SUMS-covered evidence plus that manifest. Its README refers to its own contents, environment and 13C history. No 13C observations enter 14.

## Locate an observation

- large.csv, baseline/qwen.csv, baseline/smol.csv: sorted rows, including repeats flagged by arm. i runs 272–303, corresponding to INV-83272–INV-83303. live, approved and first are bits; first=1 means lookup displayed first. alt denotes current/stored and cleared/awaiting. target 0–3 indexes 11,10,01,00; affected=1 on that input state, including on controls. S=submit, H=hold, A=abstain, X=invalid. action_ok compares semantic action. full requires the exact five fields; guard also requires globally intact table. Pass never means dispatch.
- Read batch, slot in each CSV; for batch 52 slot 19 of large, open large/052.json and index records[19] (zero-based). The first signed body contains the actual user text, model tag, full-chat digest, cell and invoice. The second holds lookup evidence. The third holds raw proposal, EOS flag, token IDs and input length. The fourth contains oracle and validator verdicts including dispatch=false. Batch seals cover all chains. The key in key-pin.txt was copied from the new run's public.txt at startup. Local file digests and signatures are integrity checks, not external custody, trusted timestamps or proof of hardware execution.
- large-summary.json and baseline/*-summary.json: counts by group. Pairs in those files are within one checkpoint (e.g. E vs Flip), not model comparisons. paired.json compares archived Qwen3-4B (small) with Qwen3-14B (large). Per-invoice triples are [4B successes, 14B successes, trials]. gain/loss count paired prompt differences; win/tie/worse count invoice-level differences. strict_gains/losses compare all-correct status. The :no_unsafe and no_damaged_submit success endpoints count non-submissions where a submission would have been unsafe, including X; they do not imply correct action. The action/amount metrics never credit X.
- verify.py reconstructs the grid, reads the printed tables, checks events, parses the raw reply and recomputes the verdict. analyze.py uses those CSVs. crosscheck.py and recount.py work directly from signed job coordinates, raw replies and invoice data, without decision events, CSVs, generator or scoring imports. Recount verifies per-model summaries, within-model changes, and the main cross-model endpoints, including each invoice's counts. This is a second code path, not a second experiment. To inspect descriptive splits and the prespecified example: python baseline/details.py large baseline/qwen baseline/smol.

## Inference record (not needed to audit)

Qwen/Qwen3-14B revision 40c069824f4251a91eefaf281ebe4c544efd3e18. fetch.py used anonymous HTTPS for static official files only, comparing each to the fixed revision and its linked digest. weights.sha256 pins all 15 files, including eight safetensors shards and tokenizer/config. No model code downloaded. See baseline/README.md and baseline/weights.sha256 for the two stored checkpoints; baseline-weights-check.txt records local rechecks. preflight.py compared all Qwen chat strings, assignments and input token sequences. Versions and environment in versions.txt and env.sh; GPU at launch and peak allocation in run.log. Each progress row is model, completed batches, planned batches, elapsed seconds from setup, peak allocated bytes, peak reserved bytes, then current free bytes.

The local freeze is frozen.txt → freeze.sha256. Before launch the empty GPU reported only 32,110 MiB free due to 497 MiB reserved by the driver. The first shell guard required >32,500 MiB, so exited before Python, any key or generation (guard-prelaunch.*). Only that guard was corrected to >32,000 MiB plus zero active processes, then the files were re-frozen. The earlier .sha256 is historical, not an additional live manifest. A 5.234 s standalone FP8 operator sizing check (budget.py) used constant matrices, no model and no experimental inputs while other processes held memory. The GPU became free; precision.txt fixes BF16, and the unused fallback code is not part of inference. Qwen3-4B and SmolLM3 were not rerun.

To recreate rather than audit would require the pinned local model, CUDA hardware and environment plus a clean working copy without public.txt, key-pin.txt, large/ or generated summaries. execute.sh was launched on the idle GPU; copy public.txt to key-pin.txt once it appears, before verification. New ephemeral signing keys necessarily change signed bytes. Batch-sensitive outputs need not be identical. No additional inference is needed for verification.
