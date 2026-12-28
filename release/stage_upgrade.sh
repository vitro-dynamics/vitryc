#!/bin/sh
# Rehearse an upgrade beside the existing deployment. No switch-over or removal.
set -eu
umask 077
if [ "$#" -ne 3 ]; then
    echo "usage: sh tools/stage_upgrade.sh CURRENT_PROJECT NEW_WHEEL NEW_DIRECTORY" >&2
    exit 2
fi
project=$1
wheel=$2
stage=$3
test -f "$project/contracts.json"
test -f "$wheel"
mkdir "$stage"
current=${CURRENT_CLI:-vitryc}
"$current" --project "$project" doctor
"$current" --project "$project" backup "$stage/snapshot"
python3 -m venv "$stage/venv"
"$stage/venv/bin/python" -m pip install "$wheel"
new="$stage/venv/bin/vitryc"
"$new" restore "$stage/snapshot" "$stage/project"
"$new" --project "$stage/project" doctor
"$new" --project "$stage/project" runs > "$stage/restored.json"
"$current" --project "$project" runs > "$stage/original.json"
cmp "$stage/original.json" "$stage/restored.json"
echo "Staged in $stage; original unchanged. Inspect the restored findings before switching."
