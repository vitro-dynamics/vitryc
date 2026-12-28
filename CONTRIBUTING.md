# Contributing to Vitryc

## Working in the full repository

- Use `make setup-core` for SDK-only work or `make setup` for Studio. Use `make setup-integrations` for the full Studio, MCP and graph integration suite. All setup targets sync the same environment; rerun `make setup` to switch back from SDK-only work. Poetry selects Python 3.12 and installs the locked tools.
  The editable install uses setuptools’ package mapping in `pyproject.toml` to expose
  `src/engine` as `vitryc`. Use the Make target rather than bare `poetry install`,
  which looks for a directory named after the distribution. The browser uses `npm ci`.
- Follow the dependency direction: Studio → engine → Python standard library.
  Domain rules and replay belong in the engine, HTTP and PostgreSQL in Studio.
  Keep existing public imports working; files marked “Compatibility imports” only
  forward older APIs. Add new behavior to the owning module, not the forwarding files.
- Keep tests under `tests/engine` or `tests/studio`. Browser tests run with their
  npm dependencies in `src/studio/web/test`. Use the focused targets in the README.
- When adding an engine package or runtime data, update the setuptools declarations
  and `release/core-files.txt`. Use `make core`, not a direct setuptools build: it stages only current inventory files, normalizes modes, and compares wheel payloads. Check the installed wheel as well as the checkout.
- Use `make setup-lab` and `make test-lab` only for research. Archived CLI commands
  run via `poetry run python -m lab`. Do not regenerate saved results to make tests pass.

## Private review policy

Internal review only until ownership, license, contribution terms and a private reporting channel are approved. Use Python's standard library for the core, keep versioned interfaces compatible, provide a minimal synthetic reproduction for a behavior change, and run the included offline tests before review. Test present, missing and corrected records, preserve the original knowledge cut, and never turn a missing observation into a positive result.

For behavioral comparisons include guidance, information lookup, constrained writing and simulated payments. Include both current and missing evidence and report regressions and truncations separately. Never submit private captures, production data, model weights, access tokens or vendor-owned datasets. Keep examples authored for public use distinct from training and evaluation material.
