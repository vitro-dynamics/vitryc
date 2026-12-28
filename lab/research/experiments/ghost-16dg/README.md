# 16D–G • local verification

Read [results](report.md) and [protocol](plan.md). Standard Python via uv. Keep ghost-16/ beside ghost-16dg/. The frozen input to F and G is ghost-16/views.jsonl. No model or network.

From the directory containing both:

~~~sh
set -eo pipefail
(cd ghost-16 && sha256sum --quiet -c SHA256SUMS)
(cd ghost-16dg && sha256sum --quiet -c SHA256SUMS plan.sha256 {d,e,f,g}.sha256)
t=$(mktemp -d); trap 'rm -rf -- "$t"' EXIT
cp -R ghost-16 ghost-16dg "$t/"
for x in d e f g sensitivity; do
 (cd "$t/ghost-16dg"; uv run --offline --no-project python -B "$x.py") | cmp - "ghost-16dg/$x.log"
done
cmp "$t/ghost-16dg/costs.json" ghost-16dg/costs.json
~~~

costs.json records session, erased-slot bitmask and six costs in order: fetch-all, chronological, minimax, hindsight, chronological worst, minimax worst. d.py and e.py also define the transition functions tested by g.py. File hashes are consistency checks, not external timestamping. Results use synthetic symbols; no live authorization, real payments or human identities.