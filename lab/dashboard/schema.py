"""The printed schema and the running schema always use the same feature selection."""

from pathlib import Path

_QUERY = Path(__file__).with_suffix(".graphql").read_text(encoding="utf-8")
_WRITE = Path(__file__).with_name("ingest.graphql").read_text(encoding="utf-8")


def sdl(allow_ingest: bool = False) -> str:
    return _QUERY + ("\n" + _WRITE if allow_ingest else "")
