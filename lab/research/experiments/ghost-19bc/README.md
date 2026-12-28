# Reproduce 19B/C offline

[Findings and proof](report.md) · [Locked thresholds](plan.md) · [All metrics](results.json). Run inside `research/experiments/ghost-19bc`. No downloads, API calls or GPU. `PY` must point at a prepared Python interpreter. Stdlib checks need Python 3.12+; only retraining requires torch (recorded Python 3.12.13, torch 2.10.0+cu128, CPU, one thread).

```sh
export PY=/tmp/ghost-venv/bin/python  # or equivalent local interpreter
export CUDA_VISIBLE_DEVICES='' OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
run() { uv run --offline --no-project --python "$PY" python -B "$@"; }
sha256sum -c SHA256SUMS
run ../../../engineering/drift.py                   # 1901: old 7 → new 27
run ../../../engineering/drift.py --check           # 19B regression, incl. rejection tests
run verify.py                                     # 19C stdlib frozen-readout recount
run run.py                                        # retrain and compare exact artifacts
```

`run.py` without flags never writes results. The initial run used `--save` (exclusive creation only). A byte mismatch on a different torch, math library or CPU requires investigation; it is not itself evidence against the algebra. `plan.sha256` and `plan.time` precede implementation; `methods.sha256` and `methods.time` precede the first training run. These are local provenance records, not external timestamps. `SHA256SUMS` includes the engineering script and all files here except itself. [Original CPU log](run.log) · [Retrain and 19B regression](replay.log) · [19C recount](verify.log). Initial five trials took 1.78 s wall including Python/torch startup; 19B regression 0.31 s; 19C recount 0.85 s. No retries or exclusions.

## What each check covers

* `1901.json` through `1905.json` each hold one synthetic network's three tiny parameter tables (`base`, `reordered`, `updated`), the frozen `[slopes, intercept]`, `watch`, `order[new] = old`, and 2,048 held-out `records`. Replace column 1 of each row with −1 and +1 for the two hints; truth is column 0 ≥ 0. The network schema is `rows` (hidden × input), `bias` (hidden), `out` (hidden) and scalar `offset`; activation is tanh. No external checkpoints.
* `drift.py --fixture 1902.json` (use the relative script path above) replays the declared reorder. For another dense tanh layer with the same schema, call `verified_lookup(base, candidate, order)` to get an old-to-new index list or a `ValueError` for incompatible parameters. The helper expects trusted, well-formed snapshots and equality of parsed numeric values. It is not a provenance check. `--check` compares the paired 19B metrics against the torch archive within 1e−10, checks identity lookup and rejects wrong order, duplicate indices, unmodified head columns, changed output bias and real training updates. Python's scalar evaluation can give exactly zero where batched torch has roundoff.
* `verify.py` independently recomputes frozen 19C activations, loss, actions, switches, readout, confusion counts and disagreements with scalar arithmetic. It checks the failures, not just the successful task training. The refreshed and shuffled fits and identity forward control are reproduced by retraining with `run.py`, not by the scalar recount. Same-artifact replay is not outside replication.
* `results.json` uses fractions, not percentages. `switches` counts pairs; `wrong`, `caught`, `false` and flip counts use rows. `probe_acc` is accuracy against the external target, not agreement with actions. `updated` uses the frozen probe, `refreshed` uses a refit. Parameters are restored exactly after 19B before the 19C training stage.
