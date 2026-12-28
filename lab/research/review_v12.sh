#!/usr/bin/env bash
# Work only in a temporary directory; no model, external effect or service.
set -euo pipefail
cd "$(dirname "$0")/experiments"
umask 077
py(){ uv run --offline --no-project python -B "$@"; }
(cd ghost-16; sha256sum --quiet -c SHA256SUMS freeze.sha256 methods.sha256)
(cd ghost-16dg; sha256sum --quiet -c SHA256SUMS plan.sha256 {d,e,f,g}.sha256)
for p in ghost-16/inputs/*; do cmp "$p" "ghost-15c/${p##*/}"; done
awk -F '\t' 'NR>1 {n[$6$7]++}END{print "15C correct V/I, not correct V/I:",n["1V"],n["1I"],n["0V"],n["0I"]; if(n["1V"]!=67 || n["1I"]!=99 || n["0V"]!=39 || n["0I"]!=51) exit 1}' ghost-15c/paths.tsv
(cd ghost-16/durability
 for t in main repeat; do
  gzip -dc "$t.jsonl.gz" | py recount.py /dev/stdin | cmp - results.json
  gzip -dc "$t.jsonl.gz" | py pairs.py /dev/stdin | cmp - pairs.json
 done
 cmp main.jsonl.gz repeat.jsonl.gz)
echo "16A stored readback and repeat verified"
t=$(mktemp -d); trap 'rm -rf -- "$t"' EXIT
cp -R ghost-16 ghost-16dg "$t/"
(cd "$t/ghost-16"; py observe.py > scores.json; py domains.py > domains.log; py recount.py > recount.log; py collisions.py > collisions.log)
for f in views.jsonl scores.json domains.log domains.json recount.log collisions.log; do cmp "$t/ghost-16/$f" "ghost-16/$f"; done
echo "16B/C projections, counts and domain checks reproduced"
for x in d e f g sensitivity; do
 (cd "$t/ghost-16dg"; py "$x.py") | cmp - "ghost-16dg/$x.log"
 echo "$x: output matches"
done
cmp "$t/ghost-16dg/costs.json" ghost-16dg/costs.json
echo "16D–G and post-review checks reproduced"
