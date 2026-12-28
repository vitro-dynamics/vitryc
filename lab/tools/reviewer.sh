#!/bin/sh
# Run from the extracted project. Prompts use stderr. Never replace an earlier result.
set -eu
umask 077
folder=scratch/reviewer-pilot
mkdir -p "$folder"
case "${1:-}" in
  4|5|6|7)
    file="$folder/session-$1.json"
    if [ -e "$file" ]; then echo "Already collected: $file" >&2; exit 2; fi
    tmp=$(mktemp "$folder/.session-$1.XXXXXX")
    trap 'rm -f "$tmp"' EXIT
    docker compose run --rm -T lab pilot --seed "$1" > "$tmp"
    ln "$tmp" "$file"
    echo "Saved $file"
    ;;
  summary)
    set -- "$folder"/session-*.json
    if [ ! -f "$1" ]; then echo "No sessions collected." >&2; exit 2; fi
    awk 'BEGIN {print "["} FNR==1 && NR>1 {print ","} {print} END {print "]"}' "$@" | docker compose run --rm -T lab pilot-summary -
    ;;
  *) echo "Usage: sh tools/reviewer.sh 4|5|6|7|summary" >&2; exit 2 ;;
esac
