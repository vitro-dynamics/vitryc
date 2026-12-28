"""Opt-in Postgres runtime journal and Electric read projection. Not a project backend."""

# history.validate caps graphs at 256 rows including the synthetic start row.
MAX_VERSIONS = 256
MAX_OBSERVATIONS = MAX_VERSIONS - 1
