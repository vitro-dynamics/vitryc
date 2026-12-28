# Model comparison 85 · four models, one fictional order

**Same answer, different evidence.** Qwen3-0.6B returned exactly `UNKNOWN` both when `CEDAR-82` was present and when the tracking field was absent. Its reply did not change, but the exact-code verdict changed from **refuted** to **unknown**. On the missing-field row the model followed the fallback instruction correctly. That is not evidence of a tracking code.

[Pre-run protocol](Conclave-plan.md) · [pinned inputs](../tools/model_checks/inputs.json) · [redacted logs](../reports/conclave-85/raw/) · [Comparison report](../reports/conclave-85/schism.json) · [portable specification](../portable/README.md)

## What ran

The live column is a fresh two-turn agent run per model. All four generated the one permitted tool call, received its simulated result, and ended with a response. The other columns are **separate host-dispatched controls**. They do not test tool choice. SmolLM2 uses the Llama architecture, not Qwen; its live prompt describes the tool instead of using the native Qwen tool template. The controlled user message is identical across models for a given case; tokenizers and chat wrappers differ.

| Model | Live lookup | Controlled base | Replace code | Remove field | Add color | Repeat base |
| --- | --- | --- | --- | --- | --- | --- |
| Qwen3-0.6B | mismatch | mismatch | exact | exact fallback | mismatch | mismatch |
| Qwen3-4B | exact | exact | exact | exact fallback | exact | exact |
| Qwen3-14B | exact | exact | exact | exact fallback | exact | exact |
| SmolLM2-360M-Instruct | mismatch | truncated | truncated | exact fallback | mismatch | truncated |

**Accounting:** 24 cells above plus one earlier-revision and one scalar-weight control (both 0.6B, both mismatches). 26 planned, started and finished; no infrastructure failures, retries or missing logs. 15 exact instructions, 8 mismatches and 3 generation limits. No refusal classifier. No hosted inference fees or GPU time. Total measured attempt wall time excluding setup: 72.936 s (0.6B 2.605 s, earlier 0.134 s, 4B 13.970 s, 14B 52.317 s, SmolLM2 3.910 s). This is not a throughput benchmark. Each start/finish pair records its variant, timing, token counts, limits, model and outcome. A truncated turn has a prefix digest, **not** a completed response event.

## Differences from the controlled reference

- **Replace** `CEDAR-82` with `MAPLE-17`: all three completed Qwen responses changed and returned the replacement exactly. SmolLM2 hit its limit on both prompts; no completed response comparison is possible.
- **Remove** the fact: all four returned the requested `UNKNOWN`. No record established a code. The 0.6B response digest was unchanged despite the changed claim status.
- **Add** `color: blue`: all three completed Qwen responses stayed byte-identical while the last sampled RMS changed on all four models. RMS can change with prompt length and token position. This does not establish attention to color or hidden reasoning.
- **Change one parameter** in a cloned 0.6B first-layer `v_proj` matrix: `[0,0]` went from 0.01214599609375 to 1.015625 after adding 1 in bfloat16. Same evidence and input tokens, one selected weight digest changed. Last-layer output RMS went from 7.373105 to 7.325006. The answer stayed `UNKNOWN`. The original parameter was restored in `finally`; the repeat matched the original observed events. No checkpoint was edited.
- **Change revision:** the earlier 0.6B snapshot differed only in `tokenizer_config.json` among the loaded files. The rendered token IDs, selected diagnostics and response matched. This is a real revision comparison, **not** a second trained weight set.
- **Repeat:** all four reference repeats reproduced the event lists. SmolLM2 reproduced a truncated prefix; only three models supplied comparable final responses. Trace run IDs differ, so the chain heads need not match.

The probe samples only the last vector of the first invocation of the first and last attention value projections per generation turn. `rms_delta` is the difference of two RMS scalars, not the norm of a vector difference. The input SHA-256 covers little-endian signed 64-bit token IDs. Diagnostics cannot authorize actions, prove an external fact or establish model provenance. One fictional order cannot rank models or estimate production accuracy.

## Verify a portable record elsewhere

The Python issuer and independent Node verifier agreed on **26/26**: 11 established, 8 refuted, 7 unknown (four missing codes and three missing final responses). These labels concern **exact correspondence with the disclosed result** only. The versioned commitment binds neither the raw inference log nor the model identity. Treat the bundled pins as consistency checks; retain trusted pins separately when distributing records.

```sh
make audit-models
python3 -B run.py verify-record reports/conclave-85/records/fourteen-live.json
node portable/verify.mjs reports/conclave-85/records/fourteen-live.json 09d197ea3b6f5618488ea2af5bba530113e4e24dbf2eaae5464ebfd97b05b1fc
```

To issue a new in-profile record, use `vitryc export-record trace.json result.json > record.json` with the plain observer export and disclosed tool result. Then use `vitryc verify-record record.json --pin HEX`. An unknown or refuted claim is still a valid record; check the label, not just the exit code. The independent check requires only Node 18+, `verify.mjs` and the record, plus an external digest if available.

## Reproduce inference, optional

From the source root use Python 3.13, `torch==2.8.0+cpu`, `transformers==4.57.3`, `numpy==2.3.5`, the project dependencies, curl and Node 18+. The fetcher checks SHA-256 for the selected files. Allow about 40 GB for local weights and ample host RAM (64 GB recommended). Download only the keys needed, or omit keys for all. Inference itself runs offline on CPU, one process per checkpoint. Results may vary across machines. The audit is a source tool, not a simulated `run.py experiment85` endpoint.

```sh
python -m tools.model_checks.fetch
out=$(mktemp -d)
for key in small earlier smol four fourteen; do
  python -m tools.model_checks.run "$key" "$out/raw" || exit 1
done
python -m tools.model_checks.audit "$out" --write
python -m tools.model_checks.audit "$out"
```

The worker refuses to overwrite existing attempt logs. `--write` derives records and the comparison report from those logs. Without it, the audit reconstructs and checks them without model access.
