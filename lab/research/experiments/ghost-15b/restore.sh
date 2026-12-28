#!/usr/bin/env bash
# From an extraction; never modifies original data.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sha256sum --quiet -c SHA256SUMS
sha256sum --quiet -c protocol.sha256
sha256sum --quiet -c freeze.sha256
sha256sum --quiet -c sealed.sha256
py(){ uv run --offline --no-project python -B "$@"; }
py -V
py recount.py
home=$PWD
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
cp *.py plan.md protocol.sha256 freeze.sha256 cases.jsonl answers.jsonl upstream.sha256 "$scratch/"
cd "$scratch"
py run.py
py transport.py
py score.py > summary.log
py recount.py >> summary.log
py display.py > display.log
for f in capture.jsonl private.jsonl predictions.jsonl sealed.sha256 cells.tsv channels.tsv pairs.tsv timeline.json packet-examples.json display.log; do
    cmp "$f" "$home/$f"
done
cmp summary.log "$home/verification.log"
echo 'Regeneration and recount match: service journals, captures, decisions, tables, packet examples and summaries byte-for-byte.'
