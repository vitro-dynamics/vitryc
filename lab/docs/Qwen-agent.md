# Vitryc with a local Qwen agent

**The tool ran and replay matched. The answer failed the exact-format check.**
In the [recorded CPU run](../reports/qwen-agent.json), Qwen3-0.6B generated one
valid call (23 new tokens). After the lookup it generated a reply (17 new tokens)
that contained the fictional tracking code but was not just that code. Both turns
ended with EOS, included in those counts. No fallback or second dispatch ran.
An initial run using the checkpoint's sampling defaults had the same negative
result. Disabling those defaults for greedy decoding and repeating the test gave
the same response digest and checkpoint in that initial setup. I then moved the
probe from a separate forward pass into both actual generation turns. All
non-neural event digests stayed identical, including the final answer. Adding a
second diagnostic event changed the checkpoint. This is one fixture, not a success rate.

## 0.17 regression check

A fresh offline CPU rerun of the same fixture after moving modules reproduced all five events, including both neural commitments and the final response digest. The exact-format grade stayed negative. This is a repeatability check on the same input and weights, not another independent test case. To compare two recorded reports, extract each `trace` object and run [trace-diff](Runtime-journal.md#compare-two-observations). That comparison verifies observations, not the response grade.

## Replay without a model

Run `make audit-agent` for a disposable local journal and backup/restore check. It does not rerun the model. For just the neural digests, from the repository root:

```sh
python -B - <<'PY'
import json
from pathlib import Path
from vitryc import verify_neural

r = json.loads(Path('reports/qwen-agent.json').read_text())
t = r['trace']
print(verify_neural(t, r['probes'], checkpoint=t['checkpoint']))
PY
```

Expect five events: prompt diagnostics, one call, one successful result,
second-turn diagnostics and the response. The runner compares the complete replay state to the live observer
using its in-memory checkpoint. The offline check above verifies consistency
with the bundled checkpoint, not independent provenance. It neither invokes the
tool nor verifies the answer grade. The file omits prompts, arguments, result
and generated text. Digests of small known fixtures are guessable, not secret.

## Run fresh (Linux x86-64, Python 3.13, uv)

Fetch the [official model](https://huggingface.co/Qwen/Qwen3-0.6B/tree/c1899de289a04d12100db370d81485cdf75e47ca)
once, about 1.52 GB. Use a dedicated cache directory. No account is needed.

```sh
(
  set -eu
  rev=c1899de289a04d12100db370d81485cdf75e47ca
  dir="$HOME/.cache/argus/Qwen3-0.6B/$rev"
  mkdir -p "$dir"
  cd "$dir"
  for f in config.json generation_config.json tokenizer_config.json tokenizer.json model.safetensors; do
    test ! -f "$f" || continue
    curl -q -fsSL --connect-timeout 10 --max-time 180 \
      "https://huggingface.co/Qwen/Qwen3-0.6B/resolve/$rev/$f" -o "$f.part"
    mv "$f.part" "$f"
  done
)
```

Run from the repository root. Omit `--offline` on the first invocation if uv
needs to install Python or dependencies. Model loading and inference stay local.

```sh
uv run --offline --no-project --python 3.13 \
  --index https://download.pytorch.org/whl/cpu \
  --with torch==2.8.0+cpu --with numpy==2.3.5 \
  --with transformers==4.57.3 --with graphql-core==3.2.14 \
  python -B -m tools.run_qwen_agent > /tmp/qwen-agent.json
```

**Exit 1 is expected for the recorded `not_exact` outcome.** Inspect the JSON:
exit 0 requires an exact answer and matching replay. Setup errors raise rather
than producing a model grade. The [runner](../tools/run_qwen_agent.py) checks
all five SHA-256 digests, loads safetensors with remote code disabled, and uses
four CPU threads, float32, thinking disabled and at most 96 new tokens per turn.
Results can vary with hardware or library versions.

Only a complete, single Qwen `<tool_call>` containing the exact allowed JSON
object can reach `Observer.invoke`. Duplicate keys, unexpected arguments,
other tools and extra text fail closed. The host supplies a fixed read-only
Python callback, never executes generated code, and passes the result back via
the chat template. `Observer.finish` receives the untrimmed UTF-8 reply without
the terminal EOS. A [first-invocation probe](Neural-probe.md) measures the actual
prompt pass of each generation, not every decoding token. It inspects layer
0's query projection and layer 27's output projection (2,097,152 weight
elements each). The largest sampled float64 discrepancy was about 3.22e-6.
These measurements do not attest to reasoning or answer correctness.

[Store and restore the trace](Runtime-journal.md) with the normal project CLI.
The five events are observation steps, not elapsed time. The neural reports
remain separate from the journal and can be rechecked against the loaded trace.
