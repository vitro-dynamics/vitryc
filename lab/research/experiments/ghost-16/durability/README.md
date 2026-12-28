# Reproduce private 16A

Linux, single-threaded CPython 3.14.4 (SQLite 3.46.1 here), standard library only. Run in this directory. No network or deployment. A fresh pass took about 15–22 s on this host. Output filenames must not exist; disposable databases are created here and removed after each world. The logs preserve each complete readback, not database images. Keep diagnostics separate from acknowledgements.

```bash
set -eo pipefail
export UV_OFFLINE=1 UV_NO_MANAGED_PYTHON=1 UV_CACHE_DIR="$PWD/.cache" TMPDIR="$PWD" UV_NO_CONFIG=1
py(){ uv run --offline --no-project --python /usr/bin/python3 python -B "$@"; }
sha256sum -c SHA256SUMS
sha256sum -c protocol.sha256 methods.sha256
for t in main repeat; do
  gzip -dc "$t.jsonl.gz" | py recount.py /dev/stdin | cmp - results.json
  gzip -dc "$t.jsonl.gz" | py pairs.py /dev/stdin | cmp - pairs.json
done
cmp main.jsonl.gz repeat.jsonl.gz
# Fresh pass (one or both)
for t in main repeat; do
  py run.py "$t.jsonl"
  py recount.py "$t.jsonl" | cmp - results.json
done
sha256sum -c traces.sha256
cmp main.jsonl repeat.jsonl
```

Each JSONL line is a world. Case = [mode, first decision, retry order, cut, gap]. Before and reopened are the initial fixture and post-gap readback. Initial and retries each record d, process exit (71 controlled stop, 0 normal), diagnostic, ack (null if absent), and post-exit state. State = tick t, tickets in [decision, operation, reviewer, review tick, assenter, assent tick, inclusive deadline, revoked] order, spent decisions, [decision,operation] markers. Results counters prefixed recovery include all eight submissions after the first process; negative and invalidated are overlapping breakdowns of recovery, not extra submissions. All numbers are per pass.

[Report](report.md) · [Protocol](protocol.md) · [Writer](run.py) · [Standalone recount](recount.py) · [Counts](results.json) · [Order pairs](pairs.json). SHA256SUMS covers distributed files except itself; traces.sha256 covers decompressed logs. Checksums document file consistency, not independent timestamping or authorship.
