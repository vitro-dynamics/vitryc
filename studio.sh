#!/bin/sh
# Compatibility entry point for private Studio workspaces. See make help.
set -eu
cd "$(dirname "$0")"
umask 077
case "${1:-}" in
  build)
    make setup
    exec make studio ;;
  check)
    if [ "${2:-}" = --live ]; then exec make test-electric; fi
    exec poetry run python -B -m unittest discover -s tests/studio ;;
  example) shift; exec poetry run python -B -m src.studio.example "$@" ;;
  *) exec poetry run python -B -m src.studio --config "${VITRYC_CONFIG:-vitryc.json}" "$@" ;;
esac
