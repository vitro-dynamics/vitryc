# Argus 16 — private research

Start with [theory.md](theory.md) and [report.md](report.md); [16A](durability/report.md) has the restart details. [Scope](plan.md), [prior work](sources.md). No integration, services, model weights or real people. Inputs are unmodified copies of synthetic 15C traces, closes and labels; all results are local.

Offline recount from this directory, Linux with uv and standard Python, assertions enabled:

```bash
set -eo pipefail
sha256sum --quiet -c SHA256SUMS
sha256sum --quiet -c freeze.sha256 methods.sha256
py(){ uv run --offline --no-project python -B "$@"; }
py recount.py | cmp - recount.log
py collisions.py | cmp - collisions.log
(cd durability; sha256sum --quiet -c SHA256SUMS
 for t in main repeat; do
   gzip -dc "$t.jsonl.gz" | py recount.py /dev/stdin | cmp - results.json
   gzip -dc "$t.jsonl.gz" | py pairs.py /dev/stdin | cmp - pairs.json
 done)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cp -r observe.py domains.py inputs "$tmp/"
(cd "$tmp"; py observe.py > scores.json; py domains.py > domains.log)
for f in scores.json domains.json domains.log views.jsonl; do cmp "$tmp/$f" "$f"; done
```

For a fresh process-exit run follow [durability/README.md](durability/README.md) in a disposable copy. Hashes document consistency, not independent timing or authorship. The separate 16A protocol controls 16A; plan.md controls B and C, stored freeze.time was written shortly after making the plan digest. Methods fixed before scoring. Recount and the explicitly exploratory collisions analysis were written after scoring. No combined performance rate or PoC.

views.jsonl: one row per session. Index m in views erases call j when bit j of m is set, zero-based in time order. Each five-character string denotes refuse, slot, operation, bit, and exact verdicts (V verified / I violated / U unknown). For intact slots the exact category remains. A hyphen in word means no credit. The code uses full observed slots only to construct these experimental views. domains.json records actual partitions, response flags and the bad domain tested. Auxiliary tests of the human guard exercise Boolean combinations, not observed actors.
