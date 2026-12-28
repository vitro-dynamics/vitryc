# Vitryc 0.16: local neural diagnostics

Use `vitryc.probe` (implemented in `vitryc.neural_probe`) with a trusted local PyTorch model you control. The probe
imports PyTorch and NumPy only on entry. Install compatible versions separately
(tested with PyTorch 2.8 CPU). It does not load a model, fetch dependencies, write
files or send observations anywhere.

```python
import json
from collections import OrderedDict

import torch
from vitryc import probe

model = torch.nn.Sequential(OrderedDict([
    ("fc1", torch.nn.Linear(4, 8)),
    ("relu", torch.nn.ReLU()),
    ("fc2", torch.nn.Linear(8, 2)),
])).eval()
inputs = torch.ones(1, 3, 4)
with probe(model, layers=["fc1", "fc2"]) as observer:
    output = model(inputs)
metrics = observer.report()
print(json.dumps(metrics, allow_nan=False))
```

Call `model.eval()` yourself. The context enters `torch.inference_mode()` and
restores the previous mode on exit. As with ordinary inference mode, don't reuse
its outputs for training. The hooks do not replace or modify inputs, outputs or
parameters. They are removed even if setup, measurement or the forward pass fails.
Only a successful exit makes a report available.

For generation loops, `probe(model, layers=..., first_only=True)` samples only the first invocation of each selected layer and ignores subsequent decoding calls. This is an explicit sampling policy, not a measurement of the entire generation. Use a new context per turn. See the [local Qwen experiment](Qwen-agent.md).

For a different question — whether intervening on a particular signal transfers a decision error — see the [matched causal tracing study and source-lab localize command](Localization-95.md). This passive probe does not perform those interventions.

## Reading the report

`metrics["kind"]` is `neural_diagnostics`. Each `metrics["layers"][path]` contains:

- `weight` and `bias` (null if absent): `shape`, element `count`, `dtype`, `l2`
  (Frobenius norm for a matrix) and `sha256` of contiguous row-major bytes in
  native byte order. Compare shape and dtype as well as the digest. These describe
  the selected parameters at hook time, not a checkpoint or the whole model.
- `output_shape` and `last_vector`: `output_rms` is the root mean square across
  output features. `max_abs_residual` is the largest absolute component of
  `y - (W @ x + b)`, recomputed on CPU in float64 from the hook's input and
  parameters. Only the final vector is sampled: `[:]`, `[-1, :]` or `[-1, -1, :]`.
  This can be padding. It is not an average over tokens or batches.

Rounding, mixed precision or earlier hooks can produce a nonzero residual. There
is no pass threshold. No raw tensor values are exported, but shapes, fingerprints
and aggregates can still be sensitive (a scalar RMS reveals its magnitude).
**These are diagnostics, not evidence** of model identity, reasoning, authorization,
execution or a correct result. They do not affect Vitryc decisions or replay.

## Scope and limits

- Use a single-owner, eager model with stable parameters. Pass a list or tuple of
  1–8 distinct, nonempty dotted paths (at most 256 characters each, e.g.
  `blocks.0.proj`). Each must resolve to a different plain `torch.nn.Linear` in
  eval mode and run exactly once via the module call. Missing, skipped, repeated
  or unsupported layers fail rather than yielding a partial observation. Direct
  `forward` calls bypass hooks. Compiled, distributed and concurrent runs are out
  of scope.
- Each input and output width must be 1–16,384; at most 8,388,608 weight elements
  per layer, plus optional bias. Parameters must be contiguous. Accepts nonempty
  dense CPU or CUDA tensors of float16, bfloat16, float32 or float64 and inputs
  of rank 1–3. Non-finite norms, sampled RMS or residuals fail. Unsampled
  activations are not checked.
- The probe reads **all** selected parameter bytes in blocks of at most 262,144
  elements. It indexes the last input and output before copying to CPU, retains
  no tensor in the report and performs reductions and matrix arithmetic on CPU.
  CUDA transfers synchronize and can be expensive. These bounds apply only to
  the probe, not to the model's own inference costs.
