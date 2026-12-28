#!/bin/bash
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
for f in SHA256SUMS freeze.sha256 methods.sha256 sealed.sha256; do sha256sum --quiet -c "$f"; done
src=$PWD
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp *.py *.jsonl *vocab.json results.txt "$tmp"
cd "$tmp"
models=()
for m in 14 4; do if [[ -f ${m}vocab.json ]]; then models+=("$m"); fi; done
rm cases.jsonl answers.jsonl
python -IB -c 'import sys,runpy; sys.path.insert(0,".");runpy.run_path("protocol.py",run_name="__main__")'
for name in cases.jsonl answers.jsonl; do cmp "$name" "$src/$name"; done
python -B score.py predict "${models[@]}" > predictions.jsonl
cmp predictions.jsonl "$src/predictions.jsonl"
python -B score.py score "${models[@]}" > results.txt
cmp results.txt "$src/results.txt"
python -B recount.py "${models[@]}"
python -B display.py "${models[@]}"
for f in timeline.json paths.tsv; do cmp "$f" "$src/$f"; done
echo 'PASS byte-identical fixtures, predictions, estimates and displays'
