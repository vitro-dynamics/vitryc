# Reproduce 18A

See [report](report.md), [protocol](plan.md), [mobile viewer](view.html), [PoC instructions](../../../engineering/README.md). Run from this directory:

~~~sh
sha256sum --quiet -c SHA256SUMS plan.sha256 methods.sha256
uv run --offline --no-project python -B check.py | cmp - check.log
~~~

The primary research runner [capture.py](capture.py) uses the original 02 archive and prompt builder and the engineering hooks. With the pinned checkpoint cached, a prepared GPU interpreter and offline environment from engineering/README.md, run that interpreter on `capture.py NEW_DIRECTORY --swap` to reproduce the primary run. Without --swap it measures only. Compare semantic results, not timestamps. [calls.jsonl](evidence/calls.jsonl) records primary starts/outcomes. The [engineering replay](evidence/engineering-replay.json) uses fixed input tokens regenerated from those prompts; its supplemental projected attention metrics are not part of the original gate. [weights.sha256](weights.sha256) is checked inside the model snapshot directory only. Local checksums are consistency pins, not proof of identity. A compact observer ZIP may omit the earlier archive and its methods-check dependencies; use the full checkout for primary re-generation.