# Vitryc name and Python installation

Use Vitryc for the private Python distribution, import and command. No rights or public registry reservations are implied.

## Why we retired the Argus name

Checked 26 December 2026 (US Central) against public product pages and [PyPI metadata](https://pypi.org/):

- [Argus AI Agent Observability](https://argusapp.io/) describes observing model calls, tools and actions. [ArgusLabs](https://github.com/ArgusLabs-ai/ARGUS) covers agent failures and replay. [Repello](https://docs.repello.ai/) and [Akto](https://ai-security-docs.akto.io/akto-argus-agentic-ai-security-for-homegrown-ai/overview) also use the name in agent runtime security.
- [argus-ai-sdk](https://pypi.org/project/argus-ai-sdk/) 0.2.3 and [argus-agents](https://pypi.org/project/argus-agents/) 0.19.0 each document importing **argus**. The [argus](https://pypi.org/project/argus/) distribution name is already used for unrelated camera work. `argus-integrity` returned no PyPI project at the time of checking; that neither reserves the name nor isolates imports.

## Product scope

[LangSmith](https://docs.langchain.com/langsmith/observability) and [Langfuse](https://langfuse.com/docs/observability/overview) already cover agent tracing. [ThreatClaw's Argus](https://argus.threatclaw.ai/about) also describes action governance and provenance. These pages indicate positioning, not independent product testing. Do not market basic capture or replay as unique. The narrower question to test with operators is whether reconciling authorization, external outcomes and later corrections produces fewer unsupported decisions or less manual review than their current tools.

## Check your environment

Use a dedicated virtual environment. Install the private wheel, **not** a similarly named public package. From the source checkout, with the release wheel in `dist/`:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install ./dist/vitryc-0.27.0rc2-py3-none-any.whl
python -I tools/check_namespace.py
```

The script uses the standard library and does not import `vitryc`. It checks installed file ownership, the resolved package path, console script metadata and the selected shell executable. Exit 0 means the check found only `vitryc` providing both names and the matching paths. Exit 1 means inspect the JSON. Recreate a clean environment rather than uninstalling overlapping packages in place. This is a wheel installation check, not an editable-source or file authenticity check. `-I` deliberately excludes the source checkout and user-site packages; use the same interpreter and environment that will run the app.
